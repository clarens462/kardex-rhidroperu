"""DEV_LAYOUT: inicia, detiene o informa SOLO esta instancia de revisión (PG 55851, API 8181, web antes 5351, web después 5352).
Uso: python control_layout.py iniciar | detener | estado. Solo termina procesos registrados por esta instancia o con su propia línea de comando."""
import subprocess, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from uat import *

orden = sys.argv[1] if len(sys.argv) > 1 else 'estado'
if orden == 'iniciar':
    iniciar_pg(); verificar_identidad(); iniciar_api(); iniciar_web()
    if not abierto(WEB_ANTES):
        lanzar('web_antes', ['node', 'node_modules/vite/bin/vite.js', 'preview', '--config', str(HERR / 'vite.antes.config.mjs'), '--configLoader', 'native'], FRONT, base_env())
        esperar(WEB_ANTES, 'WEB_ANTES')
elif orden == 'detener':
    parar_web(); parar_proceso('web_antes', WEB_ANTES, str(HERR / 'vite.antes.config.mjs').replace('/', '\\')); parar_api(); parar_pg()
print(dict(postgres=abierto(PG), api=abierto(API), web_despues=abierto(WEB), web_antes=abierto(WEB_ANTES)))
