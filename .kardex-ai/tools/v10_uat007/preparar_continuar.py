"""DEV_UAT007: continúa preparar_uat.py tras initdb cuando el arranque de PostgreSQL expiró (mismo procedimiento, sin crear otro clúster).
Exige el clúster recién creado sin RECEIPT.json y sin bases de la aplicación."""
import json, secrets, subprocess, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from uat import *

assert PGD.exists() and not RECIBO.exists(), 'ESTADO_NO_ESPERADO'
iniciar_pg()
servidor = psql('SELECT system_identifier::text FROM pg_control_system()', 'postgres')
RECIBO.write_text(json.dumps(dict(marca=MARCA, creado=time.strftime('%Y-%m-%dT%H:%M:%S'), proposito='DESECHABLE: revisión de UAT-007 (aprobación interna configurable por empresa) antes de OWNER_UAT. Datos 100 % ficticios. No es piloto ni instalación comercial.',
                                  directorio=str(RAIZ), port=PG, database=DB, backend_port=API, frontend_port=WEB, system_identifier=servidor, rama=RAMA, source_code_head=SOURCE_CODE_HEAD, instalado_con='dc6c383 (UAT-005) y migrado a UAT-007',
                                  persistente=False, eliminacion='Desechable: detener con herramientas/control_dev.py detener y borrar D:/KardexDevUAT007 al cerrar UAT-007',
                                  fixture=str(HERR / 'preparar_uat.py') + ' + sembrar_uat.py', demo_5195_o_5210_leidos=False), ensure_ascii=False, indent=1), encoding='utf-8')
psql(f"CREATE ROLE kardex_app LOGIN PASSWORD '{leer('kardex_app')}'", 'postgres')
r = subprocess.run([str(BIN / 'psql.exe'), '-h', '127.0.0.1', '-p', str(PG), '-U', 'postgres', '-d', 'postgres', '-w', '-v', 'ON_ERROR_STOP=1', '-f', str(WT / 'deploy/sql/ROLES_PRESTEP.sql')], env=env_su(), capture_output=True, stdin=subprocess.DEVNULL)
assert r.returncode == 0, 'ROLES_PRESTEP_FALLO'
instalar_base()
crear_recibo_ensayo()
print('CABEZA', psql('SELECT version_num FROM alembic_version'), 'ORGANIZACIONES', psql('SELECT codigo FROM tenants'), 'PERMISOS', psql('SELECT count(*) FROM permisos'))
if FASE_BASE: raise SystemExit(0)  # fase de históricos: solo base y API; el frontend se construye con el código de UAT-007
b = subprocess.run(['node', 'node_modules/vite/bin/vite.js', 'build', '--config', str(VITE_CFG), '--configLoader', 'native'], cwd=str(FRONT), env=base_env(), capture_output=True, text=True, encoding='utf-8', errors='replace', stdin=subprocess.DEVNULL, timeout=600)
(LOGS / 'build.log').write_text(b.stdout + b.stderr, encoding='utf-8')
print('BUILD', b.returncode)
if b.returncode: raise SystemExit('BUILD_FALLO: ver logs/build.log')
