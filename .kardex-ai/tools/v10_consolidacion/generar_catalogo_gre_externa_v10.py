"""Genera backend/app/data/gre_externa_catalogo_v1.json a partir de los archivos oficiales descargados (no se versionan: el directorio INEI
contiene datos personales de autoridades). Reproducible: mismas fuentes -> mismos bytes. Solo lee; no contacta ningún servicio.

Uso: python -I generar_catalogo_gre_externa_v10.py <dir_fuentes> <salida.json>
  <dir_fuentes>/sunat/anexo1-000240-2024.pdf, anexo-000108-2026.pdf, 000108-2026.pdf, 000124-2026.pdf, 000240-2024.pdf
  <dir_fuentes>/inei/directorio_nov2026.xlsx, ubigeo2022.xlsx
Requiere pdftotext (poppler). Las reglas por motivo son decisiones de Kardex trazadas a filas del XSL oficial ya fijado en gre5c."""
import hashlib, json, re, subprocess, sys, unicodedata, zipfile, xml.etree.ElementTree as ET
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[3]
GRE5C = RAIZ / 'backend/app/services/gre5c/data'
SUNAT = 'https://www.sunat.gob.pe/legislacion/superin/'
CONSULTA = '2026-11-07'

# Reglas condicionales del XSL oficial de la GRE remitente (gre5c/data/reglas_remitente.json, SUNAT 25/09/2026). 'filas' = filas del XSL.
# destinatario: DISTINTO (filas 121) / IGUAL (fila 122) al remitente; destinatario_ruc: tipo 6 obligatorio (fila 116).
# Severidad OBSERV de SUNAT -> observación visible, no rechazo (la guía ya fue aceptada por SUNAT con esa observación).
COMUN = dict(destinatario=None, destinatario_ruc=False, requiere_descripcion=False, proveedor='NO_APLICA', comprador='NO_APLICA', establecimientos=False,
             llegada=True, docs_emisor={}, salida=True, registro=True, bloqueo=None)
POLITICA = {
    '01': dict(destinatario='DISTINTO', docs_emisor={'01': 'REMITENTE', '03': 'REMITENTE', '12': 'REMITENTE'}, filas=[102, 121, 442]),
    '02': dict(destinatario='IGUAL', proveedor='ESPERADO', proveedor_tipos=['1', '4', '6', '7'], docs_emisor={'04': 'REMITENTE', '48': 'REMITENTE'}, salida=False,
               nota_salida='Una compra trae bienes al remitente desde un tercero: sustenta un ingreso, no una salida de stock.', filas=[104, 122, 134, 135, 142, 143, 147, 155]),
    '03': dict(destinatario='DISTINTO', comprador='ESPERADO', docs_emisor={'01': 'REMITENTE', '03': 'REMITENTE', '12': 'REMITENTE'}, filas=[102, 121, 159, 160, 165, 169, 170, 178, 442]),
    '04': dict(destinatario='IGUAL', establecimientos=True, filas=[122, 416, 421, 443, 448]),
    '05': dict(destinatario='DISTINTO', filas=[121, 442]),
    '06': dict(destinatario='DISTINTO', destinatario_ruc=True, docs_emisor={'01': 'DESTINATARIO', '03': 'DESTINATARIO', '12': 'DESTINATARIO'}, filas=[105, 116, 121, 442]),
    '07': dict(destinatario='IGUAL', proveedor='ESPERADO', proveedor_tipos=['6'], salida=False,
               nota_salida='El recojo de bienes transformados los devuelve al remitente: sustenta un ingreso, no una salida de stock.', filas=[122, 134, 136, 142, 147, 155]),
    '08': dict(registro=False, salida=False, filas=[50, 51, 78, 79, 193, 197, 204, 210, 212, 213, 222, 257, 408, 409, 415, 422, 461, 469, 492]),
    '09': dict(registro=False, salida=False, filas=[50, 51, 80, 81, 193, 199, 209, 221, 222, 436, 450, 461, 492, 510, 511]),
    '13': dict(requiere_descripcion=True, proveedor='OPCIONAL', comprador='OPCIONAL', filas=[52, 134, 137, 159, 160, 188, 189, 190, 192]),
    '14': dict(destinatario='DISTINTO', filas=[121, 442]),
    '17': dict(destinatario='DISTINTO', destinatario_ruc=True, filas=[116, 121, 442]),
    '18': dict(destinatario='IGUAL', llegada=False, filas=[122, 433, 439, 449]),
    '19': dict(registro=False, salida=False, filas=[54, 55, 57, 58, 59, 60, 116, 255, 262, 407, 408, 444, 448, 462, 470, 482, 512, 513, 514, 515, 516]),
}
BLOQUEO_ADUANERO = ('Traslado de comercio exterior: exige DAM/DS/Manifiesto de Carga con formato por régimen, puerto o aeropuerto validado contra su '
                    'catálogo, contenedores, precintos, bultos e indicadores (RS 000240-2024 y RS 000108-2026). Esos catálogos y reglas no están '
                    'integrados en Kardex: el registro de esta GRE queda bloqueado; los demás motivos no se ven afectados.')
