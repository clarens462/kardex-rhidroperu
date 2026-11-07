"""Certificación técnica V10: base sintética C6 (antes de recepción parcial y de EPP) → alembic upgrade head (D7+E8) con el código final.
Reutiliza legacy_sources_v10.prepare y prepare_legacy_c6_v10 (fixture congelado e2df19b). Respaldo previo y restauración como vía de
recuperación sin downgrade; historial íntegro; recepción parcial idempotente y saldos sobre la base migrada. Ejecutar con certificacion_redirigir_v10.py."""
import hashlib, importlib.util, json, os, subprocess, sys, traceback, uuid
from decimal import Decimal
from pathlib import Path
from urllib.parse import quote

BASE = Path('D:/KardexIntegracionV10'); H = BASE / '.kardex-ai/tools/v10_consolidacion'; CERT = Path(os.environ['CERT_V10_OUT']); X = CERT / 'upgrade'; X.mkdir(parents=True, exist_ok=True)
from legacy_sources_v10 import prepare, OUT as CIERRE
checks = []; R = dict(head=subprocess.check_output(['git', '-C', str(BASE), 'rev-parse', 'HEAD'], text=True).strip(), checks=checks)
def check(name, value, detail=None):
    checks.append(dict(name=name, passed=bool(value), **({'detail': str(detail)[:400]} if detail is not None and not value else {}))); print('PASS' if value else 'FAIL', name, flush=True)
def guardar(): R.update(PASS=sum(x['passed'] for x in checks), FAIL=sum(not x['passed'] for x in checks)); (X / 'CERT_UPGRADE.json').write_text(json.dumps(R, ensure_ascii=False, indent=1, default=str), encoding='utf-8')

