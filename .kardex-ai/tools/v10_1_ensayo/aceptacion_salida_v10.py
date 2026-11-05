"""Aceptación de la salida con GRE externa en ensayo y de la corrección de CONSULTA. Solo API y solo sobre la base kardex_v10_pruebas, copia de la demo sintética en su mismo clúster.
La base y el servidor nacen y mueren aquí; la demo no se consume. Sin SUNAT. Resultado: evidencia/ACEPTACION_SALIDA.json"""
import datetime, json, os, shutil, subprocess, sys, threading, urllib.error, urllib.request, uuid
from decimal import Decimal
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
sys.stdout.reconfigure(encoding='utf-8', errors='replace')
from v10 import *

PAPI = 8062; PB = 'kardex_v10_pruebas'; ZONA = RAIZ / 'pruebas-salida'; RES = RAIZ / 'evidencia/ACEPTACION_SALIDA.json'; R = {}; HOY = (datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(hours=5)).date().isoformat(); RUC = '20400000019'; E = '/api/gre-externas'
def ok(n, c, d=''): R[n] = dict(ok=bool(c), detalle=str(d)[:300]); print('PASS' if c else 'FAIL', n, '' if c else str(d)[:300], flush=True)
def q(s): return psql(s, PB)
class Resp:
    def __init__(s, st, b): s.status_code, s.body = st, b
    @property
    def text(s): return s.body.decode('utf-8', 'replace')
    def json(s): return json.loads(s.body)
class H:
    def __init__(s, t=None): s.t = t
    def crudo(s, m, r, d=None, tipo='application/json'):
        x = urllib.request.Request(f'http://127.0.0.1:{PAPI}{r}', data=d, method=m, headers={'Content-Type': tipo, **({'Authorization': 'Bearer ' + s.t} if s.t else {})})
        try:
            with urllib.request.urlopen(x, timeout=90) as y: return Resp(y.status, y.read())
        except urllib.error.HTTPError as e: return Resp(e.code, e.read())
    def get(s, r): return s.crudo('GET', r)
    def post(s, r, c=None): return s.crudo('POST', r, json.dumps(c if c is not None else {}).encode())
    def patch(s, r, c=None): return s.crudo('PATCH', r, json.dumps(c).encode())
    def mp(s, r, campos, cont):
        b = 'V10L'; d = b''
        for k, v in campos.items(): d += f'--{b}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode()
        d += f'--{b}\r\nContent-Disposition: form-data; name="archivo"; filename="s.pdf"\r\nContent-Type: application/pdf\r\n\r\n'.encode() + cont + f'\r\n--{b}--\r\n'.encode()
        return s.crudo('POST', r, d, 'multipart/form-data; boundary=' + b)
def entrar(u):
    r = H().post('/api/auth/login', dict(username=u, password=leer(u))); assert r.status_code == 200, u; return H(r.json()['access_token'])
srv = None
def arrancar(**extra):
    global srv
    assert not abierto(PAPI)
    env = env_api() | dict(DATABASE_URL=f"postgresql+psycopg://kardex_app:{leer('kardex_app')}@127.0.0.1:{PG}/{PB}", KARDEX_STORAGE_ROOT=str(ZONA / 'storage'), KARDEX_SECRETOS_DIR=str(ZONA / 'secretos'), KARDEX_ENSAYO_RECIBO=str(ZONA / 'recibo.json'))
    for k, v in extra.items():
        if v is None: env.pop(k, None)
        else: env[k] = v
    srv = subprocess.Popen([PY, '-m', 'uvicorn', 'app.main:app', '--host', '127.0.0.1', '--port', str(PAPI), '--log-level', 'warning'], cwd=str(BACK), stdin=subprocess.DEVNULL, stdout=open(ZONA / 'api.log', 'ab'), stderr=subprocess.STDOUT, env=env, creationflags=0x08000000 | 0x00000200)
    esperar(PAPI, 'API_PRUEBAS', 180)
def parar():
    global srv
    if srv: subprocess.run(['taskkill', '/T', '/F', '/PID', str(srv.pid)], capture_output=True, stdin=subprocess.DEVNULL); srv.wait(30); srv = None
    for _ in range(40):
        if not abierto(PAPI): return
        time.sleep(.5)
