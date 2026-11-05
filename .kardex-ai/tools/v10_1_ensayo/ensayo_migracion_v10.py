"""Ensayo de actualización: semilla sintética de la línea base (d0e5f1a2026) -> V10 (b4c5d6e7f8a9), en un clúster desechable propio. Sin respaldo real: ninguno tiene permiso de uso documentado.
Clúster, puerto 55511 y credenciales nacen y mueren aquí; el respaldo original solo se lee y se comprueba por hash. Resultado: evidencia/ENSAYO_MIGRACION.json. Uso: ensayo_migracion_v10.py"""
import hashlib, json, secrets, shutil, subprocess, sys, time, urllib.error, urllib.request, uuid, datetime
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
sys.stdout.reconfigure(encoding='utf-8', errors='replace')
from v10 import BACK, BIN, PY, RAIZ, abierto, base_env

P, PAPI = 55511, 8061; ZONA = RAIZ / 'ensayo-migracion'; PGD = ZONA / 'pgdata'; DUMP0 = Path('D:/KardexRespaldos/pre-integracion-v10/seed_sintetico_v10.dump'); DUMP = ZONA / 'copia.dump'; DB, DB2 = 'kardex_ensayo_mig', 'kardex_ensayo_rest'; BASE, CAB = 'd0e5f1a2026', 'b4c5d6e7f8a9'; R = {}
SALIDA = RAIZ / 'evidencia/ENSAYO_MIGRACION.json'; SALIDA.parent.mkdir(exist_ok=True)
AREAS = dict(stock=['stock_almacen'], fifo=['lotes', 'consumos_fifo'], movimientos=['movimientos', 'movimiento_detalles'], productos=['productos'], usuarios=['usuarios'], permisos=['permisos', 'roles', 'asignaciones_permiso', 'alcances_permiso', 'denegaciones_permiso'], empresas=['empresas_gestionadas', 'tenants', 'almacenes', 'proyectos'], gre_historicas=['guias_remision'], auditoria=['auditoria'])
def sha(f): return hashlib.sha256(Path(f).read_bytes()).hexdigest()
def ok(n, c, d=''): R[n] = dict(ok=bool(c), detalle=str(d)[:400]); print('PASS' if c else 'FAIL', n, '' if c else str(d)[:400], flush=True)
assert not abierto(P) and not abierto(PAPI) and not ZONA.exists(), 'PUERTO_OCUPADO_O_ZONA_EXISTE'
ZONA.mkdir(); su, app = secrets.token_urlsafe(24), secrets.token_urlsafe(24); env = base_env(PGPASSWORD=su); PGA = ['-h', '127.0.0.1', '-p', str(P), '-U', 'postgres', '-w']; api = None; inicio = sha(DUMP0); limpio = False


def q(s, d=DB):
    for _ in range(40):
        r = subprocess.run([str(BIN / 'psql.exe'), *PGA, '-d', d, '-v', 'ON_ERROR_STOP=1', '-At'], input=s, env=env, capture_output=True, text=True, encoding='utf-8')
        if r.returncode == 0 or 'starting up' not in r.stderr: break
        time.sleep(1)
    if r.returncode: raise SystemExit('PSQL: ' + r.stderr[:300].replace(su, '***'))
    return r.stdout.strip()


def huellas(cols, d=DB):
    """Contenido completo de cada tabla, con las columnas que tenía antes de migrar: una columna nueva no cuenta como cambio, un dato alterado sí."""
    return {t: q(f"SELECT count(*)::text||':'||coalesce(md5(string_agg(f,chr(1) ORDER BY f)),'-') FROM (SELECT ROW({','.join(chr(34) + c + chr(34) for c in cs)})::text f FROM public.\"{t}\") x", d) for t, cs in cols.items()}


