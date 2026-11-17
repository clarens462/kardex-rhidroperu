"""GRE end-to-end on a fresh disposable PostgreSQL cluster (adapted from official-persistence-v1/run_clone.py).

Receipt before any migration, SCRAM password only in memory/temporary pwfile, fresh install at the V10 head (which already
contains the official persistence revision), owned cluster stopped, verified stopped and removed in finally. Nothing outside the cluster's own new directory is written, and no SUNAT host is reachable (pytest
plugin kardex_test_network denies non-loopback sockets).

  python run_e2e_gre.py --evidencia DIR --bundle DIR tests/test_a.py [tests/test_b.py ...]
"""
from pathlib import Path
import argparse, json, os, secrets, shutil, socket, subprocess, sys, tempfile

ROOT = Path(os.environ.get('KARDEX_E2E_RAIZ') or Path(__file__).resolve().parents[3])   # another checkout (A/B base) when set
TIEMPO = int(os.environ.get('KARDEX_E2E_TIEMPO', '1500'))
PG = Path('C:/Program Files/PostgreSQL/18/bin')


def main(argv=None):
    import psycopg
    from sqlalchemy.engine import URL
    p = argparse.ArgumentParser(); p.add_argument('--evidencia', required=True); p.add_argument('--bundle', required=True)
    p.add_argument('pruebas', nargs='+'); a = p.parse_args(argv)
    out = Path(a.evidencia).resolve(); out.mkdir(parents=True, exist_ok=True)
    bundle = Path(a.bundle).resolve(); assert (bundle / 'MANIFEST.json').is_file(), 'XSD bundle not found'
    assert shutil.disk_usage(ROOT).free > 15 * 1024**3
    work = Path(tempfile.mkdtemp(prefix='cluster-', dir=out)); data = work / 'pgdata'
    with socket.socket() as s:
        s.bind(('127.0.0.1', 0)); port = s.getsockname()[1]
    assert port not in (5432, 55630, 55791)
    receipt = dict(status='CREATING', directory=str(data), port=port, purpose='GRE E2E (work/v10-gre-e2e), synthetic disposable cluster',
                   fixture='run_e2e_gre.py: fresh migrate_install.py at the V10 head, synthetic data only', pruebas=a.pruebas, removed=False)
    def save():(out / 'CLONE_RECEIPT.json').write_text(json.dumps(receipt, indent=2), encoding='utf-8')
    save()
    password = secrets.token_urlsafe(32)
    def run(args, *, env=None, timeout=300):
        with (out / 'PG_TOOLS.log').open('ab') as f:   # the native daemon inherits handles on Windows: log to a file
            return subprocess.run(args, env=env, stdout=f, stderr=subprocess.STDOUT, timeout=timeout, check=True, creationflags=subprocess.CREATE_NO_WINDOW)
    try:
        (work / 'pwfile').write_text(password, encoding='utf-8')
        run([str(PG / 'initdb.exe'), '-D', str(data), '-U', 'postgres', '--auth=scram-sha-256', '--pwfile', str(work / 'pwfile'), '-E', 'UTF8', '--no-instructions'])
        (work / 'pwfile').unlink()
        run([str(PG / 'pg_ctl.exe'), '-D', str(data), '-l', str(work / 'postgres.log'), '-o', f'-h 127.0.0.1 -p {port} -c lc_messages=C', '-w', 'start'])
        connect = dict(host='127.0.0.1', port=port, user='postgres', password=password)
        with psycopg.connect(**connect, dbname='postgres', autocommit=True) as c:
            identity = c.execute('SELECT system_identifier::text FROM pg_control_system()').fetchone()[0]
            assert Path(c.execute('SHOW data_directory').fetchone()[0]).resolve() == data.resolve()
            receipt.update(system_identifier=identity, status='VERIFIED_BEFORE_INSTALLATION'); save()
            c.execute('CREATE ROLE kardex_app LOGIN NOSUPERUSER NOBYPASSRLS')
            c.execute('CREATE DATABASE gre_official_seed OWNER kardex_app')
        seed = URL.create('postgresql+psycopg', 'postgres', password, '127.0.0.1', port, 'gre_official_seed')
        env = {**os.environ, 'KARDEX_SU_URL': seed.render_as_string(hide_password=False), 'JWT_SECRET_KEY': secrets.token_urlsafe(48),
               'DATABASE_URL': seed.render_as_string(hide_password=False)}
        r = subprocess.run([sys.executable, str(ROOT / 'deploy/scripts/migrate_install.py'), '--database', 'gre_official_seed'], env=env,
                           capture_output=True, text=True, timeout=300)
        (out / 'INSTALL.log').write_text((r.stdout + r.stderr).replace(password, '[redacted]'), encoding='utf-8')
        assert r.returncode == 0, 'Fresh installer failed; see INSTALL.log'
        receipt['fresh_install'] = 'PASS'; save()   # V10 head already contains the official persistence revision d0e5f1a2026
        with psycopg.connect(**connect, dbname='postgres', autocommit=True) as c:
            assert c.execute('SELECT system_identifier::text FROM pg_control_system()').fetchone()[0] == identity
            c.execute('CREATE DATABASE gre_official_clone TEMPLATE gre_official_seed OWNER kardex_app')
        env.update(KARDEX_OFFICIAL_CLONE_URL=seed.set(database='gre_official_clone').render_as_string(hide_password=False),
                   KARDEX_OFFICIAL_CLONE_ID=identity, KARDEX_OFFICIAL_CLONE_DIRECTORY=str(data.resolve()),
                   KARDEX_TEST_ALLOWED_TCP=json.dumps([['127.0.0.1', port]]), KARDEX_E2E_BUNDLE_SOURCE=str(bundle))
        r = subprocess.run([sys.executable, 'run_isolated_tests.py', *a.pruebas, '-q', '--tb=short', '-p', 'no:cacheprovider',
                            '--basetemp=' + str(work / 'pytest'), '--junitxml=' + str(out / 'PRUEBAS.xml')], cwd=ROOT / 'backend', env=env,
                           capture_output=True, text=True, timeout=TIEMPO)
        (out / 'PRUEBAS.log').write_text((r.stdout + r.stderr).replace(password, '[redacted]'), encoding='utf-8')
        if (out / 'PRUEBAS.xml').exists():
            (out / 'PRUEBAS.xml').write_text((out / 'PRUEBAS.xml').read_text(encoding='utf-8').replace(password, '[redacted]'), encoding='utf-8')
        receipt.update(tests_exit=r.returncode, status='PASS' if r.returncode == 0 else 'FAIL'); save()
    finally:
        if data.exists():
            st = subprocess.run([str(PG / 'pg_ctl.exe'), '-D', str(data), 'status'], capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW)
            if st.returncode == 0:
                try:run([str(PG / 'pg_ctl.exe'), '-D', str(data), '-m', 'fast', '-t', '180', '-w', 'stop'], timeout=240)
                except Exception:receipt['stop_helper_failed'] = True
            receipt['stopped_verified'] = subprocess.run([str(PG / 'pg_ctl.exe'), '-D', str(data), 'status'], capture_output=True,
                                                         creationflags=subprocess.CREATE_NO_WINDOW).returncode == 3
        else:receipt['stopped_verified'] = True
        save()
        assert receipt['stopped_verified'], 'Owned cluster retained: stop not verified'
        # Only this run's own new directory; no reparse points are created inside it.
        if any(p.is_symlink() or p.is_junction() for p in work.rglob('*')):receipt['removed'] = False
        else:   # some tests create git repositories with read-only object files
            shutil.rmtree(work, onexc=lambda f, p, e: (os.chmod(p, 0o700), f(p))); receipt['removed'] = True
        save()
    print(json.dumps({k: v for k, v in receipt.items() if k != 'directory'}))
    return receipt.get('tests_exit', 1)


if __name__ == '__main__':
    raise SystemExit(main())
