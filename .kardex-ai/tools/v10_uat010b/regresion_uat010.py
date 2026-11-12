"""UAT-010B: regresión focalizada de UAT-010 con el código de la rama. Restaura en ESTA instancia el punto de partida de la aceptación de
UAT-010 (respaldos/migrada_uat010.dump, c0d1e2f3a4b5), lo migra a d1e2f3a4b5c6 y ejecuta aceptacion_uat010.py de la carpeta v10_uat010 SIN
cambios, salvo la comprobación de la cabeza (c0d1e2f3a4b5 → d1e2f3a4b5c6). Destructiva: al final se restaura respaldos/migrada_uat010b.dump.
Resultado: resultados/API_ACEPTACION_UAT010.json (escrito por la propia suite) y resultados/REGRESION_UAT010.json."""
import json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from uat import *

ORIGEN = WT / '.kardex-ai/tools/v10_uat010'
assert not FASE_BASE; codigo_certificado(); iniciar_pg(); verificar_identidad()
for nombre in ('aceptacion_uat010.py', 'migracion_historica_uat010.py'):
    texto = (ORIGEN / nombre).read_text(encoding='utf-8')
    if nombre == 'aceptacion_uat010.py':
        ancla = "assert q('SELECT version_num FROM alembic_version') == 'c0d1e2f3a4b5'"
        assert texto.count(ancla) == 1, 'ANCLA_DE_CABEZA_NO_ENCONTRADA'
        texto = texto.replace(ancla, "assert q('SELECT version_num FROM alembic_version') == 'd1e2f3a4b5c6'  # regresión UAT-010B")
    (HERR / nombre).write_text(texto, encoding='utf-8', newline='\n')


def restaurar(dump):
    r = subprocess.run([PY, str(HERR / 'restaurar_sembrada.py'), dump], capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=3600)
    if r.returncode: raise SystemExit('RESTAURAR_FALLO: ' + ocultar((r.stdout + r.stderr)[-400:]))


restaurar('migrada_uat010.dump'); parar_api()
codigo = ('from alembic.config import Config; from alembic import command; import os\nfrom sqlalchemy import create_engine\n'
          'c = Config("alembic.ini"); c.set_main_option("script_location", "migrations")\ne = create_engine(os.environ["URL_MIGRACION"])\n'
          'with e.begin() as cx:\n    c.attributes["connection"] = cx\n    command.upgrade(c, "head")\n')
r = subprocess.run([PY, '-c', codigo], cwd=str(BACK), env=env_api() | dict(URL_MIGRACION=url_su()), capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=1800, stdin=subprocess.DEVNULL)
if r.returncode: raise SystemExit('UPGRADE_FALLO: ' + ocultar((r.stdout + r.stderr)[-500:]))
iniciar_api()
try:
    a = subprocess.run([PY, str(HERR / 'aceptacion_uat010.py')], cwd=str(HERR), capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=7200)
    total = next((l for l in a.stdout.splitlines() if l.startswith('TOTAL')), 'SIN_TOTAL')
    fallos = [l for l in a.stdout.splitlines() if l.startswith('FAIL')]
finally:
    restaurar('migrada_uat010b.dump')
salida = dict(suite='aceptacion_uat010.py', codigo='rama UAT-010B (d1e2f3a4b5c6)', total=total, fallos=fallos, salida_final=ocultar(a.stdout[-600:]))
(RAIZ / 'resultados' / 'REGRESION_UAT010.json').write_text(json.dumps(salida, ensure_ascii=False, indent=1), encoding='utf-8')
print(total); print('\n'.join(fallos))
