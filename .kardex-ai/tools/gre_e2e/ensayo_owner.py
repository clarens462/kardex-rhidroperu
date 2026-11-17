"""Ensayo de traslado a OWNER 5230 SIN tocar OWNER ni sus respaldos: copia desechable de la copia en frío de su pgdata.

Origen (solo lectura): D:/KardexRespaldos/owner-uat-5230-preflight-20261113/origen/{pgdata,storage}. Todo lo demás vive en --trabajo.
Pasos: copiar (sin postmaster.pid) → arrancar en un puerto propio con autenticación local 'trust' SOLO en la copia → contar filas →
pg_dump de reversión → alembic upgrade head con el código de esta rama (una transacción, como actualizar_a_uat010.py) → contar →
API real sobre los datos migrados (contraseña temporal SOLO en la copia; módulo GRE por la función de operador) → alembic downgrade
al punto de partida → contar → parar, verificar parada y borrar. Uso: ensayo_owner.py --trabajo DIR
"""
from pathlib import Path
import argparse, json, os, secrets, shutil, socket, subprocess, sys, time, urllib.error, urllib.request

ROOT = Path(__file__).resolve().parents[3]; BACK = ROOT / 'backend'; PG = Path('C:/Program Files/PostgreSQL/18/bin')
ORIGEN = Path('D:/KardexRespaldos/owner-uat-5230-preflight-20261113/origen'); IDENTIDAD_OWNER = '7706184653953461596'
DB = 'kardex_uat_propietario'; INICIO = 'a0b1c2d3e4f5'
TABLAS = ('tenants', 'usuarios', 'productos', 'almacenes', 'proyectos', 'stock_almacen', 'lotes', 'movimientos', 'movimiento_detalles', 'requerimientos',
          'cotizaciones', 'ordenes_compra', 'guias_remision', 'gre_externas', 'auditoria')


