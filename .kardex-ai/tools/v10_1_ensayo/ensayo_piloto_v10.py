"""Ensayo de la cadena V10 sobre una COPIA del respaldo del piloto, autorizado por el propietario. Sin conexión a la base viva; la carpeta secrets del respaldo no se lee ni se copia.
Clúster desechable 55512 con credenciales nuevas. Toda la salida y la evidencia son estados, conteos y nombres técnicos: ningún valor de fila, y los errores se reducen a su clase. El clúster, la copia y sus logs se eliminan al terminar.
Sin ensayo de salidas: el servidor arranca con las variables de ensayo activadas a propósito y sin recibo, y debe rechazar. Resultado: evidencia/ENSAYO_PILOTO.json"""
import hashlib, json, re, secrets, shutil, subprocess, sys, time, urllib.error, urllib.request, uuid, zipfile
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
sys.stdout.reconfigure(encoding='utf-8', errors='replace')
from v10 import BACK, BIN, PY, RAIZ, WT, abierto, base_env

P, PAPI = 55512, 8063; PILOTO = Path('D:/KardexPiloto'); ORIGEN = PILOTO / 'backups/20261031-164006'; ZONA = RAIZ / 'ensayo-piloto'; PGD = ZONA / 'pgdata'; DB, DB2 = 'kardex_piloto_ensayo', 'kardex_piloto_rest'; CAB = 'b4c5d6e7f8a9'; R = {}; I = {}
SALIDA = RAIZ / 'evidencia/ENSAYO_PILOTO.json'; SEC_VAL = []
AREAS = dict(stock=['stock_almacen'], lotes_fifo=['lotes', 'consumos_fifo'], movimientos=['movimientos', 'movimiento_detalles'], productos=['productos'], usuarios=['usuarios'], permisos=['permisos', 'roles', 'asignaciones_permiso', 'alcances_permiso', 'denegaciones_permiso'], organizaciones=['tenants', 'almacenes', 'proyectos'], datos_fiscales=['empresas_gestionadas'], documentos=['documentos_compra', 'adjuntos_operativos'], ordenes_y_compras=['requerimientos', 'cotizaciones', 'ordenes_compra', 'orden_compra_detalles', 'movimientos_financieros'], gre_historicas=['guias_remision'], auditoria=['auditoria'])
sha = lambda f: hashlib.sha256(Path(f).read_bytes()).hexdigest()
def limpio(t): return ','.join(sorted({x for g in re.findall(r'errors\.(\w+)|\b([A-Z][a-zA-Z]+Error)\b', t or '') for x in g if x})) or 'sin_clase'
def ok(n, c, d=''): R[n] = dict(ok=bool(c), detalle=str(d)[:200]); print('PASS' if c else 'FAIL', n, '' if c else str(d)[:200], flush=True)
assert not abierto(P) and not abierto(PAPI) and not ZONA.exists(), 'PUERTO_OCUPADO_O_ZONA_EXISTE'
su, app = secrets.token_urlsafe(24), secrets.token_urlsafe(24); env = base_env(PGPASSWORD=su); PGA = ['-h', '127.0.0.1', '-p', str(P), '-U', 'postgres', '-w']; api = None; ini = {}
class Bloqueo(Exception): pass


def q(s, d=DB):
    for _ in range(40):
        r = subprocess.run([str(BIN / 'psql.exe'), *PGA, '-d', d, '-v', 'ON_ERROR_STOP=1', '-v', 'VERBOSITY=sqlstate', '-At'], input=s, env=env, capture_output=True, text=True, encoding='utf-8', errors='replace')
        if r.returncode == 0 or 'starting up' not in r.stderr: break
        time.sleep(1)
    if r.returncode: raise SystemExit('PSQL_FALLO ' + ''.join(re.findall(r'ERROR:\s+(\w{5})', r.stderr))[:12])
    return r.stdout.strip()


def huella(t, cs, d=DB):
    col = ','.join('"' + c + '"' for c in cs)
    return q(f"SELECT count(*)::text||':'||coalesce(md5(string_agg(f,chr(1) ORDER BY f)),'-') FROM (SELECT ROW({col})::text f FROM public.\"{t}\") x", d)


def todas(cols, d=DB): return {t: huella(t, cs, d) for t, cs in cols.items()}


