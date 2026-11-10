"""UAT-004, UAT-005, UAT-007 y UAT-008 (vista previa) (política sin aprobación adicional): el simulador y el modo B se niegan fuera de la instancia autorizada. Levanta una API TEMPORAL en 8110 (misma rama) con configuraciones no
autorizadas y comprueba que capacidad, contexto, emisión, respuesta, PDF y salida fallan cerrados, sin mover stock y con auditoría.
Casos: solo variables sin recibo; recibo de ensayo antiguo sin alcance; alcance alterado; otra instancia; sin KARDEX_GRE_ENSAYO_SALIDA;
misma configuración contra un CLON de la base (otra base: «instalación no autorizada»). El clon se borra al terminar."""
import json, sys, time, uuid, urllib.error, urllib.request
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from uat import *

PUERTO = 8110; CLON = 'kardex_dev_uat008_clon'; TMP = RAIZ / 'run' / 'guardia'; TMP.mkdir(parents=True, exist_ok=True)
SALIDA = RAIZ / 'resultados' / 'GUARDIA_UAT008.json'; CFG = '/api/configuracion/entregas/politica-aprobacion'; R = {}; G = '/api/gre-simulada'
HOY = psql("SELECT (now() AT TIME ZONE 'America/Lima')::date")


def caso(n, ok, **d):
    R[n] = dict(ok=bool(ok), **d); print('PASS' if ok else 'FAIL', n, '' if ok else json.dumps(d, ensure_ascii=False)[:300], flush=True)


def http(puerto, m, ruta, cuerpo=None, token=None):
    q = urllib.request.Request(f'http://127.0.0.1:{puerto}{ruta}', data=None if cuerpo is None else json.dumps(cuerpo).encode(), method=m,
                               headers={'Content-Type': 'application/json', **({'Authorization': 'Bearer ' + token} if token else {})})
    try:
        with urllib.request.urlopen(q, timeout=180) as x: return x.status, x.read()
    except urllib.error.HTTPError as e: return e.code, e.read()


def token(puerto, u):
    s, b = http(puerto, 'POST', '/api/auth/login', dict(username=u, password=leer(u))); assert s == 200, (u, s); return json.loads(b)['access_token']


# Preparación por la API autorizada (8095): una GRE simulada aceptada y aprobada, lista para salir.
ta, tal = token(API, 'admin.uat'), token(API, 'almacen.uat')
prod = int(psql("SELECT id FROM productos WHERE codigo='MAT-CLA'")); obra = int(psql("SELECT id FROM proyectos WHERE nombre='Obra Ficticia Río Claro'"))
emp = int(psql("SELECT id FROM empresas_gestionadas WHERE tipo='PRINCIPAL'")); ruc = psql(f'SELECT ruc FROM empresas_gestionadas WHERE id={emp}')
traslado = dict(motivo='13', motivo_descripcion='Ensayo de guardia', modalidad='02', destinatario=dict(tipo_documento='6', documento=ruc, nombre='Destinatario ficticio'),
                partida=dict(ubigeo='150101', direccion='Av. Ficticia de Prueba 110'), llegada=dict(ubigeo='150132', direccion='Jr. Ficticio 200'), peso_bruto='10', unidad_peso='KGM',
                vehiculo=dict(placa='ZZZ999'), conductor=dict(tipo_documento='1', documento='99000901', nombre='Conductor Ficticio UAT', licencia='Q99000901'))
cuerpo = lambda: dict(clave_idempotencia=str(uuid.uuid4()), empresa_id=emp, proyecto_id=obra, fecha_traslado=HOY, detalles=[dict(producto_id=prod, cantidad=1)], traslado=traslado)
s, b = http(API, 'POST', G, cuerpo(), tal); lista_g = json.loads(b); gid = lista_g['id']
http(API, 'POST', f'{G}/{gid}/respuestas', dict(escenario='ACEPTACION', clave_idempotencia=str(uuid.uuid4())), tal); s, _ = http(API, 'POST', f'{G}/{gid}/aprobar', None, ta)
caso('preparacion_autorizada', s == 200, gre=gid)
stock0 = psql(f"SELECT sum(cantidad) FROM stock_almacen WHERE producto_id={prod}"); politicas0 = psql('SELECT count(*) FROM politicas_aprobacion_entrega')
recibo = json.loads(RECIBO_ENSAYO.read_text(encoding='utf-8'))
sin_alcance = {k: v for k, v in recibo.items() if k not in ('alcance', 'vigente_desde', 'vigente_hasta', 'instancia', 'firma_simulador')}
alterado = dict(recibo, vigente_hasta='2099-12-31')
for nombre, contenido in (('sin_alcance', sin_alcance), ('alterado', alterado)):
    (TMP / f'{nombre}.json').write_text(json.dumps(contenido, ensure_ascii=False), encoding='utf-8')