def main():
    a = argparse.ArgumentParser(); a.add_argument('--trabajo', required=True); t = Path(a.parse_args().trabajo).resolve()
    if t.exists(): raise SystemExit('TRABAJO_YA_EXISTE')
    t.mkdir(parents=True); data = t / 'pgdata'; R = dict(origen=str(ORIGEN), nota='copia desechable; OWNER y sus respaldos no se modifican')
    def guardar(): (t / 'ENSAYO_OWNER.json').write_text(json.dumps(R, indent=1, ensure_ascii=False, default=str), encoding='utf-8')
    with socket.socket() as s: s.bind(('127.0.0.1', 0)); port = s.getsockname()[1]
    R['puerto'] = port; guardar()
    shutil.copytree(ORIGEN / 'pgdata', data, ignore=shutil.ignore_patterns('postmaster.pid'))
    shutil.copytree(ORIGEN / 'storage', t / 'storage')
    (data / 'pg_hba.conf').write_text('host all all 127.0.0.1/32 trust\nhost all all ::1/128 trust\n', encoding='utf-8')   # copy only
    with (data / 'postgresql.conf').open('a', encoding='utf-8') as f: f.write(f"\nport={port}\nlisten_addresses='127.0.0.1'\n")
    def pgtool(*args, timeout=300):
        with (t / 'pg_tools.log').open('ab') as f:
            return subprocess.run([str(PG / args[0]), *args[1:]], stdout=f, stderr=subprocess.STDOUT, timeout=timeout, check=True, creationflags=subprocess.CREATE_NO_WINDOW)
    import psycopg
    def q(sql, db=DB):
        with psycopg.connect(host='127.0.0.1', port=port, user='postgres', dbname=db, autocommit=True) as c: return c.execute(sql).fetchall()
    def conteos(): return {x: q(f'SELECT count(*) FROM {x}')[0][0] for x in TABLAS} | dict(stock_total=float(q('SELECT COALESCE(sum(cantidad),0) FROM stock_almacen')[0][0]))
    url = f'postgresql+psycopg://postgres@127.0.0.1:{port}/{DB}'
    env = {k: v for k, v in os.environ.items() if not k.startswith('KARDEX_') and k not in ('DATABASE_URL', 'JWT_SECRET_KEY')}
    env.update(DATABASE_URL=url, JWT_SECRET_KEY=secrets.token_urlsafe(48), PYTHONIOENCODING='utf-8', URL_MIGRACION=url)
    def alembic(accion, destino):
        codigo = ('from alembic.config import Config; from alembic import command; import os\nfrom sqlalchemy import create_engine\n'
                  'c = Config("alembic.ini"); c.set_main_option("script_location", "migrations")\ne = create_engine(os.environ["URL_MIGRACION"])\n'
                  f'with e.begin() as cx:\n    c.attributes["connection"] = cx\n    command.{accion}(c, "{destino}")\n')
        r = subprocess.run([sys.executable, '-c', codigo], cwd=str(BACK), env=env, capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=900)
        (t / f'alembic_{accion}.log').write_text(r.stdout + r.stderr, encoding='utf-8')
        if r.returncode: raise SystemExit(f'ALEMBIC_{accion.upper()}_FALLO: ver alembic_{accion}.log')
    api = None
    try:
        pgtool('pg_ctl.exe', '-D', str(data), '-l', str(t / 'postgres.log'), '-w', 'start')
        R['system_identifier'] = q('SELECT system_identifier::text FROM pg_control_system()', 'postgres')[0][0]
        assert R['system_identifier'] == IDENTIDAD_OWNER, 'NO_ES_LA_COPIA_DE_OWNER'
        R['version_antes'] = q('SELECT version_num FROM alembic_version')[0][0]; assert R['version_antes'] == INICIO, R['version_antes']
        R['conteos_antes'] = conteos(); guardar()
        pgtool('pg_dump.exe', '-h', '127.0.0.1', '-p', str(port), '-U', 'postgres', '-Fc', '-f', str(t / 'reversion_antes.dump'), DB)
        alembic('upgrade', 'head'); R['version_despues'] = q('SELECT version_num FROM alembic_version')[0][0]; R['conteos_despues'] = conteos()
        negocio = lambda c: {k: v for k, v in c.items() if k != 'auditoria'}   # migrations append their own audit events
        R['datos_conservados'] = negocio(R['conteos_despues']) == negocio(R['conteos_antes'])
        R['auditoria_nuevos_eventos'] = R['conteos_despues']['auditoria'] - R['conteos_antes']['auditoria']; guardar()
        # API real (código de esta rama) sobre los datos migrados
        os.environ.update(DATABASE_URL=url, JWT_SECRET_KEY=env['JWT_SECRET_KEY']); sys.path.insert(0, str(BACK)); os.chdir(BACK)
        from app.core.security import generar_hash_password
        clave = secrets.token_urlsafe(16); admin = q("SELECT username FROM usuarios WHERE upper(rol)='ADMIN' AND activo ORDER BY id LIMIT 1")[0][0]
        with psycopg.connect(host='127.0.0.1', port=port, user='postgres', dbname=DB, autocommit=True) as c:   # copy only
            c.execute('UPDATE usuarios SET password_hash=%s WHERE username=%s', (generar_hash_password(clave), admin))
            from sqlalchemy import create_engine
            from app.services.modulos_organizacion import cambiar_modulo
        e = create_engine(url)
        with e.begin() as cx: cambiar_modulo(cx, tenant_id=q('SELECT id FROM tenants ORDER BY id LIMIT 1')[0][0], codigo='gre', habilitado=True, operador='ensayo-traslado', motivo='Ensayo del traslado de GRE a OWNER (copia)')
        e.dispose()
        with socket.socket() as s: s.bind(('127.0.0.1', 0)); apip = s.getsockname()[1]
        envapi = dict(env, KARDEX_STORAGE_ROOT=str(t / 'storage'), KARDEX_ENTREGA_LEGADO='0')
        api = subprocess.Popen([sys.executable, '-m', 'uvicorn', 'app.main:app', '--host', '127.0.0.1', '--port', str(apip), '--log-level', 'warning'], cwd=str(BACK), env=envapi,
                               stdout=open(t / 'api.log', 'ab'), stderr=subprocess.STDOUT, creationflags=subprocess.CREATE_NO_WINDOW)
        fin = time.monotonic() + 120
        while time.monotonic() < fin:
            with socket.socket() as s:
                if s.connect_ex(('127.0.0.1', apip)) == 0: break
            time.sleep(.5)
        def llamar(m, ruta, cuerpo=None, token=None):
            rq = urllib.request.Request(f'http://127.0.0.1:{apip}{ruta}', data=None if cuerpo is None else json.dumps(cuerpo).encode(), method=m,
                                        headers={'Content-Type': 'application/json', **({'Authorization': 'Bearer ' + token} if token else {})})
            try:
                with urllib.request.urlopen(rq, timeout=60) as h: return h.status, json.loads(h.read() or b'null')
            except urllib.error.HTTPError as x: return x.code, None
        s, b = llamar('POST', '/api/auth/login', dict(username=admin, password=clave)); assert s == 200, f'LOGIN {s}'
        tok = b['access_token']; R['api'] = {}
        for ruta in ('/api/auth/me', '/api/gre/capacidades', '/api/gre/guias', '/api/gre/series', '/api/proyectos', '/api/requerimientos', '/api/ordenes-compra/capacidades/aceptacion-interna',
                     '/api/compras/catalogos/productos', '/api/empresas-gestionadas', '/api/gre-externas'):
            R['api'][ruta] = llamar('GET', ruta, token=tok)[0]
        R['api_ok'] = all(v == 200 for v in R['api'].values()); guardar()
        api.terminate(); api.wait(30); api = None
        # Reversión ensayada: vuelta al punto de partida
        alembic('downgrade', INICIO); R['version_tras_downgrade'] = q('SELECT version_num FROM alembic_version')[0][0]
        R['conteos_tras_downgrade'] = conteos(); R['downgrade_conserva_datos'] = negocio(R['conteos_tras_downgrade']) == negocio(R['conteos_antes'])
    finally:
        if api is not None: api.terminate()
        if data.exists():
            if subprocess.run([str(PG / 'pg_ctl.exe'), '-D', str(data), 'status'], capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW).returncode == 0:
                pgtool('pg_ctl.exe', '-D', str(data), '-m', 'fast', '-w', 'stop')
            R['parado_verificado'] = subprocess.run([str(PG / 'pg_ctl.exe'), '-D', str(data), 'status'], capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW).returncode == 3
            if R['parado_verificado'] and not any(p.is_symlink() or p.is_junction() for p in t.rglob('*')):
                shutil.rmtree(data); shutil.rmtree(t / 'storage', ignore_errors=True); R['copia_eliminada'] = True
        guardar()
    print(json.dumps({k: v for k, v in R.items() if not k.startswith('conteos')}, ensure_ascii=False, default=str))


if __name__ == '__main__':
    main()
