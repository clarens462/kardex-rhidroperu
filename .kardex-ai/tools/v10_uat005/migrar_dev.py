"""DEV_UAT005: respalda la base desechable (respaldos/pre_uat005.dump) y la lleva a la cabeza de la rama con Alembic. Comprueba la identidad del
clúster antes; solo toca kardex_dev_uat005 en 55660. Detiene la API para que no sirva código nuevo sobre el esquema anterior."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from uat import *

iniciar_pg(); verificar_identidad(); print('API_DETENIDA', parar_api())
RESPALDOS.mkdir(exist_ok=True); dump = RESPALDOS / 'pre_uat005.dump'
d = subprocess.run([str(BIN / 'pg_dump.exe'), '-h', '127.0.0.1', '-p', str(PG), '-U', 'postgres', '-w', '-Fc', '-f', str(dump), DB], env=env_su(), capture_output=True, text=True)
if d.returncode: raise SystemExit('RESPALDO_FALLO: ' + d.stderr[-200:])
codigo = ('from alembic.config import Config; from alembic import command; import os\nfrom sqlalchemy import create_engine\n'
          'c = Config("alembic.ini"); c.set_main_option("script_location", "migrations")\ne = create_engine(os.environ["URL_MIGRACION"])\n'
          'with e.begin() as cx:\n    c.attributes["connection"] = cx\n    command.upgrade(c, "head")\n')
r = subprocess.run([PY, '-c', codigo], cwd=str(BACK), env=env_api() | dict(URL_MIGRACION=url_su()), capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=600, stdin=subprocess.DEVNULL)
print(ocultar((r.stdout + r.stderr)[-300:]))
if r.returncode: raise SystemExit('MIGRACION_FALLO')
print('CABEZA', psql('SELECT version_num FROM alembic_version'), 'PERMISOS', psql('SELECT count(DISTINCT codigo) FROM permisos'))
