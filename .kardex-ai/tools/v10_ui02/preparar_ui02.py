"""DEV_UI02 (uso único): clúster nuevo (initdb) con la semilla ficticia aprobada de UAT-010B y datos sintéticos para «Elegir productos».
- 24 productos sintéticos con etiquetas de búsqueda: 1 «UI02-UNICO», 5 «UI02-CINCO» y 18 «UI02-DIECIOCHO» (con la semilla, más de 30 en total).
- La asociación ALMACEN/ALM-GEN pasa a «Solo una lista» (catálogo restringido) para que el área LOGISTICA ofrezca «Elegir productos».
- Contraseñas nuevas para admin.uat y proveedor.uat (DPAPI).
- Compila el frontend de dd8cc0d (el worktree debe estar limpio) en frontend-dist-antes y deja encendidas la API (8171) y la web de antes (5341)."""
import json, secrets, subprocess, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from uat import *

assert not PGD.exists() and not RECIBO.exists(), 'YA_EXISTE'
assert not any(abierto(p) for p in (PG, API, WEB, WEB_ANTES)), 'PUERTO_OCUPADO'
codigo_certificado()
limpio = subprocess.run(['git', '-C', str(WT), '-c', 'core.autocrlf=false', 'status', '--porcelain'], capture_output=True, text=True).stdout.strip()
assert not limpio, 'EL_WORKTREE_DEBE_ESTAR_LIMPIO_PARA_COMPILAR_EL_ANTES'
for d in (STORAGE, LOGS, RUN, RESPALDOS, RAIZ / 'secretos', SEC, RAIZ / 'resultados'): d.mkdir(parents=True, exist_ok=True)
for n in ('postgres_superuser', 'kardex_app'): guardar(n, secrets.token_urlsafe(24))
guardar('jwt', secrets.token_urlsafe(48))
pw = SEC / 'pw.tmp'; pw.write_text(leer('postgres_superuser'))
try:
    subprocess.run([str(BIN / 'initdb.exe'), '-D', str(PGD), '-U', 'postgres', '-A', 'scram-sha-256', '--pwfile', str(pw), '-E', 'UTF8', '--locale=C'], env=base_env(), check=True,
                   capture_output=True, stdin=subprocess.DEVNULL, timeout=300)
finally:
    pw.unlink(missing_ok=True)
with open(PGD / 'postgresql.conf', 'a', encoding='utf-8') as f: f.write(f"\nport={PG}\nlisten_addresses='127.0.0.1'\nshared_buffers=128MB\nmax_connections=40\n")
iniciar_pg()
servidor = psql('SELECT system_identifier::text FROM pg_control_system()', 'postgres')
RECIBO.write_text(json.dumps(dict(marca=MARCA, creado=time.strftime('%Y-%m-%dT%H:%M:%S'),
    proposito='DESECHABLE y 100 % sintética: corrección UAT-010B-UI-02 («Elegir productos»).', directorio=str(RAIZ), pgdata=str(PGD), port=PG, database=DB,
    backend_port=API, frontend_antes=WEB_ANTES, frontend_despues=WEB, system_identifier=servidor, rama=RAMA, base=SOURCE_CODE_HEAD,
    semilla='respaldos/migrada_uat010b.dump (misma huella que D:/KardexDevUAT010B/respaldos)', persistente=False,
    fixture='herramientas/preparar_ui02.py', eliminacion='Solo con autorización expresa del propietario'), ensure_ascii=False, indent=1), encoding='utf-8')
verificar_identidad()
psql(f"CREATE ROLE kardex_app LOGIN PASSWORD '{leer('kardex_app')}'", 'postgres')
r = subprocess.run([str(BIN / 'psql.exe'), '-h', '127.0.0.1', '-p', str(PG), '-U', 'postgres', '-d', 'postgres', '-w', '-v', 'ON_ERROR_STOP=1', '-f', str(WT / 'deploy/sql/ROLES_PRESTEP.sql')],
                   env=env_su(), capture_output=True, stdin=subprocess.DEVNULL)
