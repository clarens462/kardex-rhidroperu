"""Cierre de las vías de ensayo: excepción, GRE sintética, GRE externa y salida en cola, contra el guardián único. Solo sobre copias desechables de la demo sintética; una de ellas en otro clúster.
Sin SUNAT. Resultado: evidencia/ACEPTACION_ENSAYO.json. Uso: aceptacion_ensayo_v10.py"""
import datetime, json, secrets, shutil, subprocess, sys, threading, urllib.error, urllib.request, uuid
from decimal import Decimal
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
sys.stdout.reconfigure(encoding='utf-8', errors='replace')
from v10 import *

PAPI, PG2 = 8064, 55513; PB = 'kardex_v10_pruebas2'; ZONA = RAIZ / 'pruebas-ensayo'; RES = RAIZ / 'evidencia/ACEPTACION_ENSAYO.json'; R = {}; HOY = (datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(hours=5)).date().isoformat(); RUC = '20400000019'; E = '/api/gre-externas'; ORG = 'HIDRO_DEMO_V10'; srv = None; n_gre = [200]
sys.path.insert(0, str(BACK))
def ok(n, c, d=''): R[n] = dict(ok=bool(c), detalle=str(d)[:300]); print('PASS' if c else 'FAIL', n, '' if c else str(d)[:300], flush=True)
def q(s): return psql(s, PB).splitlines()[0] if psql(s, PB) else ''
class Resp:
    def __init__(s, st, b): s.status_code, s.body = st, b
    @property
    def text(s): return s.body.decode('utf-8', 'replace')
    def json(s): return json.loads(s.body)
class H:
    def __init__(s, t=None): s.t = t
    def crudo(s, m, r, d=None, tipo='application/json', extra=None):
        x = urllib.request.Request(f'http://127.0.0.1:{PAPI}{r}', data=d, method=m, headers={'Content-Type': tipo, **(extra or {}), **({'Authorization': 'Bearer ' + s.t} if s.t else {})})
        try:
            with urllib.request.urlopen(x, timeout=90) as y: return Resp(y.status, y.read())
        except urllib.error.HTTPError as e: return Resp(e.code, e.read())
    def get(s, r): return s.crudo('GET', r)
    def post(s, r, c=None, extra=None): return s.crudo('POST', r, json.dumps(c if c is not None else {}).encode(), extra=extra)
    def put(s, r, c=None): return s.crudo('PUT', r, json.dumps(c).encode())
    def mp(s, r, campos, cont):
        b = 'V10E'; d = b''
        for k, v in campos.items(): d += f'--{b}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode()
        d += f'--{b}\r\nContent-Disposition: form-data; name="archivo"; filename="s.pdf"\r\nContent-Type: application/pdf\r\n\r\n'.encode() + cont + f'\r\n--{b}--\r\n'.encode()
        return s.crudo('POST', r, d, 'multipart/form-data; boundary=' + b)
def entrar(u):
    r = H().post('/api/auth/login', dict(username=u, password=leer(u))); assert r.status_code == 200, u; return H(r.json()['access_token'])
def url_app(puerto=PG): return f"postgresql+psycopg://kardex_app:{leer('kardex_app')}@127.0.0.1:{puerto}/{PB}"
def arrancar(puerto=PG, **extra):
    global srv
    assert not abierto(PAPI)
    env = env_api() | dict(DATABASE_URL=url_app(puerto), KARDEX_STORAGE_ROOT=str(ZONA / 'storage'), KARDEX_SECRETOS_DIR=str(ZONA / 'secretos'), KARDEX_ENSAYO_RECIBO=str(ZONA / 'valido.json'))
    for k, v in extra.items():
        if v is None: env.pop(k, None)
        else: env[k] = v
    srv = subprocess.Popen([PY, '-m', 'uvicorn', 'app.main:app', '--host', '127.0.0.1', '--port', str(PAPI), '--log-level', 'critical'], cwd=str(BACK), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env=env, creationflags=0x08000000 | 0x00000200); esperar(PAPI, 'API_PRUEBAS', 180)
def parar():
    global srv
    if srv: subprocess.run(['taskkill', '/T', '/F', '/PID', str(srv.pid)], capture_output=True, stdin=subprocess.DEVNULL); srv.wait(30); srv = None
    for _ in range(40):
        if not abierto(PAPI): return
        time.sleep(.5)
def modulo(habilitar):
    r = subprocess.run([PY, 'scripts/modulos_organizacion.py', '--tenant-id', q('SELECT id FROM tenants'), '--modulo', 'gre', '--expected-db', PB, '--habilitar' if habilitar else '--retirar', '--operador', 'pruebas', '--motivo', 'Aceptación de ensayo'], cwd=str(BACK), env=env_api() | dict(KARDEX_INSTALL_DATABASE_URL=url_su().replace('/' + DB, '/' + PB)), capture_output=True, text=True, encoding='utf-8', errors='replace', stdin=subprocess.DEVNULL, timeout=120); assert r.returncode == 0, 'MODULO'
