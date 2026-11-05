"""Instalaciones limpias reproducibles: dos empresas nuevas desde PostgreSQL vacío, sin semillas, respaldos ni secretos de otra instalación.
Por ejecución: clúster propio por cliente, instalador normal de la rama, verificación de esquema e independencia, suites aplicables por la API y limpieza solo de lo creado (por recibo).
Uso: instalacion_limpia_v10.py <etiqueta>   Resultado: evidencia/limpio/<etiqueta>/RESULTADOS.json"""
import json, os, re, secrets, shutil, socket, subprocess, sys, time
from pathlib import Path
sys.stdout.reconfigure(encoding='utf-8', errors='replace')
H = Path(__file__).resolve().parent; CFG = H / 'limpio'; DEV = Path('D:/KardexV2Dev'); W = Path('D:/KardexIntegracionV10'); BACK = W / 'backend'; BIN = Path(r'C:\Program Files\PostgreSQL\18\bin')
PY = sys.executable; RZ = Path('D:/proyectos/kardex-rhidroperu'); E = RZ / '.kardex-ai/diagnostics'; K = E / 'comercial-post-v9/integracion'; M = E / 'comercial-multicliente-v1'
ETQ = sys.argv[1]; assert re.fullmatch(r'[a-zA-Z0-9_-]+', ETQ), 'ETIQUETA_INVALIDA'; OUT = Path('D:/KardexV10Local/evidencia/limpio') / ETQ; OUT.mkdir(parents=True, exist_ok=True); LOG = OUT / 'logs'; LOG.mkdir(exist_ok=True)
PUERTO = dict(a=55481, b=55482); MARCA = 'instalacion_limpia_v10'; R = {}; CHK = {}
ENV0 = {k: v for k, v in os.environ.items() if not k.startswith('KARDEX_') and k not in ('DATABASE_URL', 'JWT_SECRET_KEY', 'PGPASSWORD')}
ENV0.update(PYTHONIOENCODING='utf-8', PYTHONUTF8='1', PYTHONDONTWRITEBYTECODE='1', KARDEX_CANDIDATO=str(W), KARDEX_CABEZA='b4c5d6e7f8a9', KARDEX_CFG_DIR=str(CFG), KARDEX_RESULTADOS=str(OUT))
raiz = lambda n: DEV / f'tmp/v9-cli-{n}'


def abierto(p):
    with socket.socket() as s:
        s.settimeout(.5); return s.connect_ex(('127.0.0.1', p)) == 0


def q(n, sql, db=None):
    env = dict(ENV0, PGPASSWORD=(raiz(n) / 'su.txt').read_text().strip(), PGCLIENTENCODING='UTF8')
    r = subprocess.run([str(BIN / 'psql.exe'), '-h', '127.0.0.1', '-p', str(PUERTO[n]), '-U', 'postgres', '-w', '-d', db or f'kardex_cliente_{n}', '-v', 'ON_ERROR_STOP=1', '-At'], input=sql, env=env, capture_output=True, text=True, encoding='utf-8')
    if r.returncode: raise RuntimeError('PSQL ' + r.stderr[:200])
    return r.stdout.strip()


def detener_y_borrar(n):
    """Solo borra una instalación que este ejecutor creó: recibo propio y mismo clúster en el puerto."""
    z = raiz(n); rec = z / 'RECIBO_LIMPIO.json'
    if not z.exists(): return 'NO_EXISTE'
    if not rec.exists(): raise SystemExit(f'{z} existe sin recibo de {MARCA}: no se toca')
    r = json.loads(rec.read_text(encoding='utf-8')); assert r.get('creado_por') == MARCA and Path(r['pgdata']) == z / 'pgdata', 'RECIBO_AJENO'
    assert z.resolve() == (DEV / f'tmp/v9-cli-{n}').resolve() and not z.is_symlink() and not z.is_junction(), 'RUTA_NO_PROPIA'
    if abierto(PUERTO[n]):
        assert r['system_identifier'], 'IDENTIDAD_NO_VERIFICADA'
        assert q(n, 'SELECT system_identifier::text FROM pg_control_system()', 'postgres') == r['system_identifier'], 'CLUSTER_DISTINTO_EN_EL_PUERTO'
    if (z / 'pgdata/postmaster.pid').exists(): subprocess.run([str(BIN / 'pg_ctl.exe'), '-D', str(z / 'pgdata'), '-m', 'fast', '-w', '-t', '180', 'stop'], capture_output=True, timeout=200, stdin=subprocess.DEVNULL)
    for _ in range(60):
        if not abierto(PUERTO[n]) and not (z / 'pgdata/postmaster.pid').exists(): break
        time.sleep(1)
    estado = subprocess.run([str(BIN / 'pg_ctl.exe'), '-D', str(z / 'pgdata'), 'status'], capture_output=True, stdin=subprocess.DEVNULL)
    assert not abierto(PUERTO[n]) and not (z / 'pgdata/postmaster.pid').exists() and estado.returncode in (3, 4), 'SIGUE_ACTIVO'
    shutil.rmtree(z); return 'ELIMINADO'


