"""Chequeo de salud de la API (Docker HEALTHCHECK): la API responde (401 sin credenciales) y la base acepta consultas. Sin secretos en la salida."""
from pathlib import Path
import os, sys, urllib.error, urllib.request
sys.path.insert(0, str(Path(__file__).resolve().parent))
from comun import conectar, BASE

try:
    urllib.request.urlopen(f"http://127.0.0.1:{os.environ.get('KARDEX_DEMO_API_PUERTO', '8020')}/api/almacenes/operativos", timeout=5)
    sys.exit('API_SIN_AUTENTICACION')        # una ruta protegida nunca debe responder 200 sin token
except urllib.error.HTTPError as e:
    if e.code != 401:
        sys.exit(f'API_{e.code}')
except Exception:
    sys.exit('API_NO_RESPONDE')
try:
    with conectar(BASE, 'kardex_app') as c:
        c.execute('SELECT 1').fetchone()
except Exception:
    sys.exit('BASE_NO_RESPONDE')
print('OK')