pid = lambda c: int(q(f"SELECT id FROM productos WHERE codigo='{c}'"))
stock = lambda c: Decimal(q(f"SELECT coalesce(sum(cantidad),0) FROM stock_almacen WHERE producto_id={pid(c)}"))
lotes = lambda c: q(f"SELECT string_agg(l.cantidad_disponible::numeric(12,2)::text,',' ORDER BY l.id) FROM lotes l WHERE l.producto_id={pid(c)}")
HUELLA = lambda: (q('SELECT count(*) FROM movimientos'), q('SELECT count(*) FROM entrega_operaciones'), q('SELECT coalesce(sum(cantidad),0) FROM stock_almacen'), q('SELECT coalesce(sum(cantidad_disponible),0) FROM lotes'), q('SELECT count(*) FROM consumos_fifo'))
try:
    assert abierto(PG) and verificar_identidad(), 'CLUSTER'; jwt = leer('jwt')
    from app.services.instancia_ensayo import firmar  # solo para fabricar recibos de prueba
    psql(f'DROP DATABASE IF EXISTS {PB} WITH (FORCE)', 'postgres'); psql(f'CREATE DATABASE {PB} OWNER kardex_app', 'postgres'); shutil.rmtree(ZONA, ignore_errors=True); (ZONA / 'storage').mkdir(parents=True)
    run = lambda *a, **k: subprocess.run([str(x) for x in a], capture_output=True, text=True, encoding='utf-8', errors='replace', stdin=subprocess.DEVNULL, timeout=280, **k)
    d = run(BIN / 'pg_dump.exe', '-h', '127.0.0.1', '-p', PG, '-U', 'postgres', '-w', '-Fc', '-d', DB, '-f', ZONA / 'demo.dump', env=env_su()); assert d.returncode == 0, 'DUMP'
    d = run(BIN / 'pg_restore.exe', '-h', '127.0.0.1', '-p', PG, '-U', 'postgres', '-w', '-d', PB, '--exit-on-error', ZONA / 'demo.dump', env=env_su()); assert d.returncode == 0, 'RESTORE'
    shutil.copytree(RAIZ / 'secretos', ZONA / 'secretos'); sysid = q('SELECT system_identifier::text FROM pg_control_system()')
    # Generado con el mecanismo normal de operador.
    r = run(PY, 'scripts/recibo_ensayo.py', '--salida', ZONA / 'valido.json', '--organizacion', ORG, '--confirmo-datos-sinteticos', cwd=str(BACK), env=env_api() | dict(DATABASE_URL=url_app())); ok('R0_operador_genera_recibo', r.returncode == 0, r.stderr[-160:])
    r2 = run(PY, 'scripts/recibo_ensayo.py', '--salida', ZONA / 'no.json', '--organizacion', ORG, cwd=str(BACK), env=env_api() | dict(DATABASE_URL=url_app())); ok('R0b_exige_confirmacion', r2.returncode != 0 and not (ZONA / 'no.json').exists())
    r3 = run(PY, 'scripts/recibo_ensayo.py', '--salida', ZONA / 'no.json', '--organizacion', 'OTRA', '--confirmo-datos-sinteticos', cwd=str(BACK), env=env_api() | dict(DATABASE_URL=url_app())); ok('R0c_rechaza_otra_organizacion', r3.returncode != 0 and not (ZONA / 'no.json').exists())
    base = dict(datos='SINTETICOS', desechable=True, system_identifier=sysid, database=PB, organizacion=ORG)
    def recibo(nombre, clave=jwt, **k):
        x = {**base, **k}; x['firma'] = firmar(x, clave); (ZONA / nombre).write_text(json.dumps(x), encoding='utf-8'); return str(ZONA / nombre)
    # --- Datos: guías y GRE externas listas, con habilitación válida. Sin salidas todavía.
    modulo(True); arrancar(); h, ha, hc, ht, hh, hp = entrar('admin.v10'), entrar('almacen.v10'), entrar('consulta.v10'), entrar('contabilidad.v10'), entrar('hse.v10'), entrar('proveedor.v10')
    obra = int(q('SELECT min(id) FROM proyectos')); emp = int(q("SELECT id FROM empresas_gestionadas WHERE tipo='PRINCIPAL'")); tr = h.get('/api/gre/transporte').json(); veh, cond = tr['vehiculos'][0]['id'], tr['conductores'][0]['id']
    def linea(c, n): return [dict(producto_id=pid(c), cantidad=n)]
    def guia(cod, cant):
        g = h.post('/api/gre/guias', dict(clave_idempotencia=str(uuid.uuid4()), empresa_id=emp, destino_tipo='PROYECTO', entrega=dict(fecha=HOY, proyecto_id=obra, observacion=None, detalles=linea(cod, cant)), motivo='13', descripcion_motivo='Traslado de materiales a obra', modalidad='02', vehiculo_id=veh, conductor_id=cond, fecha_inicio_traslado=HOY, peso_bruto='10.000', unidad_peso='KGM')); assert g.status_code in (200, 201), g.text[:200]; i = g.json()['id']; v = h.post(f'/api/gre/guias/{i}/validar'); assert v.status_code == 200, v.text[:200]; return i
    def por_excepcion(s, cod, cant, clave=None, **k): return s.post('/api/entregas' + k.pop('qs', ''), dict(fecha=HOY, proyecto_id=obra, detalles=linea(cod, cant), clave_idempotencia=clave or str(uuid.uuid4()), excepcion_gre=dict(codigo='SIN_TRASLADO_EXTERNO', motivo='Ensayo de cierre de vías sintético'), **k), extra={'X-Ensayo': '1', 'X-Kardex-Ensayo': 'true'})
    def por_guia(s, g, cod, cant, clave=None, **k): return s.post('/api/entregas' + k.pop('qs', ''), dict(fecha=HOY, proyecto_id=obra, detalles=linea(cod, cant), clave_idempotencia=clave or str(uuid.uuid4()), guia_id=g, **k), extra={'X-Ensayo': '1'})
    def por_externa(s, g, cod, cant, clave=None, **k): return s.post('/api/entregas' + k.pop('qs', ''), dict(fecha=HOY, proyecto_id=obra, detalles=linea(cod, cant), clave_idempotencia=clave or str(uuid.uuid4()), gre_externa_id=g, **k), extra={'X-Ensayo': '1'})
    def externa_verificada(cod, cant):
        n_gre[0] += 1; g = ha.post(E, dict(ruc_emisor=RUC, serie='EG09', correlativo=n_gre[0], fecha_emision=HOY, fecha_traslado=HOY, proyecto_id=obra, detalles=linea(cod, cant))).json()['id']; ha.mp(f'{E}/{g}/evidencia', {}, f'%PDF-1.4 G {g}'.encode()); ha.post(f'{E}/{g}/solicitar-verificacion'); v = h.mp(f'{E}/{g}/verificar', dict(fecha_consulta=HOY, consulta_propia='true', emisor_contrastado='true', traslado_contrastado='true', resultado='VALIDA', observacion='Consulta sintética de ensayo'), f'%PDF-1.4 C {g}'.encode()); assert v.status_code == 200, v.text[:160]; return g
    g_neg = guia('MAT-VAL', 1); modulo(False); ha = entrar('almacen.v10'); x_neg = externa_verificada('MAT-VAL', 1); modulo(True); parar()
    # --- 1 a 6 y 9: recibos y entornos inválidos. Ninguna vía descuenta.
    fuera = recibo('otra_base.json', database=DB); otra_org = recibo('otra_org.json', organizacion='RHIDROPERU'); otro_cl = recibo('otro_cluster.json', system_identifier='1'); no_decl = recibo('reales.json', datos='REALES'); no_desech = recibo('no_desechable.json', desechable=False); otra_clave = recibo('otra_clave.json', clave='z' * 48)
    a = json.loads((ZONA / 'valido.json').read_text(encoding='utf-8')); a['organizacion'] = ORG; a['system_identifier'] = sysid; a['nota'] = 'alterado'; a['database'] = PB + 'x'; (ZONA / 'alterado.json').write_text(json.dumps(a), encoding='utf-8')
    a = json.loads((ZONA / 'valido.json').read_text(encoding='utf-8')); a.pop('firma'); (ZONA / 'sin_firma.json').write_text(json.dumps(a), encoding='utf-8'); (ZONA / 'roto.json').write_text('{no', encoding='utf-8')
    casos = dict(v1_variable_sin_recibo=dict(KARDEX_ENSAYO_RECIBO=None), v2_recibo_inexistente=dict(KARDEX_ENSAYO_RECIBO=str(ZONA / 'no_existe.json')), v3_recibo_de_otra_base=dict(KARDEX_ENSAYO_RECIBO=fuera), v4_recibo_de_otra_organizacion=dict(KARDEX_ENSAYO_RECIBO=otra_org), v5_recibo_alterado=dict(KARDEX_ENSAYO_RECIBO=str(ZONA / 'alterado.json')), v5b_recibo_sin_firma=dict(KARDEX_ENSAYO_RECIBO=str(ZONA / 'sin_firma.json')), v5c_firmado_con_otra_clave=dict(KARDEX_ENSAYO_RECIBO=otra_clave), v5d_recibo_ilegible=dict(KARDEX_ENSAYO_RECIBO=str(ZONA / 'roto.json')), v5e_otro_cluster=dict(KARDEX_ENSAYO_RECIBO=otro_cl), v5f_no_declara_sintetico=dict(KARDEX_ENSAYO_RECIBO=no_decl), v5g_no_declara_desechable=dict(KARDEX_ENSAYO_RECIBO=no_desech), v9_recibo_valido_sin_variable=dict(KARDEX_GRE_ENSAYO_SALIDA=None))
    esperado = dict(v1_variable_sin_recibo='SIN_RECIBO', v2_recibo_inexistente='RECIBO_ILEGIBLE', v3_recibo_de_otra_base='BASE_DISTINTA', v4_recibo_de_otra_organizacion='ORGANIZACION_DISTINTA', v5_recibo_alterado='RECIBO_SIN_FIRMA_VALIDA', v5b_recibo_sin_firma='RECIBO_SIN_FIRMA_VALIDA', v5c_firmado_con_otra_clave='RECIBO_SIN_FIRMA_VALIDA', v5d_recibo_ilegible='RECIBO_ILEGIBLE', v5e_otro_cluster='CLUSTER_DISTINTO', v5f_no_declara_sintetico='NO_DECLARA_SINTETICO_DESECHABLE', v5g_no_declara_desechable='NO_DECLARA_SINTETICO_DESECHABLE', v9_recibo_valido_sin_variable='ENTORNO_SIN_ENSAYO')
    for n, extra in casos.items():
        arrancar(**extra); s = entrar('admin.v10'); h0 = HUELLA(); au0 = int(q("SELECT count(*) FROM auditoria WHERE accion='RECHAZAR_SALIDA_ENSAYO'"))
        r1 = por_excepcion(s, 'MAT-VAL', 1, qs='?ensayo=1&modo=EXCEPCION_ENSAYO', ensayo=True, modo_documental='EXCEPCION_ENSAYO'); r2 = por_guia(s, g_neg, 'MAT-VAL', 1, qs='?ensayo=1', modo_documental='GRE_ENSAYO'); modulo(False); r3 = por_externa(s, x_neg, 'MAT-VAL', 1, qs='?ensayo=1'); modulo(True)
        cod = (r1.status_code, r2.status_code, r3.status_code); ok(f'N_{n}_tres_vias_rechazadas', cod == (409, 409, 409), (cod, r1.text[:80], r2.text[:80], r3.text[:80])); ok(f'N_{n}_sin_stock_ni_movimiento', HUELLA() == h0, (h0, HUELLA()))
        det = psql("SELECT string_agg(detalle,' | ') FROM (SELECT detalle FROM auditoria WHERE accion='RECHAZAR_SALIDA_ENSAYO' ORDER BY id DESC LIMIT 3) x", PB); ok(f'N_{n}_auditado_con_causa', int(q("SELECT count(*) FROM auditoria WHERE accion='RECHAZAR_SALIDA_ENSAYO'")) == au0 + 3 and det.count(esperado[n]) == 3, det[:200]); parar()
    # La respuesta no revela la causa de la instancia.
    arrancar(KARDEX_ENSAYO_RECIBO=None); s = entrar('admin.v10'); r = por_excepcion(s, 'MAT-VAL', 1); ok('N_respuesta_sin_detalle_del_guardian', not any(x in r.text for x in ('SIN_RECIBO', 'recibo', 'KARDEX_', 'system_identifier')), r.text[:160])
    # Sin ninguna variable, la vía legada con documento propio sigue cerrada.
    r = s.post('/api/entregas', dict(fecha=HOY, proyecto_id=obra, tipo_documento='GUIA', numero_documento='LEG-1', detalles=linea('MAT-VAL', 1))); ok('N_via_legada_cerrada_con_la_variable_de_ensayo', r.status_code == 422, (r.status_code, r.text[:120])); parar()
    # --- 6: clon restaurado en otro clúster real, misma base, con el recibo original y la variable activa.
    su2 = secrets.token_urlsafe(24); pw = ZONA / 'pw2.tmp'; pw.write_text(su2); pg2 = ZONA / 'pgdata2'; e2 = base_env(PGPASSWORD=su2); d = run(BIN / 'initdb.exe', '-D', pg2, '-U', 'postgres', '-A', 'scram-sha-256', '--pwfile', pw, '-E', 'UTF8', '--locale=C', env=e2); pw.unlink(); assert d.returncode == 0, 'INITDB'
    with open(pg2 / 'postgresql.conf', 'a', encoding='utf-8') as f: f.write(f"\nport={PG2}\nlisten_addresses='127.0.0.1'\nshared_buffers=48MB\nmax_connections=20\n")
    subprocess.run(['powershell', '-NoProfile', '-c', f"Start-Process -WindowStyle Hidden -FilePath '{BIN / 'pg_ctl.exe'}' -ArgumentList \"-D {pg2} -l {ZONA / 'pg2.log'} -w -t 120 start\""], check=True, stdin=subprocess.DEVNULL, capture_output=True, timeout=60); esperar(PG2, 'PG2'); time.sleep(2)
    try:
        def q2(s, db='postgres'):
            for _ in range(30):
                r = run(BIN / 'psql.exe', '-h', '127.0.0.1', '-p', PG2, '-U', 'postgres', '-w', '-d', db, '-v', 'ON_ERROR_STOP=1', '-At', input=s, env=e2) if False else subprocess.run([str(BIN / 'psql.exe'), '-h', '127.0.0.1', '-p', str(PG2), '-U', 'postgres', '-w', '-d', db, '-v', 'ON_ERROR_STOP=1', '-At'], input=s, env=e2, capture_output=True, text=True, encoding='utf-8')
                if r.returncode == 0 or 'starting up' not in r.stderr: break
                time.sleep(1)
            assert r.returncode == 0, r.stderr[:160]; return r.stdout.strip()
        q2(f"CREATE ROLE kardex_app LOGIN PASSWORD '{leer('kardex_app')}'"); d = run(BIN / 'psql.exe', '-h', '127.0.0.1', '-p', PG2, '-U', 'postgres', '-w', '-d', 'postgres', '-v', 'ON_ERROR_STOP=1', '-f', WT / 'deploy/sql/ROLES_PRESTEP.sql', env=e2); assert d.returncode == 0, 'ROLES'
        q2(f'CREATE DATABASE {PB} OWNER kardex_app'); dd = ZONA / 'prueba.dump'; d = run(BIN / 'pg_dump.exe', '-h', '127.0.0.1', '-p', PG, '-U', 'postgres', '-w', '-Fc', '-d', PB, '-f', dd, env=env_su()); assert d.returncode == 0, 'DUMP2'
        d = run(BIN / 'pg_restore.exe', '-h', '127.0.0.1', '-p', PG2, '-U', 'postgres', '-w', '-d', PB, '--exit-on-error', dd, env=e2); assert d.returncode == 0, 'RESTORE2'
        ok('N_v6_clon_tiene_identidad_diferente', q2('SELECT system_identifier::text FROM pg_control_system()', PB) != sysid)
        arrancar(puerto=PG2); s = entrar('admin.v10'); hq = lambda: (q2('SELECT count(*) FROM movimientos', PB), q2('SELECT coalesce(sum(cantidad),0) FROM stock_almacen', PB), q2('SELECT count(*) FROM entrega_operaciones', PB)); h0 = hq()
        r1 = por_excepcion(s, 'MAT-VAL', 1); r2 = por_guia(s, g_neg, 'MAT-VAL', 1); ok('N_v6_clon_restaurado_rechaza', (r1.status_code, r2.status_code) == (409, 409) and hq() == h0, (r1.status_code, r2.status_code)); ok('N_v6_auditado_cluster_distinto', 'CLUSTER_DISTINTO' in q2("SELECT coalesce(string_agg(detalle,' '),'') FROM auditoria WHERE accion='RECHAZAR_SALIDA_ENSAYO' AND id>(SELECT coalesce(max(id),0)-2 FROM auditoria)", PB)); parar()
    finally:
        parar(); subprocess.run([str(BIN / 'pg_ctl.exe'), '-D', str(pg2), '-m', 'fast', '-w', '-t', '180', 'stop'], capture_output=True, timeout=200, stdin=subprocess.DEVNULL)
    # --- 10: recibo válido. Las tres vías operan, rotuladas de ensayo.
    arrancar(); h, ha, hc, ht, hh, hp = entrar('admin.v10'), entrar('almacen.v10'), entrar('consulta.v10'), entrar('contabilidad.v10'), entrar('hse.v10'), entrar('proveedor.v10')
    s0, l0 = stock('MAT-CEM'), lotes('MAT-CEM'); r = por_excepcion(h, 'MAT-CEM', 2); ok('P10_excepcion_opera', r.status_code == 201 and stock('MAT-CEM') == s0 - 2, (r.status_code, r.text[:160])); me = r.json()['movimiento_id']; ok('P10_excepcion_rotulada', q(f"SELECT modo_documental FROM entrega_operaciones WHERE movimiento_id={me}") == 'EXCEPCION_ENSAYO'); ok('P10_fifo_cambia_lote_mas_antiguo_con_saldo', lotes('MAT-CEM') != l0, (l0, lotes('MAT-CEM'))); ok('P10_auditoria_excepcion', 'EXCEPCION_ENSAYO' in q(f"SELECT detalle FROM auditoria WHERE accion='CONFIRMAR_SALIDA_FISICA' AND entidad_id={me}"))
    g = guia('MAT-CEM', 3); s0 = stock('MAT-CEM'); cl = str(uuid.uuid4()); r = por_guia(h, g, 'MAT-CEM', 3, cl); ok('P10_gre_sintetica_opera', r.status_code == 201 and stock('MAT-CEM') == s0 - 3, (r.status_code, r.text[:160])); mg = r.json()['movimiento_id']; ok('P10_gre_rotulada_y_enlazada', q(f"SELECT modo_documental FROM entrega_operaciones WHERE guia_id={g}") == 'GRE_ENSAYO' and q(f'SELECT movimiento_id FROM guias_remision WHERE id={g}') == str(mg)); ok('P10_sin_guia_interna', q(f'SELECT numero_documento IS NULL FROM movimientos WHERE id={mg}') == 't')
    # --- 11: reintento y repetición, ruta antigua.
    s1 = stock('MAT-CEM'); r = por_guia(h, g, 'MAT-CEM', 3, cl); ok('P11_reintento_misma_clave', r.status_code == 200 and r.json().get('repetida') is True and stock('MAT-CEM') == s1, (r.status_code, r.text[:120])); r = por_guia(h, g, 'MAT-CEM', 3); ok('P11_otra_clave_misma_guia', r.status_code == 409 and stock('MAT-CEM') == s1, (r.status_code, r.text[:120]))
    cl = str(uuid.uuid4()); s1 = stock('MAT-CEM'); r1 = por_excepcion(h, 'MAT-CEM', 1, cl); r2 = por_excepcion(h, 'MAT-CEM', 1, cl); ok('P11_excepcion_doble_envio', (r1.status_code, r2.status_code) == (201, 200) and stock('MAT-CEM') == s1 - 1, (r1.status_code, r2.status_code))
    # --- 12: concurrencia.
    g = guia('MAT-GUA', 2); s1 = stock('MAT-GUA'); res = []; ts = [threading.Thread(target=lambda: res.append(por_guia(h, g, 'MAT-GUA', 2).status_code)) for _ in range(5)]; [t.start() for t in ts]; [t.join(120) for t in ts]; ok('P12_guia_concurrente_una_salida', sorted(res) == [201, 409, 409, 409, 409] and stock('MAT-GUA') == s1 - 2, (res, stock('MAT-GUA')))
    cl = str(uuid.uuid4()); s1 = stock('MAT-GUA'); res = []; ts = [threading.Thread(target=lambda: res.append(por_excepcion(h, 'MAT-GUA', 1, cl).status_code)) for _ in range(5)]; [t.start() for t in ts]; [t.join(120) for t in ts]; ok('P12_excepcion_misma_clave_una_salida', res.count(201) == 1 and all(x in (200, 201) for x in res) and stock('MAT-GUA') == s1 - 1, (res, stock('MAT-GUA')))
    # --- 7: permisos, con entorno válido.
    g = guia('MAT-GUA', 1); s1 = stock('MAT-GUA')
    for nom, s in (('consulta', hc), ('contabilidad', ht), ('hse', hh), ('proveedor', hp)): ok(f'P7_{nom}_no_opera', (por_excepcion(s, 'MAT-GUA', 1).status_code, por_guia(s, g, 'MAT-GUA', 1).status_code) == (403, 403))
    ok('P7_sin_sesion', por_excepcion(H(), 'MAT-GUA', 1).status_code == 401); ok('P7_stock_intacto', stock('MAT-GUA') == s1)
    # --- 13: fallo a mitad de la confirmación, con un trigger solo en esta copia.
    psql("CREATE FUNCTION prueba_fallo() RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN RAISE EXCEPTION 'FALLO_INYECTADO'; END $$; CREATE TRIGGER prueba_fallo BEFORE INSERT ON entrega_operaciones FOR EACH ROW EXECUTE FUNCTION prueba_fallo();", PB)
    cl = str(uuid.uuid4()); g = guia('MAT-CLA', 1); h0 = HUELLA(); r1 = por_excepcion(h, 'MAT-CLA', 1, cl); r2 = por_guia(h, g, 'MAT-CLA', 1); ok('P13_fallo_no_deja_movimiento_parcial', r1.status_code >= 500 and r2.status_code >= 500 and HUELLA() == h0 and q(f'SELECT movimiento_id IS NULL FROM guias_remision WHERE id={g}') == 't', (r1.status_code, r2.status_code, h0, HUELLA()))
    psql('DROP TRIGGER prueba_fallo ON entrega_operaciones; DROP FUNCTION prueba_fallo();', PB); s1 = stock('MAT-CLA'); r = por_excepcion(h, 'MAT-CLA', 1, cl); ok('P13_reintento_tras_fallo_una_salida', r.status_code == 201 and stock('MAT-CLA') == s1 - 1, (r.status_code, r.text[:120]))
    # --- Cola: salida de ensayo encolada; al cerrar sin recibo no descuenta ni cierra; con recibo descuenta una vez.
    h, ha = entrar('admin.v10'), entrar('almacen.v10'); inv = h.post('/api/inventarios-fisicos', dict(almacen_codigo='ALM-001', fecha_ajuste=HOY, responsable_nombre='Responsable ficticio')).json()['id']; r = h.post(f'/api/inventarios-fisicos/{inv}/iniciar', dict()); assert r.status_code in (200, 201), r.text[:160]
    s1 = stock('MAT-VAL'); cl = str(uuid.uuid4()); r = por_excepcion(h, 'MAT-VAL', 1, cl); ok('Q01_entra_en_cola_sin_descontar', r.status_code in (200, 201, 202) and stock('MAT-VAL') == s1 and q(f"SELECT operacion_pendiente_id IS NOT NULL FROM entrega_operaciones WHERE clave_idempotencia='{cl}'") == 't', (r.status_code, r.text[:160]))
    d = h.get(f'/api/inventarios-fisicos/{inv}').json()['detalles']; r = h.put(f'/api/inventarios-fisicos/{inv}/conteos', dict(detalles=[dict(detalle_id=x['id'], conteo_fisico=str(x['stock_sistema'])) for x in d])); assert r.status_code == 200, r.text[:200]; r = h.post(f'/api/inventarios-fisicos/{inv}/analizar', dict()); assert r.status_code in (200, 201), r.text[:200]; parar()
    arrancar(KARDEX_ENSAYO_RECIBO=None); h = entrar('admin.v10'); h0 = HUELLA(); au0 = int(q("SELECT count(*) FROM auditoria WHERE accion='RECHAZAR_SALIDA_ENSAYO'")); r = h.post(f'/api/inventarios-fisicos/{inv}/cerrar', dict(fecha=HOY)); ok('Q02_cierre_sin_recibo_no_aplica_la_cola', r.status_code == 409 and HUELLA() == h0 and q(f'SELECT estado FROM inventarios_fisicos WHERE id={inv}') != 'CERRADO', (r.status_code, r.text[:200], h0, HUELLA())); ok('Q03_cierre_rechazado_auditado', int(q("SELECT count(*) FROM auditoria WHERE accion='RECHAZAR_SALIDA_ENSAYO'")) > au0 and 'cola=' in q("SELECT detalle FROM auditoria WHERE accion='RECHAZAR_SALIDA_ENSAYO' ORDER BY id DESC LIMIT 1")); parar()
    arrancar(); h = entrar('admin.v10'); print('INTEGRIDAD antes de cerrar', json.dumps(h.get('/api/integridad').json().get('problemas'), ensure_ascii=False)[:600], flush=True); r = h.post(f'/api/inventarios-fisicos/{inv}/cerrar', dict(fecha=HOY)); ok('Q04_cierre_con_recibo_aplica_una_vez', r.status_code in (200, 201) and stock('MAT-VAL') == s1 - 1, (r.status_code, r.text[:200], stock('MAT-VAL'))); ok('Q05_operacion_enlazada', q(f"SELECT movimiento_id IS NOT NULL FROM entrega_operaciones WHERE clave_idempotencia='{cl}'") == 't'); r = por_excepcion(h, 'MAT-VAL', 1, cl); ok('Q06_reintento_tras_aplicar', r.status_code == 200 and stock('MAT-VAL') == s1 - 1, (r.status_code, r.text[:120]))
    # --- 14: GRE cancelada y salida revertida.
    g = guia('MAT-CLA', 1); r = h.post(f'/api/gre/guias/{g}/cancelar', dict(motivo='Ensayo de cancelación')); ok('P14_cancela_guia', r.status_code == 200, (r.status_code, r.text[:120])); s1 = stock('MAT-CLA'); r = por_guia(h, g, 'MAT-CLA', 1); ok('P14_guia_cancelada_no_sale', r.status_code == 409 and stock('MAT-CLA') == s1, (r.status_code, r.text[:120]))
    g = guia('MAT-VAL', 1); s1 = stock('MAT-VAL'); lv = lotes('MAT-VAL'); r = por_guia(h, g, 'MAT-VAL', 1); m = r.json()['movimiento_id']; ok('P14_sale', r.status_code == 201 and stock('MAT-VAL') == s1 - 1); r = h.post(f'/api/entregas/{m}/anular', dict(motivo='Ensayo de reversión')); ok('P14_revierte_una_vez', r.status_code in (200, 201) and stock('MAT-VAL') == s1 and lotes('MAT-VAL') == lv, (r.status_code, r.text[:120]))
    pr = h.get('/api/integridad').json(); R['_HALLAZGO_previo_integridad_tras_anular'] = dict(ok=True, detalle=str([(x['tipo'], x['detalle']) for x in pr['problemas']])[:300]); print('HALLAZGO integridad tras anular', pr['total_problemas'], flush=True)
    ser = h.get('/api/gre/series').json()[0]['id']; r = h.post(f'/api/gre/guias/{g}/reservar-correlativo', dict(serie_id=ser)); r = h.post(f'/api/gre/guias/{g}/preparar-envio', dict(operacion_id=str(uuid.uuid4()))); ok('P14_salida_revertida_no_prepara_envio', r.status_code == 409 and q(f"SELECT count(*) FROM gre_outbox_5e WHERE guia_id={g}") == '0', (r.status_code, r.text[:140]))
    r = por_guia(h, g, 'MAT-VAL', 1); ok('P14_guia_revertida_no_vuelve_a_salir', r.status_code == 409 and stock('MAT-VAL') == s1, (r.status_code, r.text[:120]))
    # --- 15: el recibo no autoriza un despacho real. Guía marcada ACEPTADA solo en esta copia: sin CDR confiable no sale, ni por entrega ni por confirmar.
    g = guia('MAT-VAL', 1); psql(f"UPDATE guias_remision SET estado='ACEPTADA' WHERE id={g}", PB); s1 = stock('MAT-VAL'); r1 = por_guia(h, g, 'MAT-VAL', 1); r2 = h.post(f'/api/gre/guias/{g}/confirmar-entrega'); ok('P15_recibo_no_sustituye_cdr', r1.status_code >= 400 and r2.status_code >= 400 and stock('MAT-VAL') == s1, (r1.status_code, r2.status_code, r1.text[:100], r2.text[:100]))
    print('INTEGRIDAD tras P15', json.dumps(h.get('/api/integridad').json().get('problemas'), ensure_ascii=False)[:500], flush=True)
    psql(f"UPDATE guias_remision SET estado='VALIDADA' WHERE id={g}", PB); print('INTEGRIDAD guia restaurada', h.get('/api/integridad').json().get('total_problemas'), flush=True)
    ok('P15_ningun_modo_real_registrado', q("SELECT count(*) FROM entrega_operaciones WHERE modo_documental NOT LIKE '%\\_ENSAYO' ESCAPE '\\'") == '0', q('SELECT string_agg(DISTINCT modo_documental,chr(44)) FROM entrega_operaciones')); ok('P15_despacho_real_cerrado', 'DESPACHO_REAL_AUTORIZADO = False' in (BACK / 'app/services/gre_externa.py').read_text(encoding='utf-8')); ok('P15_cola_sunat_no_procesada', q("SELECT count(*) FROM gre_outbox_5e WHERE estado NOT IN ('PENDIENTE_ENVIO','PREPARADA')") == '0')
    # --- GRE externa nueva, con el guardián único.
    modulo(False); g = externa_verificada('MAT-CEM', 2); s1 = stock('MAT-CEM'); cl = str(uuid.uuid4()); r = por_externa(h, g, 'MAT-CEM', 2, cl); ok('X10_externa_opera_y_rotula', r.status_code == 201 and stock('MAT-CEM') == s1 - 2 and q(f"SELECT modo_documental FROM entrega_operaciones WHERE gre_externa_id={g}") == 'GRE_EXTERNA_ENSAYO', (r.status_code, r.text[:140])); r = por_externa(h, g, 'MAT-CEM', 2, cl); ok('X11_reintento', r.status_code == 200 and stock('MAT-CEM') == s1 - 2)
    g = externa_verificada('MAT-CEM', 1); s1 = stock('MAT-CEM'); res = []; ts = [threading.Thread(target=lambda: res.append(por_externa(h, g, 'MAT-CEM', 1).status_code)) for _ in range(5)]; [t.start() for t in ts]; [t.join(120) for t in ts]; ok('X12_concurrencia', sorted(res) == [201, 409, 409, 409, 409] and stock('MAT-CEM') == s1 - 1, (res, stock('MAT-CEM'))); modulo(True)
    # --- 8: empresa ajena, con el guardián superado a propósito solo en este proceso; y una segunda organización real cierra el ensayo.
    parar(); prog = "import os,sys; from unittest import mock\nfrom fastapi import HTTPException\nfrom sqlalchemy import create_engine,select\nfrom sqlalchemy.orm import Session\nfrom app.services import gre_externa as g, gre as s\nfrom app.models.usuario import Usuario\nE=create_engine(os.environ['DATABASE_URL'])\nwith Session(E) as db:\n  u=db.scalar(select(Usuario).where(Usuario.username=='admin.v10')); db.expunge(u); u.tenant_id=-999\n  with mock.patch.object(g,'ensayo_habilitado',lambda d:True), mock.patch.object(g,'_exigir_sin_gre_integrada',lambda *a:None):\n    try: g.comprobar_para_salida(db,u,int(sys.argv[1]),None); print('SIN_ERROR')\n    except HTTPException as e: print('EXTERNA',e.status_code)\n  try: s._guia(db,u,int(sys.argv[2]),bloquear=True); print('SIN_ERROR')\n  except HTTPException as e: print('GUIA',e.status_code)\n  db.rollback()\nE.dispose()"
    g = q('SELECT min(id) FROM guias_remision'); r = subprocess.run([PY, '-c', prog, str(x_neg), g], cwd=str(BACK), env=env_api() | dict(DATABASE_URL=url_su().replace('/' + DB, '/' + PB)), capture_output=True, text=True, encoding='utf-8', errors='replace', stdin=subprocess.DEVNULL, timeout=120); ok('P8_empresa_ajena_404_en_externa_y_guia', 'EXTERNA 404' in r.stdout and 'GUIA 404' in r.stdout and 'SIN_ERROR' not in r.stdout, (r.stdout[-90:], r.stderr[-180:].replace(leer('postgres_superuser'), '***')))
    psql(f"INSERT INTO tenants(id,codigo,nombre,activo) VALUES(-94101,'SEG_OTRA','Otra empresa sintetica',TRUE)", PB); arrancar(); h = entrar('admin.v10'); h0 = HUELLA(); r = por_excepcion(h, 'MAT-VAL', 1); ok('P8_segunda_organizacion_cierra_el_ensayo', r.status_code == 409 and HUELLA() == h0 and 'ORGANIZACION_DISTINTA' in q("SELECT detalle FROM auditoria WHERE accion='RECHAZAR_SALIDA_ENSAYO' ORDER BY id DESC LIMIT 1"), (r.status_code, r.text[:120]))
finally:
    parar()
    try: psql(f'DROP DATABASE IF EXISTS {PB} WITH (FORCE)', 'postgres')
    except SystemExit: print('BASE_PRUEBAS_NO_ELIMINADA')
    if not abierto(PG2): shutil.rmtree(ZONA, ignore_errors=True)
    RES.write_text(json.dumps(R, ensure_ascii=False, indent=1), encoding='utf-8'); f = [k for k, v in R.items() if not v['ok']]; print('TOTAL', len(R) - len(f), '/', len(R), 'FALLOS', f, 'ZONA', ZONA.exists(), 'PG2', abierto(PG2))