def instalar(n):
    """Mismos pasos que un operador: clúster vacío, roles, base vacía de kardex_app, instalador de la rama con la configuración de la empresa."""
    z = raiz(n); assert not z.exists() and not abierto(PUERTO[n]), 'OCUPADO'
    z.mkdir(parents=True); (z / 'storage').mkdir()
    (z / 'RECIBO_LIMPIO.json').write_text(json.dumps(dict(creado_por=MARCA, ejecucion=ETQ, pgdata=str(z / 'pgdata'), puerto=PUERTO[n], system_identifier=None, fixture=str(Path(__file__)))), encoding='utf-8')
    su, app, admin, jwt = (secrets.token_urlsafe(24), secrets.token_urlsafe(24), secrets.token_urlsafe(18), secrets.token_urlsafe(48))
    for f, v in (('su.txt', su), ('app.txt', app), ('admin.txt', admin), ('admin_inicial.txt', admin), ('jwt.txt', jwt)): (z / f).write_text(v)
    env = dict(ENV0, PGPASSWORD=su, PGCLIENTENCODING='UTF8')
    subprocess.run([str(BIN / 'initdb.exe'), '-D', str(z / 'pgdata'), '-U', 'postgres', '-A', 'scram-sha-256', '--pwfile', str(z / 'su.txt'), '-E', 'UTF8', '--locale=C'], env=env, check=True, capture_output=True, stdin=subprocess.DEVNULL, timeout=200)
    with open(z / 'pgdata/postgresql.conf', 'a', encoding='utf-8') as f: f.write(f"\nport={PUERTO[n]}\nlisten_addresses='127.0.0.1'\nshared_buffers=64MB\nmax_connections=40\n")
    subprocess.run(['powershell', '-NoProfile', '-c', f"Start-Process -WindowStyle Hidden -FilePath '{BIN / 'pg_ctl.exe'}' -ArgumentList \"-D {z / 'pgdata'} -l {z / 'postgres.log'} -w -t 120 start\""], check=True, stdin=subprocess.DEVNULL, capture_output=True, timeout=60)
    for _ in range(240):
        if abierto(PUERTO[n]): break
        time.sleep(.5)
    time.sleep(2)
    sysid = None
    for _ in range(30):
        try: sysid = q(n, 'SELECT system_identifier::text FROM pg_control_system()', 'postgres'); break
        except RuntimeError: time.sleep(1)
    recibo = dict(creado_por=MARCA, ejecucion=ETQ, pgdata=str(z / 'pgdata'), puerto=PUERTO[n], system_identifier=sysid, fixture=str(Path(__file__)), proposito='Instalación sintética desde PostgreSQL vacío')
    (z / 'RECIBO_LIMPIO.json').write_text(json.dumps(recibo), encoding='utf-8')
    (OUT / f'RECIBO_{n}.json').write_text(json.dumps(recibo), encoding='utf-8')
    q(n, f"CREATE ROLE kardex_app LOGIN PASSWORD '{app}'", 'postgres')
    subprocess.run([str(BIN / 'psql.exe'), '-h', '127.0.0.1', '-p', str(PUERTO[n]), '-U', 'postgres', '-w', '-d', 'postgres', '-v', 'ON_ERROR_STOP=1', '-f', str(W / 'deploy/sql/ROLES_PRESTEP.sql')], env=env, check=True, capture_output=True, stdin=subprocess.DEVNULL)
    db = f'kardex_cliente_{n}'; q(n, f'CREATE DATABASE {db} OWNER kardex_app', 'postgres'); q(n, f'REVOKE ALL ON DATABASE {db} FROM PUBLIC', 'postgres')
    CHK[f'{n}_base_vacia_antes'] = q(n, "SELECT count(*) FROM pg_tables WHERE schemaname='public'") == '0'
    r = subprocess.run([PY, 'scripts/instalar_cliente.py', '--config', str(CFG / f'cliente_{n}.json'), '--expected-db', db, '--expected-host', '127.0.0.1', '--expected-port', str(PUERTO[n]), '--expected-server', sysid, '--clave-archivo', str(z / 'admin_inicial.txt'), '--secretos-dir', str(z / 'secretos')], cwd=str(BACK),
                       env=dict(ENV0, KARDEX_INSTALL_DATABASE_URL=f'postgresql+psycopg://postgres:{su}@127.0.0.1:{PUERTO[n]}/{db}', JWT_SECRET_KEY=jwt, DATABASE_URL=f'postgresql+psycopg://postgres:{su}@127.0.0.1:{PUERTO[n]}/{db}'), capture_output=True, text=True, encoding='utf-8', errors='replace', stdin=subprocess.DEVNULL, timeout=600)
    (LOG / f'instalar_{n}.txt').write_text((r.stdout + r.stderr).replace(su, '***').replace(app, '***').replace(admin, '***')[-4000:], encoding='utf-8')
    return r.returncode == 0 and 'INSTALACION' in r.stdout and '"PASS"' in r.stdout


