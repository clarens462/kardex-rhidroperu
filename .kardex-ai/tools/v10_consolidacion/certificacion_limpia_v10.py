"""Certificación técnica V10, fase de instalación limpia sobre el HEAD final (E8).
Reutiliza la batería certificada de dos empresas (instalacion_limpia_v10 + ab_funcional_v10), los extras fiscales/recepción parcial y añade
circuitos C/E/F por API e interfaz, backup/restauración con huella de todas las tablas, integridad referencial y aislamiento final.
Ejecutar mediante certificacion_redirigir_v10.py con CERT_V10_OUT para no tocar evidencia anterior."""
import hashlib, importlib.util, json, os, subprocess, sys, traceback
from pathlib import Path

BASE = Path('D:/KardexIntegracionV10'); H = BASE / '.kardex-ai/tools/v10_consolidacion'; CERT = Path(os.environ['CERT_V10_OUT']); X = CERT / 'limpia'; X.mkdir(parents=True, exist_ok=True)
CABEZA = 'e8f9a0b1c2d3'
driver = H / 'instalacion_limpia_v10.py'; sys.argv = [str(driver), 'certificacion-tecnica']
spec = importlib.util.spec_from_file_location('cert_clean', driver); m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m); m.ENV0['KARDEX_CABEZA'] = CABEZA
EPP_TABLAS = ('epp_devoluciones', 'epp_inspecciones_devolucion', 'epp_politicas_reuso', 'epp_reincorporaciones', 'recepciones_pago', 'recepcion_pago_detalles')
original_verify = m.verificar_limpia
def verificar(n):
    v = original_verify(n)
    for t in EPP_TABLAS: v['filas_de_negocio'][t] = int(m.q(n, f'SELECT count(*) FROM {t}'))
    return v
m.verificar_limpia = verificar
original_suite = m.suite
def suite(name, cmd, cwd, env_extra=None, tiempo=900):
    cmd = [str(H / 'ab_funcional_v10.py') if str(x) == str(m.H / 'ab_v10.py') else x for x in cmd]
    return original_suite(name, cmd, cwd, env_extra, tiempo)
m.suite = suite
R = dict(head=subprocess.check_output(['git', '-C', str(BASE), 'rev-parse', 'HEAD'], text=True).strip(), etapas={})
def guardar(): (X / 'CERT_LIMPIA.json').write_text(json.dumps(R, ensure_ascii=False, indent=1, default=str), encoding='utf-8')


def etapa(nombre, fn):
    try: R['etapas'][nombre] = dict(estado='COMPLETADA', resultado=fn())
    except BaseException as e: R['etapas'][nombre] = dict(estado='ERROR', error=repr(e)[:600], traza=traceback.format_exc()[-1500:])
    print('ETAPA', nombre, R['etapas'][nombre]['estado'], flush=True); guardar()


HUELLA_TABLAS = "SELECT string_agg(tablename, ',' ORDER BY tablename) FROM pg_tables WHERE schemaname='public'"
def huella(n, db):
    tablas = m.q(n, HUELLA_TABLAS, db).split(',')
    return {t: hashlib.sha256(m.q(n, f"SELECT coalesce(json_agg(x ORDER BY x::text),'[]'::json)::text FROM (SELECT row_to_json(t) x FROM public.\"{t}\" t) s", db).encode()).hexdigest() for t in tablas}


def backup_ampliado(a9):
    out = {}
    for n in ('a', 'b'):
        c = a9.Cliente(n); su = c.leer('su.txt'); env = dict(m.ENV0, PGPASSWORD=su, PGCLIENTENCODING='UTF8'); base = ['-h', '127.0.0.1', '-p', str(m.PUERTO[n]), '-U', 'postgres', '-w']
        db = f'kardex_cliente_{n}'; destino = db + '_cert_restaurada'; dump = m.raiz(n) / 'cert.dump'; r = {}
        h0 = huella(n, db); r['tablas'] = len(h0); r['filas_movimientos'] = int(m.q(n, 'SELECT count(*) FROM movimientos', db)); r['filas_devoluciones_epp'] = int(m.q(n, 'SELECT count(*) FROM epp_devoluciones', db))
        p = subprocess.run([str(m.BIN / 'pg_dump.exe'), *base, '-Fc', '-f', str(dump), db], env=env, capture_output=True, text=True, timeout=300); r['dump_ok'] = p.returncode == 0 and dump.stat().st_size > 0
        subprocess.run([str(m.BIN / 'psql.exe'), *base, '-d', 'postgres', '-c', f'DROP DATABASE IF EXISTS {destino} WITH (FORCE)', '-c', f'CREATE DATABASE {destino} OWNER kardex_app'], env=env, check=True, capture_output=True)
        p = subprocess.run([str(m.BIN / 'pg_restore.exe'), *base, '-d', destino, '--exit-on-error', str(dump)], env=env, capture_output=True, text=True, timeout=300); r['restore_ok'] = p.returncode == 0; r['restore_err'] = p.stderr[-300:]
        h1 = huella(n, destino); r['todas_las_tablas_identicas'] = h0 == h1; r['tablas_distintas'] = [t for t in h0 if h0.get(t) != h1.get(t)]
        r['misma_revision'] = m.q(n, 'SELECT version_num FROM alembic_version', destino) == CABEZA
        r['fk_no_validadas'] = int(m.q(n, "SELECT count(*) FROM pg_constraint WHERE contype='f' AND NOT convalidated AND connamespace='public'::regnamespace", destino))
        r['triggers_iguales'] = m.q(n, 'SELECT count(*) FROM pg_trigger WHERE NOT tgisinternal', db) == m.q(n, 'SELECT count(*) FROM pg_trigger WHERE NOT tgisinternal', destino)
        original = c.db; c.db = destino
        try:
            c.arrancar()
            try:
                hh = a9.entrar(c.api, c.cfg['administrador']['usuario'], c.leer('admin.txt')); s = hh.get('/api/stock?limite=100')
                r['api_opera_sobre_restaurada'] = s.status_code == 200; r['stock_restaurado_total'] = s.json().get('cantidad_total') if s.status_code == 200 else None
            finally: c.parar()
        finally: c.db = original
        c.arrancar()
        try:
            hh = a9.entrar(c.api, c.cfg['administrador']['usuario'], c.leer('admin.txt')); r['stock_original_total'] = hh.get('/api/stock?limite=100').json().get('cantidad_total')
        finally: c.parar()
        r['PASS'] = all([r['dump_ok'], r['restore_ok'], r['todas_las_tablas_identicas'], r['misma_revision'], r['fk_no_validadas'] == 0, r['triggers_iguales'], r['api_opera_sobre_restaurada'], r['stock_restaurado_total'] == r['stock_original_total']])
        subprocess.run([str(m.BIN / 'psql.exe'), *base, '-d', 'postgres', '-c', f'DROP DATABASE IF EXISTS {destino} WITH (FORCE)'], env=env, capture_output=True); dump.unlink(missing_ok=True)
        out[n] = r; print('BACKUP_AMPLIADO', n, r['PASS'], flush=True)
    return out


