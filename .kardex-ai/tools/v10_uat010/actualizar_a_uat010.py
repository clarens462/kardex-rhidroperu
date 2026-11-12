"""DEV_UAT010: aplica la migración c0d1e2f3a4b5 (código de la rama feat/uat-010-areas) a la base de ESTA instancia desechable, que estaba en
b9d0e1f2a3b4 con datos históricos, y construye el frontend certificado. Antes guarda respaldos/historico_base_329b3eb.dump."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from uat import *

assert not FASE_BASE; codigo_certificado(); iniciar_pg(); verificar_identidad()
assert (RESPALDOS / 'historico_base_329b3eb.dump').exists(), 'FALTA_RESPALDO_BASE'
if psql('SELECT version_num FROM alembic_version') != 'c0d1e2f3a4b5':
    codigo = ('from alembic.config import Config; from alembic import command; import os\nfrom sqlalchemy import create_engine\n'
              'c = Config("alembic.ini"); c.set_main_option("script_location", "migrations")\ne = create_engine(os.environ["URL_MIGRACION"])\n'
              'with e.begin() as cx:\n    c.attributes["connection"] = cx\n    command.upgrade(c, "head")\n')
    r = subprocess.run([PY, '-c', codigo], cwd=str(BACK), env=env_api() | dict(URL_MIGRACION=url_su()), capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=900, stdin=subprocess.DEVNULL)
    if r.returncode: raise SystemExit('UPGRADE_FALLO: ' + ocultar((r.stdout + r.stderr)[-500:]))
print('CABEZA', psql('SELECT version_num FROM alembic_version'), 'PERMISOS', psql('SELECT count(DISTINCT codigo) FROM permisos'))
b = subprocess.run(['node', 'node_modules/vite/bin/vite.js', 'build', '--config', str(VITE_CFG), '--configLoader', 'native'], cwd=str(FRONT), env=base_env(), capture_output=True, text=True, encoding='utf-8', errors='replace', stdin=subprocess.DEVNULL, timeout=900)
(LOGS / 'build.log').write_text(b.stdout + b.stderr, encoding='utf-8'); print('BUILD', b.returncode)
if b.returncode: raise SystemExit('BUILD_FALLO: ver logs/build.log')
iniciar_api(); iniciar_web(); print(dict(api=abierto(API), web=abierto(WEB)))