ESCENARIOS = {
    'solo_variables_sin_recibo': (DB, dict(KARDEX_ENSAYO_RECIBO='')),
    'recibo_sin_alcance_simulador': (DB, dict(KARDEX_ENSAYO_RECIBO=str(TMP / 'sin_alcance.json'))),
    'alcance_alterado': (DB, dict(KARDEX_ENSAYO_RECIBO=str(TMP / 'alterado.json'))),
    'otra_instancia': (DB, dict(KARDEX_INSTANCIA='OWNER_UAT_V10')),
    'sin_modo_ensayo': (DB, dict(KARDEX_GRE_ENSAYO_SALIDA='0')),
    'base_no_autorizada_clon': (CLON, {}),
}
# Clon de la base sembrada y probada: misma organización y datos, otra base. El recibo no la cubre.
psql(f'DROP DATABASE IF EXISTS {CLON}', 'postgres'); psql(f'CREATE DATABASE {CLON} OWNER kardex_app', 'postgres')
d = subprocess.run([str(BIN / 'pg_dump.exe'), '-h', '127.0.0.1', '-p', str(PG), '-U', 'postgres', '-w', '-Fc', '-f', str(TMP / 'clon.dump'), DB], env=env_su(), capture_output=True)
r = subprocess.run([str(BIN / 'pg_restore.exe'), '-h', '127.0.0.1', '-p', str(PG), '-U', 'postgres', '-w', '-d', CLON, str(TMP / 'clon.dump')], env=env_su(), capture_output=True)
caso('clon_creado', d.returncode == 0 and r.returncode == 0)
try:
    for nombre, (base, extra) in ESCENARIOS.items():
        env = env_api(base) | extra
        p = subprocess.Popen([PY, '-m', 'uvicorn', 'app.main:app', '--host', '127.0.0.1', '--port', str(PUERTO), '--log-level', 'warning'], cwd=str(BACK), env=env,
                             stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=0x08000000)
        try:
            esperar(PUERTO, 'API_GUARDIA', 120)
            ta2, tal2 = token(PUERTO, 'admin.uat'), token(PUERTO, 'almacen.uat')
            cap = json.loads(http(PUERTO, 'GET', f'{G}/capacidad', None, tal2)[1])
            res = dict(capacidad=cap['habilitado'], contexto=http(PUERTO, 'GET', f'{G}/contexto', None, tal2)[0], emitir=http(PUERTO, 'POST', G, cuerpo(), tal2)[0],
                       listar=http(PUERTO, 'GET', G, None, tal2)[0], vista_previa=http(PUERTO, 'POST', f'{G}/vista-previa', cuerpo(), tal2)[0], pdf=http(PUERTO, 'GET', f'{G}/{gid}/pdf', None, tal2)[0],
                       responder=http(PUERTO, 'POST', f'{G}/{gid}/respuestas', dict(escenario='RECHAZO', clave_idempotencia=str(uuid.uuid4())), tal2)[0],
                       aprobar=http(PUERTO, 'POST', f'{G}/{gid}/aprobar', None, ta2)[0],
                       autocompletar=http(PUERTO, 'POST', f'{G}/autocompletar', dict(proyecto_id=obra, detalles=[dict(producto_id=prod, cantidad=1)]), tal2)[0],
                       maestro_conductor=http(PUERTO, 'POST', f'{G}/maestro/conductores', dict(tipo_documento='1', numero_documento='99000977', nombres='No', apellidos='Autorizado', licencia='Q99000977'), ta2)[0],
                       salida=http(PUERTO, 'POST', '/api/entregas', dict(fecha=HOY, proyecto_id=obra, detalles=[dict(producto_id=prod, cantidad=1)], clave_idempotencia=str(uuid.uuid4()), gre_simulada_id=gid), tal2)[0])
            causa = psql("SELECT detalle FROM auditoria WHERE accion='RECHAZAR_SALIDA_ENSAYO' ORDER BY id DESC LIMIT 1", base)  # la del simulador, antes del intento de política
            # UAT-007: fuera de la instancia autorizada no se registra el modo sin aprobación y rige la obligatoria.
            cfg = json.loads(http(PUERTO, 'GET', CFG, None, ta2)[1])
            cambio = http(PUERTO, 'PUT', CFG, dict(politica='SIN_APROBACION_ADICIONAL', motivo='Intento fuera de la instancia autorizada', responsable_id=int(psql("SELECT id FROM usuarios WHERE username='admin.uat'")),
                                                   version_esperada=cfg['version'], confirmo=True, clave_idempotencia=str(uuid.uuid4())), ta2)
            res.update(politica_efectiva=cfg['politica'], ensayo_autorizado=cfg['ensayo_autorizado'], cambio_modo_b=cambio[0], modo_b_disponible=cfg['politicas'][1]['disponible'])
            stock = psql(f"SELECT sum(cantidad) FROM stock_almacen WHERE producto_id={prod}", base)
            simuladas = psql('SELECT count(*) FROM gre_simuladas', base)
            ok = res['politica_efectiva'] == 'APROBACION_OBLIGATORIA' and res['cambio_modo_b'] == 409 and res['ensayo_autorizado'] is False and res['modo_b_disponible'] is False                 and psql('SELECT count(*) FROM politicas_aprobacion_entrega', base) == politicas0 and res['capacidad'] is False and all(res[k] == 409 for k in ('contexto', 'emitir', 'vista_previa', 'listar', 'pdf', 'responder', 'aprobar', 'autocompletar', 'maestro_conductor', 'salida')) and psql("SELECT count(*) FROM conductores WHERE numero_documento='99000977'", base) == '0' and stock == stock0
            politica_rechazada = psql("SELECT count(*) FROM auditoria WHERE accion='RECHAZAR_SALIDA_ENSAYO' AND detalle LIKE 'politica_aprobacion SIN_APROBACION_ADICIONAL%'", base) != '0'
            caso(nombre, ok and politica_rechazada and 'gre_simulada' in (causa or ''), **res, stock_sin_cambio=stock == stock0, gre_simuladas=simuladas, ultima_auditoria=causa)
        finally:
            subprocess.run(['taskkill', '/T', '/F', '/PID', str(p.pid)], capture_output=True); p.wait(30)
            for _ in range(40):
                if not abierto(PUERTO): break
                time.sleep(.5)
    # UAT-007: con el modo B ya registrado en la instancia autorizada, una configuración no autorizada aplica la obligatoria (copia restaurada, recibo alterado).
    s, b = http(API, 'PUT', CFG, dict(politica='SIN_APROBACION_ADICIONAL', motivo='Ensayo autorizado antes de alterar el recibo', responsable_id=int(psql("SELECT id FROM usuarios WHERE username='admin.uat'")),
                                      version_esperada=json.loads(http(API, 'GET', CFG, None, ta)[1])['version'], confirmo=True, clave_idempotencia=str(uuid.uuid4())), ta)
    caso('modo_b_registrado_en_autorizada', s == 200 and json.loads(b)['politica'] == 'SIN_APROBACION_ADICIONAL')
    p = subprocess.Popen([PY, '-m', 'uvicorn', 'app.main:app', '--host', '127.0.0.1', '--port', str(PUERTO), '--log-level', 'warning'], cwd=str(BACK), env=env_api(DB) | dict(KARDEX_ENSAYO_RECIBO=str(TMP / 'alterado.json')),
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=0x08000000)
    try:
        esperar(PUERTO, 'API_GUARDIA', 120); cfg = json.loads(http(PUERTO, 'GET', CFG, None, token(PUERTO, 'admin.uat'))[1])
        caso('modo_b_inactivo_con_recibo_alterado', cfg['politica'] == 'APROBACION_OBLIGATORIA' and cfg['inactiva_fuera_de_ensayo'] is True and cfg['registrada']['politica'] == 'SIN_APROBACION_ADICIONAL', politica=cfg['politica'])
    finally:
        subprocess.run(['taskkill', '/T', '/F', '/PID', str(p.pid)], capture_output=True); p.wait(30)
    caso('api_autorizada_sigue_habilitada', json.loads(http(API, 'GET', f'{G}/capacidad', None, tal)[1])['habilitado'] is True)
finally:
    psql(f"SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname='{CLON}'", 'postgres'); psql(f'DROP DATABASE IF EXISTS {CLON}', 'postgres')
    for f in TMP.glob('*'): f.unlink()  # se borran después del último uso del recibo alterado
    caso('clon_eliminado', psql(f"SELECT count(*) FROM pg_database WHERE datname='{CLON}'", 'postgres') == '0')
SALIDA.write_text(json.dumps(R, ensure_ascii=False, indent=1), encoding='utf-8')
fallos = [k for k, v in R.items() if not v['ok']]
print('TOTAL', len(R), 'PASS', len(R) - len(fallos), 'FAIL', len(fallos), fallos)
