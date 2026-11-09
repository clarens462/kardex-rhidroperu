"""DEV_UAT004: ejecuta un script de Playwright (Edge) pasando las contraseñas ficticias por entorno (DPAPI), sin imprimirlas.
Uso: correr_e2e.py <script.cjs> <carpeta_salida> [VAR=valor ...]"""
import os, subprocess, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from uat import *

PWC = 'C:/Users/ACER/AppData/Local/Temp/claude/D--proyectos-kardex-rhidroperu/03282394-c7d5-40c2-b26d-7da1de1493d1/scratchpad/uat003/pw/node_modules/playwright-core'
script, salida = sys.argv[1], sys.argv[2]; Path(salida).mkdir(parents=True, exist_ok=True)
extra = dict(a.split('=', 1) for a in sys.argv[3:])
env = base_env(PWC=PWC, BASE=f'http://127.0.0.1:{WEB}', OUT=salida, AUDITOR=str(WT / '.kardex-ai/tools/v10_layout/auditor_scroll.js'),
               PW_ADMIN=leer('admin.uat'), PW_ALMACEN=leer('almacen.uat'), PW_CONSULTA=leer('consulta.uat'), PW_CONTABILIDAD=leer('contabilidad.uat'), PW_HSE=leer('hse.uat'), PW_PROVEEDOR=leer('proveedor.uat'), **extra)
r = subprocess.run(['node', script], env=env, capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=3000)
print(ocultar(r.stdout)[-12000:]); print(ocultar(r.stderr)[-3000:]); sys.exit(r.returncode)
