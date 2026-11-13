"""DEV_SEC_PROVEEDOR, paso 2 (uso único): segunda organización ficticia B completa y contraseñas nuevas; luego las dos API.
- B: área, roles ADMIN/ALMACEN/PROVEEDOR (copian las concesiones GLOBAL de los roles homónimos de A: no se inventa ningún permiso),
  almacenes propios con funciones PRINCIPAL y BOTIQUIN, módulos distintos de A (solo gre) y un proveedor propio.
- Contraseñas nuevas (DPAPI) para todas las cuentas de A y B; recibos de ensayo firmados con el JWT de esta instancia.
- API 8151 con el código certificado 740155b (D:/KardexFixUAT010B) y API 8152 con la rama corregida, ambas sobre kx_sec."""
import json, secrets, subprocess, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from uat import *

codigo_certificado(); iniciar_pg(); verificar_identidad()
assert psql("SELECT count(*) FROM tenants WHERE codigo='ORG_B_SINTETICA'") == '0', 'B_YA_EXISTE'
B = psql("INSERT INTO tenants(codigo,nombre,activo) VALUES('ORG_B_SINTETICA','Organización B ficticia',true) RETURNING id").splitlines()[0]
AREA = psql(f"INSERT INTO areas_organizacionales(tenant_id,codigo,nombre,activo) VALUES({B},'GENERAL-B','General B',true) RETURNING id").splitlines()[0]
for m in ('warehouse', 'modulos_separados', 'gre'):
    psql(f"INSERT INTO tenant_modulos(tenant_id,modulo_id,habilitado) SELECT {B},id,true FROM modulos WHERE codigo='{m}'")
psql(f"""INSERT INTO almacenes(tenant_id,codigo,nombre,activo,rol_operativo) VALUES
  ({B},'B-CENTRAL','Almacén central B (ficticio)',true,'PRINCIPAL'),({B},'B-BOTIQUIN','Botiquín B (ficticio)',true,'BOTIQUIN')""")
PROV = psql(f"INSERT INTO proveedores(razon_social,ruc,tenant_id) VALUES('PROVEEDOR B FICTICIO S.A.C.','20999999913',{B}) RETURNING id").splitlines()[0]
roles = {}
for codigo in ('ADMIN', 'ALMACEN', 'PROVEEDOR'):
    roles[codigo] = psql(f"INSERT INTO roles(tenant_id,codigo,nombre,es_sistema,activo) VALUES({B},'{codigo}','{codigo}',true,true) RETURNING id").splitlines()[0]
    psql(f"""INSERT INTO asignaciones_permiso(permiso_id,rol_id,scope_mode,activo) SELECT a.permiso_id,{roles[codigo]},'GLOBAL',a.activo FROM asignaciones_permiso a
        JOIN roles r ON r.id=a.rol_id WHERE r.tenant_id=1 AND r.codigo='{codigo}' AND a.scope_mode='GLOBAL'""")
for u, rol in (('admin.b', 'ADMIN'), ('almacen.b', 'ALMACEN'), ('proveedor.b', 'PROVEEDOR')):
    psql(f"""INSERT INTO usuarios(username,nombre,password_hash,rol,activo,tenant_id,area_organizacional_id,rol_id,proveedor_id)
        VALUES('{u}','{u} (ficticio)','pendiente','{rol}',true,{B},{AREA},{roles[rol]},{PROV if rol == 'PROVEEDOR' else 'NULL'})""")
usuarios = psql("SELECT string_agg(username, ',' ORDER BY username) FROM usuarios").split(',')
for u in usuarios: guardar(u, secrets.token_urlsafe(18))
HASH = 'import json, os, sys\nfrom app.core.security import generar_hash_password\nprint("RESULTADO=" + json.dumps({u: generar_hash_password(os.environ["PW_" + u.replace(".", "_")]) for u in sys.argv[1:]}))\n'
h = subprocess.run([PY, '-c', HASH, *usuarios], cwd=str(BACK), env=env_api() | {('PW_' + u.replace('.', '_')): leer(u) for u in usuarios}, capture_output=True, text=True, encoding='utf-8', errors='replace')
verificar_identidad()
for u, x in json.loads(next(l for l in h.stdout.splitlines() if l.startswith('RESULTADO='))[10:]).items(): psql(f"UPDATE usuarios SET password_hash='{x}' WHERE username='{u}'")
crear_recibo_ensayo()
lanzar('api_base', [PY, str(HERR / 'lanzar_api_auditada.py'), str(API_BASE)], BACK_BASE, env_api()); esperar(API_BASE, 'API_BASE', 180)
lanzar('api', [PY, str(HERR / 'lanzar_api_auditada.py'), str(API)], BACK, env_api()); esperar(API, 'API', 180)
print('B', B, 'ROLES', roles, 'USUARIOS', len(usuarios), dict(pg=abierto(PG), api_base=abierto(API_BASE), api=abierto(API)))
