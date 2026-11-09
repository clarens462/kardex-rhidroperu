"""UAT-004: guardián del simulador, bloqueo de red, PDF rotulado y aislamiento estático. Sin base de datos ni red."""
import ast
import json
import re
import socket
import zlib
from datetime import date, timedelta
from pathlib import Path

import pytest

from app.services import gre_simulada_guardia as guardia
from app.services import instancia_ensayo, sin_red
from app.services.gre_simulada_pdf import LEYENDAS, generar

APP = Path(__file__).resolve().parents[1] / 'app'
CLAVE = 'secreto-de-prueba-uat004'
IDENTIDAD = ('7000000000000000001', 'kardex_ensayo', ['ORG_ENSAYO'])
HOY = date(2026, 11, 9)


@pytest.fixture
def recibo(tmp_path, monkeypatch):
    def hacer(**cambios):
        base = dict(datos='SINTETICOS', desechable=True, system_identifier=IDENTIDAD[0], database=IDENTIDAD[1], organizacion=IDENTIDAD[2][0])
        base['firma'] = instancia_ensayo.firmar(base, CLAVE)
        base.update(alcance=['GRE_SIMULADA'], vigente_desde=(HOY - timedelta(days=1)).isoformat(), vigente_hasta=(HOY + timedelta(days=7)).isoformat(), instancia='DEV_UAT004')
        base['firma_simulador'] = guardia.firmar_alcance(base, CLAVE)
        base.update(cambios)
        ruta = tmp_path / 'recibo.json'; ruta.write_text(json.dumps(base), encoding='utf-8')
        return ruta
    monkeypatch.setenv('JWT_SECRET_KEY', CLAVE); monkeypatch.setenv('KARDEX_GRE_ENSAYO_SALIDA', '1'); monkeypatch.setenv('KARDEX_INSTANCIA', 'DEV_UAT004')
    monkeypatch.setattr(instancia_ensayo, 'identidad_conexion', lambda db: IDENTIDAD)
    monkeypatch.setattr('app.services.hora_peru.hoy_peru', lambda: HOY)
    return hacer


def _motivo(monkeypatch, ruta):
    monkeypatch.setenv('KARDEX_ENSAYO_RECIBO', str(ruta))
    return guardia.motivo_rechazo_simulador(object())


def test_recibo_valido_habilita(recibo, monkeypatch):
    assert _motivo(monkeypatch, recibo()) is None


@pytest.mark.parametrize('cambio, motivo', [
    (dict(alcance=['OTRO']), 'SIMULADOR_SIN_FIRMA_VALIDA'),          # alterar el alcance rompe la segunda firma
    (dict(vigente_hasta='2099-01-01'), 'SIMULADOR_SIN_FIRMA_VALIDA'),
    (dict(instancia='OTRA'), 'SIMULADOR_SIN_FIRMA_VALIDA'),
    (dict(firma_simulador='0' * 64), 'SIMULADOR_SIN_FIRMA_VALIDA'),
    (dict(firma_simulador=None), 'SIMULADOR_SIN_FIRMA_VALIDA'),
    (dict(datos='REALES'), 'RECIBO_SIN_FIRMA_VALIDA'),               # el recibo base sigue protegido por su propia firma
    (dict(organizacion='OTRA_ORG'), 'RECIBO_SIN_FIRMA_VALIDA'),
])
def test_recibo_alterado_rechaza(recibo, monkeypatch, cambio, motivo):
    assert _motivo(monkeypatch, recibo(**cambio)) == motivo


def test_recibo_sin_alcance_del_simulador(recibo, monkeypatch, tmp_path):
    ruta = recibo(); datos = json.loads(ruta.read_text(encoding='utf-8'))
    for k in ('alcance', 'vigente_desde', 'vigente_hasta', 'instancia', 'firma_simulador'):
        datos.pop(k)
    ruta.write_text(json.dumps(datos), encoding='utf-8')  # recibo de ensayo antiguo: válido para las otras vías, no para el simulador
    assert _motivo(monkeypatch, ruta) == 'SIMULADOR_SIN_FIRMA_VALIDA'
    assert instancia_ensayo.motivo_rechazo(object()) is None