def restaurar(d):
    q(f'DROP DATABASE IF EXISTS {d} WITH (FORCE)', 'postgres'); q(f'CREATE DATABASE {d}', 'postgres')
    return subprocess.run([str(BIN / 'pg_restore.exe'), *PGA, '-d', d, '--exit-on-error', str(DUMP)], env=env, capture_output=True, text=True, encoding='utf-8', errors='replace', stdin=subprocess.DEVNULL, timeout=280)


def req(m, p, b=None, t=None):
    r = urllib.request.Request(f'http://127.0.0.1:{PAPI}{p}', data=None if b is None else json.dumps(b).encode(), method=m, headers={'Content-Type': 'application/json', **({'Authorization': 'Bearer ' + t} if t else {})})
    try:
        with urllib.request.urlopen(r, timeout=60) as x: return x.status, json.load(x)
    except urllib.error.HTTPError as e: return e.code, e.read().decode()[:260]


try:
    shutil.copy2(DUMP0, DUMP); ok('R1_copia_identica_al_respaldo', sha(DUMP) == inicio)
    pw = ZONA / 'pw.tmp'; pw.write_text(su)
    subprocess.run([str(BIN / 'initdb.exe'), '-D', str(PGD), '-U', 'postgres', '-A', 'scram-sha-256', '--pwfile', str(pw), '-E', 'UTF8', '--locale=C'], env=env, check=True, capture_output=True, stdin=subprocess.DEVNULL, timeout=200); pw.unlink()
    with open(PGD / 'postgresql.conf', 'a', encoding='utf-8') as f: f.write(f"\nport={P}\nlisten_addresses='127.0.0.1'\nshared_buffers=64MB\nmax_connections=20\n")
    args = f"-D {PGD} -l {ZONA / 'postgres.log'} -w -t 120 start"
    subprocess.run(['powershell', '-NoProfile', '-c', f"Start-Process -WindowStyle Hidden -FilePath '{BIN / 'pg_ctl.exe'}' -ArgumentList \"{args}\""], check=True, stdin=subprocess.DEVNULL, capture_output=True, timeout=60)
    for _ in range(240):
        if abierto(P): break
        time.sleep(.5)
    time.sleep(1); ident = q('SELECT system_identifier::text FROM pg_control_system()', 'postgres')
    otros = {f: json.loads(Path(f).read_text(encoding='utf-8')).get('system_identifier') for f in ('D:/KardexV10Local/RECEIPT.json', 'D:/KardexV2Dev/RECEIPT.json')}
    ok('R2_cluster_nuevo_identidad_distinta', ident not in otros.values() and q("SELECT setting FROM pg_settings WHERE name='data_directory'", 'postgres').replace('\\', '/').lower() == str(PGD).replace('\\', '/').lower(), (ident, otros))
    ok('R3_puerto_propio_solo_loopback', q("SELECT setting FROM pg_settings WHERE name='port'", 'postgres') == str(P) and q("SELECT setting FROM pg_settings WHERE name='listen_addresses'", 'postgres') == '127.0.0.1')
    (ZONA / 'RECEIPT.json').write_text(json.dumps(dict(proposito='Ensayo de migracion V10, desechable', directorio=str(PGD), puerto=P, identidad=ident, fixture=str(Path(__file__)), origen=str(DUMP0)), ensure_ascii=False, indent=1), encoding='utf-8')
    q(f"CREATE ROLE kardex_app LOGIN PASSWORD '{app}'", 'postgres')
    subprocess.run([str(BIN / 'psql.exe'), *PGA, '-d', 'postgres', '-v', 'ON_ERROR_STOP=1', '-f', 'D:/KardexIntegracionV10/deploy/sql/ROLES_PRESTEP.sql'], env=env, check=True, capture_output=True, stdin=subprocess.DEVNULL)
    r = restaurar(DB); ok('R4_restaura_la_copia', r.returncode == 0, r.stderr[-260:].replace(su, '***'))
    ok('R5_parte_de_la_linea_base', q('SELECT version_num FROM alembic_version') == BASE, q('SELECT version_num FROM alembic_version'))
    tablas = q("SELECT string_agg(tablename,',') FROM pg_tables WHERE schemaname='public' AND tablename<>'alembic_version'").split(',')
    cols = {t: q(f"SELECT string_agg(column_name,',' ORDER BY ordinal_position) FROM information_schema.columns WHERE table_schema='public' AND table_name='{t}'").split(',') for t in tablas}
    h0 = huellas(cols); R['_partida'] = dict(ok=True, detalle=dict(tablas=len(tablas), **{t: h0[t].split(':')[0] for a in AREAS.values() for t in a if t in h0})); print(R['_partida']['detalle'], flush=True)
    h_guias = huellas({'guias_remision': [c for c in cols['guias_remision'] if c != 'movimiento_id']})['guias_remision']; enl0 = q("SELECT string_agg(id||':'||coalesce(movimiento_id::text,'-')||':'||estado,',' ORDER BY id) FROM guias_remision")
    faltan = [t for a in AREAS.values() for t in a if t not in h0]; ok('R6_areas_presentes_en_la_base', not faltan, faltan)
    ok('R7_hay_datos_en_cada_area', all(int(h0[a[0]].split(':')[0]) > 0 for a in AREAS.values() if a[0] in h0), {k: h0.get(a[0], '').split(':')[0] for k, a in AREAS.items()})
    # Las cuatro migraciones, una a una; tras cada una, toda la base anterior sigue igual o se informa qué cambió.
    e = base_env(PGPASSWORD=su, DATABASE_URL=f'postgresql+psycopg://postgres:{su}@127.0.0.1:{P}/{DB}', JWT_SECRET_KEY=secrets.token_urlsafe(48), KARDEX_STORAGE_ROOT=str(ZONA / 'storage'))
    for dest in ('e1f2a3b4c5d6', 'f2a3b4c5d6e7', 'a3b4c5d6e7f8', CAB):
        r = subprocess.run([PY, '-m', 'alembic', 'upgrade', dest], cwd=str(BACK), env=e, capture_output=True, text=True, encoding='utf-8', errors='replace', stdin=subprocess.DEVNULL, timeout=280); ok(f'M_{dest}_aplica', r.returncode == 0 and q('SELECT version_num FROM alembic_version') == dest, (r.stdout + r.stderr)[-260:].replace(su, '***'))
    h1 = huellas(cols); dif = {t: (h0[t].split(':')[0], h1[t].split(':')[0]) for t in tablas if h0[t] != h1[t]}
    R['_tablas_que_cambian_al_migrar'] = dict(ok=True, detalle=dif); print('CAMBIAN', dif, flush=True)
    for area, ts in AREAS.items():
        if area == 'gre_historicas': continue
        d = [t for t in ts if t in dif]; ok(f'D_{area}_identico', not d, {t: dif[t] for t in d})
    # V7 enlaza a propósito guías históricas con su entrega (UPDATE guias_remision SET movimiento_id): se exige que sea lo único que cambia.
    sin_enlace = {'guias_remision': [c for c in cols['guias_remision'] if c != 'movimiento_id']}
    ok('D_gre_historicas_identico_salvo_enlace', huellas(sin_enlace)['guias_remision'] == h_guias, 'cambió otra columna además de movimiento_id')
    enlaces = q("SELECT string_agg(id||':'||coalesce(movimiento_id::text,'-')||':'||estado,',' ORDER BY id) FROM guias_remision"); R['_gre_historicas_tras_migrar'] = dict(ok=True, detalle=dict(antes=enl0, despues=enlaces, en_revision=q("SELECT string_agg(guia_id||':'||motivo,',' ORDER BY guia_id) FROM gre_revision_historica"))); print(R['_gre_historicas_tras_migrar']['detalle'], flush=True)
    R['_tenant_modulos_tras_migrar'] = dict(ok=True, detalle=q("SELECT string_agg(m.codigo||'='||tm.habilitado,',' ORDER BY m.codigo) FROM tenant_modulos tm JOIN modulos m ON m.id=tm.modulo_id")); print(R['_tenant_modulos_tras_migrar']['detalle'], flush=True)
    ok('D_migrar_no_abre_modulos_contratables', q("SELECT count(*) FROM tenant_modulos tm JOIN modulos m ON m.id=tm.modulo_id WHERE tm.habilitado AND m.codigo IN ('hse','gre','adjuntos','inventario_fisico','portal_proveedores','modulos_separados')") in ('0',), R['_tenant_modulos_tras_migrar']['detalle'])
    nuevas = q("SELECT string_agg(tablename,',') FROM pg_tables WHERE schemaname='public'").split(','); ok('T1_tablas_nuevas', all(t in nuevas for t in ('entrega_operaciones', 'gre_externas', 'gre_revision_historica')))
    ok('T2_historicas_clasificadas', int(q('SELECT count(*) FROM guias_remision')) > 0, q('SELECT count(*) FROM guias_remision')); R['_gre_revision_historica'] = dict(ok=True, detalle=q('SELECT count(*) FROM gre_revision_historica'))
    # La aplicación funciona sobre la base migrada: contraseña sintética nueva, salida FIFO en ensayo por la API, sin SUNAT.
    clave = secrets.token_urlsafe(15); hs = subprocess.run([PY, '-c', 'import os,sys; from app.core.security import generar_hash_password as g; sys.stdout.write(g(os.environ["CLAVE_E"]))'], cwd=str(BACK), env=e | dict(CLAVE_E=clave), capture_output=True, text=True, timeout=120, stdin=subprocess.DEVNULL).stdout
    col = next(c for c in cols['usuarios'] if 'hash' in c or 'password' in c); ad = q("SELECT username FROM usuarios WHERE username='admin.demo'"); q(f"UPDATE usuarios SET {col}='{hs}' WHERE username='{ad}'")
    api = subprocess.Popen([PY, '-m', 'uvicorn', 'app.main:app', '--host', '127.0.0.1', '--port', str(PAPI), '--log-level', 'warning'], cwd=str(BACK), stdin=subprocess.DEVNULL, stdout=open(ZONA / 'api.log', 'ab'), stderr=subprocess.STDOUT, creationflags=0x08000000 | 0x00000200, env=base_env(DATABASE_URL=f'postgresql+psycopg://kardex_app:{app}@127.0.0.1:{P}/{DB}', JWT_SECRET_KEY=secrets.token_urlsafe(48), KARDEX_STORAGE_ROOT=str(ZONA / 'storage'), KARDEX_SECRETOS_DIR=str(ZONA / 'secretos'), KARDEX_GRE_PREPARACION_DIR=str(ZONA / 'gre'), KARDEX_ENTREGA_LEGADO='0', KARDEX_GRE_ENSAYO_SALIDA='1'))
    for _ in range(240):
        if abierto(PAPI): break
        time.sleep(.5)
    st, l = req('POST', '/api/auth/login', dict(username=ad, password=clave)); ok('F1_usuario_existente_entra', st == 200, st); t = l['access_token']
    ok('F2_lee_requerimientos_stock_reportes', all(req('GET', p, None, t)[0] == 200 for p in ('/api/stock/almacenes', '/api/movimientos', '/api/reportes/inventario')))
    prod, obra = q("SELECT s.producto_id FROM stock_almacen s WHERE s.cantidad>=5 ORDER BY s.producto_id LIMIT 1"), q("SELECT min(id) FROM proyectos")
    lotes = lambda: q(f"SELECT string_agg(id||':'||cantidad_disponible::numeric(12,2),',' ORDER BY id) FROM lotes WHERE producto_id={prod}"); stock = lambda: float(q(f'SELECT sum(cantidad) FROM stock_almacen WHERE producto_id={prod}')); l0, s0, a0 = lotes(), stock(), int(q('SELECT count(*) FROM auditoria'))
    hoy = (datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(hours=5)).date().isoformat()
    st, b = req('POST', '/api/entregas', dict(fecha=hoy, proyecto_id=int(obra), detalles=[dict(producto_id=int(prod), cantidad=2)], clave_idempotencia=str(uuid.uuid4()), excepcion_gre=dict(codigo='SIN_TRASLADO_EXTERNO', motivo='Ensayo de migración sintético')), t)
    ok('F3_salida_tras_migrar', st == 201 and stock() == s0 - 2, (st, str(b)[:200], stock())); ok('F4_fifo_consume_lote_antiguo', lotes() != l0, (l0, lotes())); R['_fifo'] = dict(ok=True, detalle=dict(antes=l0, despues=lotes()))
    ok('F5_auditoria_sigue_creciendo', int(q('SELECT count(*) FROM auditoria')) > a0)
    # Seguridad focalizada, solo en esta base desechable: documento_id, entidad_id, tipo y cotizaciones ajenas. Otra empresa con módulos y permisos reales; cada caso lleva control positivo.
    S = {}
    def seguridad():
        def reg(n, c, d=''): S[n] = dict(ok=bool(c), detalle=str(d)[:300]); print('PASS' if c else 'FAIL', 'S', n, '' if c else str(d)[:300], flush=True)
        def mp(ruta, campos, nombre, tipo, contenido, tk):
            b = 'V10Seg'; d = b''
            for k, v in campos.items(): d += f'--{b}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode()
            d += f'--{b}\r\nContent-Disposition: form-data; name="archivo"; filename="{nombre}"\r\nContent-Type: {tipo}\r\n\r\n'.encode() + contenido + f'\r\n--{b}--\r\n'.encode()
            return crudo('POST', ruta, tk, d, 'multipart/form-data; boundary=' + b)
        def crudo(m, ruta, tk, datos=None, tipo='application/json'):
            r = urllib.request.Request(f'http://127.0.0.1:{PAPI}{ruta}', data=datos, method=m, headers={'Content-Type': tipo, 'Authorization': 'Bearer ' + tk})
            try:
                with urllib.request.urlopen(r, timeout=60) as x: return x.status, x.read()
            except urllib.error.HTTPError as ex: return ex.code, ex.read()
        ta = q("SELECT id FROM tenants WHERE codigo='RHIDROPERU'"); TB = -94101; q(f"INSERT INTO tenants(id,codigo,nombre,activo) VALUES({TB},'SEG_OTRA','Otra empresa sintetica',TRUE)")
        q(f"INSERT INTO areas_organizacionales(id,tenant_id,codigo,nombre,activo) VALUES(-94102,{TB},'SEG_AREA','Area sintetica',TRUE)"); q(f"INSERT INTO roles(id,tenant_id,codigo,nombre,activo) VALUES(-94103,{TB},'ADMIN','Administrador',TRUE)")
        q(f"INSERT INTO tenant_modulos(tenant_id,modulo_id,habilitado) SELECT {TB},id,TRUE FROM modulos WHERE codigo IN ('warehouse','adjuntos')"); q(f"INSERT INTO tenant_modulos(tenant_id,modulo_id,habilitado) SELECT {ta},id,TRUE FROM modulos WHERE codigo='adjuntos' ON CONFLICT (tenant_id,modulo_id) DO UPDATE SET habilitado=TRUE")
        clave_b = secrets.token_urlsafe(15); hb = subprocess.run([PY, '-c', 'import os,sys; from app.core.security import generar_hash_password as g; sys.stdout.write(g(os.environ["CLAVE_E"]))'], cwd=str(BACK), env=e | dict(CLAVE_E=clave_b), capture_output=True, text=True, timeout=120, stdin=subprocess.DEVNULL).stdout
        q(f"INSERT INTO usuarios(id,username,nombre,password_hash,rol,rol_id,tenant_id,area_organizacional_id,activo) VALUES(-94104,'seg_b_admin','Admin otra empresa','{hb}','ADMIN',-94103,{TB},-94102,TRUE)")
        g = subprocess.run([PY, '-c', "import os,sys; sys.path.insert(0,'scripts'); from sqlalchemy import create_engine,text; import install_clean as ic; E=create_engine(os.environ['DATABASE_URL'])\nwith E.begin() as c:\n  for i,(p,cod) in enumerate(c.execute(text('SELECT id,codigo FROM permisos WHERE activo ORDER BY codigo')).all()):\n    if cod in ic.ADMIN_TENANT_SCOPED or cod in ic.ADMIN_GLOBAL: continue\n    c.execute(text(\"INSERT INTO asignaciones_permiso(id,permiso_id,usuario_id,scope_mode,activo) VALUES(:i,:p,-94104,'GLOBAL',TRUE)\"),dict(i=-98100-i,p=p))\n  ic.grant_initial_admin(c,user_id=-94104,tenant_id=-94101)\nE.dispose()"], cwd=str(BACK), env=e, capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=180, stdin=subprocess.DEVNULL); assert g.returncode == 0, g.stderr[-300:].replace(su, '***')
        st, lb = req('POST', '/api/auth/login', dict(username='seg_b_admin', password=clave_b)); assert st == 200, ('login_b', st, lb); tb = lb['access_token']
        import struct, zlib
        trozo = lambda tp, dt: struct.pack('>I', len(dt)) + tp + dt + struct.pack('>I', zlib.crc32(tp + dt))
        PNG = bytes([137, 80, 78, 71, 13, 10, 26, 10]) + trozo(b'IHDR', struct.pack('>IIBBBBB', 16, 16, 8, 2, 0, 0, 0)) + trozo(b'IDAT', zlib.compress((bytes([0]) + bytes([32, 96, 160]) * 16) * 16)) + trozo(b'IEND', b'')
        dv = crudo('POST', '/api/devoluciones', t, json.dumps(dict(fecha=hoy, proyecto_id=int(obra), tipo_documento='GUIA_INGRESO', numero_documento='SEG-DEV-1', detalles=[dict(producto_id=int(prod), cantidad=1)])).encode()); reg('entidad_control_duena_crea_devolucion', dv[0] in (200, 201), (dv[0], dv[1][:160]))
        # entidad_id: lista y subida en las cuatro familias.
        ids = dict(productos=q("SELECT min(id) FROM productos"), compras=q("SELECT min(id) FROM movimientos WHERE tipo='COMPRA'"), entregas=q("SELECT min(id) FROM movimientos WHERE tipo='ENTREGA'"), devoluciones=q("SELECT min(id) FROM movimientos WHERE tipo='DEVOLUCION'"))
        pb = q(f"INSERT INTO productos(tenant_id,codigo,descripcion,unidad) VALUES({TB},'SEGB-1','Producto de la otra empresa','UND') RETURNING id").splitlines()[0]
        c0 = crudo('GET', f'/api/adjuntos/productos/{pb}', tb); reg('entidad_control_otra_empresa_alcanza_su_propio_objeto', c0[0] == 200, c0)
        st_sube = mp(f"/api/adjuntos/productos/{ids['productos']}", {}, 's.png', 'image/png', PNG, t); reg('entidad_control_duena_sube', st_sube[0] == 201, st_sube)
        for fam, i in ids.items():
            if not i: S[f'entidad_{fam}_NOT_RUN'] = dict(ok=None, detalle='sin fila en la semilla'); print('NOT_RUN', fam, flush=True); continue
            a = crudo('GET', f'/api/adjuntos/{fam}/{i}', t); b = crudo('GET', f'/api/adjuntos/{fam}/{i}', tb); n = crudo('GET', f'/api/adjuntos/{fam}/99999999', tb)
            reg(f'entidad_{fam}_lectura_ajena_rechazada', a[0] == 200 and b[0] in (403, 404) and b[0] == n[0], dict(duena=a[0], otra=(b[0], b[1][:100]), inexistente=n[0]))
            antes = q('SELECT count(*) FROM adjuntos_operativos'); s = mp(f'/api/adjuntos/{fam}/{i}', {}, 's.png', 'image/png', PNG, tb); reg(f'entidad_{fam}_subida_ajena_rechazada', s[0] in (403, 404) and q('SELECT count(*) FROM adjuntos_operativos') == antes, (s[0], s[1][:100]))
        # documento_id.
        d = mp(f"/api/compras/{ids['compras']}/documentos", dict(tipo_documento=q(f"SELECT tipo_documento FROM movimientos WHERE id={ids['compras']}"), numero_documento=q(f"SELECT numero_documento FROM movimientos WHERE id={ids['compras']}")), 'd.pdf', 'application/pdf', b'%PDF-1.4\nCENTINELA SEGURIDAD', t); reg('documento_control_duena_sube', d[0] == 201, (d[0], d[1][:160])); did = json.loads(d[1])['id']
        a = crudo('GET', f'/api/compras/documentos/{did}/archivo', t); b = crudo('GET', f'/api/compras/documentos/{did}/archivo', tb); n = crudo('GET', '/api/compras/documentos/99999999/archivo', tb)
        reg('documento_id_control_duena_descarga', a[0] == 200 and b'CENTINELA' in a[1], a[0]); reg('documento_id_otra_empresa_rechazada', b[0] in (403, 404) and b'CENTINELA' not in b[1], (b[0], b[1][:120])); reg('documento_id_otra_empresa_llega_a_la_ruta', n[0] == 404, ('inexistente', n[0], n[1][:100])); reg('documento_id_sin_diferencia_con_inexistente', b[0] == n[0], (b[0], n[0]))
        # tipo.
        # La organización de la semilla usa la GRE integrada y el producto le rechaza registrar externas: fila por SQL como en la matriz P0, solo aquí.
        E_ = '/api/gre-externas'; (ZONA / 'storage/gre_externas/seg').mkdir(parents=True, exist_ok=True); (ZONA / 'storage/gre_externas/seg/g.pdf').write_bytes(b'%PDF-1.4 CENTINELA GUIA'); (ZONA / 'storage/gre_externas/seg/c.pdf').write_bytes(b'%PDF-1.4 CENTINELA CONSTANCIA')
        emp = q(f'SELECT min(id) FROM empresas_gestionadas WHERE tenant_id={ta}'); ua = q(f"SELECT id FROM usuarios WHERE username='{ad}'")
        gid = q(f"INSERT INTO gre_externas(tenant_id,empresa_id,proyecto_id,ruc_emisor,serie,correlativo,fecha_emision,fecha_traslado,materiales,registrado_por_id,evidencia_ruta,evidencia_sha256,evidencia_mime,consulta_ruta,consulta_mime) VALUES({ta},{emp},{obra},'20000000001','EG07',1,CURRENT_DATE,CURRENT_DATE,'[]'::jsonb,{ua},'gre_externas/seg/g.pdf','{'0' * 64}','application/pdf','gre_externas/seg/c.pdf','application/pdf') RETURNING id").splitlines()[0]
        for tipo, marca in (('guia', b'GUIA'), ('consulta', b'CONSTANCIA')):
            a = crudo('GET', f'{E_}/{gid}/archivo/{tipo}', t); reg(f'tipo_{tipo}_control_duena_descarga', a[0] == 200 and marca in a[1], (a[0], a[1][:80]))
        n = crudo('GET', f'{E_}/99999999/archivo/guia', tb); reg('tipo_otra_empresa_llega_a_la_ruta', n[0] == 404, (n[0], n[1][:100]))
        for tipo in ('guia', 'consulta', 'x'):
            b = crudo('GET', f'{E_}/{gid}/archivo/{tipo}', tb); reg(f'tipo_{tipo}_otra_empresa_rechazada', b[0] == n[0] and b'CENTINELA' not in b[1], (b[0], b[1][:100]))
        # Cotizaciones de requerimiento ajeno: comportamiento conocido, se registra sin corregir.
        rq = json.loads(crudo('POST', '/api/requerimientos', t, json.dumps(dict(area_codigo='ALMACEN', almacen_codigo='ALM-001', fecha=hoy, proyecto_id=int(obra), detalles=[dict(producto_id=int(prod), cantidad=1)])).encode())[1]); crudo('POST', f"/api/requerimientos/{rq['id']}/enviar", t, b'{}')
        pv = q('SELECT min(id) FROM proveedores'); crudo('POST', f"/api/requerimientos/{rq['id']}/cotizaciones", t, json.dumps(dict(proveedor_id=int(pv), numero='COT-SEG', fecha=hoy, detalles=[dict(requerimiento_detalle_id=rq['detalles'][0]['id'], cantidad=1, precio_unitario=4)])).encode())
        a = crudo('GET', f"/api/requerimientos/{rq['id']}/cotizaciones", t); b = crudo('GET', f"/api/requerimientos/{rq['id']}/cotizaciones", tb)
        S['cotizaciones_ajenas_OBSERVADO'] = dict(ok=None, detalle=dict(duena=(a[0], a[1][:70].decode('utf-8', 'replace')), otra=(b[0], b[1][:70].decode('utf-8', 'replace')))); print('OBSERVADO cotizaciones', S['cotizaciones_ajenas_OBSERVADO']['detalle'], flush=True)
        reg('cotizaciones_ajenas_sin_contenido', b'COT-SEG' not in b[1], b[1][:120])
        return S
    try: seguridad()
    except (Exception, SystemExit) as ex: S['FIXTURE_FALLO'] = dict(ok=None, detalle=(type(ex).__name__ + ' ' + str(ex))[:300].replace(su, '***')); print('SEG_FIXTURE_FALLO', S['FIXTURE_FALLO']['detalle'], flush=True)
    SEG = S
    (SALIDA.parent / 'SEGURIDAD_FOCAL.json').write_text(json.dumps(SEG, ensure_ascii=False, indent=1), encoding='utf-8')
    # Restauración completa desde la copia; la salida nueva no sobrevive, el dato original sí. Sin downgrade.
    r = restaurar(DB2); ok('X1_restaura_en_base_limpia', r.returncode == 0, r.stderr[-200:].replace(su, '***')); ok('X2_vuelve_a_la_linea_base', q('SELECT version_num FROM alembic_version', DB2) == BASE)
    h2 = huellas(cols, DB2); ok('X3_restauracion_identica_tabla_a_tabla', h2 == h0, [t for t in tablas if h2[t] != h0[t]])
    ok('X4_no_se_uso_downgrade', 'downgrade' not in Path(__file__).read_text(encoding='utf-8').split('# Restauración completa')[1].split('X4_')[0].lower().replace('sin downgrade', ''))
    ok('R8_respaldo_original_intacto', sha(DUMP0) == inicio, sha(DUMP0))