def restaurar(d):
    # Un rol técnico que solo existe en el piloto se crea sin acceso. Cualquier otro error detiene: su texto puede citar datos y no se imprime.
    for _ in range(12):
        q(f'DROP DATABASE IF EXISTS {d} WITH (FORCE)', 'postgres'); q(f'CREATE DATABASE {d}', 'postgres')
        r = subprocess.run([str(BIN / 'pg_restore.exe'), *PGA, '-d', d, '--exit-on-error', str(ZONA / 'copia.dump')], env=env, capture_output=True, text=True, encoding='utf-8', errors='replace', stdin=subprocess.DEVNULL, timeout=280)
        m = re.search(r'role "(kardex[a-z0-9_]*)" does not exist', r.stderr)
        if r.returncode == 0 or not m: break
        q(f'CREATE ROLE "{m[1]}" NOLOGIN' + (' SUPERUSER' if m[1].endswith('_su') else ''), 'postgres'); I.setdefault('roles_creados_sin_acceso', []).append(m[1]); print('ROL_SIN_ACCESO', m[1], flush=True)
    # Solo la línea principal y la entrada del índice; DETAIL y CONTEXT pueden citar filas y se descartan. Lo entrecomillado se enmascara.
    lineas = [l for l in r.stderr.splitlines() if re.search('ERROR:|TOC', l) and not re.search('CONTEXT|DETAIL|COPY', l)]
    r.clase = ' | '.join(re.sub(r'"[^"]*"|\'[^\']*\'', '<x>', l)[:110] for l in lineas[:3]) or 'sin_linea_principal'
    return r


def req(m, p, b=None, t=None):
    r = urllib.request.Request(f'http://127.0.0.1:{PAPI}{p}', data=None if b is None else json.dumps(b).encode(), method=m, headers={'Content-Type': 'application/json', **({'Authorization': 'Bearer ' + t} if t else {})})
    try:
        with urllib.request.urlopen(r, timeout=60) as x: x.read(); return x.status
    except urllib.error.HTTPError as e: e.read(); return e.code


