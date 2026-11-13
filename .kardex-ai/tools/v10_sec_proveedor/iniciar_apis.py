"""DEV_SEC_PROVEEDOR: inicia PostgreSQL y las dos API (8151 = 740155b certificado, 8152 = rama corregida) sobre kx_sec. Sin recibo de ensayo:
con dos organizaciones el ensayo de GRE queda cerrado por diseño."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from uat import *
codigo_certificado(); iniciar_pg(); verificar_identidad()
if not abierto(API_BASE): lanzar('api_base', [PY, str(HERR / 'lanzar_api_auditada.py'), str(API_BASE)], BACK_BASE, env_api())
esperar(API_BASE, 'API_BASE', 180)
if not abierto(API): lanzar('api', [PY, str(HERR / 'lanzar_api_auditada.py'), str(API)], BACK, env_api())
esperar(API, 'API', 180)
print('ORGANIZACIONES', psql("SELECT string_agg(id||':'||codigo, ',') FROM tenants"), dict(pg=abierto(PG), api_base=abierto(API_BASE), api=abierto(API)))
