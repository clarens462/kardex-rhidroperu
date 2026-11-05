"""Integridad tras anular y cierre de la vía heredada. Solo sobre una copia desechable de la demo sintética; sin SUNAT. Resultado: evidencia/ACEPTACION_INTEGRIDAD.json. Uso: aceptacion_integridad_v10.py"""
import datetime, json, shutil, subprocess, sys, threading, urllib.error, urllib.request, uuid
from decimal import Decimal
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
sys.stdout.reconfigure(encoding='utf-8', errors='replace')
from v10 import *

PAPI = 8065; PB = 'kardex_v10_pruebas3'; ZONA = RAIZ / 'pruebas-integridad'; RES = RAIZ / 'evidencia/ACEPTACION_INTEGRIDAD.json'; R = {}; HOY = (datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(hours=5)).date().isoformat(); ORG = 'HIDRO_DEMO_V10'; srv = None
def ok(n, c, d=''): R[n] = dict(ok=bool(c), detalle=str(d)[:300]); print('PASS' if c else 'FAIL', n, '' if c else str(d)[:300], flush=True)
def q(s):
    x = psql(s, PB); return x.splitlines()[0] if x else ''
class Resp:
    def __init__(s, st, b): s.status_code, s.body = st, b
    @property
    def text(s): return s.body.decode('utf-8', 'replace')
    def json(s): return json.loads(s.body)
class H:
    def __init__(s, t=None): s.t = t
    def crudo(s, m, r, d=None, extra=None):
        x = urllib.request.Request(f'http://127.0.0.1:{PAPI}{r}', data=d, method=m, headers={'Content-Type': 'application/json', **(extra or {}), **({'Authorization': 'Bearer ' + s.t} if s.t else {})})
        try:
            with urllib.request.urlopen(x, timeout=90) as y: return Resp(y.status, y.read())
        except urllib.error.HTTPError as e: return Resp(e.code, e.read())
    def get(s, r): return s.crudo('GET', r)
    def post(s, r, c=None, extra=None): return s.crudo('POST', r, json.dumps(c if c is not None else {}).encode(), extra)
    def put(s, r, c=None): return s.crudo('PUT', r, json.dumps(c).encode())
def entrar(u):
    r = H().post('/api/auth/login', dict(username=u, password=leer(u))); assert r.status_code == 200, u; return H(r.json()['access_token'])
def url_app(): return f"postgresql+psycopg://kardex_app:{leer('kardex_app')}@127.0.0.1:{PG}/{PB}"
def arrancar(**extra):
    global srv
    assert not abierto(PAPI)
    env = env_api() | dict(DATABASE_URL=url_app(), KARDEX_STORAGE_ROOT=str(ZONA / 'storage'), KARDEX_SECRETOS_DIR=str(ZONA / 'secretos'), KARDEX_ENSAYO_RECIBO=str(ZONA / 'valido.json'), **extra)
    srv = subprocess.Popen([PY, '-m', 'uvicorn', 'app.main:app', '--host', '127.0.0.1', '--port', str(PAPI), '--log-level', 'critical'], cwd=str(BACK), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env=env, creationflags=0x08000000 | 0x00000200); esperar(PAPI, 'API_PRUEBAS', 180)
def parar():
    global srv
    if srv: subprocess.run(['taskkill', '/T', '/F', '/PID', str(srv.pid)], capture_output=True, stdin=subprocess.DEVNULL); srv.wait(30); srv = None
    for _ in range(40):
        if not abierto(PAPI): return
        time.sleep(.5)
pid = lambda c: int(q(f"SELECT id FROM productos WHERE codigo='{c}'"))
stock = lambda c: Decimal(q(f"SELECT coalesce(sum(cantidad),0) FROM stock_almacen WHERE producto_id={pid(c)}"))
lotes = lambda c: q(f"SELECT string_agg(l.cantidad_disponible::numeric(12,2)::text,',' ORDER BY l.id) FROM lotes l WHERE l.producto_id={pid(c)}")
HUELLA = lambda: (q('SELECT count(*) FROM movimientos'), q('SELECT count(*) FROM entrega_operaciones'), q('SELECT coalesce(sum(cantidad),0) FROM stock_almacen'), q('SELECT coalesce(sum(cantidad_disponible),0) FROM lotes'), q('SELECT count(*) FROM consumos_fifo'))
def integridad(s): return s.get('/api/integridad').json()
def en_script(cuerpo, *args):
    r = subprocess.run([PY, '-c', cuerpo, *map(str, args)], cwd=str(BACK), env=env_api() | dict(DATABASE_URL=url_app(), KARDEX_STORAGE_ROOT=str(ZONA / 'storage')), capture_output=True, text=True, encoding='utf-8', errors='replace', stdin=subprocess.DEVNULL, timeout=120); return r
