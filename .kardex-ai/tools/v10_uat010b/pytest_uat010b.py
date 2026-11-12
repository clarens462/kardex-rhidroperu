"""UAT-010B (copia adaptada de pytest_uat010.py): suites pytest del backend afectadas, contra una base vacía nueva de ESTE clúster desechable (instalada con install_clean de la rama).
- test_commercial_bootstrap.py: matriz de roles (ADMIN 121 con areas.ver) y concesiones del administrador inicial (18 con areas.gestionar).
- Suites sin base (o que se omiten solas sin su entorno): arquitectura de autorización, organización fase A, resolvedor de permisos, aislamiento.
Borra la base. Resultado: resultados/PYTEST_UAT010.json."""
import json, re, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from uat import *

BASE_COD = '--base' in sys.argv  # comparación: el mismo procedimiento con el código certificado 5bd889d (UAT-010)
BACK = Path('D:/KardexFixUAT010/backend') if BASE_COD else BACK
BASE_T = 'kardex_pytest_uat010b'; R = {}
# Intento 2: --basetemp propio (WinError 5 en %TEMP%\pytest-of-ACER). Con --solo-mt corre solo las dos suites multiempresa.
SUITES = ['tests/test_commercial_bootstrap.py', 'tests/test_authorization_architecture.py', 'tests/test_organizacion_fase_a.py', 'tests/test_permission_resolver.py',
          'tests/test_clean_install.py', 'tests/test_multi_tenant_requisition.py', 'tests/test_multi_tenant_warehouse.py', 'tests/test_permission_route_batch_v1.py']
if '--solo-mt' in sys.argv: SUITES = ['tests/test_multi_tenant_requisition.py', 'tests/test_multi_tenant_warehouse.py']
assert not FASE_BASE; BACK.exists() and codigo_certificado(); iniciar_pg(); verificar_identidad()
servidor = psql('SELECT system_identifier::text FROM pg_control_system()', 'postgres')
psql(f"SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname='{BASE_T}'", 'postgres'); psql(f'DROP DATABASE IF EXISTS {BASE_T}', 'postgres')
try:
    psql(f'CREATE DATABASE {BASE_T} OWNER kardex_app', 'postgres'); psql(f'REVOKE ALL ON DATABASE {BASE_T} FROM PUBLIC', 'postgres')
    r = subprocess.run([PY, 'scripts/install_clean.py', '--expected-db', BASE_T, '--expected-host', '127.0.0.1', '--expected-port', str(PG), '--expected-server', servidor],
                       cwd=str(BACK), env=env_api(BASE_T) | dict(KARDEX_INSTALL_DATABASE_URL=url_su(BASE_T)), capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=900, stdin=subprocess.DEVNULL)
    R['install_clean'] = dict(ok=r.returncode == 0 and 'CLEAN_INSTALL = PASS' in r.stdout, salida=ocultar(r.stdout[-200:] + r.stderr[-200:]))
    for suite in SUITES:
        env = env_api(BASE_T) | dict(KARDEX_TEST_ALLOWED_TCP=json.dumps([['127.0.0.1', PG]]), KARDEX_COMMERCIAL_SU_URL=url_su(BASE_T), KARDEX_COMMERCIAL_ID=servidor, KARDEX_COMMERCIAL_ORG_CODE='UAT_PYTEST_ORG', KARDEX_COMMERCIAL_ORG_NAME='Organización ficticia de pytest')
        if 'commercial' not in suite:
            env = {k: v for k, v in env.items() if not k.startswith('KARDEX_COMMERCIAL')}
        x = subprocess.run([PY, 'run_isolated_tests.py', suite, '-q', '-rfE', '-p', 'no:cacheprovider', '--basetemp', str(RUN / ('pytest_tmp_' + Path(suite).stem))], cwd=str(BACK), env=env, capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=1800, stdin=subprocess.DEVNULL)
        (RUN / f"pytest_{'base5bd889d' if BASE_COD else 'uat010b'}_{Path(suite).stem}.txt").write_text(ocultar(x.stdout + x.stderr), encoding='utf-8')
        resumen = (re.findall(r'^=+ (.*) =+$', x.stdout, re.M) or [x.stdout.strip().splitlines()[-1] if x.stdout.strip() else ''])[-1]
        R[suite] = dict(ok=x.returncode in (0, 5) and 'failed' not in resumen and 'error' not in resumen, codigo=x.returncode, resumen=resumen,
                        **({} if x.returncode in (0, 5) else dict(salida=ocultar((x.stdout + x.stderr)[-1500:]))))
        print('PASS' if R[suite]['ok'] else 'FAIL', suite, resumen, flush=True)
finally:
    psql(f"SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname='{BASE_T}'", 'postgres'); psql(f'DROP DATABASE IF EXISTS {BASE_T}', 'postgres')
(RAIZ / 'resultados' / (('PYTEST_BASE_5bd889d' if BASE_COD else 'PYTEST_UAT010B') + ('_MT_intento2' if '--solo-mt' in sys.argv else '') + '.json')).write_text(json.dumps(R, ensure_ascii=False, indent=1), encoding='utf-8')
print('TOTAL', sum(v['ok'] for v in R.values()), '/', len(R))