def test_alcance_firmado_pero_ajeno(recibo, monkeypatch):
    ruta = recibo(); datos = json.loads(ruta.read_text(encoding='utf-8'))
    datos['alcance'] = ['GRE_EXTERNA']; datos['firma_simulador'] = guardia.firmar_alcance(datos, CLAVE)
    ruta.write_text(json.dumps(datos), encoding='utf-8')
    assert _motivo(monkeypatch, ruta) == 'SIMULADOR_FUERA_DE_ALCANCE'


def test_vigencia_vencida(recibo, monkeypatch):
    ruta = recibo(); datos = json.loads(ruta.read_text(encoding='utf-8'))
    datos['vigente_hasta'] = (HOY - timedelta(days=1)).isoformat(); datos['firma_simulador'] = guardia.firmar_alcance(datos, CLAVE)
    ruta.write_text(json.dumps(datos), encoding='utf-8')
    assert _motivo(monkeypatch, ruta) == 'SIMULADOR_FUERA_DE_VIGENCIA'


def test_otra_instancia(recibo, monkeypatch):
    ruta = recibo(); monkeypatch.setenv('KARDEX_INSTANCIA', 'OWNER_UAT')
    assert _motivo(monkeypatch, ruta) == 'INSTANCIA_DISTINTA'


def test_solo_variables_no_habilita(recibo, monkeypatch):
    monkeypatch.delenv('KARDEX_ENSAYO_RECIBO', raising=False)
    assert guardia.motivo_rechazo_simulador(object()) == 'SIN_RECIBO'
    monkeypatch.setenv('KARDEX_GRE_ENSAYO_SALIDA', '0'); monkeypatch.setenv('KARDEX_ENSAYO_RECIBO', str(recibo()))
    assert guardia.motivo_rechazo_simulador(object()) == 'ENTORNO_SIN_ENSAYO'


def test_otro_secreto_otra_base(recibo, monkeypatch):
    ruta = recibo(); monkeypatch.setenv('JWT_SECRET_KEY', 'otra-instalacion')
    assert _motivo(monkeypatch, ruta) == 'RECIBO_SIN_FIRMA_VALIDA'
    monkeypatch.setenv('JWT_SECRET_KEY', CLAVE); monkeypatch.setattr(instancia_ensayo, 'identidad_conexion', lambda db: ('otro', IDENTIDAD[1], IDENTIDAD[2]))
    assert _motivo(monkeypatch, ruta) == 'CLUSTER_DISTINTO'
    monkeypatch.setattr(instancia_ensayo, 'identidad_conexion', lambda db: (IDENTIDAD[0], IDENTIDAD[1], ['ORG_ENSAYO', 'OTRA']))
    assert _motivo(monkeypatch, ruta) == 'ORGANIZACION_DISTINTA'


def test_controles_reales_abiertos_cierran_el_simulador(recibo, monkeypatch):
    from app.services import gre_externa, salida_entrega
    ruta = recibo()
    monkeypatch.setattr(gre_externa, 'DESPACHO_REAL_AUTORIZADO', True)
    assert _motivo(monkeypatch, ruta) == 'CONTROL_REAL_ABIERTO'
    monkeypatch.setattr(gre_externa, 'DESPACHO_REAL_AUTORIZADO', False); monkeypatch.setattr(salida_entrega, 'EXCEPCIONES_VALIDADAS', frozenset({'X'}))
    assert _motivo(monkeypatch, ruta) == 'CONTROL_REAL_ABIERTO'


def test_controles_reales_siguen_cerrados():
    from app.services import gre_externa, gre_externa_habilitacion, salida_entrega
    assert gre_externa.DESPACHO_REAL_AUTORIZADO is False and gre_externa_habilitacion.MODO_REAL_HABILITABLE is False and salida_entrega.EXCEPCIONES_VALIDADAS == frozenset()


