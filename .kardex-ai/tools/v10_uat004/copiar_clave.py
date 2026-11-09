"""DEV_UAT004: copia al portapapeles la contraseña de un usuario FICTICIO de esta instancia (descifrada con DPAPI de tu usuario de Windows).
No la imprime ni la escribe en disco. Uso: copiar_clave.py admin.uat | almacen.uat | consulta.uat"""
import subprocess, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from uat import leer, SEC

usuario = sys.argv[1] if len(sys.argv) > 1 else 'admin.uat'
permitidos = sorted(p.stem for p in SEC.glob('*.uat.dpapi'))
if usuario not in permitidos:
    raise SystemExit(f'USUARIO_NO_DISPONIBLE: {usuario}. Disponibles: {", ".join(permitidos)}')
subprocess.run(['clip'], input=leer(usuario).encode('utf-16-le'), check=True)
print(f'Contraseña de {usuario} copiada al portapapeles. Pégala en el inicio de sesión de http://127.0.0.1:5250.')