try:
    # Procedencia e integridad.
    sumas = {}
    for l in (ORIGEN / 'SHA256SUMS.txt').read_text(encoding='utf-8-sig').splitlines():
        m = re.match(r'^\s*([0-9a-fA-F]{64})\s+\d+\s+(.+?)\s*$', l)
        if m: sumas[m[2]] = m[1].lower()
    inicio = {n: sha(ORIGEN / n) for n in ('kardex_piloto.dump', 'storage.zip', 'SHA256SUMS.txt')}
    ok('O1_integridad_dump', sumas.get('kardex_piloto.dump') == inicio['kardex_piloto.dump']); ok('O2_integridad_documentos', sumas.get('storage.zip') == inicio['storage.zip'])
    if not (R['O1_integridad_dump']['ok'] and R['O2_integridad_documentos']['ok']): raise Bloqueo('INTEGRIDAD')
    recibo = json.loads((PILOTO / 'RECEIPT.json').read_text(encoding='utf-8')); I['origen'] = dict(carpeta=ORIGEN.name, tamano_dump=(ORIGEN / 'kardex_piloto.dump').stat().st_size, formato='pg_dump custom 18.6')
    ZONA.mkdir(); shutil.copy2(ORIGEN / 'kardex_piloto.dump', ZONA / 'copia.dump'); shutil.copy2(ORIGEN / 'storage.zip', ZONA / 'copia.zip'); ok('O3_copia_identica', sha(ZONA / 'copia.dump') == inicio['kardex_piloto.dump'] and sha(ZONA / 'copia.zip') == inicio['storage.zip'])
    # Destino desechable.
    pw = ZONA / 'pw.tmp'; pw.write_text(su)
    subprocess.run([str(BIN / 'initdb.exe'), '-D', str(PGD), '-U', 'postgres', '-A', 'scram-sha-256', '--pwfile', str(pw), '-E', 'UTF8', '--locale=C'], env=env, check=True, capture_output=True, stdin=subprocess.DEVNULL, timeout=200); pw.unlink()
    with open(PGD / 'postgresql.conf', 'a', encoding='utf-8') as f: f.write(f"\nport={P}\nlisten_addresses='127.0.0.1'\nshared_buffers=64MB\nmax_connections=20\nlog_statement='none'\nlog_min_error_statement='panic'\n")
    args = f"-D {PGD} -l {ZONA / 'postgres.log'} -w -t 120 start"
    subprocess.run(['powershell', '-NoProfile', '-c', f"Start-Process -WindowStyle Hidden -FilePath '{BIN / 'pg_ctl.exe'}' -ArgumentList \"{args}\""], check=True, stdin=subprocess.DEVNULL, capture_output=True, timeout=60)
    for _ in range(240):
        if abierto(P): break
        time.sleep(.5)
    ident = q('SELECT system_identifier::text FROM pg_control_system()', 'postgres'); persistentes = {recibo.get('system_identifier')} | {json.loads(Path(f).read_text(encoding='utf-8')).get('system_identifier') for f in ('D:/KardexV10Local/RECEIPT.json', 'D:/KardexV2Dev/RECEIPT.json')}
    ok('D1_cluster_nuevo_distinto_del_piloto', ident not in persistentes); ok('D2_solo_loopback_y_directorio_propio', q("SELECT setting FROM pg_settings WHERE name='listen_addresses'", 'postgres') == '127.0.0.1' and q("SELECT setting FROM pg_settings WHERE name='data_directory'", 'postgres').replace('\\', '/').lower() == str(PGD).replace('\\', '/').lower() and P != recibo.get('port'))
    (ZONA / 'RECEIPT.json').write_text(json.dumps(dict(proposito='Ensayo de migración V10 sobre copia del piloto, desechable', directorio=str(PGD), puerto=P, identidad=ident, fixture=str(Path(__file__)))), encoding='utf-8')
    q(f"CREATE ROLE kardex_app LOGIN PASSWORD '{app}'", 'postgres'); subprocess.run([str(BIN / 'psql.exe'), *PGA, '-d', 'postgres', '-v', 'ON_ERROR_STOP=1', '-f', str(WT / 'deploy/sql/ROLES_PRESTEP.sql')], env=env, check=True, capture_output=True, stdin=subprocess.DEVNULL)
    # Restauración de la copia.
    r = restaurar(DB); ok('R1_restaura_la_copia', r.returncode == 0, r.clase)
    if r.returncode: raise Bloqueo('RESTAURACION')
    version = q('SELECT string_agg(version_num,\',\') FROM alembic_version'); I['version_partida'] = version; print('VERSION', version, flush=True)
    tablas = q("SELECT string_agg(tablename,',') FROM pg_tables WHERE schemaname='public' AND tablename<>'alembic_version'").split(',')
    cols = {t: q(f"SELECT string_agg(column_name,',' ORDER BY ordinal_position) FROM information_schema.columns WHERE table_schema='public' AND table_name='{t}'").split(',') for t in tablas}
    h0 = todas(cols); I['conteos'] = {a: {t: int(h0[t].split(':')[0]) for t in ts if t in h0} for a, ts in AREAS.items()}; I['areas_sin_tabla'] = [t for ts in AREAS.values() for t in ts if t not in h0]; I['tablas'] = len(tablas); print(json.dumps(I['conteos']), 'sin_tabla', I['areas_sin_tabla'], flush=True)
    # Sensibilidad, sin leer valores fuera de esta máquina: se asume sensible y solo se cuenta.
    I['sensibilidad'] = dict(clasificacion='TRATADA_COMO_SENSIBLE', proposito_declarado_sintetico='synthetic' in str(recibo.get('purpose', '')).lower(), organizaciones=int(q('SELECT count(*) FROM tenants')), usuarios=int(q('SELECT count(*) FROM usuarios')), trabajadores=int(q('SELECT count(*) FROM trabajadores')) if 'trabajadores' in cols else 0, empresas_con_ruc=int(q('SELECT count(*) FROM empresas_gestionadas WHERE ruc IS NOT NULL')), usuarios_con_correo=int(q("SELECT count(*) FROM usuarios WHERE username LIKE '%@%'")), archivos=len(zipfile.ZipFile(ZONA / 'copia.zip').namelist()))
    print(json.dumps(I['sensibilidad']), flush=True)
    identidad = ['username'] ; secreto_vals = set(filter(None, q("SELECT coalesce(username,'') FROM usuarios").splitlines()))
    for c in ('ruc', 'nombre', 'razon_social', 'domicilio_fiscal', 'direccion_documentos'):
        if c in cols['empresas_gestionadas']: secreto_vals |= set(filter(None, q(f'SELECT "{c}" FROM empresas_gestionadas WHERE "{c}" IS NOT NULL').splitlines()))
    if 'nombre' in cols['tenants']: secreto_vals |= set(filter(None, q('SELECT nombre FROM tenants').splitlines()))
    # Cadena V10, por pasos.
    e = base_env(PGPASSWORD=su, DATABASE_URL=f'postgresql+psycopg://postgres:{su}@127.0.0.1:{P}/{DB}', JWT_SECRET_KEY=secrets.token_urlsafe(48), KARDEX_STORAGE_ROOT=str(ZONA / 'storage'))
    pasos = ('e1f2a3b4c5d6', 'f2a3b4c5d6e7', 'a3b4c5d6e7f8', CAB) if version == 'd0e5f1a2026' else (CAB,); ok('M0_parte_de_la_linea_base_conocida', version == 'd0e5f1a2026', version)
    for dest in pasos:
        r = subprocess.run([PY, '-m', 'alembic', 'upgrade', dest], cwd=str(BACK), env=e, capture_output=True, text=True, encoding='utf-8', errors='replace', stdin=subprocess.DEVNULL, timeout=280); ok(f'M_{dest}', r.returncode == 0 and q('SELECT version_num FROM alembic_version') == dest, limpio(r.stdout + r.stderr))
        if r.returncode: raise Bloqueo('MIGRACION_' + dest)
    h1 = todas(cols); dif = [t for t in tablas if h0[t] != h1[t]]; I['tablas_que_cambian'] = dif; print('CAMBIAN', dif, flush=True)
    columnas = {}
    # Qué columna cambia, comparando contra una restauración limpia; sin valores.
    r = restaurar(DB2); ok('X1_restaura_en_base_limpia', r.returncode == 0, r.clase)
    h2 = todas(cols, DB2); ok('X2_restauracion_identica_tabla_a_tabla', h2 == h0, [t for t in tablas if h2[t] != h0[t]]); ok('X3_vuelve_a_la_version_de_partida', q('SELECT version_num FROM alembic_version', DB2) == version)
    for t in dif: columnas[t] = [c for c in cols[t] if huella(t, [c]) != huella(t, [c], DB2)]
    I['columnas_que_cambian'] = columnas; print('COLUMNAS', columnas, flush=True)
    esperado = {'guias_remision': {'movimiento_id'}, 'modulos': set(), 'tenant_modulos': set()}
    for area, ts in AREAS.items():
        malas = [t for t in ts if t in dif and not (t in esperado and set(columnas[t]) <= esperado[t])]; ok(f'A_{area}', not malas, {t: columnas[t] for t in malas})
    otras = [t for t in dif if t not in esperado]; ok('A_ninguna_otra_tabla_cambia', not otras, otras)
    I['filas_modulos'] = dict(antes=int(h0.get('tenant_modulos', '0:').split(':')[0]), despues=int(h1.get('tenant_modulos', '0:').split(':')[0]))
    ABIERTOS = "SELECT count(*) FROM tenant_modulos tm JOIN modulos m ON m.id=tm.modulo_id WHERE tm.habilitado AND m.codigo IN ('hse','gre','adjuntos','inventario_fisico','portal_proveedores')"
    ok('A_no_abre_modulos_contratables', q(ABIERTOS) == q(ABIERTOS, DB2), (q(ABIERTOS, DB2), q(ABIERTOS)))
    I['guias'] = dict(total=int(q('SELECT count(*) FROM guias_remision')), enlazadas=int(q('SELECT count(*) FROM guias_remision WHERE movimiento_id IS NOT NULL')), en_revision=int(q('SELECT count(*) FROM gre_revision_historica')), citadas_por_movimiento_anulado=int(q("SELECT count(*) FROM guias_remision g JOIN movimientos m ON m.id=g.movimiento_id WHERE m.estado<>'CONFIRMADO'")))
    print(json.dumps(I['guias']), flush=True)
    ok('A_nuevas_tablas', all(q(f"SELECT to_regclass('public.{t}') IS NOT NULL") == 't' for t in ('entrega_operaciones', 'gre_externas', 'gre_revision_historica')))
    # Documentos: las rutas de la base existen en la copia del almacenamiento. Solo conteos.
    (ZONA / 'storage').mkdir(); z = zipfile.ZipFile(ZONA / 'copia.zip'); assert not any(n.startswith(('/', '\\')) or '..' in n for n in z.namelist()); z.extractall(ZONA / 'storage'); z.close()
    base_st = ZONA / 'storage'; rutas = q("SELECT string_agg(ruta_relativa,chr(10)) FROM adjuntos_operativos") if 'adjuntos_operativos' in cols else ''; lista = [x for x in rutas.splitlines() if x]
    def existe(x): return (base_st / x).is_file() or any(base_st.glob('*/' + x.replace('\\', '/')))
    I['documentos'] = dict(adjuntos_en_base=len(lista), adjuntos_con_archivo=sum(existe(x) for x in lista), archivos_en_copia=sum(1 for f in base_st.rglob('*') if f.is_file()))
    if 'documentos_compra' in cols and 'ruta_relativa' in cols['documentos_compra']:
        docs = [x for x in q("SELECT string_agg(ruta_relativa,chr(10)) FROM documentos_compra").splitlines() if x]; I['documentos']['documentos_compra'] = len(docs); I['documentos']['documentos_compra_con_archivo'] = sum(existe(x) for x in docs); lista = lista + docs
    print(json.dumps(I['documentos']), flush=True); ok('C_documentos_recuperables', sum(existe(x) for x in lista) == len(lista), (len(lista), sum(existe(x) for x in lista)))
    # Aplicación sobre el clon: solo estados. Variables de ensayo activadas como por accidente, sin recibo: ninguna salida posible.
    jwt = secrets.token_urlsafe(48)
    api = subprocess.Popen([PY, '-m', 'uvicorn', 'app.main:app', '--host', '127.0.0.1', '--port', str(PAPI), '--log-level', 'critical'], cwd=str(BACK), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=0x08000000 | 0x00000200, env=base_env(DATABASE_URL=f'postgresql+psycopg://kardex_app:{app}@127.0.0.1:{P}/{DB}', JWT_SECRET_KEY=jwt, KARDEX_STORAGE_ROOT=str(base_st), KARDEX_SECRETOS_DIR=str(ZONA / 'secretos'), KARDEX_GRE_PREPARACION_DIR=str(ZONA / 'gre'), KARDEX_ENTREGA_LEGADO='0', KARDEX_GRE_ENSAYO_SALIDA='1', KARDEX_GRE_EXTERNA_ENSAYO='1'))
    for _ in range(360):
        if abierto(PAPI): break
        time.sleep(.5)
    uid = q("SELECT min(id) FROM usuarios WHERE rol='ADMIN' AND activo"); tk = subprocess.run([PY, '-c', 'import os,sys; from app.core.security import crear_access_token as c; sys.stdout.write(c(usuario_id=int(os.environ["U_E"]), username="ensayo", rol="ADMIN")[0])'], cwd=str(BACK), env=base_env(DATABASE_URL=e['DATABASE_URL'], JWT_SECRET_KEY=jwt, U_E=uid), capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=120).stdout
    lectura = {p: req('GET', p, None, tk) for p in ('/api/stock/almacenes', '/api/movimientos', '/api/requerimientos', '/api/reportes/inventario', '/api/gre/guias', '/api/usuarios', '/api/empresas-gestionadas', '/api/gre-externas')}; I['lecturas_http'] = lectura; print(lectura, flush=True)
    ok('F1_lecturas_principales', all(v == 200 for k, v in lectura.items() if k not in ('/api/gre/guias', '/api/gre-externas')), lectura)
    ant = (q('SELECT count(*) FROM movimientos'), q('SELECT coalesce(sum(cantidad),0) FROM stock_almacen'), q('SELECT count(*) FROM entrega_operaciones'))
    pr, ob = q('SELECT coalesce(min(producto_id),1) FROM stock_almacen WHERE cantidad>0'), q('SELECT min(id) FROM proyectos')
    cuerpo = dict(fecha='2026-11-05', proyecto_id=int(ob), detalles=[dict(producto_id=int(pr), cantidad=1)], clave_idempotencia=str(uuid.uuid4()))
    a = req('POST', '/api/entregas?ensayo=1', dict(cuerpo, excepcion_gre=dict(codigo='SIN_TRASLADO_EXTERNO', motivo='Intento en clon, debe rechazarse')), tk); b = req('POST', '/api/entregas?ensayo=1', dict(cuerpo, clave_idempotencia=str(uuid.uuid4()), gre_externa_id=1), tk)
    ok('F2_clon_rechaza_salida_con_excepcion', a in (403, 409), a); ok('F3_clon_rechaza_salida_con_gre_externa', b in (403, 404, 409), b); ok('F4_clon_sin_movimientos_nuevos', ant == (q('SELECT count(*) FROM movimientos'), q('SELECT coalesce(sum(cantidad),0) FROM stock_almacen'), q('SELECT count(*) FROM entrega_operaciones')))
    # Guardián directo: con las variables de ensayo puestas y un recibo que copie la identidad de este clon, la organización real no coincide con uno sintético honesto.
    sys.path.insert(0, str(BACK)); from app.services.instancia_ensayo import firmar; falso = dict(datos='SINTETICOS', desechable=True, system_identifier=ident, database=DB, organizacion='HIDRO_DEMO_V10'); falso['firma'] = firmar(falso, jwt); rec = ZONA / 'recibo_falso.json'; rec.write_text(json.dumps(falso), encoding='utf-8'); prog = "import os; from sqlalchemy import create_engine\nfrom sqlalchemy.orm import Session\nfrom app.services.gre_externa import ensayo_habilitado\nE=create_engine(os.environ['DATABASE_URL'])\nwith Session(E) as d: print(ensayo_habilitado(d))\nE.dispose()"
    for nombre, x in (('sin_recibo', {}), ('recibo_con_identidad_copiada', dict(KARDEX_ENSAYO_RECIBO=str(rec)))):
        s = subprocess.run([PY, '-c', prog], cwd=str(BACK), env=base_env(DATABASE_URL=f'postgresql+psycopg://kardex_app:{app}@127.0.0.1:{P}/{DB}', JWT_SECRET_KEY=jwt, KARDEX_GRE_ENSAYO_SALIDA='1', KARDEX_GRE_EXTERNA_ENSAYO='1', **x), capture_output=True, text=True, encoding='utf-8', errors='replace', stdin=subprocess.DEVNULL, timeout=120); ok(f'F5_guardian_{nombre}', s.stdout.strip().endswith('False'), limpio(s.stderr))
    ok('Z1_respaldo_original_intacto', all(sha(ORIGEN / n) == h for n, h in inicio.items()))
    ok('Z3_puerto_piloto_sin_uso_del_ensayo', int(recibo.get('port', 0)) != P)