assert r.returncode == 0, 'ROLES_PRESTEP_FALLO'
psql(f'CREATE DATABASE {DB} OWNER kardex_app', 'postgres'); psql(f'REVOKE ALL ON DATABASE {DB} FROM PUBLIC', 'postgres')
r = subprocess.run([str(BIN / 'pg_restore.exe'), '-h', '127.0.0.1', '-p', str(PG), '-U', 'postgres', '-w', '-d', DB, '--exit-on-error', str(RESPALDOS / 'migrada_uat010b.dump')],
                   env=env_su(), capture_output=True, text=True, encoding='utf-8', errors='replace')
if r.returncode: raise SystemExit('RESTAURACION_FALLO: ' + ocultar(r.stderr[-400:]))
unidad = psql("SELECT unidad FROM productos WHERE unidad IS NOT NULL ORDER BY id LIMIT 1")
filas = [('UI02-UNICO-01', 'Producto único de prueba UI02', 'MARCAUNICA')]
filas += [(f'UI02-CINCO-{i:02d}', f'Producto cinco de prueba UI02 número {i}', 'MARCACINCO') for i in range(1, 6)]
filas += [(f'UI02-DIECIOCHO-{i:02d}', f'Producto dieciocho de prueba UI02 con una descripción larga para comprobar el ajuste de línea número {i}', 'MARCADIECIOCHO') for i in range(1, 19)]
valores = ','.join(f"('{c}','{d}','{m}','{unidad}',1)" for c, d, m in filas)
psql(f"INSERT INTO productos(codigo,descripcion,marca,unidad,tenant_id) VALUES {valores}")
psql("UPDATE areas_requerimiento_almacenes x SET catalogo_abierto=false FROM areas_requerimiento r, almacenes a WHERE x.area_requerimiento_id=r.id AND x.almacen_id=a.id AND r.codigo='ALMACEN' AND a.codigo='ALM-GEN'")
for u in ('admin.uat', 'proveedor.uat'): guardar(u, secrets.token_urlsafe(18))
HASH = 'import json, os, sys\nfrom app.core.security import generar_hash_password\nprint("RESULTADO=" + json.dumps({u: generar_hash_password(os.environ["PW_" + u.replace(".", "_")]) for u in sys.argv[1:]}))\n'
h = subprocess.run([PY, '-c', HASH, 'admin.uat', 'proveedor.uat'], cwd=str(BACK), env=env_api() | {('PW_' + u.replace('.', '_')): leer(u) for u in ('admin.uat', 'proveedor.uat')},
                   capture_output=True, text=True, encoding='utf-8', errors='replace')
verificar_identidad()
for u, x in json.loads(next(l for l in h.stdout.splitlines() if l.startswith('RESULTADO='))[10:]).items(): psql(f"UPDATE usuarios SET password_hash='{x}' WHERE username='{u}'")
crear_recibo_ensayo()
print('PRODUCTOS', psql('SELECT count(*) FROM productos WHERE tenant_id=1'), 'SINTETICOS', psql("SELECT count(*) FROM productos WHERE codigo LIKE 'UI02-%'"),
      'CATALOGO_ALM_GEN', psql("SELECT catalogo_abierto FROM areas_requerimiento_almacenes x JOIN almacenes a ON a.id=x.almacen_id WHERE a.codigo='ALM-GEN'"))
b = subprocess.run(['node', 'node_modules/vite/bin/vite.js', 'build', '--config', str(HERR / 'vite.antes.config.mjs'), '--configLoader', 'native'], cwd=str(FRONT), env=base_env(),
                   capture_output=True, text=True, encoding='utf-8', errors='replace', stdin=subprocess.DEVNULL, timeout=900)
(LOGS / 'build_antes.log').write_text(b.stdout + b.stderr, encoding='utf-8'); assert b.returncode == 0, 'BUILD_ANTES_FALLO'
iniciar_api()
lanzar('web_antes', ['node', 'node_modules/vite/bin/vite.js', 'preview', '--config', str(HERR / 'vite.antes.config.mjs'), '--configLoader', 'native'], FRONT, base_env())
esperar(WEB_ANTES, 'WEB_ANTES'); print(dict(pg=abierto(PG), api=abierto(API), web_antes=abierto(WEB_ANTES)))