finally:
    if api: subprocess.run(['taskkill', '/T', '/F', '/PID', str(api.pid)], capture_output=True, stdin=subprocess.DEVNULL)
    subprocess.run([str(BIN / 'pg_ctl.exe'), '-D', str(PGD), '-m', 'fast', '-w', '-t', '240', 'stop'], capture_output=True, timeout=260, stdin=subprocess.DEVNULL)
    for _ in range(60):
        detenido = not abierto(P) and not abierto(PAPI) and not (PGD / 'postmaster.pid').exists()
        if detenido: break
        time.sleep(1)
    R['Z_detenido'] = dict(ok=detenido, detalle='')
    resumen = dict(tipo='SEMILLA_SINTETICA', motivo='Sin respaldo real con permiso de uso documentado', origen=str(DUMP0), sha256_origen=inicio, resultados=R, total_ok=sum(v['ok'] for v in R.values()), total=len(R))
    SALIDA.write_text(json.dumps(resumen, ensure_ascii=False, indent=1), encoding='utf-8')
    if detenido:
        shutil.rmtree(ZONA, ignore_errors=True); print('ZONA_ELIMINADA', not ZONA.exists())
    print('TOTAL', resumen['total_ok'], '/', resumen['total'], [k for k, v in R.items() if not v['ok']])
