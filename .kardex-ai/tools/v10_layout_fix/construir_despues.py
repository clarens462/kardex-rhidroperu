"""DEV_LAYOUT: compila el frontend de la rama (después) en frontend-dist-despues y lo sirve en 5352 (reinicia solo la web de esta instancia)."""
import subprocess, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from uat import *

codigo_certificado()
if abierto(WEB): parar_web()
b = subprocess.run(['node', 'node_modules/vite/bin/vite.js', 'build', '--config', str(VITE_CFG), '--configLoader', 'native'], cwd=str(FRONT), env=base_env(),
                   capture_output=True, text=True, encoding='utf-8', errors='replace', stdin=subprocess.DEVNULL, timeout=900)
(LOGS / 'build_despues.log').write_text(b.stdout + b.stderr, encoding='utf-8'); assert b.returncode == 0, 'BUILD_DESPUES_FALLO'
iniciar_api(); iniciar_web(); print(dict(api=abierto(API), web=abierto(WEB)))