def test_sin_red_bloquea_y_cuenta():
    assert sin_red.instalado()
    antes = len(sin_red.intentos)
    with sin_red.sin_red():
        for intento in (lambda: socket.create_connection(('api-seguridad.sunat.gob.pe', 443), timeout=1),
                        lambda: socket.getaddrinfo('e-guiaremision.sunat.gob.pe', 443),
                        lambda: socket.socket().connect(('203.0.113.10', 443))):
            with pytest.raises(sin_red.ConexionProhibida):
                intento()
    assert len(sin_red.intentos) >= min(antes + 3, 50)
    assert any('sunat' in x for x in sin_red.intentos)


def test_sin_red_solo_dentro_del_bloque():
    assert not sin_red._activo.get()
    with sin_red.sin_red():
        assert sin_red._activo.get()
    assert not sin_red._activo.get()


VISTA = dict(numero='ENSAYO-SIM-000007', estado_texto='Aceptación simulada', remitente=dict(ruc='20000000001', razon_social='Empresa Ficticia de Ensayo SAC'),
             proyecto_nombre='Proyecto Ficticio Norte', almacen_codigo='ALM-PRUEBA', fecha_emision='2026-11-09', fecha_traslado='2026-11-10', observacion='Ensayo UAT-004',
             traslado=dict(motivo='13', motivo_nombre='Otros', motivo_descripcion='Traslado a obra de ensayo', modalidad='02', modalidad_nombre='Transporte privado',
                           destinatario=dict(tipo_documento='6', documento='20000000001', nombre='Empresa Ficticia de Ensayo SAC'),
                           partida=dict(ubigeo='150101', direccion='Av. Ficticia 123', lugar=dict(distrito='LIMA', provincia='LIMA', departamento='LIMA')),
                           llegada=dict(ubigeo='150132', direccion='Jr. Inventado 456'), peso_bruto='12.500', unidad_peso='KGM', vehiculo_placa='ABC123',
                           conductor=dict(tipo_documento='1', documento='12345678', nombre='Conductor Ficticio', licencia='Q12345678')),
             materiales_detalle=[dict(codigo='MAT-001', descripcion='Cable de ensayo', unidad='M', cantidad='5')],
             respuestas=[dict(creado_en='2026-11-09T10:00:00+00:00', escenario_texto='Aceptación simulada', codigo='SIM-ACEPTA', mensaje='Generada por el simulador local.')])


def _texto_pdf(contenido: bytes) -> str:
    import base64
    partes = []
    for m in re.finditer(rb'\nstream\r?\n(.*?)endstream', contenido, re.S):
        datos = m.group(1).strip()
        if datos.endswith(b'~>'):  # ReportLab: /ASCII85Decode /FlateDecode, sin el prefijo <~
            datos = base64.a85decode(datos[:-2])
        try:
            partes.append(zlib.decompress(datos))
        except zlib.error:
            partes.append(datos)
    return b'\n'.join(partes).decode('latin-1')


def test_pdf_valido_rotulado_y_determinista():
    a, b = generar(VISTA), generar(VISTA)
    assert a.startswith(b'%PDF-') and b'%%EOF' in a[-2048:] and len(a) > 2000
    assert a == b, 'el mismo estado debe producir los mismos bytes (vista previa = descarga)'
    texto = _texto_pdf(a)
    for frase in ('DOCUMENTO SIMULADO', 'SIN VALIDEZ TRIBUTARIA', 'NO EMITIDO POR SUNAT', 'NO AUTORIZA TRASLADO REAL', 'ENSAYO-SIM-000007', 'SIMULACI'):
        assert frase in texto, frase
    assert LEYENDAS == ('DOCUMENTO SIMULADO — SIN VALIDEZ TRIBUTARIA', 'NO EMITIDO POR SUNAT', 'NO AUTORIZA TRASLADO REAL')
    for oficial in ('GU\xcdA DE REMISI\xd3N ELECTR\xd3NICA', 'REMITENTE ELECTR', 'Representaci\xf3n impresa', 'CDR'):
        assert oficial not in texto.replace('sin CDR', ''), oficial


def test_pdf_cambia_con_el_estado():
    otro = dict(VISTA, estado_texto='Rechazo simulado')
    assert generar(otro) != generar(VISTA)


