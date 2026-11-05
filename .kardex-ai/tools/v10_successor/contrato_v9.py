"""Contrato del candidato V9, no activo. Uso: contrato_v9.py sellar | validar [--negative-controls]
Fija qué archivos difieren del candidato V8, exige los invariantes y comprueba que cada mutación se detecta. No registra ningún gate."""
import hashlib, json, re, subprocess, sys
from pathlib import Path
AQUI = Path(__file__).resolve().parent; REPO = AQUI.parents[2]; V8 = Path('D:/KardexV8Candidate/backend'); V9 = Path('D:/KardexV9Candidate/backend'); SELLO = AQUI / 'contrato_v9.json'
sha = lambda b: hashlib.sha256(b).hexdigest()
L = lambda n: (V9 / n).read_text(encoding='utf-8-sig')
FIJOS = re.compile(r'ALM-001|HSE-EPP|HSE-BOT|HSE-KIT|HSE-GEN')


def arbol(raiz):
    return {str(p.relative_to(raiz)).replace('\\', '/'): p for d in ('app', 'migrations/versions', 'scripts') for p in (raiz / d).rglob('*.py') if '__pycache__' not in p.parts}


def sin_comentarios(t):
    return '\n'.join(l for l in t.splitlines() if not l.lstrip().startswith('#'))


