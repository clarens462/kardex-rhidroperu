"""Ensayo LOCAL de organizaciones clientes autónomas sobre la DEMO sin Docker (Windows). Mismo montaje que ensayo_windows.py
(init, siembra, material GRE, web DEMO, E2E multiempresa de la organización A) y además: alta de la organización B por el operador
(init_demo.py organizacion), material y worker de B, e2e_organizaciones.cjs fase 1, GRE del operador de B con su cuenta y fase 2
(ataques de A sobre B), reinicio con persistencia y restauración real. Credenciales sintéticas; se borran al final.
Release Cloud DEMO: la restauración comprueba los permisos de conexión de cada worker GRE por empresa (control: sin `init permisos`
no entran) y termina con una recuperación completa en una MÁQUINA NUEVA (otro clúster, solo respaldo + secretos, como
scripts/restaurar.sh --reemplazar) seguida de GRE DEMO de A y de B sobre la instalación recuperada.

  python ensayo_organizaciones.py --trabajo DIR --bundle D --pwc <playwright-core> --chromium <chrome.exe>
"""
from pathlib import Path
import argparse, base64, json, os, secrets, shutil, socket, subprocess, sys, time, urllib.error, urllib.request

AQUI = Path(__file__).resolve().parent; DEMO = AQUI.parent; REPO = DEMO.parents[1]; BACKEND = REPO / 'backend'; FRONT = REPO / 'frontend'
PG = Path('C:/Program Files/PostgreSQL/18/bin'); PY = sys.executable
TABLAS = ('tenants', 'usuarios', 'empresas_gestionadas', 'productos', 'almacenes', 'proyectos', 'stock_almacen', 'lotes', 'consumos_fifo', 'movimientos',
          'movimiento_detalles', 'requerimientos', 'ordenes_compra', 'guias_remision', 'gre_outbox_5e', 'gre_externas', 'auditoria')
R = {}


def puerto():
    with socket.socket() as s: s.bind(('127.0.0.1', 0)); return s.getsockname()[1]


