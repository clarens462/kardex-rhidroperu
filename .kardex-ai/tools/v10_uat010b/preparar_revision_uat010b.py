"""UAT-010B, uso único: crea la instancia de revisión DEV_UAT010B_REQUERIMIENTOS en un clúster propio y nuevo.
- No reinstala ni vuelve a sembrar: restaura sembrada_uat010.dump, la base que el propietario aprobó en UAT-010 (cabeza c0d1e2f3a4b5,
  datos 100 % ficticios). De DEV_UAT010 (5301) solo LEE ese respaldo y copia las claves DPAPI de las cuentas ficticias *.uat y la clave
  maestra de ensayo; nunca la detiene ni escribe en ella.
- Credenciales de PostgreSQL, de kardex_app y JWT nuevas (DPAPI). Se niega si la instancia ya existe o si algún puerto está ocupado.
Después: migrar_a_uat010b.py aplica d1e2f3a4b5c6 con el código de la rama."""
import json, secrets, shutil, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from uat import *

ORIGEN = Path('D:/KardexDevUAT010')
assert not PGD.exists() and not RECIBO.exists(), 'YA_EXISTE: usar control_dev.py iniciar o restaurar_sembrada.py'
assert not abierto(PG) and not abierto(API) and not abierto(WEB), 'PUERTO_OCUPADO'
assert not FASE_BASE; codigo_certificado()
for d in (STORAGE, LOGS, RUN, RESPALDOS, RAIZ / 'secretos', SEC): d.mkdir(parents=True, exist_ok=True)
for dump in ('sembrada_uat010.dump', 'migrada_uat010.dump'):
    shutil.copy2(ORIGEN / 'respaldos' / dump, RESPALDOS / dump)
for clave in sorted((ORIGEN / 'secrets').glob('*.uat.dpapi')):
    shutil.copy2(clave, SEC / clave.name)
shutil.copy2(ORIGEN / 'secretos' / 'clave_maestra.bin', RAIZ / 'secretos' / 'clave_maestra.bin')
for n in ('postgres_superuser', 'kardex_app'): guardar(n, secrets.token_urlsafe(24))
guardar('jwt', secrets.token_urlsafe(48))
pw = SEC / 'pw.tmp'; pw.write_text(leer('postgres_superuser'))
try:
    subprocess.run([str(BIN / 'initdb.exe'), '-D', str(PGD), '-U', 'postgres', '-A', 'scram-sha-256', '--pwfile', str(pw), '-E', 'UTF8', '--locale=C'], env=base_env(), check=True, capture_output=True, stdin=subprocess.DEVNULL, timeout=200)
finally:
    pw.unlink(missing_ok=True)
with open(PGD / 'postgresql.conf', 'a', encoding='utf-8') as f: f.write(f"\nport={PG}\nlisten_addresses='127.0.0.1'\nshared_buffers=128MB\nmax_connections=40\n")
iniciar_pg()
servidor = psql('SELECT system_identifier::text FROM pg_control_system()', 'postgres')
RECIBO.write_text(json.dumps(dict(marca=MARCA, creado=time.strftime('%Y-%m-%dT%H:%M:%S'),
                                  proposito='DESECHABLE: revisión de UAT-010B (alcance de requerimientos por área y carrera con la desactivación). Datos 100 % ficticios. No es piloto ni instalación comercial.',
                                  directorio=str(RAIZ), port=PG, database=DB, backend_port=API, frontend_port=WEB, system_identifier=servidor, rama=RAMA, source_code_head=SOURCE_CODE_HEAD,
                                  instalado_con='Restauración de D:/KardexDevUAT010/respaldos/sembrada_uat010.dump (c0d1e2f3a4b5, UAT-010 aprobado); después migración aditiva d1e2f3a4b5c6 de UAT-010B',
                                  persistente=False, eliminacion='Desechable: detener con herramientas/control_dev.py detener y borrar D:/KardexDevUAT010B al cerrar UAT-010B',
                                  fixture=str(HERR / 'preparar_revision_uat010b.py') + ' + respaldos/sembrada_uat010.dump', demo_5195_o_5210_leidos=False,
                                  dev_uat010_5301='solo lectura del respaldo y copia de claves DPAPI de cuentas ficticias'), ensure_ascii=False, indent=1), encoding='utf-8')
psql(f"CREATE ROLE kardex_app LOGIN PASSWORD '{leer('kardex_app')}'", 'postgres')
r = subprocess.run([str(BIN / 'psql.exe'), '-h', '127.0.0.1', '-p', str(PG), '-U', 'postgres', '-d', 'postgres', '-w', '-v', 'ON_ERROR_STOP=1', '-f', str(WT / 'deploy/sql/ROLES_PRESTEP.sql')], env=env_su(), capture_output=True, stdin=subprocess.DEVNULL)
assert r.returncode == 0, 'ROLES_PRESTEP_FALLO'
psql(f'CREATE DATABASE {DB} OWNER kardex_app', 'postgres'); psql(f'REVOKE ALL ON DATABASE {DB} FROM PUBLIC', 'postgres')
r = subprocess.run([str(BIN / 'pg_restore.exe'), '-h', '127.0.0.1', '-p', str(PG), '-U', 'postgres', '-w', '-d', DB, '--exit-on-error', str(RESPALDOS / 'sembrada_uat010.dump')],
                   env=env_su(), capture_output=True, text=True, encoding='utf-8', errors='replace')
if r.returncode: raise SystemExit('RESTAURACION_FALLO: ' + ocultar(r.stderr[-400:]))
crear_recibo_ensayo()
print('CABEZA', psql('SELECT version_num FROM alembic_version'), 'ORGANIZACIONES', psql('SELECT codigo FROM tenants'), 'PERMISOS', psql('SELECT count(*) FROM permisos'),
      'REQUERIMIENTOS', psql('SELECT count(*) FROM requerimientos'))