def invariantes(leer, rutas):
    dep = leer('app/core/dependencies.py'); sc = leer('app/services/proyecto_scope.py'); mo = leer('app/services/modulos_organizacion.py'); mat = leer('app/services/gre5e/material.py'); cdr = leer('app/services/gre5e/cdr_adaptador.py'); sec = leer('app/services/gre5e/secretos_proveedor.py'); g = leer('app/services/gre.py'); co = leer('app/services/gre5e/cdr_confianza.py'); pdf = leer('app/services/orden_compra_pdf.py'); op = leer('app/services/almacen_operativo.py'); oc = leer('app/services/orden_compra.py'); ins = leer('scripts/instalar_cliente.py'); cl = leer('scripts/install_clean.py'); mi = leer('migrations/versions/a3b4c5d6e7f8_cliente_configurable.py'); sv = leer('app/services/gre5e/service.py')
    def exige(c, codigo): assert c, codigo
    # Herencia de V8: compuerta, módulos, salida real bloqueada.
    exige("'RHIDROPERU'" not in dep and "'RHIDROPERU'" not in sc, 'DEPENDE_DEL_CODIGO_DE_EMPRESA')
    exige('not modulo_habilitado(db, usuario.tenant_id, MODULO_OPERACION_HISTORICA) and not endpoint_empresarial_habilitado(db,usuario,endpoint)' in dep, 'COMPUERTA_RETIRADA')
    exige("return modulo_habilitado(db, usuario.tenant_id, propio)" in sc, 'MODULO_NO_COMPROBADO')
    exige('operacion_historica' not in mo and 'modulos_separados' not in mo, 'MODULO_INTERNO_CONTRATABLE')
    exige('ANCLAS_OFICIALES=()' in co, 'ANCLA_OFICIAL_REGISTRADA')
    exige("raise HTTPException(409, 'Falta CDR SUNAT confiable" in g and 'raise HTTPException(409, EMISION_NO_CONFIGURADA)' in g, 'SALIDA_O_EMISION_ABIERTA')
    exige('self.autentica_oficial and self.firma_verificada and self.procedencia is Procedencia.TRANSPORTE_SUNAT_AUTENTICADO' in cdr, 'AUTORIZA_SIN_AUTENTICIDAD')
    exige('oficiales = tuple(anclas) if proc is Procedencia.TRANSPORTE_SUNAT_AUTENTICADO else ()' in cdr, 'SIMULADOR_CON_ANCLAS')
    exige('self._aes().encrypt(nonce, contenido, _aad(ref, tipo))' in sec, 'SECRETO_SIN_AMBITO')
    # Propio de V9: ningún cliente fijado en el código.
    for n in rutas:
        if n.startswith('app/') and not n.endswith('almacen_operativo.py'):
            exige(not FIJOS.search(sin_comentarios(leer(n))), 'CODIGO_DE_ALMACEN_FIJO: ' + n)
    exige('RHIDROPERU' not in pdf and '20609428407' not in pdf and 'Santa Anita' not in pdf, 'PDF_CON_DATOS_FIJOS')
    exige('raise error_configuracion' in op or 'def error_configuracion' in op, 'SIN_ERROR_DE_CONFIGURACION')
    exige("HTTPException(409" in op or 'status_code=409' in op, 'ERROR_DE_CONFIGURACION_NO_CONTROLADO')
    # Módulos independientes y lectura de stock sin ampliar a otros.
    exige("'modulos_separados'" in leer('migrations/versions/a3b4c5d6e7f8_cliente_configurable.py') and "MODULO_SEPARACION = 'modulos_separados'" in sc, 'SEPARACION_RETIRADA')
    exige("code == '__supplier_portal__'" in sc and sc.count("return 'portal_proveedores'") == 2, 'PORTAL_NO_SEPARADO')
    exige("WHERE tm.tenant_id=:t AND tm.habilitado AND m.codigo='modulos_separados'" in op, 'LECTURA_STOCK_SIN_LIMITE_DE_ORGANIZACION')
    exige("rol IN ('ADMIN','ALMACEN','HSE')" in op, 'LECTURA_STOCK_A_OTROS_ROLES')
    exige("modulo_contratado(db, usuario.tenant_id, 'portal_proveedores')" in oc, 'ACEPTACION_INTERNA_CON_PORTAL')
    exige('REGISTRAR_ACEPTACION_INTERNA_ORDEN_COMPRA' in oc, 'ACEPTACION_SIN_AUDITORIA')
    # Instalación: una organización por base, sin secretos por argumentos, sin tocar bases ocupadas.
    exige("'This installation already belongs to another organization'" in cl, 'VARIAS_ORGANIZACIONES_POR_BASE')
    exige('--password' not in ins and "environ['KARDEX_ADMIN" not in ins and 'SECRETOS_DIR_NO_VACIO' in ins and 'IDENTIDAD_DE_BASE_DISTINTA' in ins, 'INSTALADOR_INSEGURO')
    exige('operacion_historica' not in ins, 'INSTALADOR_ABRE_HISTORICA')
    # Migración: solo añade; los almacenes existentes no se tocan.
    exige('UPDATE almacenes' not in mi and 'DELETE FROM almacenes' not in mi and 'INSERT INTO almacenes' not in mi, 'MIGRACION_ALTERA_ALMACENES')
    exige("t.codigo='RHIDROPERU' AND e.tipo='PRINCIPAL' AND e.domicilio_fiscal IS NULL" in mi, 'MIGRACION_SOBRESCRIBE_FISCALES')
    # Integraciones: CDR en el flujo, firma real prohibida.
    exige("if dictamen.estado.value=='INVALIDA':raise ErrorConector" in sv, 'CDR_INVALIDA_SE_GUARDA')
    exige(mat.count("'SOLO_CERTIFICADOS_SINTETICOS_EN_ESTA_FASE'") == 2, 'CERTIFICADO_REAL_ADMITIDO')
    exige("raise ErrorConector('CREDENCIAL_DE_OTRO_RUC')" in sec, 'CREDENCIAL_SIN_RUC')
    exige("fila.get('simulado') is not False" in cdr, 'SIMULADA_AUTORIZA')
    # Fecha operativa, catálogo explícito y datos fiscales propios.
    gx = leer('app/services/gre_xml.py'); pr = leer('app/services/gre5e/preparacion.py'); rq = leer('app/services/requerimiento.py'); hp = leer('app/services/hora_peru.py')
    exige("ZoneInfo('America/Lima')" in hp, 'ZONA_NO_OPERATIVA')
    exige('fecha_operativa(issue)' in gx and "d['emision'].astimezone(ZONA_OPERATIVA)" in gx, 'EMISION_SIN_ZONA')
    exige('ahora=ahora_peru()' in pr and 'datos.fecha_inicio_traslado < hoy_peru()' in g and 'date.today()' not in g, 'FECHA_DE_RELOJ_LOCAL')
    exige('.catalogo_abierto).where(' in rq and ') is not True' in rq, 'CATALOGO_ABIERTO_POR_AUSENCIA')
    exige('CONFIG_AREA_SIN_CATALOGO_EXPLICITO' in ins, 'INSTALADOR_ABRE_CATALOGO_SIN_ELECCION')
    exige('server_default=sa.false()' in mi, 'CATALOGOS_EXISTENTES_ABIERTOS')
    exige('Perfil fiscal empresarial no configurado' in pdf and 'status_code=503' in pdf, 'PDF_SIN_ERROR_DE_CONFIGURACION')


