"""DEV_UAT004: vuelve la base de esta instancia desechable al estado sembrado (respaldos/sembrada_demo.dump) para repetir pruebas o entregar
la instancia de revisión limpia. Comprueba la identidad del clúster antes de borrar nada; solo toca kardex_dev_uat004 en el puerto 55650."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from uat import *

DUMP = RESPALDOS / 'sembrada_demo.dump'
assert DUMP.exists(), 'FALTA_RESPALDO_SEMBRADO'
iniciar_pg(); verificar_identidad()
print('API_DETENIDA', parar_api())
psql(f"SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname='{DB}' AND pid<>pg_backend_pid()", 'postgres')
psql(f'DROP DATABASE {DB}', 'postgres'); psql(f'CREATE DATABASE {DB} OWNER kardex_app', 'postgres'); psql(f'REVOKE ALL ON DATABASE {DB} FROM PUBLIC', 'postgres')
r = subprocess.run([str(BIN / 'pg_restore.exe'), '-h', '127.0.0.1', '-p', str(PG), '-U', 'postgres', '-w', '-d', DB, '--exit-on-error', str(DUMP)], env=env_su(), capture_output=True, text=True, encoding='utf-8', errors='replace')
if r.returncode: raise SystemExit('RESTAURACION_FALLO: ' + ocultar(r.stderr[-300:]))
print('CABEZA', psql('SELECT version_num FROM alembic_version'), 'GRE_SIMULADAS', psql('SELECT count(*) FROM gre_simuladas'), 'MOVIMIENTOS', psql('SELECT count(*) FROM movimientos'))
iniciar_api(); print('API', abierto(API))
