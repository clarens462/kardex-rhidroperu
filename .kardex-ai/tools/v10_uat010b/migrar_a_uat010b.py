"""UAT-010B: aplica la migración d1e2f3a4b5c6 (código de la rama feat/uat-010b-areas-requerimientos) a la base de ESTA instancia desechable,
que estaba en c0d1e2f3a4b5 con los datos aprobados de UAT-010, y construye el frontend. Antes guarda respaldos/historico_uat010_5bd889d.dump.
Al terminar guarda respaldos/migrada_uat010b.dump, el punto de partida de la aceptación y de la entrega."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from uat import *


def volcar(nombre):
    d = subprocess.run([str(BIN / 'pg_dump.exe'), '-h', '127.0.0.1', '-p', str(PG), '-U', 'postgres', '-w', '-Fc', '-f', str(RESPALDOS / nombre), DB], env=env_su(), capture_output=True, text=True)
    if d.returncode: raise SystemExit('RESPALDO_FALLO: ' + ocultar(d.stderr[-300:]))


assert not FASE_BASE; codigo_certificado(); iniciar_pg(); verificar_identidad()
if psql('SELECT version_num FROM alembic_version') == 'c0d1e2f3a4b5':
    volcar('historico_uat010_5bd889d.dump')
    codigo = ('from alembic.config import Config; from alembic import command; import os\nfrom sqlalchemy import create_engine\n'
              'c = Config("alembic.ini"); c.set_main_option("script_location", "migrations")\ne = create_engine(os.environ["URL_MIGRACION"])\n'
              'with e.begin() as cx:\n    c.attributes["connection"] = cx\n    command.upgrade(c, "head")\n')
    r = subprocess.run([PY, '-c', codigo], cwd=str(BACK), env=env_api() | dict(URL_MIGRACION=url_su()), capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=900, stdin=subprocess.DEVNULL)
    if r.returncode: raise SystemExit('UPGRADE_FALLO: ' + ocultar((r.stdout + r.stderr)[-500:]))
assert psql('SELECT version_num FROM alembic_version') == 'd1e2f3a4b5c6', 'CABEZA_INESPERADA'
volcar('migrada_uat010b.dump')
print('CABEZA', psql('SELECT version_num FROM alembic_version'), 'PERMISOS', psql('SELECT count(DISTINCT codigo) FROM permisos'))
b = subprocess.run(['node', 'node_modules/vite/bin/vite.js', 'build', '--config', str(VITE_CFG), '--configLoader', 'native'], cwd=str(FRONT), env=base_env(), capture_output=True, text=True, encoding='utf-8', errors='replace', stdin=subprocess.DEVNULL, timeout=900)
(LOGS / 'build.log').write_text(b.stdout + b.stderr, encoding='utf-8'); print('BUILD', b.returncode)
if b.returncode: raise SystemExit('BUILD_FALLO: ver logs/build.log')
iniciar_api(); iniciar_web(); print(dict(api=abierto(API), web=abierto(WEB)))