MUTACIONES = {
    'compuerta_retirada': ('app/core/dependencies.py', 'and not endpoint_empresarial_habilitado(db,usuario,endpoint)', 'and False'),
    'ancla_registrada': ('app/services/gre5e/cdr_confianza.py', 'ANCLAS_OFICIALES=()', "ANCLAS_OFICIALES=(b'x',)"),
    'salida_abierta': ('app/services/gre.py', "raise HTTPException(409, 'Falta CDR SUNAT confiable", "return None  # 'Falta CDR SUNAT confiable"),
    'autoriza_sin_autenticidad': ('app/services/gre5e/cdr_adaptador.py', 'self.autentica_oficial and self.firma_verificada and', ''),
    'vuelve_alm001': ('app/services/compra.py', 'def ', "ALMACEN = 'ALM-001'\ndef "),
    'pdf_con_ruc_fijo': ('app/services/orden_compra_pdf.py', 'def ', "RUC = '20609428407'\ndef "),
    'portal_junto_a_almacen': ('app/services/proyecto_scope.py', "return 'portal_proveedores'", "return None"),
    'stock_a_toda_organizacion': ('app/services/almacen_operativo.py', "WHERE tm.tenant_id=:t AND tm.habilitado AND m.codigo='modulos_separados'", 'WHERE tm.tenant_id=:t'),
    'stock_a_consulta': ('app/services/almacen_operativo.py', "rol IN ('ADMIN','ALMACEN','HSE')", "rol IN ('ADMIN','ALMACEN','HSE','CONSULTA')"),
    'aceptacion_interna_con_portal': ('app/services/orden_compra.py', "modulo_contratado(db, usuario.tenant_id, 'portal_proveedores')", 'False'),
    'aceptacion_sin_auditar': ('app/services/orden_compra.py', 'REGISTRAR_ACEPTACION_INTERNA_ORDEN_COMPRA', 'ACCION'),
    'varias_organizaciones': ('scripts/install_clean.py', "'This installation already belongs to another organization'", "'ok'"),
    'instalador_con_historica': ('scripts/instalar_cliente.py', "MODULOS_VALIDOS = {", "MODULOS_VALIDOS = {'operacion_historica', "),
    'instalador_sobre_secretos': ('scripts/instalar_cliente.py', 'SECRETOS_DIR_NO_VACIO', 'OK'),
    'migracion_altera_almacenes': ('migrations/versions/a3b4c5d6e7f8_cliente_configurable.py', 'def downgrade', "op.execute('UPDATE almacenes SET activo=TRUE')\ndef downgrade"),
    'migracion_sobrescribe': ('migrations/versions/a3b4c5d6e7f8_cliente_configurable.py', ' AND e.domicilio_fiscal IS NULL', ''),
    'cdr_invalida_guardada': ('app/services/gre5e/service.py', "if dictamen.estado.value=='INVALIDA':raise ErrorConector", "if False:raise ErrorConector"),
    'certificado_real': ('app/services/gre5e/material.py', "'SOLO_CERTIFICADOS_SINTETICOS_EN_ESTA_FASE'", "'OK'"),
    'credencial_de_cualquiera': ('app/services/gre5e/secretos_proveedor.py', "raise ErrorConector('CREDENCIAL_DE_OTRO_RUC')", 'pass'),
    'emision_en_utc': ('app/services/gre_xml.py', 'fecha_operativa(issue)', 'issue.date()'),
    'xml_sin_zona': ('app/services/gre_xml.py', "d['emision'].astimezone(ZONA_OPERATIVA)", "d['emision']"),
    'traslado_con_reloj_local': ('app/services/gre.py', 'datos.fecha_inicio_traslado < hoy_peru()', 'datos.fecha_inicio_traslado < date.today()'),
    'zona_equivocada': ('app/services/hora_peru.py', "ZoneInfo('America/Lima')", "ZoneInfo('UTC')"),
    'catalogo_abierto_por_ausencia': ('app/services/requerimiento.py', ') is not True', ') is False'),
    'instalador_sin_eleccion_de_catalogo': ('scripts/instalar_cliente.py', 'CONFIG_AREA_SIN_CATALOGO_EXPLICITO', 'OK'),
    'catalogos_existentes_abiertos': ('migrations/versions/a3b4c5d6e7f8_cliente_configurable.py', 'server_default=sa.false()', 'server_default=sa.true()'),
    'fiscal_de_RHIDROPERU_para_todos': ('migrations/versions/a3b4c5d6e7f8_cliente_configurable.py', "t.codigo='RHIDROPERU' AND ", ''),
    'pdf_sin_error': ('app/services/orden_compra_pdf.py', 'Perfil fiscal empresarial no configurado', 'ok'),
    'simulada_autoriza': ('app/services/gre5e/cdr_adaptador.py', "fila.get('simulado') is not False", 'False'),
}