TEXTO = """SELECT string_agg(t,',') FROM (SELECT DISTINCT c.table_name t FROM information_schema.columns c JOIN pg_tables p ON p.tablename=c.table_name AND p.schemaname='public'
 WHERE c.table_schema='public' AND c.data_type IN ('character varying','text','jsonb')) x"""


def verificar_limpia(n):
    """Esquema, catálogos de sistema y ausencia total de datos de otra empresa, recién instalada."""
    cfg = json.loads((CFG / f'cliente_{n}.json').read_text(encoding='utf-8')); o = cfg['organizacion']; v = {}
    v['cabeza'] = q(n, 'SELECT version_num FROM alembic_version'); v['tablas'] = int(q(n, "SELECT count(*) FROM pg_tables WHERE schemaname='public'"))
    v['restricciones'] = int(q(n, "SELECT count(*) FROM pg_constraint WHERE connamespace='public'::regnamespace")); v['indices'] = int(q(n, "SELECT count(*) FROM pg_indexes WHERE schemaname='public'")); v['triggers'] = int(q(n, 'SELECT count(*) FROM pg_trigger WHERE NOT tgisinternal'))
    v['esquema_md5'] = q(n, """SELECT md5(string_agg(t,'|' ORDER BY t)) FROM (SELECT table_name||'.'||column_name||':'||data_type t FROM information_schema.columns WHERE table_schema='public'
      UNION ALL SELECT conrelid::regclass||':'||pg_get_constraintdef(oid) FROM pg_constraint WHERE connamespace='public'::regnamespace UNION ALL SELECT indexdef FROM pg_indexes WHERE schemaname='public') x""")
    v['permisos'] = int(q(n, 'SELECT count(*) FROM permisos')); v['modulos'] = q(n, "SELECT string_agg(codigo,',' ORDER BY codigo) FROM modulos"); v['roles'] = q(n, "SELECT string_agg(codigo,',' ORDER BY codigo) FROM roles")
    v['organizaciones'] = q(n, "SELECT string_agg(codigo,',') FROM tenants"); v['empresas'] = q(n, "SELECT string_agg(coalesce(ruc,'-'),',') FROM empresas_gestionadas")
    v['almacenes'] = q(n, "SELECT string_agg(codigo,',' ORDER BY codigo) FROM almacenes"); v['usuarios'] = q(n, "SELECT string_agg(username,',') FROM usuarios"); v['auditoria_inicial'] = int(q(n, 'SELECT count(*) FROM auditoria'))
    negocio = ('productos', 'proveedores', 'movimientos', 'movimiento_detalles', 'lotes', 'consumos_fifo', 'requerimientos', 'cotizaciones', 'ordenes_compra', 'documentos_compra', 'guias_remision', 'gre_externas', 'entrega_operaciones', 'trabajadores', 'adjuntos_operativos', 'gre_outbox_5e', 'inventarios_fisicos', 'movimientos_financieros')
    v['filas_de_negocio'] = {t: int(q(n, f'SELECT count(*) FROM {t}')) for t in negocio}; v['stock_positivo'] = int(q(n, 'SELECT count(*) FROM stock_almacen WHERE cantidad<>0'))
    # Rastros de otra organización en cualquier texto de cualquier tabla: RHIDROPERU, su RUC, la DEMO, el piloto y los códigos de almacén históricos.
    marcas = ['RHIDROPERU', '20609428407', 'admin.demo', 'almacen.demo', 'HIDRO_DEMO', 'ALM-001', 'HSE-EPP', 'RH_SINTETICA', 'ANDINA']
    hall = {}
    for t in q(n, TEXTO).split(','):
        cols = q(n, f"SELECT string_agg(quote_ident(column_name)||'::text',' || chr(1) || ' ORDER BY column_name) FROM information_schema.columns WHERE table_schema='public' AND table_name='{t}' AND data_type IN ('character varying','text','jsonb')")
        if not cols: continue
        for mk in marcas:
            c = int(q(n, f"SELECT count(*) FROM public.\"{t}\" WHERE coalesce({cols},'') ILIKE '%{mk}%'"))
            if c: hall.setdefault(mk, {})[t] = c
    v['rastros_ajenos'] = hall; return v