def modulo(habilitar):
    r = subprocess.run([PY, 'scripts/modulos_organizacion.py', '--tenant-id', q('SELECT id FROM tenants'), '--modulo', 'gre', '--expected-db', PB, '--habilitar' if habilitar else '--retirar', '--operador', 'pruebas', '--motivo', 'Aceptación de salida'], cwd=str(BACK), env=env_api() | dict(KARDEX_INSTALL_DATABASE_URL=url_su().replace('/' + DB, '/' + PB)), capture_output=True, text=True, encoding='utf-8', errors='replace', stdin=subprocess.DEVNULL, timeout=120); assert r.returncode == 0, r.stderr[-200:].replace(leer('postgres_superuser'), '***')
pid = lambda c: int(q(f"SELECT id FROM productos WHERE codigo='{c}'"))
stock = lambda c: Decimal(q(f"SELECT coalesce(sum(cantidad),0) FROM stock_almacen WHERE producto_id={pid(c)}"))
lotes = lambda c: q(f"SELECT string_agg(l.costo_unitario::numeric(12,2)||':'||l.cantidad_disponible::numeric(12,2),',' ORDER BY l.id) FROM lotes l WHERE l.producto_id={pid(c)}")
VF = dict(fecha_consulta=HOY, consulta_propia='true', emisor_contrastado='true', traslado_contrastado='true'); n_gre = [100]
try:
    assert abierto(PG) and verificar_identidad(), 'CLUSTER'
    psql(f'DROP DATABASE IF EXISTS {PB} WITH (FORCE)', 'postgres'); psql(f'CREATE DATABASE {PB} OWNER kardex_app', 'postgres'); shutil.rmtree(ZONA, ignore_errors=True); (ZONA / 'storage').mkdir(parents=True)
    d = subprocess.run([str(BIN / 'pg_dump.exe'), '-h', '127.0.0.1', '-p', str(PG), '-U', 'postgres', '-w', '-Fc', '-d', DB, '-f', str(ZONA / 'demo.dump')], env=env_su(), capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=200); assert d.returncode == 0, d.stderr[:200]
    d = subprocess.run([str(BIN / 'pg_restore.exe'), '-h', '127.0.0.1', '-p', str(PG), '-U', 'postgres', '-w', '-d', PB, '--exit-on-error', str(ZONA / 'demo.dump')], env=env_su(), capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=200); assert d.returncode == 0, d.stderr[:200]
    shutil.copytree(RAIZ / 'secretos', ZONA / 'secretos')
    sysid = q('SELECT system_identifier::text FROM pg_control_system()'); rr = subprocess.run([PY, 'scripts/recibo_ensayo.py', '--salida', str(ZONA / 'recibo.json'), '--organizacion', 'HIDRO_DEMO_V10', '--confirmo-datos-sinteticos'], cwd=str(BACK), env=env_api() | dict(DATABASE_URL=f"postgresql+psycopg://kardex_app:{leer('kardex_app')}@127.0.0.1:{PG}/{PB}"), capture_output=True, text=True, encoding='utf-8', errors='replace', stdin=subprocess.DEVNULL, timeout=120); assert rr.returncode == 0, 'RECIBO'
    modulo(False); arrancar()
    h, ha, hc, ht, hh, hp = entrar('admin.v10'), entrar('almacen.v10'), entrar('consulta.v10'), entrar('contabilidad.v10'), entrar('hse.v10'), entrar('proveedor.v10')
    obra = int(q('SELECT min(id) FROM proyectos')); obra2 = int(q('SELECT max(id) FROM proyectos'))
    def registrar(cod, cant, **k):
        n_gre[0] += 1; return ha.post(E, {**dict(ruc_emisor=RUC, serie='EG08', correlativo=n_gre[0], fecha_emision=HOY, fecha_traslado=HOY, proyecto_id=obra, detalles=[dict(producto_id=pid(cod), cantidad=cant)]), **k}).json()['id']
    def solicitar(g): ha.mp(f'{E}/{g}/evidencia', {}, b'%PDF-1.4 GUIA ' + str(g).encode()); return ha.post(f'{E}/{g}/solicitar-verificacion')
    def verificar(g, res='VALIDA'): return h.mp(f'{E}/{g}/verificar', dict(VF, resultado=res, observacion='Consulta sintética: ensayo sin contacto con SUNAT'), b'%PDF-1.4 CONSTANCIA ' + str(g).encode())
    def verificada(cod, cant): g = registrar(cod, cant); solicitar(g); r = verificar(g); assert r.status_code == 200, r.text[:200]; return g
    def salida(s, g, cod, cant, clave=None, **k): return s.post('/api/entregas', {**dict(fecha=HOY, proyecto_id=obra, detalles=[dict(producto_id=pid(cod), cantidad=cant)], clave_idempotencia=clave or str(uuid.uuid4()), gre_externa_id=g), **k})
    # 1. Salida, FIFO, rotulado.
    ok('G00_lista_informa_ensayo', all(x['salida_ensayo_disponible'] is True and x['equivale_a_cdr'] is False and x['despacho_real_autorizado'] is False for x in h.get(E).json()))
    g = verificada('MAT-CEM', 95); fila = next(x for x in h.get(E).json() if x['id'] == g)
    ok('G01_vista_con_verificador_y_materiales', fila['verificado_por_nombre'] and fila['verificado_en'] and fila['materiales_detalle'][0]['codigo'] == 'MAT-CEM' and fila['salida_registrada'] is False, fila)
    s0, l0 = stock('MAT-CEM'), lotes('MAT-CEM'); clave = str(uuid.uuid4()); r = salida(ha, g, 'MAT-CEM', 95, clave); ok('G02_una_salida', r.status_code == 201 and stock('MAT-CEM') == s0 - 95, (r.status_code, r.text[:200], stock('MAT-CEM')))
    m = r.json()['movimiento_id']; ok('G03_fifo_agota_lote_antiguo_primero', lotes('MAT-CEM') == '25.50:0.00,27.00:47.00', (l0, lotes('MAT-CEM'))); ok('G03b_costo_fifo', Decimal(str(r.json()['costo_total'])) == Decimal('92') * Decimal('25.5') + 3 * 27, r.json()['costo_total'])
    ok('G04_modo_rotulado_ensayo', q(f"SELECT modo_documental FROM entrega_operaciones WHERE gre_externa_id={g}") == 'GRE_EXTERNA_ENSAYO'); ok('G05_vinculo_gre_movimiento', q(f'SELECT movimiento_id FROM gre_externas WHERE id={g}') == str(m))
    ok('G06_sin_guia_interna', q(f'SELECT numero_documento IS NULL FROM movimientos WHERE id={m}') == 't')
    ok('G07_auditoria_salida', f'gre_externa={g}' in q(f"SELECT detalle FROM auditoria WHERE accion='CONFIRMAR_SALIDA_FISICA' AND entidad_id={m}") and 'GRE_EXTERNA_ENSAYO' in q(f"SELECT detalle FROM auditoria WHERE accion='CONFIRMAR_SALIDA_FISICA' AND entidad_id={m}"))
    ok('G08_lista_marca_usada', next(x for x in h.get(E).json() if x['id'] == g)['salida_registrada'] is True)
    # 2. Idempotencia y reintentos.
    s1 = stock('MAT-CEM'); r = salida(ha, g, 'MAT-CEM', 95, clave); ok('I01_reintento_misma_clave_sin_otra_salida', r.status_code == 200 and r.json().get('repetida') is True and r.json()['movimiento_id'] == m and stock('MAT-CEM') == s1, (r.status_code, r.text[:160]))
    r = salida(ha, g, 'MAT-CEM', 95); ok('I02_otra_clave_misma_gre_rechazada', r.status_code == 409 and stock('MAT-CEM') == s1, (r.status_code, r.text[:160]))
    r = salida(ha, g, 'MAT-CEM', 94, clave); ok('I03_misma_clave_otros_datos_rechazada', r.status_code == 409 and stock('MAT-CEM') == s1, (r.status_code, r.text[:160]))
    # 3. Concurrencia: distintas claves y misma clave.
    g2 = verificada('MAT-GUA', 2); sc = stock('MAT-GUA'); res = []; hs = [threading.Thread(target=lambda: res.append(salida(ha, g2, 'MAT-GUA', 2).status_code)) for _ in range(5)]; [t.start() for t in hs]; [t.join(120) for t in hs]
    ok('C01_claves_distintas_una_sola_salida', sorted(res) == [201, 409, 409, 409, 409] and stock('MAT-GUA') == sc - 2, (res, stock('MAT-GUA')))
    g3 = verificada('MAT-GUA', 3); sc = stock('MAT-GUA'); cl = str(uuid.uuid4()); res = []; hs = [threading.Thread(target=lambda: res.append(salida(ha, g3, 'MAT-GUA', 3, cl).status_code)) for _ in range(5)]; [t.start() for t in hs]; [t.join(120) for t in hs]
    ok('C02_misma_clave_una_sola_salida', sorted(res).count(201) == 1 and all(x in (200, 201) for x in res) and stock('MAT-GUA') == sc - 3 and q(f'SELECT count(*) FROM entrega_operaciones WHERE gre_externa_id={g3}') == '1', (res, stock('MAT-GUA')))
    # 4. La GRE debe corresponder y estar verificada.
    g4 = verificada('MAT-CLA', 2); sc = stock('MAT-CLA')
    ok('V01_otra_cantidad', salida(ha, g4, 'MAT-CLA', 3).status_code == 409); ok('V02_otro_proyecto', salida(ha, g4, 'MAT-CLA', 2, proyecto_id=obra2).status_code == 409); ok('V03_otra_fecha', salida(ha, g4, 'MAT-CLA', 2, fecha='2020-01-01').status_code == 409); ok('V04_otro_material', salida(ha, g4, 'MAT-VAL', 2).status_code == 409); ok('V05_gre_inexistente', salida(ha, 99999999, 'MAT-CLA', 2).status_code == 404); ok('V06_sin_movimiento_tras_rechazos', stock('MAT-CLA') == sc)
    g5 = registrar('MAT-CLA', 1); ok('V07_pendiente_no_sale', salida(ha, g5, 'MAT-CLA', 1).status_code == 409); solicitar(g5); ok('V08_en_verificacion_no_sale', salida(ha, g5, 'MAT-CLA', 1).status_code == 409)
    g6 = registrar('MAT-CLA', 1); solicitar(g6); verificar(g6, 'INCIERTA'); ok('V09_incierta_no_sale', salida(ha, g6, 'MAT-CLA', 1).status_code == 409); g7 = registrar('MAT-CLA', 1); solicitar(g7); verificar(g7, 'NO_ENCONTRADA'); ok('V10_rechazada_no_sale', salida(ha, g7, 'MAT-CLA', 1).status_code == 409); ok('V11_stock_sin_cambio', stock('MAT-CLA') == sc)
    n_gre[0] += 1; g8 = h.post(E, dict(ruc_emisor=RUC, serie='EG08', correlativo=n_gre[0], fecha_emision=HOY, fecha_traslado=HOY, proyecto_id=obra, detalles=[dict(producto_id=pid('MAT-CLA'), cantidad=1)])).json()['id']; h.mp(f'{E}/{g8}/evidencia', {}, b'%PDF-1.4 PROPIA'); h.post(f'{E}/{g8}/solicitar-verificacion'); r = verificar(g8); ok('V12_no_se_verifica_a_si_mismo', r.status_code == 403, (r.status_code, r.text[:120]))
    # 5. Permisos.
    g9 = verificada('MAT-CLA', 1)
    for nom, s in (('consulta', hc), ('contabilidad', ht), ('hse', hh), ('proveedor', hp)): ok(f'P01_{nom}_no_confirma', salida(s, g9, 'MAT-CLA', 1).status_code == 403)
    ok('P02_sin_sesion', salida(H(), g9, 'MAT-CLA', 1).status_code == 401); ok('P03_stock_intacto', stock('MAT-CLA') == sc)
    # 6. El navegador no habilita nada: sin recibo, con recibo falso o con parámetros, se rechaza sin stock.
    parar(); intentos = dict(sin_recibo=dict(KARDEX_ENSAYO_RECIBO=None), una_sola_variable=dict(KARDEX_GRE_EXTERNA_ENSAYO=None))
    falsos = dict(cluster_ajeno=dict(datos='SINTETICOS', system_identifier='1', database=PB, organizacion='HIDRO_DEMO_V10'), base_ajena=dict(datos='SINTETICOS', system_identifier=sysid, database=DB, organizacion='HIDRO_DEMO_V10'), organizacion_ajena=dict(datos='SINTETICOS', system_identifier=sysid, database=PB, organizacion='RHIDROPERU'), no_declara_sintetico=dict(datos='REALES', system_identifier=sysid, database=PB, organizacion='HIDRO_DEMO_V10'))
    for n, f in falsos.items(): (ZONA / f'{n}.json').write_text(json.dumps(f), encoding='utf-8'); intentos[n] = dict(KARDEX_ENSAYO_RECIBO=str(ZONA / f'{n}.json'))
    (ZONA / 'roto.json').write_text('{no json', encoding='utf-8'); intentos['recibo_ilegible'] = dict(KARDEX_ENSAYO_RECIBO=str(ZONA / 'roto.json'))
    for n, extra in intentos.items():
        arrancar(**extra); ta = entrar('admin.v10'); r = ta.post('/api/entregas?ensayo=1&modo=GRE_EXTERNA_ENSAYO', dict(fecha=HOY, proyecto_id=obra, detalles=[dict(producto_id=pid('MAT-CLA'), cantidad=1)], clave_idempotencia=str(uuid.uuid4()), gre_externa_id=g9))
        ok(f'S01_{n}_rechaza', r.status_code == 409 and 'responsable tributario' in r.text and stock('MAT-CLA') == sc and all(x['salida_ensayo_disponible'] is False for x in ta.get(E).json()), (r.status_code, r.text[:140])); parar()
    arrancar(); h, ha = entrar('admin.v10'), entrar('almacen.v10')
    r = h.post('/api/entregas', dict(fecha=HOY, proyecto_id=obra, detalles=[dict(producto_id=pid('MAT-CLA'), cantidad=1)], clave_idempotencia=str(uuid.uuid4()), gre_externa_id=g9, modo_documental='GRE_EXTERNA')); ok('S02_campo_del_navegador_no_cambia_el_modo', r.status_code == 422 or q(f"SELECT modo_documental FROM entrega_operaciones WHERE gre_externa_id={g9}") == 'GRE_EXTERNA_ENSAYO', (r.status_code, r.text[:140]))
    # 7. Anulación: restaura una vez; la GRE no sale otra vez.
    g10 = verificada('MAT-VAL', 4); sv, lv = stock('MAT-VAL'), lotes('MAT-VAL'); r = salida(h, g10, 'MAT-VAL', 4); mv = r.json()['movimiento_id']; ok('A01_sale', r.status_code == 201 and stock('MAT-VAL') == sv - 4)
    r = h.post(f'/api/entregas/{mv}/anular', dict(motivo='Ensayo de anulación')); ok('A02_anula_y_restaura', r.status_code in (200, 201) and stock('MAT-VAL') == sv and lotes('MAT-VAL') == lv, (r.status_code, r.text[:160], lotes('MAT-VAL')))
    r2 = h.post(f'/api/entregas/{mv}/anular', dict(motivo='Ensayo de anulación')); ok('A03_segunda_anulacion_sin_doble_reposicion', r2.status_code >= 400 and stock('MAT-VAL') == sv, (r2.status_code, stock('MAT-VAL')))
    r = salida(h, g10, 'MAT-VAL', 4); ok('A04_gre_anulada_no_vuelve_a_salir', r.status_code == 409 and stock('MAT-VAL') == sv, (r.status_code, r.text[:140])); ok('A05_auditoria_anulacion', int(q(f"SELECT count(*) FROM auditoria WHERE entidad_id={mv} AND accion ILIKE '%ANUL%'")) >= 1)
    # 8. Con inventario físico abierto queda en cola y la GRE no se reutiliza.
    r = h.post('/api/inventarios-fisicos', dict(almacen_codigo='ALM-001', fecha_ajuste=HOY, responsable_nombre='Responsable ficticio')); inv = r.json()['id']; h.post(f'/api/inventarios-fisicos/{inv}/iniciar', dict())
    g11 = verificada('MAT-VAL', 1); sq = stock('MAT-VAL'); r = salida(h, g11, 'MAT-VAL', 1); ok('Q01_en_cola_sin_descontar', r.status_code in (200, 201, 202) and stock('MAT-VAL') == sq, (r.status_code, r.text[:160])); r = salida(h, g11, 'MAT-VAL', 1); ok('Q02_en_cola_no_se_reutiliza', r.status_code == 409 and stock('MAT-VAL') == sq, r.status_code); h.post(f'/api/inventarios-fisicos/{inv}/cancelar', dict(motivo='Ensayo de aceptación'))
    # 9. Con GRE integrada la salida externa se rechaza.
    g12 = verificada('MAT-VAL', 1); modulo(True); r = salida(h, g12, 'MAT-VAL', 1); ok('M01_con_gre_integrada_rechaza', r.status_code == 409, (r.status_code, r.text[:140])); modulo(False)
    # 10. Empresa correcta: con el guardián superado, otra organización recibe 404 por la fila; en la API, una segunda organización hace fallar el guardián.
    parar(); prog = "import os,sys; from unittest import mock\nfrom fastapi import HTTPException\nfrom sqlalchemy import create_engine,text\nfrom sqlalchemy.orm import Session\nfrom app.services import gre_externa as g\nfrom app.models.usuario import Usuario\nE=create_engine(os.environ['DATABASE_URL'])\nwith Session(E) as db:\n  u=db.scalar(__import__('sqlalchemy').select(Usuario).where(Usuario.username=='admin.v10')); db.expunge(u); u.tenant_id=-999\n  with mock.patch.object(g,'ensayo_habilitado',lambda d:True), mock.patch.object(g,'_exigir_sin_gre_integrada',lambda *a:None):\n    try: g.comprobar_para_salida(db,u,int(sys.argv[1]),None); print('SIN_ERROR')\n    except HTTPException as e: print(e.status_code)\n  db.rollback()\nE.dispose()"
    r = subprocess.run([PY, '-c', prog, str(g9)], cwd=str(BACK), env=env_api() | dict(DATABASE_URL=url_su().replace('/' + DB, '/' + PB)), capture_output=True, text=True, encoding='utf-8', errors='replace', stdin=subprocess.DEVNULL, timeout=120); ok('T01_otra_organizacion_404', r.stdout.strip().endswith('404'), (r.stdout[-80:], r.stderr[-200:].replace(leer('postgres_superuser'), '***')))
    sc2 = stock('MAT-CLA'); q("INSERT INTO tenants(id,codigo,nombre,activo) VALUES(-94101,'SEG_OTRA','Otra empresa sintetica',TRUE)"); arrancar(); ha = entrar('almacen.v10'); r = salida(ha, g9, 'MAT-CLA', 1); ok('T02_segunda_organizacion_cierra_el_ensayo', r.status_code == 409 and 'responsable tributario' in r.text and stock('MAT-CLA') == sc2, (r.status_code, r.text[:140])); parar(); q('DELETE FROM tenants WHERE id=-94101'); arrancar()
    # 11. CONSULTA: sin lectura, 403 con la causa real; no se conceden escrituras. Con una concesión real, solo lee.
    hc, ha, h = entrar('consulta.v10'), entrar('almacen.v10'), entrar('admin.v10')
    for ruta in ('/api/stock/almacenes', '/api/stock'):
        r = hc.get(ruta); ok(f'K01_consulta{ruta.replace("/", "_")}', r.status_code == 403 and 'permiso para consultar el stock' in r.text and 'aislamiento' not in r.text, (r.status_code, r.text[:120]))
    ok('K02_admin_y_almacen_leen', h.get('/api/stock/almacenes').status_code == 200 and ha.get('/api/stock/almacenes').status_code == 200)
    ok('K03_movimientos_y_reportes_de_consulta', hc.get('/api/movimientos').status_code == 200 and hc.get('/api/reportes/inventario').status_code == 200, (hc.get('/api/movimientos').status_code, hc.get('/api/reportes/inventario').status_code))
    uc = q("SELECT id FROM usuarios WHERE username='consulta.v10'"); perm = q("SELECT id FROM permisos WHERE codigo='stock.ver'"); a0 = q(f'SELECT count(*) FROM asignaciones_permiso WHERE usuario_id={uc}')
    ok('K04_correccion_no_concede_nada', q(f'SELECT count(*) FROM asignaciones_permiso WHERE usuario_id={uc} AND permiso_id={perm}') == '0')
    asig = q(f"INSERT INTO asignaciones_permiso(usuario_id,permiso_id,scope_mode,activo) VALUES({uc},{perm},'RESTRICTED',TRUE) RETURNING id").splitlines()[0]; al = q("SELECT id FROM almacenes WHERE codigo='ALM-001'"); q(f"INSERT INTO alcances_permiso(asignacion_permiso_id,permiso_id,tipo_recurso,recurso_clave) VALUES({asig},{perm},'almacen','{al}')")
    r = hc.get('/api/stock/almacenes'); ok('K05_con_concesion_lee_solo_su_almacen', r.status_code == 200 and [x['codigo'] for x in r.json()] == ['ALM-001'], (r.status_code, r.text[:120]))
    st = q(f"SELECT id FROM stock_almacen WHERE almacen_id={al} ORDER BY id LIMIT 1"); ok('K06_sigue_sin_escribir', hc.patch(f'/api/stock/{st}/minimo', dict(stock_minimo=1)).status_code in (403, 404, 405) and hc.post('/api/compras', dict(fecha=HOY, proveedor_id=1, almacen_codigo='ALM-001', documento_pendiente=True, motivo_factura_pendiente='No debe', detalles=[dict(producto_id=pid('MAT-CLA'), cantidad=1, costo_unitario=1)])).status_code == 403)
    # 12. Texto histórico y causa real por módulo.
    prog2 = "import os; from sqlalchemy import create_engine,select\nfrom sqlalchemy.orm import Session\nfrom app.models.usuario import Usuario\nfrom app.services import proyecto_scope as p\nimport app.api.gre as gre\nE=create_engine(os.environ['DATABASE_URL'])\nwith Session(E) as db:\n  u=db.scalar(select(Usuario).where(Usuario.username=='admin.v10')); print(p.motivo_bloqueo_endpoint(db,u,gre.listar_guias) if hasattr(gre,'listar_guias') else 'NA'); db.expunge(u); u.tenant_id=-999; print(p.motivo_bloqueo_endpoint(db,u,gre.capacidades if hasattr(gre,'capacidades') else None))\nE.dispose()"
    r = subprocess.run([PY, '-c', prog2], cwd=str(BACK), env=env_api() | dict(DATABASE_URL=url_su().replace('/' + DB, '/' + PB)), capture_output=True, text=True, encoding='utf-8', errors='replace', stdin=subprocess.DEVNULL, timeout=120); ok('K07_organizacion_sin_almacen_conserva_texto_historico', 'aislamiento empresarial' in r.stdout, (r.stdout[-200:], r.stderr[-200:].replace(leer('postgres_superuser'), '***')))
    h = entrar('admin.v10'); r = h.get('/api/gre/guias'); ok('K08_modulo_retirado_causa_real', r.status_code == 403 and 'aislamiento' not in r.text and 'no tiene habilitado' in r.text, (r.status_code, r.text[:140]))
    ok('Z01_despacho_real_cerrado', 'DESPACHO_REAL_AUTORIZADO = False' in (BACK / 'app/services/gre_externa.py').read_text(encoding='utf-8'))
    ok('Z02_cola_sunat_sin_tocar', q('SELECT count(*) FROM gre_outbox_5e') == psql('SELECT count(*) FROM gre_outbox_5e', DB))
finally:
    parar()
    try: psql(f'DROP DATABASE IF EXISTS {PB} WITH (FORCE)', 'postgres')
    except SystemExit: print('BASE_PRUEBAS_NO_ELIMINADA')
    shutil.rmtree(ZONA, ignore_errors=True)
    RES.write_text(json.dumps(R, ensure_ascii=False, indent=1), encoding='utf-8'); f = [k for k, v in R.items() if not v['ok']]; print('TOTAL', len(R) - len(f), '/', len(R), 'FALLOS', f)