# Catálogo 61 (RS 000108-2026, Anexo I): documentos relacionados admitidos en los motivos habilitados. Los aduaneros y de zonas francas
# (50, 52, 91, 92, 93, 94, 95) acompañan a 08/09/19 o a reglas no integradas; 81 (SCOP) y 82 (declaración de mudanza) no tienen RUC emisor.
DOCUMENTOS_ADMITIDOS = ['01', '03', '04', '09', '12', '31', '48', '49', '80']


def sha(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def texto_pdf(p):
    return subprocess.run(['pdftotext', '-raw', str(p), '-'], check=True, capture_output=True).stdout.decode('latin-1')


def catalogo_20(pdf):
    t = texto_pdf(pdf); i = t.index('Código de motivo de traslado'); bloque = t[i:t.index('(...)', i)]
    filas = re.findall(r'^([0-9]{2}) (.+?)\s*$', bloque, re.M)
    assert [c for c, _ in filas] == ['01', '02', '03', '04', '05', '06', '07', '08', '09', '13', '14', '17', '18', '19'], filas
    return [dict(codigo=c, descripcion=d) for c, d in filas]


def xlsx_filas(path):
    m = '{http://schemas.openxmlformats.org/spreadsheetml/2006/main}'; z = zipfile.ZipFile(path)
    comp = [''.join(t.text or '' for t in si.iter(m + 't')) for si in ET.fromstring(z.read('xl/sharedStrings.xml')).findall(m + 'si')]
    for row in ET.fromstring(z.read('xl/worksheets/sheet1.xml')).iter(m + 'row'):
        out = {}
        for c in row.findall(m + 'c'):
            v = c.find(m + 'v'); out[re.match('[A-Z]+', c.get('r')).group(0)] = (comp[int(v.text)] if c.get('t') == 's' else v.text) if v is not None else None
        yield out


def norm(v): return ''.join(c for c in unicodedata.normalize('NFKD', (v or '').strip().upper()) if not unicodedata.combining(c))


def contraste_ubigeo(dir_inei):
    snap = json.loads((GRE5C / 'ubigeos_inei.json').read_text(encoding='utf-8')); sfs = json.loads((GRE5C / 'catalogo_13.json').read_text(encoding='utf-8'))
    d26, actualizado = {}, None
    for f in xlsx_filas(dir_inei / 'directorio_nov2026.xlsx'):
        a = f.get('A') or ''
        if a.startswith('Actualizado al'): actualizado = a.split('al', 1)[1].strip()
        if re.fullmatch('[0-9]{6}', a):
            assert a not in d26, a; d26[a] = tuple(re.sub(r'\s*[0-9]/$', '', (f.get(k) or '').strip()) for k in 'BCD')
    u22 = {f['A']: (f['B'], f['C'], f['D']) for i, f in enumerate(xlsx_filas(dir_inei / 'ubigeo2022.xlsx')) if i and f.get('A')}
    assert set(d26) == set(snap), 'El directorio INEI vigente difiere del snapshot fijado: regenerar el snapshot antes de continuar'
    distintos = [c for c in d26 if tuple(map(norm, d26[c])) != tuple(norm(snap[c][k]) for k in ('departamento', 'provincia', 'distrito'))]
    assert not distintos, distintos
    return dict(
        vigente=dict(archivo='backend/app/services/gre5c/data/ubigeos_inei.json', sha256=sha(GRE5C / 'ubigeos_inei.json'), distritos=len(snap),
                     origen='INEI, Directorio Nacional de Municipalidades Provinciales y Distritales (snapshot fijado en gre5c, 14/10/2026)'),
        contraste=[dict(fuente='INEI, Directorio Nacional de Municipalidades 2026, actualizado al ' + actualizado,
                        url='https://www.gob.pe/institucion/inei/informes-publicaciones/3908763-directorio-nacional-de-municipalidades-provinciales-y-distritales-octubre-2024',
                        archivo='3908763-directorio-nacional-de-municipalidades-provinciales-y-distritales-noviembre-2026.xlsx', sha256=sha(dir_inei / 'directorio_nov2026.xlsx'),
                        consultado=CONSULTA, distritos=len(d26), coincidencia='codigos y nombres identicos al snapshot (sin las notas al pie)'),
                   dict(fuente='INEI, UBIGEO 2022 (1891 distritos), Plataforma Nacional de Datos Abiertos',
                        url='https://www.datosabiertos.gob.pe/sites/default/files/UBIGEO%202022_1891%20distritos.xlsx', sha256=sha(dir_inei / 'ubigeo2022.xlsx'),
                        consultado=CONSULTA, distritos=len(u22), ausentes_en_2026=sorted(set(u22) - set(d26)), nuevos_desde_2022=sorted(set(d26) - set(u22)),
                        cambios_denominacion=sorted([c, ' / '.join(u22[c]), ' / '.join(d26[c])] for c in set(u22) & set(d26) if tuple(map(norm, u22[c])) != tuple(map(norm, d26[c]))))],
        notas_inei={c: v['nota'] for c, v in sorted(snap.items()) if v.get('nota')},
        no_confirmados_sfs=sorted(c for c in snap if c not in sfs),
        regla='Partida y llegada deben pertenecer al directorio INEI vigente (distrito). Un código del INEI ausente del snapshot SFS 2.5 se admite con '
              'observación visible: la GRE ya fue emitida y aceptada en SUNAT. No se infiere, rellena ni corrige ningún código.')


def main(dir_fuentes, salida):
    s = Path(dir_fuentes) / 'sunat'; reglas = json.loads((GRE5C / 'MANIFEST.json').read_text(encoding='utf-8'))
    motivos = []
    for m in catalogo_20(s / 'anexo1-000240-2024.pdf'):
        p = {**COMUN, **POLITICA[m['codigo']]}
        if not p['registro']: p['bloqueo'] = BLOQUEO_ADUANERO
        motivos.append({**m, **p})
    datos = dict(
        version='GRE_EXT_CATALOGO_V1', generado_por='.kardex-ai/tools/v10_consolidacion/generar_catalogo_gre_externa_v10.py', consultado=CONSULTA,
        catalogo_20=dict(
            norma='Resolución de Superintendencia N.° 000240-2024/SUNAT, Anexo I (art. 5.1: sustituye el catálogo 20 del anexo 8 de la RS 097-2012/SUNAT)',
            fecha_norma='2024-11-12', vigencia_desde='2024-11-14', url=SUNAT + '2024/anexo1-000240-2024.pdf', sha256=sha(s / 'anexo1-000240-2024.pdf'),
            normas_posteriores_revisadas=[
                dict(norma='RS N.° 000240-2024/SUNAT (texto)', url=SUNAT + '2024/000240-2024.pdf', sha256=sha(s / '000240-2024.pdf'),
                     efecto='Crea el motivo 19 (traslado de mercancía extranjera) y sus requisitos.'),
                dict(norma='RS N.° 000108-2026/SUNAT (29/05/2026, vigente 01/06/2026)', url=SUNAT + '2026/000108-2026.pdf', sha256=sha(s / '000108-2026.pdf'),
                     efecto='Su Anexo I sustituye los catálogos 55 y 61; no modifica el catálogo 20. Ajusta requisitos de 08, 09 y 19 (contenedores, precintos, bultos, cita/orden de entrega).'),
                dict(norma='RS N.° 000108-2026/SUNAT, Anexos', url=SUNAT + '2026/anexo-000108-2026.pdf', sha256=sha(s / 'anexo-000108-2026.pdf'),
                     efecto='Anexo 12 (campos 23-28, 39, 39-A, 47-49, 54) y anexo 14 UBL: el motivo usa el catálogo 20 (listURI catalogo20).'),
                dict(norma='RS N.° 000124-2026/SUNAT (26/06/2026)', url=SUNAT + '2026/000124-2026.pdf', sha256=sha(s / '000124-2026.pdf'),
                     efecto='Posterga al 01/11/2026 la derogación del acápite 3.2.9.1 del RCP (ticket de salida). No modifica el catálogo 20.')],
            reglas_condicionales=dict(fuente='ValidaExprRegGreRemitente-2.0.1.xsl', sha256=reglas['source_hashes']['sources/sfs25/ValidaExprRegGreRemitente-2.0.1.xsl'],
                                      filas='backend/app/services/gre5c/data/reglas_remitente.json', version=reglas['sunat_version']),
            motivos=motivos),
        documentos_relacionados=dict(fuente='RS N.° 000108-2026/SUNAT, Anexo I, catálogo 61 (versión 2.0)', admitidos=DOCUMENTOS_ADMITIDOS),
        ubigeo=contraste_ubigeo(Path(dir_fuentes) / 'inei'))
    Path(salida).write_bytes((json.dumps(datos, ensure_ascii=False, indent=1, sort_keys=True) + '\n').encode('utf-8'))
    print(salida, sha(salida))


if __name__ == '__main__':
    main(*sys.argv[1:3])
