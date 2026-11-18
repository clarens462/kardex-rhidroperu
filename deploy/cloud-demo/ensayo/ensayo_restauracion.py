"""Ensayo LOCAL y liviano (sin navegador ni API) de la restauración de la DEMO y de los permisos de los workers GRE por empresa.

  python ensayo_restauracion.py --trabajo DIR --bundle D:/KardexGreE2E/material/bundle

Máquina 1: PostgreSQL 18 desechable -> init base -> organización B por el operador -> init gre (un login de worker por empresa de
las dos organizaciones) -> pg_dump. Restauración en una base temporal (= restaurar.sh --prueba): control (sin `init permisos` los
workers no entran: SIN_CONNECT) y `init permisos --base` (entran y ven su ámbito). Máquina 2: clúster NUEVO con los mismos secretos
y una copia del volumen de datos (= restaurar.sh --reemplazar en una máquina nueva): `init permisos --solo-roles`, base nueva,
pg_restore, conteos, control y `init permisos`. Un clúster a la vez; ambos se detienen, se verifican detenidos y se borran.
"""
from pathlib import Path
import argparse, base64, json, os, secrets, shutil, socket, subprocess, sys

AQUI = Path(__file__).resolve().parent; DEMO = AQUI.parent; REPO = DEMO.parents[1]; BACKEND = REPO / 'backend'
PG = Path('C:/Program Files/PostgreSQL/18/bin'); PY = sys.executable
R = {}


def puerto():
    with socket.socket() as s: s.bind(('127.0.0.1', 0)); return s.getsockname()[1]