# ---------------------------------------------------------------- aislamiento estático
SIMULADOR = ('services/gre_simulada.py', 'services/gre_simulada_guardia.py', 'services/gre_simulada_pdf.py', 'api/gre_simulada.py', 'models/gre_simulada.py')
PROHIBIDOS = ('requests', 'httpx', 'urllib', 'http', 'socket', 'aiohttp', 'zeep', 'ssl', 'smtplib', 'ftplib', 'app.services.gre5e', 'app.services.gre_sunat',
              'app.services.gre_cliente_offline', 'app.services.gre_envios_offline', 'app.services.gre_firma', 'app.services.gre_xml', 'app.services.gre_validacion_sunat')


def _importaciones(ruta):
    arbol = ast.parse((APP / ruta).read_text(encoding='utf-8'))
    for nodo in ast.walk(arbol):
        if isinstance(nodo, ast.Import):
            yield from (a.name for a in nodo.names)
        elif isinstance(nodo, ast.ImportFrom):
            yield nodo.module or ''


@pytest.mark.parametrize('ruta', SIMULADOR)
def test_simulador_no_importa_clientes_de_red_ni_sunat(ruta):
    for modulo in _importaciones(ruta):
        assert not any(modulo == p or modulo.startswith(p + '.') for p in PROHIBIDOS), (ruta, modulo)


@pytest.mark.parametrize('ruta', SIMULADOR)
def test_simulador_sin_credenciales_ni_cdr(ruta):
    texto = (APP / ruta).read_text(encoding='utf-8')
    for palabra in ('usuario_sol', 'clave_sol', 'CredencialesMemoria', 'secretos_proveedor', 'ACEPTADA_POR_SUNAT', 'firma_digital', 'certificado_digital'):
        assert palabra not in texto, (ruta, palabra)
    assert "'ACEPTADA'" not in texto, 'un estado del simulador nunca es el estado oficial ACEPTADA'


def test_operaciones_del_simulador_corren_sin_red():
    texto = (APP / 'services/gre_simulada.py').read_text(encoding='utf-8')
    for funcion in ('capacidad', 'contexto', 'listar', 'obtener', 'pdf', 'emitir', 'responder', 'aprobar', 'comprobar_para_salida'):
        cuerpo = texto.split(f'\ndef {funcion}(', 1)[1].split('\ndef ', 1)[0]
        assert 'with sin_red():' in cuerpo, funcion
    for funcion in ('contexto', 'listar', 'obtener', 'pdf', 'emitir', 'responder', 'aprobar'):
        cuerpo = texto.split(f'\ndef {funcion}(', 1)[1].split('\ndef ', 1)[0]
        assert 'exigir_simulador(' in cuerpo, funcion
    cuerpo = texto.split('\ndef comprobar_para_salida(', 1)[1]
    assert 'motivo_rechazo_simulador(db)' in cuerpo and "!= 'SIMULADA_ACEPTADA'" in cuerpo and 'aprobada_por_id is None' in cuerpo


def test_numeracion_no_oficial():
    from app.services.gre_simulada import PREFIJO, numero
    class F: numero_ensayo = 1
    assert numero(F) == 'ENSAYO-SIM-000001' and PREFIJO == 'ENSAYO-SIM-'
    # Una serie oficial de GRE remitente tiene exactamente 4 caracteres: el número de ensayo nunca encaja en ese formato.
    assert not re.fullmatch(r'[A-Z0-9]{4}-\d{1,8}', numero(F))


def test_estados_del_modelo_no_son_tributarios():
    from app.models.gre_simulada import ESTADOS
    assert all(e.startswith('SIMULADA_') for e in ESTADOS)
    migracion = (APP.parent / 'migrations/versions/b5c6d7e8f9a0_gre_simulada_uat004.py').read_text(encoding='utf-8')
    for regla in ("origen = 'SIMULADOR_LOCAL'", "GRE_SIMULADA_RESPUESTA_FINAL", "GRE_SIMULADA_HISTORIAL_INMUTABLE", "GRE_SIMULADA_APROBACION_INMUTABLE",
                  "aprobada_por_id <> emitida_por_id", "(modo_documental = 'GRE_SIMULADA_ENSAYO') = (gre_simulada_id IS NOT NULL)", "uq_entrega_operaciones_gre_simulada"):
        assert regla in migracion, regla
