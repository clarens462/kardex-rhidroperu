"""DEV_LAYOUT: ejecuta un script de Playwright pasando las contraseñas ficticias por entorno (DPAPI), sin imprimirlas.
Uso: correr.py <script.cjs> <carpeta_salida> [VAR=valor ...]"""
import subprocess, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from uat import *

PWC = 'C:/Users/ACER/AppData/Local/Temp/claude/D--proyectos-kardex-rhidroperu/03282394-c7d5-40c2-b26d-7da1de1493d1/scratchpad/uat003/pw/node_modules/playwright-core'
CHROMIUM = 'C:/Users/ACER/AppData/Local/ms-playwright/chromium-1248/chrome-win64/chrome.exe'
script, salida = sys.argv[1], sys.argv[2]; Path(salida).mkdir(parents=True, exist_ok=True)
extra = dict(a.split('=', 1) for a in sys.argv[3:])
env = base_env(PWC=PWC, CHROMIUM_EXE=CHROMIUM, BASE=extra.pop('BASE', f'http://127.0.0.1:{WEB}'), OUT=salida, AUDITOR=str(HERR / 'auditor_scroll.js'),
               **{('PW_' + u.split('.')[0].upper()): leer(u) for u in ('admin.uat', 'almacen.uat', 'hse.uat', 'proveedor.uat', 'consulta.uat', 'jefe.uat', 'contabilidad.uat')}, **extra)
r = subprocess.run(['node', script], env=env, capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=5400)
print(ocultar(r.stdout)[-30000:]); print(ocultar(r.stderr)[-3000:]); sys.exit(r.returncode)
