"""DEV_LAYOUT: devuelve kx_layout a la semilla aprobada (migrada_uat010b.dump) tras pruebas destructivas y vuelve a fijar las contraseñas DPAPI ya guardadas.
Detiene y reinicia solo la API 8181 de esta instancia."""
import json, subprocess, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from uat import *

iniciar_pg(); verificar_identidad(); parar_api()
psql(f"SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname='{DB}'", 'postgres'); psql(f'DROP DATABASE {DB}', 'postgres')
psql(f'CREATE DATABASE {DB} OWNER kardex_app', 'postgres'); psql(f'REVOKE ALL ON DATABASE {DB} FROM PUBLIC', 'postgres')
r = subprocess.run([str(BIN / 'pg_restore.exe'), '-h', '127.0.0.1', '-p', str(PG), '-U', 'postgres', '-w', '-d', DB, '--exit-on-error', str(RESPALDOS / 'migrada_uat010b.dump')],
                   env=env_su(), capture_output=True, text=True, encoding='utf-8', errors='replace')
if r.returncode: raise SystemExit('RESTAURACION_FALLO: ' + ocultar(r.stderr[-400:]))
usuarios = psql("SELECT username FROM usuarios WHERE username LIKE '%.uat' ORDER BY username").split()
HASH = 'import json, os, sys\nfrom app.core.security import generar_hash_password\nprint("RESULTADO=" + json.dumps({u: generar_hash_password(os.environ["PW_" + u.replace(".", "_")]) for u in sys.argv[1:]}))\n'
h = subprocess.run([PY, '-c', HASH, *usuarios], cwd=str(BACK), env=env_api() | {('PW_' + u.replace('.', '_')): leer(u) for u in usuarios}, capture_output=True, text=True, encoding='utf-8', errors='replace')
for u, x in json.loads(next(l for l in h.stdout.splitlines() if l.startswith('RESULTADO='))[10:]).items(): psql(f"UPDATE usuarios SET password_hash='{x}' WHERE username='{u}'")
iniciar_api(); print('RESTAURADA', psql('SELECT version_num FROM alembic_version'), dict(api=abierto(API)))