def integridad_y_aislamiento():
    out = {}
    for n, otro in (('a', 'b'), ('b', 'a')):
        oc = json.loads((m.CFG / f'cliente_{otro}.json').read_text(encoding='utf-8'))['organizacion']; v = original_verify(n)
        out[n] = dict(rastros_ajenos=v['rastros_ajenos'], empresa_ajena=int(m.q(n, f"SELECT count(*) FROM empresas_gestionadas WHERE ruc='{oc['ruc']}'")), organizaciones=v['organizaciones'],
                      fk_no_validadas=int(m.q(n, "SELECT count(*) FROM pg_constraint WHERE contype='f' AND NOT convalidated AND connamespace='public'::regnamespace")),
                      stock_vs_lotes_diferencias=int(m.q(n, "SELECT count(*) FROM stock_almacen s WHERE s.cantidad <> coalesce((SELECT sum(l.cantidad_disponible) FROM lotes l WHERE l.almacen_id=s.almacen_id AND l.producto_id=s.producto_id),0)")),
                      lotes_fuera_de_rango=int(m.q(n, 'SELECT count(*) FROM lotes WHERE cantidad_disponible<0 OR cantidad_disponible>cantidad_inicial')),
                      consumos_mayores_que_lote=int(m.q(n, 'SELECT count(*) FROM lotes l WHERE (SELECT coalesce(sum(cantidad_consumida),0) FROM consumos_fifo c JOIN movimiento_detalles d ON d.id=c.movimiento_detalle_id JOIN movimientos mv ON mv.id=d.movimiento_id WHERE c.lote_id=l.id AND mv.estado=\'CONFIRMADO\') > l.cantidad_inicial')))
        out[n]['PASS'] = not out[n]['rastros_ajenos'] and out[n]['empresa_ajena'] == 0 and out[n]['fk_no_validadas'] == 0 and out[n]['stock_vs_lotes_diferencias'] == 0 and out[n]['lotes_fuera_de_rango'] == 0 and out[n]['consumos_mayores_que_lote'] == 0
    return out


try:
    assert not m.abierto(8041) and not m.abierto(8042), 'DISPOSABLE_API_BUSY'
    for n in ('a', 'b'): assert not m.raiz(n).exists(), 'DISPOSABLE_CLUSTER_ALREADY_EXISTS'
    def bateria():
        try: m.main()
        finally: R['bateria_resultados'] = str(m.OUT / 'RESULTADOS.json')
        return json.loads((m.OUT / 'RESULTADOS.json').read_text(encoding='utf-8'))['totales']
    etapa('bateria_dos_instalaciones', bateria)
    assert m.raiz('a').exists() and m.raiz('b').exists(), 'CLUSTERS_NO_DISPONIBLES'
    os.environ.update(m.ENV0)
    ns = {'__name__': 'cert_fixture_adapter'}; exec(compile((m.H / 'ab_v10.py').read_text(encoding='utf-8').split('accion = sys.argv[1]')[0], str(m.H / 'ab_v10.py'), 'exec'), ns); a9 = ns['a9']
    from fiscal_versions_focus_v10 import run as fiscal
    from final_partial_ui_focus_v10 import run as parcial
    etapa('fiscal_versiones', lambda: fiscal(a9, X))
    etapa('recepcion_parcial_ui_roles_a', lambda: parcial(a9, X, 'a'))
    etapa('recepcion_parcial_ui_roles_b', lambda: parcial(a9, X, 'b'))
    from certificacion_circuitos_v10 import run as circuitos
    def circ(n):
        c = a9.Cliente(n); c.arrancar()
        try: return circuitos(c, a9.entrar(c.api, c.cfg['administrador']['usuario'], c.leer('admin.txt')), a9, X, n)
        finally: c.parar()
    etapa('circuitos_cef_a', lambda: circ('a'))
    etapa('circuitos_cef_b', lambda: circ('b'))
    etapa('integridad_y_aislamiento_final', integridad_y_aislamiento)
    etapa('backup_restauracion_ampliado', lambda: backup_ampliado(a9))
finally:
    for n in ('a', 'b'):
        try: R.setdefault('limpieza', {})[n] = m.detener_y_borrar(n)
        except BaseException as e: R.setdefault('limpieza', {})[n] = 'FALLO ' + repr(e)[:200]
    guardar(); print('LIMPIEZA', R.get('limpieza'), flush=True)
