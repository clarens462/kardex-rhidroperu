"""DEV_SEC_PROVEEDOR, paso 1 (uso único): clúster nuevo (initdb) con credenciales nuevas y la semilla ficticia aprobada de UAT-010B
(respaldos/migrada_uat010b.dump, copiada de DEV_UAT010B sin tocar esa instancia). Organización A = UAT_PROPIETARIO_V10.
Se niega si la instancia ya existe o si algún puerto está ocupado."""
import json, secrets, subprocess, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from uat import *

assert not PGD.exists() and not RECIBO.exists(), 'YA_EXISTE'
assert not abierto(PG) and not abierto(API) and not abierto(API_BASE), 'PUERTO_OCUPADO'
codigo_certificado()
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
    proposito='DESECHABLE y 100 % sintética: corrección de seguridad pre-integración (proveedor y /api/almacenes/operativos|modulos), dos organizaciones ficticias.',
    directorio=str(RAIZ), pgdata=str(PGD), port=PG, database=DB, api_corregida=API, api_base_740155b=API_BASE, system_identifier=servidor, rama=RAMA, base=SOURCE_CODE_HEAD,
    semilla='respaldos/migrada_uat010b.dump (copiada de D:/KardexDevUAT010B/respaldos, misma huella SHA-256)', persistente=False,
    fixture='herramientas/preparar_sec.py + herramientas/organizacion_b.py', eliminacion='Solo con autorización expresa del propietario'), ensure_ascii=False, indent=1), encoding='utf-8')
verificar_identidad()
psql(f"CREATE ROLE kardex_app LOGIN PASSWORD '{leer('kardex_app')}'", 'postgres')
r = subprocess.run([str(BIN / 'psql.exe'), '-h', '127.0.0.1', '-p', str(PG), '-U', 'postgres', '-d', 'postgres', '-w', '-v', 'ON_ERROR_STOP=1', '-f', str(WT / 'deploy/sql/ROLES_PRESTEP.sql')],
                   env=env_su(), capture_output=True, stdin=subprocess.DEVNULL)
assert r.returncode == 0, 'ROLES_PRESTEP_FALLO'
psql(f'CREATE DATABASE {DB} OWNER kardex_app', 'postgres'); psql(f'REVOKE ALL ON DATABASE {DB} FROM PUBLIC', 'postgres')
r = subprocess.run([str(BIN / 'pg_restore.exe'), '-h', '127.0.0.1', '-p', str(PG), '-U', 'postgres', '-w', '-d', DB, '--exit-on-error', str(RESPALDOS / 'migrada_uat010b.dump')],
                   env=env_su(), capture_output=True, text=True, encoding='utf-8', errors='replace')
if r.returncode: raise SystemExit('RESTAURACION_FALLO: ' + ocultar(r.stderr[-400:]))
print('CABEZA', psql('SELECT version_num FROM alembic_version'), 'ORGANIZACIONES', psql("SELECT string_agg(id||':'||codigo, ',') FROM tenants"),
      'USUARIOS', psql("SELECT string_agg(username||':'||rol, ',' ORDER BY username) FROM usuarios"))