def main():
    a = argparse.ArgumentParser(); a.add_argument('--trabajo', required=True); a.add_argument('--bundle', required=True)
    a.add_argument('--pwc', required=True); a.add_argument('--chromium', required=True); args = a.parse_args()
    W = Path(args.trabajo).resolve(); assert not W.exists(), 'TRABAJO_YA_EXISTE'
    for d in ('logs', 'e2e'): (W / d).mkdir(parents=True)
    SEC, DAT, PGD = W / 'secrets', W / 'datos', W / 'pgdata'
    PPG, PAPI, PWEB = puerto(), puerto(), puerto()
    recibo = dict(proposito='Ensayo local de deploy/cloud-demo (datos sintéticos)', pgdata=str(PGD), puerto_pg=PPG, puerto_api=PAPI, puerto_web=PWEB, borrado=False)
    def guardar(): (W / 'RECIBO.json').write_text(json.dumps(dict(recibo, resultados=R), indent=1, ensure_ascii=False), encoding='utf-8')
    def paso(n, ok, info=''): R[n] = dict(ok=bool(ok), info=str(info)[:500]); print('PASS' if ok else 'FAIL', n, str(info)[:200], flush=True); guardar()
    guardar()
    # Secretos sintéticos, con el mismo formato que instalar.sh.
    SEC.mkdir(); (SEC / 'generados').mkdir()
    for n in ('postgres_superuser', 'kardex_app_db', 'gre_worker_db', 'jwt_secret'): (SEC / n).write_text(secrets.token_hex(32))
    (SEC / 'gre_envoltura').write_text(base64.b64encode(os.urandom(32)).decode()); (SEC / 'admin_demo').write_text(secrets.token_hex(12))
    leer = lambda n: (SEC / n).read_text().strip()
    def ocultar(t):
        for n in ('postgres_superuser', 'kardex_app_db', 'gre_worker_db', 'jwt_secret', 'gre_envoltura', 'admin_demo'): t = t.replace(leer(n), '[secreto]')
        return t
    base_env = {k: v for k, v in os.environ.items() if not k.startswith('KARDEX_') and k not in ('DATABASE_URL', 'JWT_SECRET_KEY')}
    comun = dict(base_env, PYTHONDONTWRITEBYTECODE='1', PYTHONIOENCODING='utf-8', TZ='America/Lima', KARDEX_DEMO_SECRETS=str(SEC), KARDEX_DEMO_DATA=str(DAT),
                 KARDEX_DEMO_PG_HOST='127.0.0.1', KARDEX_DEMO_PG_PORT=str(PPG), KARDEX_DEMO_BACKEND=str(BACKEND), KARDEX_DEMO_DEPLOY=str(REPO / 'deploy'),
                 # = x-entorno-api de compose.yaml, con las rutas del volumen kardex-data en DAT
                 KARDEX_STORAGE_ROOT=str(DAT / 'storage'), KARDEX_SECRETOS_DIR=str(DAT / 'secretos'), KARDEX_ENTREGA_LEGADO='0', KARDEX_GRE_ENSAYO_SALIDA='1',
                 KARDEX_GRE_EXTERNA_ENSAYO='1', KARDEX_ENSAYO_RECIBO=str(DAT / 'recibo_ensayo.json'), KARDEX_GRE_MODO='DEMO', KARDEX_GRE_DEMO_DIR=str(DAT / 'gre-demo'),
                 KARDEX_GRE_PREPARACION_DIR=str(DAT / 'gre-material'), KARDEX_GRE_ENTORNO='ENSAYO', KARDEX_GRE_SECRETOS_DIR=str(DAT / 'gre-custodia' / 'registros'),
                 KARDEX_GRE_CLAVES_DIR=str(DAT / 'gre-custodia' / 'claves'), KARDEX_GRE_DEMO_CLAVE_ENVOLTURA=str(SEC / 'gre_envoltura'),
                 KARDEX_GRE_DEMO_WORKERS=str(DAT / 'gre-workers' / 'workers.json'), KARDEX_DEMO_API_PUERTO=str(PAPI),
                 # release Cloud DEMO (compose.yaml): límite por IP (aquí todo llega desde 127.0.0.1), clave temporal de 24 h, sin CORS ni /docs
                 KARDEX_LOGIN_LIMITE_IP='1', KARDEX_CLAVE_TEMPORAL_HORAS='24', KARDEX_CORS_ORIGENES='', KARDEX_OCULTAR_DOCS='1')
    # Lo mismo que docker/api-entrypoint.sh
    api_env = dict(comun, DATABASE_URL=f"postgresql+psycopg://kardex_app:{leer('kardex_app_db')}@127.0.0.1:{PPG}/kardex_demo",
                   KARDEX_GRE_WORKER_URL=f"postgresql+psycopg://gre_official_worker:{leer('gre_worker_db')}@127.0.0.1:{PPG}/kardex_demo", JWT_SECRET_KEY=leer('jwt_secret'))
    def correr(nombre, cmd, env, cwd=BACKEND, timeout=900):
        r = subprocess.run(cmd, cwd=str(cwd), env=env, capture_output=True, text=True, encoding='utf-8', errors='replace', stdin=subprocess.DEVNULL, timeout=timeout)
        (W / 'logs' / f'{nombre}.log').write_text(ocultar(r.stdout + r.stderr), encoding='utf-8'); return r
    def pgtool(*a, timeout=300):
        with (W / 'logs' / 'pg_tools.log').open('ab') as f:
            return subprocess.run([str(PG / a[0]), *a[1:]], stdout=f, stderr=subprocess.STDOUT, timeout=timeout, check=True, creationflags=subprocess.CREATE_NO_WINDOW)
    def psql(sql, db='kardex_demo'):
        import psycopg
        with psycopg.connect(host='127.0.0.1', port=PPG, user='postgres', password=leer('postgres_superuser'), dbname=db, autocommit=True) as c:
            cur = c.execute(sql); return cur.fetchall() if cur.description else []
    def conteos(db): return {t: psql(f'SELECT count(*) FROM {t}', db)[0][0] for t in TABLAS}
    procesos = {}
    def lanzar(nombre, cmd, env, cwd):
        f = (W / 'logs' / f'{nombre}.proceso.log').open('ab')
        procesos[nombre] = subprocess.Popen(cmd, cwd=str(cwd), env=env, stdout=f, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, creationflags=subprocess.CREATE_NO_WINDOW)
    def esperar(p, t=120):
        fin = time.monotonic() + t
        while time.monotonic() < fin:
            with socket.socket() as s:
                if s.connect_ex(('127.0.0.1', p)) == 0: return True
            time.sleep(.5)
        return False
    def parar(nombre):
        pr = procesos.pop(nombre, None)
        if pr and pr.poll() is None:
            subprocess.run(['taskkill', '/PID', str(pr.pid), '/T', '/F'], capture_output=True); pr.wait(30)
    def iniciar_api():
        lanzar('api', [PY, '-m', 'uvicorn', 'app.main:app', '--host', '127.0.0.1', '--port', str(PAPI), '--workers', '1', '--no-server-header'], api_env, BACKEND)
        return esperar(PAPI, 180)
    def salud():
        r = correr('salud', [PY, '-B', str(DEMO / 'init' / 'salud.py')], dict(comun, KARDEX_DEMO_PG_HOST='127.0.0.1'))
        return r.returncode == 0, (r.stdout + r.stderr).strip()[-200:]
    def workers(base, puerto_pg, datos):
        """Ingreso real de cada login de worker GRE por empresa (contraseñas del volumen de datos), como hace la API."""
        import psycopg
        res = {}
        for w in json.loads((datos / 'gre-workers' / 'workers.json').read_text(encoding='utf-8')).values():
            try:
                with psycopg.connect(host='127.0.0.1', port=puerto_pg, user=w['rol'], dbname=base, connect_timeout=10,
                                     password=(datos / 'gre-workers' / w['clave']).read_text(encoding='utf-8').strip()): res[w['rol']] = 'ENTRA'
            except psycopg.OperationalError as e:
                res[w['rol']] = 'SIN_CONNECT' if 'permission denied' in str(e) else 'NO_INGRESA'
        return res
    def api(m, ruta, cuerpo=None, token=None):
        q = urllib.request.Request(f'http://127.0.0.1:{PAPI}{ruta}', method=m, data=json.dumps(cuerpo).encode() if cuerpo is not None else None,
                                   headers={'Content-Type': 'application/json', **({'Authorization': 'Bearer ' + token} if token else {})})
        try:
            with urllib.request.urlopen(q, timeout=60) as x: return x.status, x.read()
        except urllib.error.HTTPError as e: return e.code, e.read()
    try:
        # 1. PostgreSQL 18 desechable, autenticación scram (como POSTGRES_INITDB_ARGS de compose.yaml)
        pw = W / 'pw.tmp'; pw.write_text(leer('postgres_superuser'))
        try: pgtool('initdb.exe', '-D', str(PGD), '-U', 'postgres', '--auth-local=scram-sha-256', '--auth-host=scram-sha-256', '--pwfile', str(pw), '-E', 'UTF8', '--locale=C', '--no-instructions')
        finally: pw.unlink()
        pgtool('pg_ctl.exe', '-D', str(PGD), '-l', str(W / 'logs' / 'postgres.log'), '-o', f'-h 127.0.0.1 -p {PPG} -c shared_buffers=256MB -c max_connections=60', '-w', 'start')
        recibo['system_identifier'] = psql('SELECT system_identifier::text FROM pg_control_system()', 'postgres')[0][0]; paso('postgresql_18_desechable', True, recibo['system_identifier'])
        # 2. init base (job init de compose: sin recibo de ensayo todavía)
        r = correr('init_base', [PY, '-B', str(DEMO / 'init' / 'init_demo.py'), 'base'], dict(comun, KARDEX_ENSAYO_RECIBO=''))
        paso('init_base', r.returncode == 0 and 'BASE_INSTALADA' in r.stdout, ocultar(r.stdout.strip()[-300:] + r.stderr[-300:]))
        r = correr('init_base_repetido', [PY, '-B', str(DEMO / 'init' / 'init_demo.py'), 'base'], dict(comun, KARDEX_ENSAYO_RECIBO=''))
        paso('init_base_idempotente', r.returncode == 0 and 'BASE_YA_INSTALADA' in r.stdout, r.stdout.strip()[-120:])
        # 3. API con el entorno de compose
        paso('api_inicia', iniciar_api()); paso('salud_api_y_base', *salud())
        # 4. Siembra por la API
        r = correr('siembra', [PY, '-B', str(DEMO / 'init' / 'sembrar_demo.py')], dict(comun, KARDEX_DEMO_API=f'http://127.0.0.1:{PAPI}', KARDEX_DEMO_SALIDA=str(SEC / 'generados')), timeout=1800)
        paso('siembra', r.returncode == 0, r.stdout.strip().splitlines()[-1] if r.stdout.strip() else r.stderr[-300:])
        # 5. Material GRE DEMO
        r = correr('init_gre', [PY, '-B', str(DEMO / 'init' / 'init_demo.py'), 'gre', '--bundle', args.bundle], dict(comun, KARDEX_ENSAYO_RECIBO=''))
        paso('init_gre', r.returncode == 0 and 'MATERIAL_GRE_DEMO' in r.stdout, r.stdout.strip()[-300:] + r.stderr[-300:])
        # 6. Web DEMO (build con VITE_KARDEX_DEMO=1) y proxy /api, como Caddy
        cfg = W / 'vite.ensayo.mjs'
        cfg.write_text("export default { root: %s, build: { outDir: 'dist' }, preview: { host: '127.0.0.1', port: %d, strictPort: true, proxy: { '/api': { target: 'http://127.0.0.1:%d', changeOrigin: true } } } };\n"
                       % (json.dumps(FRONT.as_posix()), PWEB, PAPI), encoding='utf-8')
        lanzar('web', ['node', 'node_modules/vite/bin/vite.js', 'preview', '--config', str(cfg), '--configLoader', 'native'], base_env, FRONT); paso('web_inicia', esperar(PWEB, 60))
        # 7. E2E desde el navegador
        usuarios = json.loads((SEC / 'generados' / 'usuarios_demo.json').read_text(encoding='utf-8'))
        empresas = psql('SELECT id, ruc, razon_social, tenant_id FROM empresas_gestionadas WHERE activo ORDER BY id')
        (ea, ruc_a, razon_a, tenant), (eb, ruc_b, razon_b, _) = empresas[0], empresas[1]
        certs = W / 'certs'; certs.mkdir()
        sys.path.insert(0, str(DEMO / 'init')); os.environ.update(KARDEX_DEMO_SECRETS=str(SEC))
        from init_demo import certificado_sintetico
        claves_cert = {}
        for i, ruc in ((1, ruc_a), (2, ruc_b)):
            p12, clave = certificado_sintetico(ruc); (certs / f'cert{i}.p12').write_bytes(p12); claves_cert[i] = clave.decode()
        e2e = dict(base_env, PWC=args.pwc, CHROMIUM_EXE=args.chromium, BASE=f'http://127.0.0.1:{PWEB}', U_ADMIN='admin.demo', PW_ADMIN=leer('admin_demo'))
        def nodo(nombre, script, **extra):
            r = correr(f'e2e_{nombre}', ['node', str(DEMO / 'e2e' / script)], dict(e2e, OUT=str(W / 'e2e' / nombre), **extra), cwd=W, timeout=1200)
            lineas = [l for l in r.stdout.splitlines() if l.startswith(('PASS', 'FAIL'))]
            paso(f'navegador_{nombre}', r.returncode == 0, f"{sum(l.startswith('PASS') for l in lineas)}/{len(lineas)} PASS; " + '; '.join(l for l in lineas if l.startswith('FAIL'))[:300] + r.stderr[-200:])
        nodo('recorrido', 'e2e_navegacion.cjs')
        nodo('sunat_dos_empresas', 'e2e_sunat_empresas.cjs', TENANT=str(tenant), EMP_A=str(ea), EMP_B=str(eb), RUC_A=ruc_a, RUC_B=ruc_b, RAZON_A=razon_a,
             CERT_1=str(certs / 'cert1.p12'), CERT_2=str(certs / 'cert2.p12'), PW_CERT_1=claves_cert[1], PW_CERT_2=claves_cert[2],
             U_ALMACEN='almacen.demo', PW_ALMACEN=usuarios['almacen.demo']['clave'], U_PROVEEDOR='proveedor.demo', PW_PROVEEDOR=usuarios['proveedor.demo']['clave'])
        series = json.loads((W / 'e2e' / 'sunat_dos_empresas' / 'series.json').read_text())
        nodo('gre_empresa_a', 'e2e_gre_demo.cjs', OBRA='Río Claro', LLEGADA='Ficticio 200', SERIE=series['A'], RAZON=razon_a, ESCENARIO='ACEPTADA')
        nodo('gre_empresa_b', 'e2e_gre_demo.cjs', OBRA='Puerto Sur', LLEGADA='Ficticio 400', SERIE=series['B'], RAZON=razon_b, ESCENARIO='OBSERVADA')
        guias = psql("SELECT g.empresa_id, e.ruc, s.serie, g.correlativo FROM guias_remision g JOIN empresas_gestionadas e ON e.id=g.empresa_id JOIN series_gre s ON s.id=g.serie_id ORDER BY g.id")
        paso('dos_empresas_separadas', {(g[0], g[1]) for g in guias} == {(ea, ruc_a), (eb, ruc_b)} and all(g[2] == (series['A'] if g[0] == ea else series['B']) for g in guias), guias)
        total, oficiales = psql("SELECT count(*), count(*) FILTER (WHERE NOT simulado OR aceptacion_sunat OR cdr_confiable) FROM gre_outbox_5e")[0]
        paso('sin_envios_oficiales', total == 2 and oficiales == 0, f'cola GRE: {total} filas, {oficiales} oficiales/aceptadas por SUNAT')
        # 7b. Organización cliente B por el operador de la plataforma (como scripts/alta_organizacion.sh) y su material GRE DEMO
        cfg_b = W / 'cliente_b.json'; clave_b = W / 'alta' / 'clave'; (W / 'alta').mkdir()
        cfg_b.write_text(json.dumps(dict(operador='ensayo', organizacion=dict(codigo='CLIENTE_B', nombre='Cliente B (ficticio)', razon_social='CLIENTE B DEMO S.A.C. (FICTICIA)',
            ruc='20999990062', domicilio_fiscal='Av. Cliente B 1, Lima (inexistente)', direccion_documentos='Av. Cliente B 2, Lima (inexistente)'),
            administrador=dict(usuario='admin.b', nombre='Administrador Cliente B (ficticio)'),
            almacenes=[dict(codigo='ALM-GEN', nombre='Almacén General B', direccion='Av. Cliente B 10', ubigeo='150101', rol_operativo='PRINCIPAL')],
            proyectos=[dict(nombre='Obra Cliente B Norte', direccion='Jr. Cliente B 500', ubigeo='150101')],
            areas_requerimiento=[dict(codigo='ALMACEN', nombre='Almacén', almacenes=['ALM-GEN'], catalogo='TODOS_ACTIVOS')],
            modulos=['gre', 'portal_proveedores', 'inventario_fisico', 'adjuntos'])), encoding='utf-8')
        temporal_b = 'Tmp-' + secrets.token_urlsafe(12); clave_b.write_text(temporal_b, encoding='utf-8')
        r = correr('alta_organizacion_b', [PY, '-B', str(DEMO / 'init' / 'init_demo.py'), 'organizacion', '--config', str(cfg_b), '--clave-archivo', str(clave_b)], dict(comun, KARDEX_ENSAYO_RECIBO=''))
        paso('alta_organizacion_b_por_operador', r.returncode == 0 and "'CLIENTE_B'" in r.stdout and not clave_b.exists(), ocultar(r.stdout.strip()[-200:] + r.stderr[-300:]))
        r = correr('init_gre_b', [PY, '-B', str(DEMO / 'init' / 'init_demo.py'), 'gre'], dict(comun, KARDEX_ENSAYO_RECIBO=''))
        paso('material_y_worker_de_b', r.returncode == 0 and '20999990062' in r.stdout, r.stdout.strip()[-200:])
        cred = W / 'cred.json'
        org = dict(e2e, U_ADMIN_A='admin.demo', PW_ADMIN_A=leer('admin_demo'), U_ADMIN_B='admin.b', PW_TMP_B=temporal_b, CRED_OUT=str(cred))
        def nodo_org(nombre, script, **extra):
            r = correr(f'e2e_{nombre}', ['node', str(DEMO / 'e2e' / script)], dict(org, OUT=str(W / 'e2e' / nombre), **extra), cwd=W, timeout=1200)
            lineas = [l for l in r.stdout.splitlines() if l.startswith(('PASS', 'FAIL'))]
            paso(f'navegador_{nombre}', r.returncode == 0, f"{sum(l.startswith('PASS') for l in lineas)}/{len(lineas)} PASS; " + '; '.join(l for l in lineas if l.startswith('FAIL'))[:400] + r.stderr[-200:])
        nodo_org('organizaciones_fase1', 'e2e_organizaciones.cjs', FASE='1')
        paso('diag_admin_b_tras_fase1', True, psql("SELECT debe_cambiar_clave, sesion_version, intentos_fallidos FROM usuarios WHERE username='admin.b'"))
        datos = json.loads(cred.read_text(encoding='utf-8')) if cred.exists() else None
        if datos:
            nodo_org('gre_operador_b', 'e2e_gre_demo.cjs', U_ADMIN='operador.gre.b', PW_ADMIN=datos['operador_b'], OBRA=datos['b']['obra'],
                     LLEGADA=datos['b']['llegada'], SERIE=datos['b']['serie'], RAZON=datos['b']['razon'], ESCENARIO='ACEPTADA')
            nodo_org('organizaciones_fase2', 'e2e_organizaciones.cjs', FASE='2')
        filas = psql("SELECT t.codigo, count(g.id) FROM tenants t LEFT JOIN guias_remision g ON g.tenant_id=t.id GROUP BY t.codigo ORDER BY t.codigo")
        paso('gre_por_organizacion', [tuple(f) for f in filas] == [('CLIENTE_B', 1), ('GANVEXA_DEMO', 2)], filas)
        oficiales = psql("SELECT count(*) FILTER (WHERE NOT simulado OR aceptacion_sunat OR cdr_confiable) FROM gre_outbox_5e")[0][0]
        paso('sin_envios_oficiales_tras_b', oficiales == 0, oficiales)
        # 8. Reinicio de servicios y persistencia
        antes = conteos('kardex_demo'); parar('api'); pgtool('pg_ctl.exe', '-D', str(PGD), '-m', 'fast', '-w', 'stop')
        pgtool('pg_ctl.exe', '-D', str(PGD), '-l', str(W / 'logs' / 'postgres.log'), '-o', f'-h 127.0.0.1 -p {PPG} -c shared_buffers=256MB -c max_connections=60', '-w', 'start')
        paso('reinicio_api', iniciar_api()); paso('salud_tras_reinicio', *salud())
        s, b = api('POST', '/api/auth/login', dict(username='admin.demo', password=leer('admin_demo'))); token = json.loads(b)['access_token'] if s == 200 else None
        s1, b1 = api('GET', f'/api/gre/configuracion/empresas/{ea}', token=token); s2, b2 = api('GET', '/api/gre/guias', token=token)
        g = json.loads(b2)['items'] if s2 == 200 else []
        cdr = [api('GET', f"/api/gre/guias/{x['id']}/envio/cdr", token=token)[0] for x in g]
        paso('persistencia_tras_reinicio', conteos('kardex_demo') == {**antes, 'auditoria': conteos('kardex_demo')['auditoria']} and s1 == 200 and len(g) == 2 and cdr == [200, 200],
             f'config_empresa={s1} guias={len(g)} cdr={cdr}')
        # 9. Respaldo y restauración real en una base nueva
        dump = W / 'db.dump'
        env_pg = dict(base_env, PGPASSWORD=leer('postgres_superuser'))
        subprocess.run([str(PG / 'pg_dump.exe'), '-h', '127.0.0.1', '-p', str(PPG), '-U', 'postgres', '-d', 'kardex_demo', '-Fc', '-f', str(dump)], env=env_pg, check=True, capture_output=True)
        origen = conteos('kardex_demo')
        psql('CREATE DATABASE kardex_demo_prueba OWNER kardex_app', 'postgres')
        r = subprocess.run([str(PG / 'pg_restore.exe'), '-h', '127.0.0.1', '-p', str(PPG), '-U', 'postgres', '-d', 'kardex_demo_prueba', '--exit-on-error', str(dump)], env=env_pg, capture_output=True, text=True)
        restaurada = conteos('kardex_demo_prueba') if r.returncode == 0 else {}
        version = psql('SELECT version_num FROM alembic_version')[0][0] == psql('SELECT version_num FROM alembic_version', 'kardex_demo_prueba')[0][0]
        paso('restauracion_real', r.returncode == 0 and restaurada == origen and version, f'{len(TABLAS)} tablas; pg_restore={r.returncode} {r.stderr[-200:]}')
        # 9b. Permisos de los workers GRE en la base restaurada (= restaurar.sh --prueba): pg_restore no trae CONNECT de la base.
        psql('REVOKE ALL ON DATABASE kardex_demo_prueba FROM PUBLIC', 'postgres')
        control = workers('kardex_demo_prueba', PPG, DAT)
        paso('control_restauracion_sin_permisos_workers_no_entran', len(control) == 3 and set(control.values()) == {'SIN_CONNECT'}, control)
        r = correr('permisos_prueba', [PY, '-B', str(DEMO / 'init' / 'init_demo.py'), 'permisos', '--base', 'kardex_demo_prueba'], dict(comun, KARDEX_ENSAYO_RECIBO=''))
        paso('restauracion_permisos_workers', r.returncode == 0 and 'PERMISOS_DE_WORKERS_OK' in r.stdout and set(workers('kardex_demo_prueba', PPG, DAT).values()) == {'ENTRA'},
             ocultar(r.stdout.strip()[-300:] + r.stderr[-300:]))
        psql('DROP DATABASE kardex_demo_prueba', 'postgres')
        recibo['conteos'] = origen
        # 10. Recuperación completa en una MÁQUINA NUEVA: otro clúster vacío; solo el respaldo (volcado + volumen de datos) y ./secrets.
        #     Mismo orden que restaurar.sh --reemplazar: datos -> init permisos --solo-roles -> base -> conteos -> init permisos.
        parar('api')
        DAT2, PGD2, PPG2 = W / 'maquina2_datos', W / 'maquina2_pgdata', puerto(); recibo.update(pgdata2=str(PGD2), puerto_pg2=PPG2); guardar()
        shutil.copytree(DAT, DAT2)                                    # = datos.tar.gz extraído en el volumen nuevo
        pw = W / 'pw.tmp'; pw.write_text(leer('postgres_superuser'))
        try: pgtool('initdb.exe', '-D', str(PGD2), '-U', 'postgres', '--auth-local=scram-sha-256', '--auth-host=scram-sha-256', '--pwfile', str(pw), '-E', 'UTF8', '--locale=C', '--no-instructions')
        finally: pw.unlink()
        pgtool('pg_ctl.exe', '-D', str(PGD2), '-l', str(W / 'logs' / 'postgres2.log'), '-o', f'-h 127.0.0.1 -p {PPG2} -c shared_buffers=256MB -c max_connections=60', '-w', 'start')
        comun2 = {k: (v.replace(str(DAT), str(DAT2)) if isinstance(v, str) and str(DAT) in v else v) for k, v in comun.items()}
        comun2.update(KARDEX_DEMO_PG_PORT=str(PPG2), KARDEX_DEMO_DATA=str(DAT2))
        import psycopg
        def psql2(sql, db='kardex_demo'):
            with psycopg.connect(host='127.0.0.1', port=PPG2, user='postgres', password=leer('postgres_superuser'), dbname=db, autocommit=True) as c:
                cur = c.execute(sql); return cur.fetchall() if cur.description else []
        paso('m2_cluster_nuevo', psql2('SELECT system_identifier::text FROM pg_control_system()', 'postgres')[0][0] != recibo['system_identifier'])
        r = correr('m2_roles', [PY, '-B', str(DEMO / 'init' / 'init_demo.py'), 'permisos', '--solo-roles'], dict(comun2, KARDEX_ENSAYO_RECIBO=''))
        paso('m2_roles_recuperados', r.returncode == 0 and 'ROLES_RECUPERADOS' in r.stdout, ocultar(r.stdout.strip()[-300:] + r.stderr[-300:]))
        psql2('CREATE DATABASE kardex_demo OWNER kardex_app', 'postgres'); psql2('REVOKE ALL ON DATABASE kardex_demo FROM PUBLIC', 'postgres')
        r = subprocess.run([str(PG / 'pg_restore.exe'), '-h', '127.0.0.1', '-p', str(PPG2), '-U', 'postgres', '-d', 'kardex_demo', '--exit-on-error', str(dump)], env=env_pg, capture_output=True, text=True)
        conteos2 = {t: psql2(f'SELECT count(*) FROM {t}')[0][0] for t in TABLAS} if r.returncode == 0 else {}
        paso('m2_base_restaurada', r.returncode == 0 and conteos2 == origen, f'pg_restore={r.returncode} {r.stderr[-200:]}')
        control = workers('kardex_demo', PPG2, DAT2)
        paso('m2_control_sin_permisos_workers_no_entran', set(control.values()) == {'SIN_CONNECT'}, control)
        r = correr('m2_permisos', [PY, '-B', str(DEMO / 'init' / 'init_demo.py'), 'permisos'], dict(comun2, KARDEX_ENSAYO_RECIBO=''))
        paso('m2_permisos_workers', r.returncode == 0 and 'PERMISOS_DE_WORKERS_OK' in r.stdout and set(workers('kardex_demo', PPG2, DAT2).values()) == {'ENTRA'},
             ocultar(r.stdout.strip()[-300:] + r.stderr[-300:]))
        api_env2 = {k: (v.replace(str(DAT), str(DAT2)) if isinstance(v, str) and str(DAT) in v else v) for k, v in api_env.items()}
        api_env2.update(KARDEX_DEMO_PG_PORT=str(PPG2), KARDEX_DEMO_DATA=str(DAT2), DATABASE_URL=api_env['DATABASE_URL'].replace(f':{PPG}/', f':{PPG2}/'),
                        KARDEX_GRE_WORKER_URL=api_env['KARDEX_GRE_WORKER_URL'].replace(f':{PPG}/', f':{PPG2}/'))
        lanzar('api', [PY, '-m', 'uvicorn', 'app.main:app', '--host', '127.0.0.1', '--port', str(PAPI), '--workers', '1', '--no-server-header'], api_env2, BACKEND)
        paso('m2_api_inicia', esperar(PAPI, 180))
        r = correr('m2_salud', [PY, '-B', str(DEMO / 'init' / 'salud.py')], comun2); paso('m2_salud', r.returncode == 0, (r.stdout + r.stderr).strip()[-200:])
        s, b = api('POST', '/api/auth/login', dict(username='admin.demo', password=leer('admin_demo'))); token = json.loads(b)['access_token'] if s == 200 else None
        s1, _ = api('GET', f'/api/gre/configuracion/empresas/{ea}', token=token); s2, b2 = api('GET', '/api/gre/guias', token=token)
        g = json.loads(b2)['items'] if s2 == 200 else []
        cdr = [api('GET', f"/api/gre/guias/{x['id']}/envio/cdr", token=token)[0] for x in g]
        paso('m2_login_custodia_y_cdr', s == 200 and s1 == 200 and len(g) == 2 and cdr == [200, 200], f'login={s} config={s1} guias={len(g)} cdr={cdr}')
        nodo('m2_gre_empresa_a', 'e2e_gre_demo.cjs', OBRA='Río Claro', LLEGADA='Ficticio 200', SERIE=series['A'], RAZON=razon_a, ESCENARIO='ACEPTADA')
        if datos:
            nodo_org('m2_gre_operador_b', 'e2e_gre_demo.cjs', U_ADMIN='operador.gre.b', PW_ADMIN=datos['operador_b'], OBRA=datos['b']['obra'],
                     LLEGADA=datos['b']['llegada'], SERIE=datos['b']['serie'], RAZON=datos['b']['razon'], ESCENARIO='OBSERVADA')
        filas = psql2("SELECT t.codigo, count(g.id) FROM tenants t LEFT JOIN guias_remision g ON g.tenant_id=t.id GROUP BY t.codigo ORDER BY t.codigo")
        oficiales = psql2("SELECT count(*), count(*) FILTER (WHERE NOT simulado OR aceptacion_sunat OR cdr_confiable) FROM gre_outbox_5e")[0]
        paso('m2_gre_a_y_b_tras_recuperar', [tuple(x) for x in filas] == [('CLIENTE_B', 2), ('GANVEXA_DEMO', 3)] and oficiales == (5, 0), f'{filas} cola={oficiales}')
    finally:
        for n in list(procesos): parar(n)
        (W / 'cred.json').unlink(missing_ok=True); shutil.rmtree(W / 'alta', ignore_errors=True)
        (W / 'db.dump').unlink(missing_ok=True)
        PGD2, DAT2 = W / 'maquina2_pgdata', W / 'maquina2_datos'
        if PGD2.exists():
            if subprocess.run([str(PG / 'pg_ctl.exe'), '-D', str(PGD2), 'status'], capture_output=True).returncode == 0:
                pgtool('pg_ctl.exe', '-D', str(PGD2), '-m', 'fast', '-w', 'stop')
            recibo['detenido_verificado_m2'] = subprocess.run([str(PG / 'pg_ctl.exe'), '-D', str(PGD2), 'status'], capture_output=True).returncode == 3
            if recibo['detenido_verificado_m2']:
                for d in (PGD2, DAT2): shutil.rmtree(d, ignore_errors=True)
        if PGD.exists():
            if subprocess.run([str(PG / 'pg_ctl.exe'), '-D', str(PGD), 'status'], capture_output=True).returncode == 0:
                pgtool('pg_ctl.exe', '-D', str(PGD), '-m', 'fast', '-w', 'stop')
            recibo['detenido_verificado'] = subprocess.run([str(PG / 'pg_ctl.exe'), '-D', str(PGD), 'status'], capture_output=True).returncode == 3
            if recibo['detenido_verificado']:
                for d in (PGD, DAT, SEC, W / 'certs'): shutil.rmtree(d, ignore_errors=True)
                recibo['borrado'] = not PGD.exists() and not SEC.exists() and not DAT.exists()
        guardar()
    fallos = [k for k, v in R.items() if not v['ok']]
    print('RESULTADO', 'PASS' if not fallos else 'FAIL', fallos); return 1 if fallos else 0


if __name__ == '__main__':
    raise SystemExit(main())