except Bloqueo as b:
    I['bloqueado'] = str(b); print('BLOQUEADO', b, flush=True)
except (Exception, SystemExit) as ex:
    I['interrumpido'] = str(ex)[:40] if str(ex).startswith('PSQL_FALLO') else type(ex).__name__ + ' ' + limpio(str(ex)); print('INTERRUMPIDO', I['interrumpido'], flush=True)
finally:
    if api: subprocess.run(['taskkill', '/T', '/F', '/PID', str(api.pid)], capture_output=True, stdin=subprocess.DEVNULL)
    if PGD.exists(): subprocess.run([str(BIN / 'pg_ctl.exe'), '-D', str(PGD), '-m', 'fast', '-w', '-t', '240', 'stop'], capture_output=True, timeout=260, stdin=subprocess.DEVNULL)
    detenido = False
    for _ in range(60):
        detenido = not abierto(P) and not abierto(PAPI) and not (PGD / 'postmaster.pid').exists()
        if detenido: break
        time.sleep(1)
    R['Z4_detenido'] = dict(ok=detenido, detalle='')
    res = dict(tipo='COPIA_DEL_RESPALDO_DEL_PILOTO', info=I, resultados=R, total_ok=sum(v['ok'] for v in R.values()), total=len(R)); texto = json.dumps(res, ensure_ascii=False, indent=1)
    # Barrera final: ningún valor de identidad del clon sale en la evidencia.
    vals = locals().get('secreto_vals') or set(); fugas = sum(1 for v in vals if len(v) >= 5 and v in texto); res['barrera_valores_en_evidencia'] = fugas
    if fugas: SALIDA.write_text(json.dumps(dict(tipo=res['tipo'], total_ok=res['total_ok'], total=res['total'], barrera_valores_en_evidencia=fugas, nota='Detalle retirado por contener valores'), indent=1), encoding='utf-8')
    else: SALIDA.write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding='utf-8')
    if detenido:
        shutil.rmtree(ZONA, ignore_errors=True); print('ZONA_ELIMINADA', not ZONA.exists())
    print('BARRERA', fugas, 'TOTAL', res['total_ok'], '/', res['total'], [k for k, v in R.items() if not v['ok']])