def suite(nombre, cmd, cwd, env_extra=None, tiempo=900):
    t0 = time.time(); r = subprocess.run(cmd, cwd=str(cwd), env=dict(ENV0, **(env_extra or {})), capture_output=True, text=True, encoding='utf-8', errors='replace', stdin=subprocess.DEVNULL, timeout=tiempo)
    s = r.stdout + r.stderr; (LOG / f'{nombre}.txt').write_text(s[-60000:], encoding='utf-8')
    pase = len(re.findall(r'^PASS ', s, re.M)); falla = len(re.findall(r'^FAIL ', s, re.M)); m = re.search(r'(\d+) passed', s); fp = re.search(r'(\d+) failed', s); er = re.search(r'(\d+) errors?\b', s); sk = re.search(r'(\d+) skipped', s)
    if m or fp or er:
        res = dict(PASS=int(m[1]) if m else 0, FAIL=int(fp[1]) if fp else 0, ERROR=int(er[1]) if er else 0, SKIP=int(sk[1]) if sk else 0)
    else:
        res = dict(PASS=pase, FAIL=falla, ERROR=int('Traceback' in s and falla == 0 and r.returncode != 0), SKIP=0)
    res.update(exit=r.returncode, segundos=round(time.time() - t0)); R[nombre] = res; print(nombre, res, flush=True)