driver = H / 'instalacion_limpia_v10.py'; sys.argv = [str(driver), 'certificacion-upgrade']
spec = importlib.util.spec_from_file_location('cert_upgrade', driver); m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m); m.ENV0['KARDEX_CABEZA'] = 'e8f9a0b1c2d3'
c = None
try:
    assert not m.raiz('a').exists() and not m.abierto(55481) and not m.abierto(8041), 'OWNED_CLUSTER_BUSY'
    snapshot = prepare(output=CIERRE, purpose='Certificación: fixture C6 congelado para upgrade a E8')
    with (X / 'PREPARE_C6.log').open('w', encoding='utf-8') as log:
        r = subprocess.run([sys.executable, str(H / 'prepare_legacy_c6_v10.py')], cwd=BASE, env=dict(os.environ, PYTHONPATH=str(snapshot), PYTHONIOENCODING='utf-8', PYTHONDONTWRITEBYTECODE='1'), stdout=log, stderr=subprocess.STDOUT, timeout=1200)
    check('c6_fixture_preparado', r.returncode == 0); assert r.returncode == 0, 'C6_FIXTURE_FAILED'
    legacy = json.loads((CIERRE / 'LEGACY_C6_FIXTURE.json').read_text(encoding='utf-8')); receipt = json.loads((m.raiz('a') / 'RECIBO_LIMPIO.json').read_text(encoding='utf-8'))
    check('identidad_cluster_propio', m.q('a', 'SELECT system_identifier::text FROM pg_control_system()', 'postgres') == receipt['system_identifier'])
    check('cabeza_previa_c6', m.q('a', 'SELECT version_num FROM alembic_version') == 'c6d7e8f9a0b1')
    db = 'kardex_cliente_a'; su = (m.raiz('a') / 'su.txt').read_text().strip(); env_pg = dict(m.ENV0, PGPASSWORD=su, PGCLIENTENCODING='UTF8'); base = ['-h', '127.0.0.1', '-p', '55481', '-U', 'postgres', '-w']
    def huella(dbn):
        tablas = m.q('a', "SELECT string_agg(tablename, ',' ORDER BY tablename) FROM pg_tables WHERE schemaname='public'", dbn).split(',')
        return {t: hashlib.sha256(m.q('a', f"SELECT coalesce(json_agg(x ORDER BY x::text),'[]'::json)::text FROM (SELECT row_to_json(t) x FROM public.\"{t}\" t) s", dbn).encode()).hexdigest() for t in tablas}
    h_c6 = huella(db); R['tablas_c6'] = len(h_c6)
    dump = m.raiz('a') / 'pre_upgrade_c6.dump'
    p = subprocess.run([str(m.BIN / 'pg_dump.exe'), *base, '-Fc', '-f', str(dump), db], env=env_pg, capture_output=True, text=True, timeout=300); check('respaldo_previo_al_upgrade', p.returncode == 0 and dump.stat().st_size > 0, p.stderr[-200:])
    env = dict(m.ENV0, DATABASE_URL='postgresql+psycopg://postgres:' + quote(su, safe='') + '@127.0.0.1:55481/' + db, JWT_SECRET_KEY=(m.raiz('a') / 'jwt.txt').read_text().strip())
    p = subprocess.run([sys.executable, '-m', 'alembic', 'upgrade', 'head'], cwd=BASE / 'backend', env=env, capture_output=True, text=True, encoding='utf-8', timeout=300)
    (X / 'UPGRADE_C6_E8.log').write_text(p.stdout + p.stderr, encoding='utf-8'); check('alembic_upgrade_head_sin_error', p.returncode == 0, p.stderr[-600:])
    check('cabeza_final_e8', m.q('a', 'SELECT version_num FROM alembic_version') == 'e8f9a0b1c2d3')
    h_e8 = huella(db); cambiadas = sorted(t for t in h_c6 if t != 'alembic_version' and h_c6[t] != h_e8.get(t)); nuevas = sorted(set(h_e8) - set(h_c6)); R['tablas_cambiadas'] = cambiadas; R['tablas_nuevas'] = nuevas
    check('historial_c6_intacto_todas_las_tablas', not cambiadas, cambiadas)
    check('tablas_nuevas_recepcion_y_epp', {'recepciones_pago', 'recepcion_pago_detalles', 'epp_devoluciones', 'epp_reincorporaciones'} <= set(nuevas), nuevas)
    check('tablas_nuevas_sin_filas_inventadas', all(m.q('a', f'SELECT count(*) FROM {t}') == '0' for t in ('recepciones_pago', 'recepcion_pago_detalles', 'epp_devoluciones', 'epp_inspecciones_devolucion', 'epp_politicas_reuso', 'epp_reincorporaciones')))
    check('fk_validadas', m.q('a', "SELECT count(*) FROM pg_constraint WHERE contype='f' AND NOT convalidated AND connamespace='public'::regnamespace") == '0')
    for t, esperado in legacy['tables_sha256'].items(): check('fixture_hash_' + t, h_e8.get(t) == esperado)
    tope = {t: int(m.q('a', f'SELECT coalesce(max(id),0) FROM {t}')) for t in ('movimientos', 'movimiento_detalles', 'lotes', 'consumos_fifo', 'movimientos_financieros', 'documentos_compra')}
    previo = {t: hashlib.sha256(m.q('a', f"SELECT coalesce(json_agg(x ORDER BY x::text),'[]'::json)::text FROM (SELECT row_to_json(t) x FROM {t} t WHERE id<={tope[t]}) s").encode()).hexdigest() for t in tope}
    # Recuperación sin downgrade: el respaldo C6 previo se restaura en otra base y conserva su contenido exacto.
    destino = db + '_c6_restaurada'
    subprocess.run([str(m.BIN / 'psql.exe'), *base, '-d', 'postgres', '-c', f'DROP DATABASE IF EXISTS {destino} WITH (FORCE)', '-c', f'CREATE DATABASE {destino} OWNER kardex_app'], env=env_pg, check=True, capture_output=True)
    p = subprocess.run([str(m.BIN / 'pg_restore.exe'), *base, '-d', destino, '--exit-on-error', str(dump)], env=env_pg, capture_output=True, text=True, timeout=300)
    check('restauracion_respaldo_previo', p.returncode == 0 and huella(destino) == h_c6 and m.q('a', 'SELECT version_num FROM alembic_version', destino) == 'c6d7e8f9a0b1', p.stderr[-300:])
    subprocess.run([str(m.BIN / 'psql.exe'), *base, '-d', 'postgres', '-c', f'DROP DATABASE IF EXISTS {destino} WITH (FORCE)'], env=env_pg, capture_output=True); dump.unlink(missing_ok=True)
    # Operación sobre la base migrada con el código final.
    os.environ.update(m.ENV0); ns = {'__name__': 'cert_upgrade_adapter'}; exec(compile((m.H / 'ab_v10.py').read_text(encoding='utf-8').split('accion = sys.argv[1]')[0], str(m.H / 'ab_v10.py'), 'exec'), ns); a9 = ns['a9']
    c = a9.Cliente('a'); c.arrancar(); h = a9.entrar(c.api, c.cfg['administrador']['usuario'], c.leer('admin.txt'))
    def data(r): assert r.status_code in (200, 201), (r.status_code, r.text[:400]); return r.json()
    oid, pid, prod = legacy['order_id'], legacy['payment_pending_id'], legacy['product_id']
    stock = lambda: Decimal(m.q('a', f'SELECT coalesce(sum(cantidad),0) FROM stock_almacen WHERE producto_id={prod}'))
    antes = data(h.get(f'/api/ordenes-compra/{oid}/pagos')); linea = next(x for x in antes['pagos'] if x['id'] == pid)['detalles_pagados'][0]
    check('recepcion_historica_visible_y_completa', next(x for x in antes['pagos'] if x['id'] == legacy['payment_received_id'])['recepcion_completa'] and stock() == 6)
    check('pendiente_cuatro_unidades', Decimal(linea['cantidad_pendiente']) == 4)
    cuerpo = dict(fecha=a9.HOY, tipo_documento='FACTURA', numero_documento='CERT-E8-1', observacion='Entrega parcial sintética tras upgrade', clave_idempotencia=str(uuid.uuid4()), detalles=[dict(pago_detalle_id=linea['id'], cantidad='2')])
    primero = data(h.post(f'/api/compras/desde-pago/{pid}', cuerpo)); check('parcial_2_de_4', stock() == 8)
    rep = h.post(f'/api/compras/desde-pago/{pid}', cuerpo); check('reintento_idempotente', rep.status_code == 200 and rep.json()['movimiento_id'] == primero['movimiento_id'] and stock() == 8)
    check('misma_clave_otro_contenido_409', h.post(f'/api/compras/desde-pago/{pid}', dict(cuerpo, numero_documento='OTRO')).status_code == 409)
    check('exceso_rechazado', h.post(f'/api/compras/desde-pago/{pid}', dict(cuerpo, clave_idempotencia=str(uuid.uuid4()), numero_documento='CERT-E8-X', detalles=[dict(pago_detalle_id=linea['id'], cantidad='3')])).status_code == 422 and stock() == 8)
    data(h.post(f'/api/compras/desde-pago/{pid}', dict(cuerpo, clave_idempotencia=str(uuid.uuid4()), numero_documento='CERT-E8-2', detalles=[dict(pago_detalle_id=linea['id'], cantidad='2')])))
    despues = data(h.get(f'/api/ordenes-compra/{oid}/pagos')); l2 = next(x for x in despues['pagos'] if x['id'] == pid)['detalles_pagados'][0]
    check('saldo_completo_sin_pendiente', stock() == 10 and Decimal(l2['cantidad_pendiente']) == 0 and Decimal(l2['cantidad_recibida']) == 4)
    check('saldos_financieros_sin_cambio', despues['importe_pagado'] == antes['importe_pagado'] and despues['saldo_pendiente'] == antes['saldo_pendiente'])
    check('conciliacion_stock_lotes', m.q('a', "SELECT count(*) FROM stock_almacen s WHERE s.cantidad <> coalesce((SELECT sum(l.cantidad_disponible) FROM lotes l WHERE l.almacen_id=s.almacen_id AND l.producto_id=s.producto_id),0)") == '0')
    filas = lambda dbn, t: hashlib.sha256(m.q('a', f"SELECT coalesce(json_agg(x ORDER BY x::text),'[]'::json)::text FROM (SELECT row_to_json(t) x FROM {t} t WHERE id<={tope[t]}) s", dbn).encode()).hexdigest()
    check('filas_historicas_c6_conservadas_tras_operar', all(filas(db, t) == previo[t] for t in tope), [t for t in tope if filas(db, t) != previo[t]])
    R['completed'] = True
except BaseException as e:
    R['completed'] = False; R['error'] = repr(e)[:800]; R['traza'] = traceback.format_exc()[-1500:]
finally:
    if c: c.parar()
    R['limpieza'] = m.detener_y_borrar('a'); guardar(); print('UPGRADE', R.get('completed'), R.get('PASS'), R.get('FAIL'), R['limpieza'], flush=True)
