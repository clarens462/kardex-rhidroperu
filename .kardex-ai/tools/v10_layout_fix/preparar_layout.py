"""DEV_LAYOUT (uso único): clúster nuevo (initdb) con la semilla ficticia aprobada de UAT-010B para la corrección de espaciado menú/contenido.
- Contraseñas nuevas (DPAPI) para todos los usuarios *.uat de la semilla; nunca se imprimen.
- Compila el frontend de cbfcbbb (el worktree debe estar limpio) en frontend-dist-antes y deja encendidas la API (8181) y la web de antes (5351)."""
import json, secrets, subprocess, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from uat import *

assert not PGD.exists() and not RECIBO.exists(), 'YA_EXISTE'
assert not any(abierto(p) for p in (PG, API, WEB, WEB_ANTES)), 'PUERTO_OCUPADO'
codigo_certificado()
limpio = subprocess.run(['git', '-C', str(WT), '-c', 'core.autocrlf=false', 'status', '--porcelain'], capture_output=True, text=True).stdout.strip()
assert not limpio, 'EL_WORKTREE_DEBE_ESTAR_LIMPIO_PARA_COMPILAR_EL_ANTES'
for d in (STORAGE, LOGS, RUN, RESPALDOS, RAIZ / 'secretos', SEC, RAIZ / 'resultados'): d.mkdir(parents=True, exist_ok=True)
for n in ('postgres_superuser', 'kardex_app'): guardar(n, secrets.token_urlsafe(24))
guardar('jwt', secrets.token_urlsafe(48))
pw = SEC / 'pw.tmp'; pw.write_text(leer('postgres_superuser'))
try:
    subprocess.run([str(BIN / 'initdb.exe'), '-D', str(PGD), '-U', 'postgres', '-A', 'scram-sha-256', '--pwfile', str(pw), '-E', 'UTF8', '--locale=C'], env=base_env(), check=True,
                   capture_output=True, stdin=subprocess.DEVNULL, timeout=300)
finally:
    pw.unlink(missing_ok=True)
with open(PGD / 'postgresql.conf', 'a', encoding='utf-8') as f: f.write(f"\nport={PG}\nlisten_addresses='127.0.0.1'\nshared_buffers=128MB\nmax_connections=40\n")
iniciar_pg()
servidor = psql('SELECT system_identifier::text FROM pg_control_system()', 'postgres')
RECIBO.write_text(json.dumps(dict(marca=MARCA, creado=time.strftime('%Y-%m-%dT%H:%M:%S'),
    proposito='DESECHABLE y 100 % sintética: corrección de espaciado menú/contenido y revisión visual del propietario.', directorio=str(RAIZ), pgdata=str(PGD), port=PG, database=DB,
    backend_port=API, frontend_antes=WEB_ANTES, frontend_despues=WEB, system_identifier=servidor, rama=RAMA, base=SOURCE_CODE_HEAD,
    semilla='respaldos/migrada_uat010b.dump (copia byte a byte de D:/KardexDevUI02/respaldos, sha256 dc7edca420c3…)', persistente=False,
    fixture='herramientas/preparar_layout.py', eliminacion='Solo con autorización expresa del propietario'), ensure_ascii=False, indent=1), encoding='utf-8')
verificar_identidad()
psql(f"CREATE ROLE kardex_app LOGIN PASSWORD '{leer('kardex_app')}'", 'postgres')
r = subprocess.run([str(BIN / 'psql.exe'), '-h', '127.0.0.1', '-p', str(PG), '-U', 'postgres', '-d', 'postgres', '-w', '-v', 'ON_ERROR_STOP=1', '-f', str(WT / 'deploy/sql/ROLES_PRESTEP.sql')],
                   env=env_su(), capture_output=True, stdin=subprocess.DEVNULL)
assert r.returncode == 0, 'ROLES_PRESTEP_FALLO'
psql(f'CREATE DATABASE {DB} OWNER kardex_app', 'postgres'); psql(f'REVOKE ALL ON DATABASE {DB} FROM PUBLIC', 'postgres')
r = subprocess.run([str(BIN / 'pg_restore.exe'), '-h', '127.0.0.1', '-p', str(PG), '-U', 'postgres', '-w', '-d', DB, '--exit-on-error', str(RESPALDOS / 'migrada_uat010b.dump')],
                   env=env_su(), capture_output=True, text=True, encoding='utf-8', errors='replace')
if r.returncode: raise SystemExit('RESTAURACION_FALLO: ' + ocultar(r.stderr[-400:]))
usuarios = psql("SELECT username FROM usuarios WHERE username LIKE '%.uat' ORDER BY username").split()
for u in usuarios: guardar(u, secrets.token_urlsafe(18))
HASH = 'import json, os, sys\nfrom app.core.security import generar_hash_password\nprint("RESULTADO=" + json.dumps({u: generar_hash_password(os.environ["PW_" + u.replace(".", "_")]) for u in sys.argv[1:]}))\n'
h = subprocess.run([PY, '-c', HASH, *usuarios], cwd=str(BACK), env=env_api() | {('PW_' + u.replace('.', '_')): leer(u) for u in usuarios},
                   capture_output=True, text=True, encoding='utf-8', errors='replace')
verificar_identidad()
for u, x in json.loads(next(l for l in h.stdout.splitlines() if l.startswith('RESULTADO='))[10:]).items(): psql(f"UPDATE usuarios SET password_hash='{x}' WHERE username='{u}'")
crear_recibo_ensayo()
print('USUARIOS', usuarios, 'ALEMBIC', psql('SELECT version_num FROM alembic_version'))
b = subprocess.run(['node', 'node_modules/vite/bin/vite.js', 'build', '--config', str(HERR / 'vite.antes.config.mjs'), '--configLoader', 'native'], cwd=str(FRONT), env=base_env(),
                   capture_output=True, text=True, encoding='utf-8', errors='replace', stdin=subprocess.DEVNULL, timeout=900)
(LOGS / 'build_antes.log').write_text(b.stdout + b.stderr, encoding='utf-8'); assert b.returncode == 0, 'BUILD_ANTES_FALLO'
iniciar_api()
lanzar('web_antes', ['node', 'node_modules/vite/bin/vite.js', 'preview', '--config', str(HERR / 'vite.antes.config.mjs'), '--configLoader', 'native'], FRONT, base_env())
esperar(WEB_ANTES, 'WEB_ANTES'); print(dict(pg=abierto(PG), api=abierto(API), web_antes=abierto(WEB_ANTES)))