try:
    assert abierto(PG) and verificar_identidad(), 'CLUSTER'
    psql(f'DROP DATABASE IF EXISTS {PB} WITH (FORCE)', 'postgres'); psql(f'CREATE DATABASE {PB} OWNER kardex_app', 'postgres'); shutil.rmtree(ZONA, ignore_errors=True); (ZONA / 'storage').mkdir(parents=True)
    run = lambda *a, **k: subprocess.run([str(x) for x in a], capture_output=True, text=True, encoding='utf-8', errors='replace', stdin=subprocess.DEVNULL, timeout=280, **k)
    assert run(BIN / 'pg_dump.exe', '-h', '127.0.0.1', '-p', PG, '-U', 'postgres', '-w', '-Fc', '-d', DB, '-f', ZONA / 'demo.dump', env=env_su()).returncode == 0, 'DUMP'
    assert run(BIN / 'pg_restore.exe', '-h', '127.0.0.1', '-p', PG, '-U', 'postgres', '-w', '-d', PB, '--exit-on-error', ZONA / 'demo.dump', env=env_su()).returncode == 0, 'RESTORE'
    shutil.copytree(RAIZ / 'secretos', ZONA / 'secretos'); assert run(PY, 'scripts/recibo_ensayo.py', '--salida', ZONA / 'valido.json', '--organizacion', ORG, '--confirmo-datos-sinteticos', cwd=str(BACK), env=env_api() | dict(DATABASE_URL=url_app())).returncode == 0, 'RECIBO'
    arrancar(); h, ha, hc, ht, hh = entrar('admin.v10'), entrar('almacen.v10'), entrar('consulta.v10'), entrar('contabilidad.v10'), entrar('hse.v10')
    obra = int(q('SELECT min(id) FROM proyectos')); ok('I00_copia_parte_limpia', integridad(h)['total_problemas'] == 0, integridad(h)['problemas'])
    def linea(c, n): return [dict(producto_id=pid(c), cantidad=n)]
    def salida(s, cod, n, clave=None): return s.post('/api/entregas', dict(fecha=HOY, proyecto_id=obra, detalles=linea(cod, n), clave_idempotencia=clave or str(uuid.uuid4()), excepcion_gre=dict(codigo='SIN_TRASLADO_EXTERNO', motivo='Prueba de integridad sintética')))
    # Entrega normal.
    s0, l0 = stock('MAT-VAL'), lotes('MAT-VAL'); r = salida(h, 'MAT-VAL', 2); m1 = r.json()['movimiento_id']; ok('I01_entrega_normal_descuenta', r.status_code == 201 and stock('MAT-VAL') == s0 - 2 and lotes('MAT-VAL') != l0); ok('I02_entrega_normal_integra', integridad(h)['total_problemas'] == 0, integridad(h)['problemas'])
    # Anulada por la ruta oficial.
    c0 = q('SELECT count(*) FROM consumos_fifo'); a0 = q('SELECT count(*) FROM auditoria'); r = h.post(f'/api/entregas/{m1}/anular', dict(motivo='Prueba de anulación')); ok('I03_anula_y_restituye', r.status_code == 200 and stock('MAT-VAL') == s0 and lotes('MAT-VAL') == l0, (r.status_code, r.text[:120])); ok('I04_conserva_consumos_historicos', q('SELECT count(*) FROM consumos_fifo') == c0); ok('I05_validador_acepta_anulada', integridad(h)['total_problemas'] == 0, integridad(h)['problemas']); ok('I05b_auditoria_crece_no_cambia', int(q('SELECT count(*) FROM auditoria')) > int(a0))
    # Anulación repetida, en serie y concurrente.
    r = h.post(f'/api/entregas/{m1}/anular', dict(motivo='Prueba de anulación')); ok('I06_anulacion_repetida_rechazada', r.status_code >= 400 and stock('MAT-VAL') == s0, (r.status_code, stock('MAT-VAL')))
    r = salida(h, 'MAT-VAL', 1); m2 = r.json()['movimiento_id']; res = []; ts = [threading.Thread(target=lambda: res.append(h.post(f'/api/entregas/{m2}/anular', dict(motivo='Concurrente')).status_code)) for _ in range(5)]; [t.start() for t in ts]; [t.join(120) for t in ts]; ok('I07_anulacion_concurrente_una_reposicion', res.count(200) == 1 and stock('MAT-VAL') == s0 and lotes('MAT-VAL') == l0, (res, stock('MAT-VAL'), lotes('MAT-VAL')))
    # FIFO con varios lotes.
    s0, l0 = stock('MAT-CEM'), lotes('MAT-CEM'); dis = [Decimal(x) for x in l0.split(',')]; ok('I08_fixture_dos_lotes', len([x for x in dis if x > 0]) >= 2, l0); n = int(dis[0]) + 3; r = salida(h, 'MAT-CEM', n); m3 = r.json()['movimiento_id']; ok('I09_consume_dos_lotes', r.status_code == 201 and int(q(f'SELECT count(*) FROM consumos_fifo c JOIN movimiento_detalles d ON d.id=c.movimiento_detalle_id WHERE d.movimiento_id={m3}')) == 2, lotes('MAT-CEM')); ok('I10_integra_con_varios_lotes', integridad(h)['total_problemas'] == 0, integridad(h)['problemas'])
    r = h.post(f'/api/entregas/{m3}/anular', dict(motivo='Anula varios lotes')); ok('I11_anula_varios_lotes_exacto', r.status_code == 200 and lotes('MAT-CEM') == l0 and stock('MAT-CEM') == s0, (r.status_code, l0, lotes('MAT-CEM'))); ok('I12_integra_tras_anular_varios_lotes', integridad(h)['total_problemas'] == 0, integridad(h)['problemas'])
    # Anulación desde Movimientos: la pantalla usa la ruta genérica; debe revertir lotes igual que la oficial.
    s0, l0 = stock('MAT-GUA'), lotes('MAT-GUA'); m4 = salida(h, 'MAT-GUA', 2).json()['movimiento_id']; r = h.post(f'/api/anulaciones/movimiento/{m4}?motivo=Desde%20Movimientos'); ok('I13_generica_de_entrega_repone_lotes', r.status_code == 200 and lotes('MAT-GUA') == l0 and stock('MAT-GUA') == s0, (r.status_code, r.text[:140], l0, lotes('MAT-GUA'))); ok('I14_generica_de_entrega_integra', integridad(h)['total_problemas'] == 0, integridad(h)['problemas'])
    r = h.post(f'/api/anulaciones/movimiento/{m4}?motivo=Repetida'); ok('I15_generica_repetida_rechazada', r.status_code >= 400 and stock('MAT-GUA') == s0, (r.status_code, stock('MAT-GUA')))
    # Compra anulada en un almacén que no es el primero: stock del almacén correcto y lote en cero.
    pv = int(q('SELECT min(id) FROM proveedores')); ep = int(q("SELECT id FROM productos WHERE codigo='EPP-LEN'")); st = lambda alm: Decimal(q(f"SELECT coalesce(sum(s.cantidad),0) FROM stock_almacen s JOIN almacenes a ON a.id=s.almacen_id WHERE s.producto_id={ep} AND a.codigo='{alm}'")); e0, p0 = st('HSE-EPP'), st('ALM-001')
    r = h.post('/api/compras', dict(fecha=HOY, proveedor_id=pv, almacen_codigo='HSE-EPP', tipo_documento='FACTURA', numero_documento='F-INT-1', detalles=[dict(producto_id=ep, cantidad=4, costo_unitario='9.00')])); mc = r.json().get('movimiento_id') or r.json().get('id'); ok('I16_compra_ingresa', r.status_code in (200, 201) and st('HSE-EPP') == e0 + 4, (r.status_code, r.text[:140]))
    r = h.post(f'/api/anulaciones/movimiento/{mc}?motivo=Compra%20equivocada'); ok('I17_compra_anulada_en_su_almacen', r.status_code == 200 and st('HSE-EPP') == e0 and st('ALM-001') == p0, (r.status_code, r.text[:140], st('HSE-EPP'), st('ALM-001'))); ok('I18_compra_anulada_integra', integridad(h)['total_problemas'] == 0, integridad(h)['problemas'])
    # Ajustes anulados desde Movimientos: el negativo repone sus lotes; el positivo ya consumido no se anula.
    aj = lambda t, cod, n, doc: h.post(f'/api/ajustes/{t}', dict(fecha=HOY, motivo='Ajuste de prueba', observacion=None, numero_documento=doc, detalles=linea(cod, n)))
    s0, l0 = stock('MAT-CEM'), lotes('MAT-CEM'); r = aj('negativos', 'MAT-CEM', 4, 'AJ-NEG-1'); ok('I18a_ajuste_negativo_descuenta', r.status_code in (200, 201) and stock('MAT-CEM') == s0 - 4 and lotes('MAT-CEM') != l0, (r.status_code, r.text[:180]))
    mn = r.json()['movimiento_id']; r = h.post(f'/api/anulaciones/movimiento/{mn}?motivo=Ajuste%20equivocado'); ok('I18b_ajuste_negativo_anulado_repone_lotes', r.status_code == 200 and stock('MAT-CEM') == s0 and lotes('MAT-CEM') == l0, (r.status_code, r.text[:140], l0, lotes('MAT-CEM'))); ok('I18c_integra', integridad(h)['total_problemas'] == 0, integridad(h)['problemas'])
    r = aj('positivos', 'MAT-VAL', 3, 'AJ-POS-1'); ok('I18d_ajuste_positivo_ingresa', r.status_code in (200, 201), (r.status_code, r.text[:180])); mp_ = r.json()['movimiento_id']; total = stock('MAT-VAL'); me = salida(h, 'MAT-VAL', int(total)); ok('I18e_se_consume_hasta_su_lote', me.status_code == 201 and stock('MAT-VAL') == 0, (me.status_code, me.text[:120], total)); s1 = stock('MAT-VAL')
    r = h.post(f'/api/anulaciones/movimiento/{mp_}?motivo=Ya%20consumido'); ok('I18f_positivo_consumido_no_se_anula', r.status_code == 400 and stock('MAT-VAL') == s1, (r.status_code, r.text[:140])); ok('I18g_integra', integridad(h)['total_problemas'] == 0, integridad(h)['problemas']); r = h.post(f"/api/entregas/{me.json()['movimiento_id']}/anular", dict(motivo='Devuelve el stock de la prueba')); ok('I18h_repone_para_seguir', r.status_code == 200 and stock('MAT-VAL') == total, (r.status_code, stock('MAT-VAL')))
    # Salida parcial: el contrato no la admite. Si una línea no alcanza, no sale ninguna.
    h0 = HUELLA(); r = h.post('/api/entregas', dict(fecha=HOY, proyecto_id=obra, detalles=linea('MAT-GUA', 1) + linea('MAT-VAL', 999999), clave_idempotencia=str(uuid.uuid4()), excepcion_gre=dict(codigo='SIN_TRASLADO_EXTERNO', motivo='Una línea no alcanza'))); ok('I19_no_admite_salida_parcial', r.status_code >= 400 and HUELLA() == h0, (r.status_code, r.text[:120]))
    # Fallo intermedio: anulación y cierre, con trigger solo en esta copia.
    m5 = salida(h, 'MAT-CLA', 2).json()['movimiento_id']; s1, l1, a1 = stock('MAT-CLA'), lotes('MAT-CLA'), q('SELECT count(*) FROM auditoria')
    psql("CREATE FUNCTION prueba_fallo() RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN IF NEW.estado='ANULADO' THEN RAISE EXCEPTION 'FALLO_INYECTADO'; END IF; RETURN NEW; END $$; CREATE TRIGGER prueba_fallo BEFORE UPDATE ON movimientos FOR EACH ROW EXECUTE FUNCTION prueba_fallo();", PB)
    r = h.post(f'/api/entregas/{m5}/anular', dict(motivo='Fallo inyectado')); ok('I20_fallo_en_anulacion_sin_parcial', r.status_code >= 500 and stock('MAT-CLA') == s1 and lotes('MAT-CLA') == l1 and q(f'SELECT estado FROM movimientos WHERE id={m5}') == 'CONFIRMADO', (r.status_code, stock('MAT-CLA'), lotes('MAT-CLA')))
    psql('DROP TRIGGER prueba_fallo ON movimientos; DROP FUNCTION prueba_fallo();', PB); r = h.post(f'/api/entregas/{m5}/anular', dict(motivo='Tras el fallo')); ok('I21_recupera_tras_fallo', r.status_code == 200 and stock('MAT-CLA') == s1 + 2, r.status_code)
    # Inventario físico después de anular: cierra con stock correcto.
    def preparar_inventario():
        i = h.post('/api/inventarios-fisicos', dict(almacen_codigo='ALM-001', fecha_ajuste=HOY, responsable_nombre='Responsable ficticio')).json()['id']; assert h.post(f'/api/inventarios-fisicos/{i}/iniciar', dict()).status_code in (200, 201); d = h.get(f'/api/inventarios-fisicos/{i}').json()['detalles']; assert h.put(f'/api/inventarios-fisicos/{i}/conteos', dict(detalles=[dict(detalle_id=x['id'], conteo_fisico=str(x['stock_sistema'])) for x in d])).status_code == 200; assert h.post(f'/api/inventarios-fisicos/{i}/analizar', dict()).status_code in (200, 201); return i
    inv = preparar_inventario(); total = q('SELECT sum(cantidad) FROM stock_almacen')
    psql("CREATE FUNCTION prueba_fallo2() RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN IF NEW.estado='CERRADO' THEN RAISE EXCEPTION 'FALLO_INYECTADO'; END IF; RETURN NEW; END $$; CREATE TRIGGER prueba_fallo2 BEFORE UPDATE ON inventarios_fisicos FOR EACH ROW EXECUTE FUNCTION prueba_fallo2();", PB)
    r = h.post(f'/api/inventarios-fisicos/{inv}/cerrar', dict(fecha=HOY)); ok('I22_fallo_en_cierre_sin_parcial', r.status_code >= 500 and q(f'SELECT estado FROM inventarios_fisicos WHERE id={inv}') == 'EN_REVISION' and q('SELECT sum(cantidad) FROM stock_almacen') == total, (r.status_code, q(f'SELECT estado FROM inventarios_fisicos WHERE id={inv}')))
    psql('DROP TRIGGER prueba_fallo2 ON inventarios_fisicos; DROP FUNCTION prueba_fallo2();', PB)
    # Inconsistencias verdaderas siguen bloqueando el cierre.
    lote = q(f"SELECT id FROM lotes WHERE producto_id={pid('MAT-CLA')} ORDER BY id LIMIT 1"); stk = q(f"SELECT s.id FROM stock_almacen s JOIN lotes l ON l.producto_id=s.producto_id AND l.almacen_id=s.almacen_id WHERE l.id={lote}")
    psql(f'UPDATE lotes SET cantidad_disponible=cantidad_disponible-1 WHERE id={lote}; UPDATE stock_almacen SET cantidad=cantidad-1 WHERE id={stk};', PB); p = integridad(h); ok('I23_detecta_saldo_alterado_aun_cuadrando_stock', any(x['tipo'] == 'SALDO_LOTE_FIFO' for x in p['problemas']), p['problemas'])
    r = h.post(f'/api/inventarios-fisicos/{inv}/cerrar', dict(fecha=HOY)); ok('I24_cierre_rechazado_con_inconsistencia_verdadera', r.status_code == 409 and q(f'SELECT estado FROM inventarios_fisicos WHERE id={inv}') == 'EN_REVISION', (r.status_code, r.text[:140]))
    psql(f'UPDATE lotes SET cantidad_disponible=cantidad_disponible+1 WHERE id={lote}; UPDATE stock_almacen SET cantidad=cantidad+1 WHERE id={stk};', PB); ok('I25_fixture_restaurado', integridad(h)['total_problemas'] == 0, integridad(h)['problemas'])
    # Marcar ANULADO sin reponer no pasa por anulación legítima.
    m6 = q(f"SELECT m.id FROM movimientos m JOIN movimiento_detalles d ON d.movimiento_id=m.id WHERE m.tipo='ENTREGA' AND m.estado='CONFIRMADO' AND EXISTS(SELECT 1 FROM consumos_fifo c WHERE c.movimiento_detalle_id=d.id) ORDER BY m.id LIMIT 1"); psql(f"UPDATE movimientos SET estado='ANULADO' WHERE id={m6}", PB); p = integridad(h); ok('I26_anulado_sin_reponer_se_detecta', any(x['tipo'] == 'SALDO_LOTE_FIFO' for x in p['problemas']), p['problemas']); r = h.post(f'/api/inventarios-fisicos/{inv}/cerrar', dict(fecha=HOY)); ok('I27_y_bloquea_el_cierre', r.status_code == 409, r.status_code); psql(f"UPDATE movimientos SET estado='CONFIRMADO' WHERE id={m6}", PB)
    # Compra anulada con el lote no llevado a cero: tampoco se acepta.
    lc = q(f"SELECT l.id FROM lotes l JOIN movimiento_detalles d ON d.id=l.movimiento_detalle_origen_id WHERE d.movimiento_id={mc}"); psql(f'UPDATE lotes SET cantidad_disponible=1 WHERE id={lc}', PB); p = integridad(h); ok('I28_lote_de_ingreso_anulado_con_saldo_se_detecta', any(x['tipo'] == 'SALDO_LOTE_FIFO' for x in p['problemas']), p['problemas']); psql(f'UPDATE lotes SET cantidad_disponible=0 WHERE id={lc}', PB)
    ok('I29_validador_limpio_antes_de_cerrar', integridad(h)['total_problemas'] == 0, integridad(h)['problemas']); r = h.post(f'/api/inventarios-fisicos/{inv}/cerrar', dict(fecha=HOY)); ok('I30_inventario_cierra_tras_anular', r.status_code in (200, 201) and q(f'SELECT estado FROM inventarios_fisicos WHERE id={inv}') == 'CERRADO' and q('SELECT sum(cantidad) FROM stock_almacen') == total, (r.status_code, r.text[:200]))
    # Vía heredada: siempre cerrada.
    def heredada(s, cod='MAT-VAL', n=1, doc=None, **k): return s.post('/api/entregas' + k.pop('qs', ''), dict(fecha=HOY, proyecto_id=k.pop('proyecto', obra), tipo_documento='GUIA_SALIDA', numero_documento=doc or 'LEG-' + uuid.uuid4().hex[:8], detalles=linea(cod, n), **k), extra={'X-Legado': '1'})
    h0 = HUELLA(); r = heredada(h); ok('L01_variable_ausente_bloqueada', r.status_code == 422 and HUELLA() == h0, (r.status_code, r.text[:120])); parar()
    arrancar(KARDEX_ENTREGA_LEGADO='1'); h, ha, hc, hh = entrar('admin.v10'), entrar('almacen.v10'), entrar('consulta.v10'), entrar('hse.v10'); h0 = HUELLA(); l0 = q('SELECT string_agg(cantidad_disponible::text,chr(44) ORDER BY id) FROM lotes')
    r = heredada(h); ok('L02_variable_en_1_no_autoriza', r.status_code == 422 and HUELLA() == h0, (r.status_code, r.text[:120])); r = heredada(ha); ok('L03_almacen_tampoco', r.status_code == 422 and HUELLA() == h0, r.status_code)
    r = heredada(h, qs='?legado=1&KARDEX_ENTREGA_LEGADO=1', legado=True); ok('L04_acceso_directo_con_parametros', r.status_code == 422 and HUELLA() == h0, (r.status_code, r.text[:120]))
    r = heredada(h, clave_idempotencia=str(uuid.uuid4())); ok('L05_con_clave_tampoco', r.status_code == 422 and HUELLA() == h0, r.status_code)
    for nom, s in (('consulta', hc), ('hse', hh)): ok(f'L06_{nom}_sin_permiso', heredada(s).status_code == 403 and HUELLA() == h0)
    ok('L07_sin_sesion', heredada(H()).status_code == 401)
    r = heredada(h, doc='ANULADO-X'); doc_an = q(f"SELECT coalesce(numero_documento,'') FROM movimientos WHERE estado='ANULADO' AND numero_documento IS NOT NULL LIMIT 1"); r2 = heredada(h, doc=doc_an or 'F-INT-1'); ok('L08_documento_anulado_rechazado', r2.status_code == 422 and HUELLA() == h0, r2.status_code)
    res = []; ds = 'LEG-DOBLE'; ts = [threading.Thread(target=lambda: res.append(heredada(h, doc=ds).status_code)) for _ in range(5)]; [t.start() for t in ts]; [t.join(120) for t in ts]; ok('L09_doble_clic_sin_descuento', res == [422] * 5 and HUELLA() == h0, res)
    ok('L10_recibo_de_ensayo_no_autoriza_despacho_real', heredada(h, doc='LEG-RECIBO').status_code == 422 and HUELLA() == h0 and q("SELECT count(*) FROM entrega_operaciones WHERE modo_documental NOT LIKE '%\\_ENSAYO' ESCAPE '\\'") == '0')
    ok('L11_stock_y_fifo_sin_alterar', q('SELECT string_agg(cantidad_disponible::text,chr(44) ORDER BY id) FROM lotes') == l0 and HUELLA() == h0); ok('L12_ninguna_referencia_en_el_codigo', not any('KARDEX_ENTREGA_LEGADO' in p.read_text(encoding='utf-8', errors='ignore') for p in (BACK / 'app').rglob('*.py')))
    # Documentos históricos, sembrados con el servicio como los creó el código anterior: se consultan y se anulan por la vía oficial.
    prog = """import sys,datetime
from sqlalchemy import select
from app.database.connection import SessionLocal
from app.models.usuario import Usuario
from app.schemas.entrega import EntregaCrear
from app.services.entrega import registrar_entrega
from app.services.proyecto_scope import configurar_scope_proyectos
db=SessionLocal(); u=db.scalar(select(Usuario).where(Usuario.username=='admin.v10')); configurar_scope_proyectos(db,u,u.rol)
r=registrar_entrega(db=db,datos=EntregaCrear(fecha=datetime.date.fromisoformat(sys.argv[1]),proyecto_id=int(sys.argv[2]),tipo_documento='GUIA_SALIDA',numero_documento='HIST-LEG-1',detalles=[dict(producto_id=int(sys.argv[3]),cantidad=1)]),usuario_id=u.id); db.commit(); print('MOV',r.movimiento_id)"""
    x = en_script(prog, HOY, obra, pid('MAT-VAL')); ok('H00_fixture_documento_historico', x.returncode == 0, (x.stdout[-80:], x.stderr[-200:])); mh = x.stdout.split()[-1]
    r = h.get(f'/api/movimientos/{mh}'); ok('H01_historico_se_consulta', r.status_code == 200 and 'HIST-LEG-1' in r.text, (r.status_code, r.text[:160])); r = h.get('/api/movimientos?limite=100'); ok('H02_historico_en_listado', r.status_code == 200 and 'HIST-LEG-1' in r.text, r.status_code); r = ha.get(f'/api/movimientos/{mh}'); ok('H03_rol_almacen_lo_lee', r.status_code == 200, r.status_code)
    s1 = stock('MAT-VAL'); r = heredada(h, doc='HIST-LEG-1'); ok('H04_no_se_repite_salida_con_ese_numero', r.status_code == 422 and stock('MAT-VAL') == s1, r.status_code); r = h.post(f'/api/entregas/{mh}/anular', dict(motivo='Anula histórico')); ok('H05_historico_se_anula_oficialmente', r.status_code == 200 and stock('MAT-VAL') == s1 + 1, (r.status_code, r.text[:120])); r = h.get(f'/api/movimientos/{mh}'); ok('H06_anulado_sigue_consultable', r.status_code == 200 and 'ANULADO' in r.text, r.status_code); ok('H07_integra', integridad(h)['total_problemas'] == 0, integridad(h)['problemas'])
    # Salida heredada que ya estaba en cola antes de actualizar: sembrada con el servicio; se aplica una vez al cerrar y queda sin nueva vía de entrada.
    i2 = h.post('/api/inventarios-fisicos', dict(almacen_codigo='ALM-001', fecha_ajuste=HOY, responsable_nombre='Responsable ficticio')).json()['id']; assert h.post(f'/api/inventarios-fisicos/{i2}/iniciar', dict()).status_code in (200, 201)
    prog = """import sys,datetime
from sqlalchemy import select
from app.database.connection import SessionLocal
from app.models.usuario import Usuario
from app.schemas.entrega import EntregaCrear
from app.services.cola_inventario import intentar_encolar_entrega
from app.services.proyecto_scope import configurar_scope_proyectos
db=SessionLocal(); u=db.scalar(select(Usuario).where(Usuario.username=='admin.v10')); configurar_scope_proyectos(db,u,u.rol)
p=intentar_encolar_entrega(db=db,datos=EntregaCrear(fecha=datetime.date.fromisoformat(sys.argv[1]),proyecto_id=int(sys.argv[2]),tipo_documento='GUIA_SALIDA',numero_documento='HIST-COLA-1',detalles=[dict(producto_id=int(sys.argv[3]),cantidad=1)]),usuario_id=u.id); db.commit(); print('COLA',p.id)"""
    x = en_script(prog, HOY, obra, pid('MAT-CLA')); ok('C00_fixture_heredada_en_cola', x.returncode == 0, (x.stdout[-80:], x.stderr[-220:])); s1 = stock('MAT-CLA')
    d = h.get(f'/api/inventarios-fisicos/{i2}').json()['detalles']; assert h.put(f'/api/inventarios-fisicos/{i2}/conteos', dict(detalles=[dict(detalle_id=y['id'], conteo_fisico=str(y['stock_sistema'])) for y in d])).status_code == 200; assert h.post(f'/api/inventarios-fisicos/{i2}/analizar', dict()).status_code in (200, 201)
    r = h.post(f'/api/inventarios-fisicos/{i2}/cerrar', dict(fecha=HOY)); ok('C01_heredada_previa_se_aplica_una_vez_al_cerrar', r.status_code in (200, 201) and stock('MAT-CLA') == s1 - 1 and q("SELECT count(*) FROM movimientos WHERE numero_documento='HIST-COLA-1'") == '1', (r.status_code, r.text[:180], stock('MAT-CLA'))); ok('C02_integra', integridad(h)['total_problemas'] == 0, integridad(h)['problemas'])
    # Aislamiento: una anomalía de otra organización no bloquea a esta ni se le muestra.
    parar(); clave_b = 'B' + uuid.uuid4().hex; hb = en_script("import os,sys; from app.core.security import generar_hash_password as g; sys.stdout.write(g(sys.argv[1]))", clave_b).stdout
    for s in ("INSERT INTO tenants(id,codigo,nombre,activo) VALUES(-94101,'SEG_OTRA','Otra empresa sintetica',TRUE)", "INSERT INTO areas_organizacionales(id,tenant_id,codigo,nombre,activo) VALUES(-94102,-94101,'SEG_AREA','Area',TRUE)", "INSERT INTO roles(id,tenant_id,codigo,nombre,activo) VALUES(-94103,-94101,'ADMIN','Administrador',TRUE)", "INSERT INTO tenant_modulos(tenant_id,modulo_id,habilitado) SELECT -94101,id,TRUE FROM modulos WHERE codigo='warehouse'", f"INSERT INTO usuarios(id,username,nombre,password_hash,rol,rol_id,tenant_id,area_organizacional_id,activo) VALUES(-94104,'seg_b_admin','Admin B','{hb}','ADMIN',-94103,-94101,-94102,TRUE)"): psql(s, PB)
    x = en_script("import os; from sqlalchemy import create_engine,text\nE=create_engine(os.environ['DATABASE_URL'])\nimport sys; sys.path.insert(0,'scripts'); import install_clean as ic\nwith E.begin() as c:\n  for i,(p,cod) in enumerate(c.execute(text('SELECT id,codigo FROM permisos WHERE activo ORDER BY codigo')).all()):\n    if cod in ic.ADMIN_TENANT_SCOPED or cod in ic.ADMIN_GLOBAL: continue\n    c.execute(text(\"INSERT INTO asignaciones_permiso(id,permiso_id,usuario_id,scope_mode,activo) VALUES(:i,:p,-94104,'GLOBAL',TRUE)\"),dict(i=-98100-i,p=p))\n  ic.grant_initial_admin(c,user_id=-94104,tenant_id=-94101)\nE.dispose()"); assert x.returncode == 0, x.stderr[-200:]
    psql("INSERT INTO almacenes(tenant_id,codigo,nombre) VALUES(-94101,'ALM-001','Almacén B')", PB); arrancar(); ta = entrar('admin.v10'); tb = H(H().post('/api/auth/login', dict(username='seg_b_admin', password=clave_b)).json()['access_token'])
    a0 = integridad(ta); b0 = tb.get('/api/integridad'); ok('O01_cada_organizacion_ve_lo_suyo', b0.status_code == 200 and b0.json()['total_problemas'] == 0, (b0.status_code, b0.text[:140]))
    psql(f'UPDATE lotes SET cantidad_disponible=cantidad_disponible-1 WHERE id={lote}; UPDATE stock_almacen SET cantidad=cantidad-1 WHERE id={stk};', PB); a1 = integridad(ta); b1 = tb.get('/api/integridad').json(); ok('O02_anomalia_de_a_no_contamina_a_b', a1['total_problemas'] > 0 and b1['total_problemas'] == 0 and 'MAT-CLA' not in json.dumps(b1), (a1['total_problemas'], b1['total_problemas'])); psql(f'UPDATE lotes SET cantidad_disponible=cantidad_disponible+1 WHERE id={lote}; UPDATE stock_almacen SET cantidad=cantidad+1 WHERE id={stk};', PB)
    r = tb.post(f'/api/entregas/{m1}/anular', dict(motivo='Anulación ajena')); ok('O03_otra_organizacion_no_anula', r.status_code in (403, 404), (r.status_code, r.text[:120])); r = tb.post(f'/api/anulaciones/movimiento/{m4}?motivo=Ajena'); ok('O04_generica_ajena_rechazada', r.status_code in (400, 403, 404), (r.status_code, r.text[:120])); r = tb.get(f'/api/movimientos/{mh}'); ok('O05_historico_ajeno_no_se_lee', r.status_code in (403, 404) and 'HIST-LEG-1' not in r.text, r.status_code)
    pb = int(q("INSERT INTO proyectos(tenant_id,nombre,estado,tipo) VALUES(-94101,'Obra B','ACTIVO','PROYECTO') RETURNING id")); r = heredada(ta, proyecto=pb); ok('O06_heredada_a_empresa_ajena', r.status_code == 422, r.status_code)
finally:
    parar()
    try: psql(f'DROP DATABASE IF EXISTS {PB} WITH (FORCE)', 'postgres')
    except SystemExit: print('BASE_PRUEBAS_NO_ELIMINADA')
    shutil.rmtree(ZONA, ignore_errors=True)
    RES.write_text(json.dumps(R, ensure_ascii=False, indent=1), encoding='utf-8'); f = [k for k, v in R.items() if not v['ok']]; print('TOTAL', len(R) - len(f), '/', len(R), 'FALLOS', f)