def main():
    t0 = time.time()
    for n in ('a', 'b'): CHK[f'{n}_previo'] = detener_y_borrar(n)
    for n in ('a', 'b'):
        CHK[f'{n}_instalacion'] = instalar(n); CHK[f'{n}_verificacion'] = verificar_limpia(n); print('INSTALADO', n, CHK[f'{n}_instalacion'], flush=True)
        v = CHK[f'{n}_verificacion']; cfg = json.loads((CFG / f'cliente_{n}.json').read_text(encoding='utf-8'))
        assert CHK[f'{n}_base_vacia_antes'] and CHK[f'{n}_instalacion'], 'INSTALACION_INCOMPLETA'
        assert v['cabeza'] == ENV0['KARDEX_CABEZA'] and v['organizaciones'] == cfg['organizacion']['codigo'], 'IDENTIDAD_O_REVISION'
        assert not any(v['filas_de_negocio'].values()) and v['stock_positivo'] == 0 and not v['rastros_ajenos'], 'DATOS_RESIDUALES'
    assert CHK['a_verificacion']['esquema_md5'] == CHK['b_verificacion']['esquema_md5'], 'ESQUEMAS_DISTINTOS'
    sh = [PY, str(H / 'ab_v10.py')]
    for n in ('a', 'b'): suite(f'operar_{n}', sh + ['operar', n], M)
    for n in ('a', 'b'): suite(f'gre_{n}', sh + ['gre', n], M)
    for n in ('a', 'b'): suite(f'hse_{n}', sh + ['hse', n], M)
    for n in ('a', 'b'): suite(f'cola_{n}', [PY, '-I', str(K / 'verificar_cola.py'), n], M)
    rutas = [str(H), str(K), str(E / 'gre-delivery-successor-v7'), str(E / 'p0-tenant-isolation'), str(E / 'gre-multicliente-v1'), str(M), str(BACK), str(BACK / 'tests')]
    env_prueba = dict(KARDEX_ISOLATED_MT10='1', KARDEX_TEST_ALLOWED_TCP='[["127.0.0.1",55481],["127.0.0.1",55482]]', DATABASE_URL=f"postgresql+psycopg://kardex_app:{(raiz('a') / 'app.txt').read_text().strip()}@127.0.0.1:55481/kardex_cliente_a", JWT_SECRET_KEY=(raiz('a') / 'jwt.txt').read_text().strip(), PYTHONPATH=';'.join(rutas), KARDEX_STORAGE_ROOT=str(OUT / 'storage'))
    for nombre, archivo in (('worker_cdr_a', 'test_worker_v9.py'), ('zona_b', 'test_zona_v9.py')):
        cliente = 'b' if nombre == 'zona_b' else 'a'
        env_cliente = dict(env_prueba, DATABASE_URL=f"postgresql+psycopg://kardex_app:{(raiz(cliente) / 'app.txt').read_text().strip()}@127.0.0.1:{PUERTO[cliente]}/kardex_cliente_{cliente}", JWT_SECRET_KEY=(raiz(cliente) / 'jwt.txt').read_text().strip())
        suite(nombre, [PY, 'run_isolated_tests.py', '-p', 'v10_loopback_pytest', '-p', 'clean_config_pytest', '-q', '-p', 'no:cacheprovider', '--tb=short', '--basetemp=' + str(OUT / 'pytest-temp'), '--rootdir=' + str(BACK), str(M / archivo)], BACK, env_cliente)
    suite('cruce', sh + ['cruce'], M)
    for n in ('a', 'b'): suite(f'backup_{n}', sh + ['backup', n], M)
    for s in ('areas', 'externa', 'otros'): suite(s, sh + [s], M)
    suite('reposicion_hse_a', [PY, str(H / 'ab_v10.py'), 'reposicion'], M)
    # Independencia tras operar: ninguna fila de una empresa en la otra.
    for n, otro in (('a', 'b'), ('b', 'a')):
        oc = json.loads((CFG / f'cliente_{otro}.json').read_text(encoding='utf-8'))['organizacion']
        CHK[f'{n}_sin_datos_de_{otro}'] = verificar_limpia(n)['rastros_ajenos'] | {'empresa_ajena': int(q(n, f"SELECT count(*) FROM empresas_gestionadas WHERE ruc='{oc['ruc']}'"))}
    resumen = dict(etiqueta=ETQ, minutos=round((time.time() - t0) / 60, 1), verificaciones=CHK, suites=R, totales={k: sum(v.get(k, 0) for v in R.values()) for k in ('PASS', 'FAIL', 'ERROR', 'SKIP')})
    resumen['head'] = subprocess.check_output(['git', '-C', str(W), 'rev-parse', 'HEAD'], text=True).strip()
    (OUT / 'RESULTADOS.json').write_text(json.dumps(resumen, ensure_ascii=False, indent=1, default=str), encoding='utf-8'); print('TOTALES', resumen['totales'], flush=True)
    assert all(R[n]['exit'] == 0 and R[n]['PASS'] > 0 for n in R) and resumen['totales']['FAIL'] == resumen['totales']['ERROR'] == resumen['totales']['SKIP'] == 0, 'SUITES_NO_APROBADAS'


if __name__ == '__main__':
    try:
        main()
    finally:
        if '--conservar' not in sys.argv:
            for n in ('a', 'b'):
                try: CHK[f'{n}_limpieza'] = detener_y_borrar(n)
                except Exception as ex: CHK[f'{n}_limpieza'] = 'FALLO ' + str(ex)[:120]
            # Los directorios compartidos anteriores pertenecen a otros ejecutores; se conservan.
        (OUT / 'LIMPIEZA.json').write_text(json.dumps({k: v for k, v in CHK.items() if 'limpieza' in k or 'previo' in k}, ensure_ascii=False), encoding='utf-8'); print('LIMPIEZA', {k: v for k, v in CHK.items() if 'limpieza' in k})