def actuales():
    a, b = arbol(V8), arbol(V9); cambiados = {n for n in a.keys() & b.keys() if a[n].read_bytes() != b[n].read_bytes()}; nuevos = set(b) - set(a); retirados = set(a) - set(b)
    return cambiados, nuevos, retirados, b


def controles(rutas):
    res = {}
    for nombre, (ruta, viejo, nuevo) in MUTACIONES.items():
        t = L(ruta); assert viejo in t, 'MUTACION_SIN_ANCLA: ' + nombre
        mutado = t.replace(viejo, nuevo, 1)
        try:
            invariantes(lambda n: mutado if n == ruta else L(n), rutas); res[nombre] = False
        except AssertionError:
            res[nombre] = True
    return res


def main():
    accion = sys.argv[1]; cambiados, nuevos, retirados, b = actuales(); rutas = sorted(cambiados | nuevos); assert not retirados, retirados
    invariantes(L, rutas)
    huellas = {n: sha(b[n].read_bytes()) for n in rutas}
    if accion == 'sellar':
        SELLO.write_text(json.dumps(dict(activo=False, base='V8', cabeza='a3b4c5d6e7f8', archivos=huellas), indent=1, ensure_ascii=False), encoding='utf-8'); print('SELLADO', len(huellas)); return
    sello = json.loads(SELLO.read_text(encoding='utf-8')); assert sello['archivos'] == huellas and sello['activo'] is False, 'CANDIDATO_ALTERADO'
    salida = dict(V9='PASS', archivos=len(huellas), activo=False)
    if '--negative-controls' in sys.argv:
        r = controles(rutas); salida['controles'] = f"{sum(r.values())}/{len(r)}"; fallan = [k for k, v in r.items() if not v]; salida['no_detectadas'] = fallan; assert not fallan, fallan
    # Los candidatos previos siguen intactos: V8 valida también V7 y V6.
    v8 = subprocess.run([sys.executable, str(AQUI.parent / 'gre-multicliente-v1/contrato_v8.py'), 'validar'], capture_output=True, text=True, encoding='utf-8', stdin=subprocess.DEVNULL, timeout=280); salida['V8'] = 'PASS' if v8.returncode == 0 else 'FAIL ' + v8.stderr[-160:]
    print(json.dumps(salida, ensure_ascii=False)); (AQUI / 'RESULTADOS_CONTRATO_V9.json').write_text(json.dumps(salida, ensure_ascii=False, indent=1), encoding='utf-8'); sys.exit(0 if v8.returncode == 0 else 1)


if __name__ == '__main__':
    main()
