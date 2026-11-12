"""UAT-010B: regresión de navegador de UAT-010 (e2e_uat010.cjs) con el código de la rama. Copia la suite de v10_uat010 con UNA sola
sustitución: FLUJO3_SOLO_AREA_DESHABILITADA comprobaba la corrección B de UAT-010 (radio «Solo usuarios de esta área» deshabilitado). UAT-010B
lo habilita por decisión del propietario, así que la aserción pasa a comprobar el comportamiento nuevo: habilitado para quien configura y
apagado por defecto. El intento 1, con la aserción antigua, se conserva en resultados/e2e_regresion_uat010_intento1.
Uso: restaurar_sembrada.py y después regresion_e2e_uat010.py <carpeta_salida>."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from uat import *

ANTIGUA = "ok('FLUJO3_SOLO_AREA_DESHABILITADA', await p.locator('.ar-radio.off input[type=radio]').isDisabled());"
NUEVA = ("ok('FLUJO3_SOLO_AREA_HABILITADA_UAT010B', await p.getByRole('radio', { name: /Solo usuarios de esta área/ }).isEnabled()"
         " && !(await p.getByRole('radio', { name: /Solo usuarios de esta área/ }).isChecked()));")
texto = (WT / '.kardex-ai/tools/v10_uat010/e2e_uat010.cjs').read_text(encoding='utf-8')
assert texto.count(ANTIGUA) == 1, 'ANCLA_NO_ENCONTRADA'
(HERR / 'e2e_uat010_regresion.cjs').write_text(texto.replace(ANTIGUA, NUEVA), encoding='utf-8', newline='\n')
exe = next(Path('C:/Users/ACER/AppData/Local/ms-playwright').glob('chromium-1248/*/chrome.exe'))
r = subprocess.run([PY, str(HERR / 'correr_e2e.py'), str(HERR / 'e2e_uat010_regresion.cjs'), sys.argv[1], f'CHROMIUM_EXE={exe.as_posix()}'], cwd=str(HERR), timeout=3600)
sys.exit(r.returncode)