def main():
    a = argparse.ArgumentParser(); a.add_argument('--trabajo', required=True); a.add_argument('--bundle', required=True); args = a.parse_args()
    W = Path(args.trabajo).resolve(); assert not W.exists(), 'TRABAJO_YA_EXISTE'
    (W / 'logs').mkdir(parents=True)
    SEC, DAT, PGD, DAT2, PGD2 = W / 'secrets', W / 'datos', W / 'pgdata', W / 'maquina2_datos', W / 'maquina2_pgdata'
    PPG, PPG2 = puerto(), puerto()
    recibo = dict(proposito='Ensayo de restauración y permisos de workers GRE (datos sintéticos)', pgdata=str(PGD), puerto_pg=PPG,
                  pgdata2=str(PGD2), puerto_pg2=PPG2, borrado=False)
    def guardar(): (W / 'RECIBO.json').write_text(json.dumps(dict(recibo, resultados=R), indent=1, ensure_ascii=False), encoding='utf-8')
    def paso(n, ok, info=''): R[n] = dict(ok=bool(ok), info=str(info)[:500]); print('PASS' if ok else 'FAIL', n, str(info)[:200], flush=True); guardar()
    guardar()
    SEC.mkdir()
    for n in ('postgres_superuser', 'kardex_app_db', 'gre_worker_db', 'jwt_secret'): (SEC / n).write_text(secrets.token_hex(32))
    (SEC / 'gre_envoltura').write_text(base64.b64encode(os.urandom(32)).decode()); (SEC / 'admin_demo').write_text(secrets.token_hex(12))
    leer = lambda n: (SEC / n).read_text().strip()
    def ocultar(t):
        for n in ('postgres_superuser', 'kardex_app_db', 'gre_worker_db', 'jwt_secret', 'gre_envoltura', 'admin_demo'): t = t.replace(leer(n), '[secreto]')
        return t
    base_env = {k: v for k, v in os.environ.items() if not k.startswith('KARDEX_') and k not in ('DATABASE_URL', 'JWT_SECRET_KEY')}
    def entorno(datos, p):
        return dict(base_env, PYTHONDONTWRITEBYTECODE='1', PYTHONIOENCODING='utf-8', TZ='America/Lima', KARDEX_DEMO_SECRETS=str(SEC), KARDEX_DEMO_DATA=str(datos),
                    KARDEX_DEMO_PG_HOST='127.0.0.1', KARDEX_DEMO_PG_PORT=str(p), KARDEX_DEMO_BACKEND=str(BACKEND), KARDEX_DEMO_DEPLOY=str(REPO / 'deploy'),
                    KARDEX_STORAGE_ROOT=str(datos / 'storage'), KARDEX_SECRETOS_DIR=str(datos / 'secretos'), KARDEX_ENSAYO_RECIBO='',
                    KARDEX_GRE_MODO='DEMO', KARDEX_GRE_ENTORNO='ENSAYO', KARDEX_GRE_ENSAYO_SALIDA='1', KARDEX_GRE_EXTERNA_ENSAYO='1')
    def correr(nombre, cmd, env, timeout=900):
        r = subprocess.run(cmd, cwd=str(BACKEND), env=env, capture_output=True, text=True, encoding='utf-8', errors='replace', stdin=subprocess.DEVNULL, timeout=timeout)
        (W / 'logs' / f'{nombre}.log').write_text(ocultar(r.stdout + r.stderr), encoding='utf-8'); return r
    init = lambda *x: [PY, '-B', str(DEMO / 'init' / 'init_demo.py'), *x]
    def pgtool(*x, timeout=300):
        with (W / 'logs' / 'pg_tools.log').open('ab') as f:
            return subprocess.run([str(PG / x[0]), *x[1:]], stdout=f, stderr=subprocess.STDOUT, timeout=timeout, check=True, creationflags=subprocess.CREATE_NO_WINDOW)
    def cluster(d, p):
        pw = W / 'pw.tmp'; pw.write_text(leer('postgres_superuser'))
        try: pgtool('initdb.exe', '-D', str(d), '-U', 'postgres', '--auth-local=scram-sha-256', '--auth-host=scram-sha-256', '--pwfile', str(pw), '-E', 'UTF8', '--locale=C', '--no-instructions')
        finally: pw.unlink()
        pgtool('pg_ctl.exe', '-D', str(d), '-l', str(W / 'logs' / f'{d.name}.log'), '-o', f'-h 127.0.0.1 -p {p} -c shared_buffers=64MB -c max_connections=30', '-w', 'start')
    def parar(d):
        if d.exists() and subprocess.run([str(PG / 'pg_ctl.exe'), '-D', str(d), 'status'], capture_output=True).returncode == 0:
            pgtool('pg_ctl.exe', '-D', str(d), '-m', 'fast', '-t', '180', '-w', 'stop', timeout=240)
        return not d.exists() or subprocess.run([str(PG / 'pg_ctl.exe'), '-D', str(d), 'status'], capture_output=True).returncode == 3
    import psycopg
    def psql(p, sql, db='kardex_demo'):
        with psycopg.connect(host='127.0.0.1', port=p, user='postgres', password=leer('postgres_superuser'), dbname=db, autocommit=True) as c:
            cur = c.execute(sql); return cur.fetchall() if cur.description else []
    def workers(base, p, datos):
        res = {}
        for w in json.loads((datos / 'gre-workers' / 'workers.json').read_text(encoding='utf-8')).values():
            try:
                with psycopg.connect(host='127.0.0.1', port=p, user=w['rol'], dbname=base, connect_timeout=10,
                                     password=(datos / 'gre-workers' / w['clave']).read_text(encoding='utf-8').strip()) as c:
                    res[w['rol']] = 'ENTRA' if c.execute('SELECT current_user').fetchone()[0] == w['rol'] else 'OTRA_IDENTIDAD'
            except psycopg.OperationalError as e:
                res[w['rol']] = 'SIN_CONNECT' if 'permission denied' in str(e) else 'NO_INGRESA'
        return res
    TABLAS = ('tenants', 'usuarios', 'empresas_gestionadas', 'almacenes', 'proyectos', 'gre5e_worker_scope', 'auditoria')
    conteos = lambda p, db: {t: psql(p, f'SELECT count(*) FROM {t}', db)[0][0] for t in TABLAS}
    env_pg = dict(base_env, PGPASSWORD=leer('postgres_superuser')); dump = W / 'db.dump'
    try:
        # Máquina 1
        cluster(PGD, PPG); recibo['system_identifier'] = psql(PPG, 'SELECT system_identifier::text FROM pg_control_system()', 'postgres')[0][0]; guardar()
        e1 = entorno(DAT, PPG)
        r = correr('init_base', init('base'), e1); paso('m1_init_base', r.returncode == 0 and 'BASE_INSTALADA' in r.stdout, ocultar(r.stdout[-200:] + r.stderr[-300:]))
        cfg = W / 'cliente_b.json'; clave = W / 'clave_b'
        cfg.write_text(json.dumps(dict(operador='ensayo', organizacion=dict(codigo='CLIENTE_B', nombre='Cliente B (ficticio)', razon_social='CLIENTE B DEMO S.A.C. (FICTICIA)',
            ruc='20999990062', domicilio_fiscal='Av. Cliente B 1, Lima (inexistente)', direccion_documentos='Av. Cliente B 2, Lima (inexistente)'),
            administrador=dict(usuario='admin.b', nombre='Administrador Cliente B (ficticio)'),
            almacenes=[dict(codigo='ALM-GEN', nombre='Almacén General B', direccion='Av. Cliente B 10', ubigeo='150101', rol_operativo='PRINCIPAL')],
            proyectos=[dict(nombre='Obra Cliente B Norte', direccion='Jr. Cliente B 500', ubigeo='150101')],
            areas_requerimiento=[dict(codigo='ALMACEN', nombre='Almacén', almacenes=['ALM-GEN'], catalogo='TODOS_ACTIVOS')], modulos=['gre'])), encoding='utf-8')
        clave.write_text('Tmp-' + secrets.token_urlsafe(12), encoding='utf-8')
        r = correr('alta_b', init('organizacion', '--config', str(cfg), '--clave-archivo', str(clave)), e1)
        paso('m1_organizacion_b', r.returncode == 0 and "'CLIENTE_B'" in r.stdout, ocultar(r.stdout[-200:] + r.stderr[-300:]))
        r = correr('init_gre', init('gre', '--bundle', args.bundle), e1)
        mapa = json.loads((DAT / 'gre-workers' / 'workers.json').read_text(encoding='utf-8')) if r.returncode == 0 else {}
        tenants = {k.split(':')[0] for k in mapa}
        paso('m1_workers_por_empresa_de_dos_organizaciones', r.returncode == 0 and len(mapa) >= 2 and len(tenants) == 2, r.stdout.strip()[-300:] + r.stderr[-300:])
        paso('m1_workers_entran', set(workers('kardex_demo', PPG, DAT).values()) == {'ENTRA'}, workers('kardex_demo', PPG, DAT))
        subprocess.run([str(PG / 'pg_dump.exe'), '-h', '127.0.0.1', '-p', str(PPG), '-U', 'postgres', '-d', 'kardex_demo', '-Fc', '-f', str(dump)], env=env_pg, check=True, capture_output=True)
        origen = conteos(PPG, 'kardex_demo'); recibo['conteos'] = origen
        # restaurar.sh --prueba
        psql(PPG, 'CREATE DATABASE kardex_demo_prueba OWNER kardex_app', 'postgres'); psql(PPG, 'REVOKE ALL ON DATABASE kardex_demo_prueba FROM PUBLIC', 'postgres')
        r = subprocess.run([str(PG / 'pg_restore.exe'), '-h', '127.0.0.1', '-p', str(PPG), '-U', 'postgres', '-d', 'kardex_demo_prueba', '--exit-on-error', str(dump)], env=env_pg, capture_output=True, text=True)
        paso('prueba_pg_restore_y_conteos', r.returncode == 0 and conteos(PPG, 'kardex_demo_prueba') == origen, r.stderr[-200:])
        control = workers('kardex_demo_prueba', PPG, DAT)
        paso('prueba_control_sin_permisos_no_entran', set(control.values()) == {'SIN_CONNECT'}, control)
        r = correr('permisos_prueba', init('permisos', '--base', 'kardex_demo_prueba'), e1)
        paso('prueba_init_permisos', r.returncode == 0 and 'PERMISOS_DE_WORKERS_OK' in r.stdout and set(workers('kardex_demo_prueba', PPG, DAT).values()) == {'ENTRA'},
             ocultar(r.stdout[-300:] + r.stderr[-300:]))
        psql(PPG, 'DROP DATABASE kardex_demo_prueba', 'postgres')
        paso('m1_detenido', parar(PGD))
        # Máquina 2: clúster nuevo; solo respaldo (volcado + volumen de datos) y secretos
        shutil.copytree(DAT, DAT2); cluster(PGD2, PPG2); e2 = entorno(DAT2, PPG2)
        paso('m2_cluster_nuevo', psql(PPG2, 'SELECT system_identifier::text FROM pg_control_system()', 'postgres')[0][0] != recibo['system_identifier'])
        r = correr('m2_roles', init('permisos', '--solo-roles'), e2)
        paso('m2_roles_recuperados', r.returncode == 0 and 'ROLES_RECUPERADOS' in r.stdout, ocultar(r.stdout[-300:] + r.stderr[-300:]))
        psql(PPG2, 'CREATE DATABASE kardex_demo OWNER kardex_app', 'postgres'); psql(PPG2, 'REVOKE ALL ON DATABASE kardex_demo FROM PUBLIC', 'postgres')
        r = subprocess.run([str(PG / 'pg_restore.exe'), '-h', '127.0.0.1', '-p', str(PPG2), '-U', 'postgres', '-d', 'kardex_demo', '--exit-on-error', str(dump)], env=env_pg, capture_output=True, text=True)
        paso('m2_pg_restore_y_conteos', r.returncode == 0 and conteos(PPG2, 'kardex_demo') == origen, r.stderr[-200:])
        control = workers('kardex_demo', PPG2, DAT2)
        paso('m2_control_sin_permisos_no_entran', set(control.values()) == {'SIN_CONNECT'}, control)
        r = correr('m2_permisos', init('permisos'), e2)
        paso('m2_init_permisos', r.returncode == 0 and 'PERMISOS_DE_WORKERS_OK' in r.stdout and set(workers('kardex_demo', PPG2, DAT2).values()) == {'ENTRA'},
             ocultar(r.stdout[-300:] + r.stderr[-300:]))
        # La aplicación entra con kardex_app (contraseña de ./secrets) y la salud de la DEMO responde sobre la base recuperada
        with psycopg.connect(host='127.0.0.1', port=PPG2, user='kardex_app', password=leer('kardex_app_db'), dbname='kardex_demo') as c:
            v = c.execute('SELECT version_num FROM alembic_version').fetchone()[0]
        paso('m2_kardex_app_entra', v == 'f3a4b5c6d7e8', v)
        paso('m2_detenido', parar(PGD2))
    finally:
        dump.unlink(missing_ok=True); (W / 'clave_b').unlink(missing_ok=True)
        recibo['detenido_verificado'] = parar(PGD) and parar(PGD2)
        if recibo['detenido_verificado']:
            for d in (PGD, PGD2, DAT, DAT2, SEC): shutil.rmtree(d, ignore_errors=True)
            recibo['borrado'] = not any(d.exists() for d in (PGD, PGD2, DAT, DAT2, SEC))
        guardar()
    fallos = [k for k, v in R.items() if not v['ok']]
    print('RESULTADO', 'PASS' if not fallos else 'FAIL', fallos); return 1 if fallos else 0


if __name__ == '__main__':
    raise SystemExit(main())
