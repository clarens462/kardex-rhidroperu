"""UAT-010B, riesgos adicionales pedidos por el propietario. Destructiva: después se restaura respaldos/migrada_uat010b.dump.
A. Carrera «desactivar la asociación almacén–área / crear requerimiento»:
   - prueba determinista: una transacción de prueba hace lo mismo que areas_requerimiento.asociar (FOR UPDATE de la configuración y
     activo=false de la asociación) mientras la API crea; contra el código certificado 5bd889d (API temporal en 8132) y contra la rama;
   - carrera real con hilos: altas y desactivación de la asociación simultáneas, sin errores 500 y con filas == altas aceptadas;
   - el almacén no puede desactivarse mientras tenga asociaciones (por eso esa variante no es alcanzable).
B. Autorización del catálogo:
   - catálogo de SELECCIÓN de un área restringida: solo quien puede pedir a su nombre (miembro o excepción); área abierta: igual que antes;
   - sin existencias ni costos en las respuestas de selección;
   - el catálogo general (catalogos.productos.ver) no se bloquea por la política de áreas;
   - existencias (/api/stock) solo para quien tiene stock.ver, comprobado rol por rol contra sus concesiones reales.
Resultado: resultados/RIESGOS_UAT010B.json."""
import datetime, json, sys, threading, time
from pathlib import Path
import psycopg
sys.path.insert(0, str(Path(__file__).parent))
from uat import *
import cliente_http
from cliente_http import entrar

R = {}; BASE_API, BASE_BACK = 8132, Path('D:/KardexFixUAT010/backend')
HOY = (datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(hours=5)).date().isoformat()
CAMPOS_SELECCION = {'id', 'codigo', 'descripcion', 'marca', 'unidad'}


def caso(n, ok, **d):
    R[n] = dict(ok=bool(ok), **d); print('PASS' if ok else 'FAIL', n, '' if ok else json.dumps(d, ensure_ascii=False, default=str)[:500], flush=True)


def j(r):
    try: return r.json()
    except Exception: return None


def q(sql): return psql(sql)
def crear(h, config, prod): return h.post('/api/requerimientos', dict(area_codigo=config, almacen_codigo='ALM-GEN', fecha=HOY, detalles=[dict(producto_id=int(prod), cantidad='1')]))
def filas(cfg): return int(q(f'SELECT count(*) FROM requerimientos WHERE area_requerimiento_id={cfg}'))


def en_paralelo(fns):
    out = [None] * len(fns); b = threading.Barrier(len(fns))
    def correr(i, f): b.wait(); out[i] = f()
    hs = [threading.Thread(target=correr, args=(i, f)) for i, f in enumerate(fns)]
    for t in hs: t.start()
    for t in hs: t.join()
    return out


def configuracion(adm, codigo):
    area = j(adm.post('/api/areas', dict(codigo=codigo, nombre=f'Riesgo {codigo}')))['id']
    cfg = j(adm.post(f'/api/areas/{area}/configuracion', dict(codigo=codigo)))['id']
    r = adm.put(f'/api/almacenes/areas-requerimiento/{cfg}/almacenes/{ALM}', dict(activo=True, catalogo_abierto=True))
    assert r.status_code == 200, r.text[:200]
    return area, cfg


def determinista(puerto, etiqueta):
    """Retiene la configuración como asociar() y desactiva la asociación mientras la API crea; devuelve lo medido."""
    cliente_http.API = puerto
    adm, alm = entrar('admin.uat'), entrar('almacen.uat'); _, cfg = configuracion(adm, f'ASOC-{etiqueta}'); salida = {}
    with psycopg.connect(f"postgresql://postgres:{leer('postgres_superuser')}@127.0.0.1:{PG}/{DB}", autocommit=False) as cx:
        cx.execute(f'SELECT 1 FROM areas_requerimiento WHERE id={cfg} FOR UPDATE')
        t = threading.Thread(target=lambda: salida.setdefault('r', crear(alm, f'ASOC-{etiqueta}', PROD))); t.start(); time.sleep(1.5)
        espero = t.is_alive()
        cx.execute(f'UPDATE areas_requerimiento_almacenes SET activo=false WHERE area_requerimiento_id={cfg} AND almacen_id={ALM}'); cx.commit()
    t.join(60)
    return dict(espero_al_bloqueo=espero, estado_http=salida['r'].status_code, requerimientos_en_asociacion_cerrada=filas(cfg))


assert not FASE_BASE; codigo_certificado(); iniciar_pg(); verificar_identidad(); iniciar_api()
assert q('SELECT version_num FROM alembic_version') == 'd1e2f3a4b5c6' and q('SELECT count(*) FROM areas_requerimiento WHERE solo_usuarios_area') == '0', 'INSTANCIA_NO_RESTAURADA'
ALM = q("SELECT id FROM almacenes WHERE codigo='ALM-GEN'"); PROD = q('SELECT min(id) FROM productos WHERE activo')
U = dict(x.split('|') for x in q('SELECT username, id FROM usuarios').splitlines())
LOG = q("SELECT id FROM areas_organizacionales WHERE codigo='LOGISTICA'")

# ------------------------------------------------------------ A. Asociación almacén–área
head = subprocess.run(['git', '-C', str(BASE_BACK.parent), 'rev-parse', 'HEAD'], capture_output=True, text=True).stdout.strip()
assert head == BASE_HEAD and not abierto(BASE_API), 'BASE_O_PUERTO_8132'
proc = None
try:
    proc = subprocess.Popen([PY, str(HERR / 'lanzar_api_auditada.py'), str(BASE_API)], cwd=str(BASE_BACK), env=env_api(), stdin=subprocess.DEVNULL,
                            stdout=open(LOGS / 'api_base_riesgos.log', 'ab'), stderr=subprocess.STDOUT, creationflags=0x08000000 | 0x00000200)
    esperar(BASE_API, 'API_BASE', 300)
    antes = determinista(BASE_API, 'ANTES')
finally:
    if proc is not None: subprocess.run(['taskkill', '/T', '/F', '/PID', str(proc.pid)], capture_output=True, stdin=subprocess.DEVNULL)
    for _ in range(40):
        if not abierto(BASE_API): break
        time.sleep(.5)
caso('api_base_detenida', not abierto(BASE_API))
caso('asociacion_defecto_reproducido_en_5bd889d', antes['estado_http'] == 201 and antes['requerimientos_en_asociacion_cerrada'] == 1, **antes)
despues = determinista(API, 'DESPUES')
caso('asociacion_corregida_en_rama', despues['espero_al_bloqueo'] and despues['estado_http'] == 422 and despues['requerimientos_en_asociacion_cerrada'] == 0, **despues)

cliente_http.API = API
adm, alm, jefe, cont, con, hse, adm2, prov = (entrar(u) for u in ('admin.uat', 'almacen.uat', 'jefe.uat', 'contabilidad.uat', 'consulta.uat', 'hse.uat', 'admin2.uat', 'proveedor.uat'))
rondas, viol = [], []
for n in range(1, 9):
    _, cfg = configuracion(adm, f'ASOC-R{n}')
    out = en_paralelo([lambda: crear(alm, f'ASOC-R{n}', PROD) for _ in range(5)]
                      + [lambda: adm.put(f'/api/almacenes/areas-requerimiento/{cfg}/almacenes/{ALM}', dict(activo=False, catalogo_abierto=True))])
    aceptadas = sum(o.status_code == 201 for o in out[:5]); despues_cierre = crear(alm, f'ASOC-R{n}', PROD).status_code
    rondas.append(dict(aceptadas=aceptadas, cierre=out[5].status_code, filas=filas(cfg), alta_tras_cierre=despues_cierre))
    if any(o.status_code >= 500 for o in out) or filas(cfg) != aceptadas or out[5].status_code != 200 or despues_cierre != 422:
        viol.append(rondas[-1])
caso('asociacion_carrera_real_consistente', not viol, violaciones=viol, rondas=rondas)
almacenes = j(adm.get('/api/almacenes')); alm_gen = next(a for a in (almacenes if isinstance(almacenes, list) else almacenes.get('items', [])) if a['codigo'] == 'ALM-GEN')
r = adm.crudo('PATCH', f"/api/almacenes/{ALM}/estado", json.dumps(dict(activo=False, actualizado_en=alm_gen['actualizado_en'])).encode())
caso('almacen_asociado_no_se_desactiva', r.status_code == 409 and 'áreas asignadas' in r.text and q(f'SELECT activo FROM almacenes WHERE id={ALM}') == 't', estado=r.status_code, cuerpo=r.text[:200])

# ------------------------------------------------------------ B. Catálogo
FOTO = (HERR / 'migracion_historica_uat010b.py').read_text(encoding='utf-8').split("FOTO = '''", 1)[1].split("'''", 1)[0]


def foto():
    r = subprocess.run([PY, '-c', FOTO], cwd=str(BACK), env=env_api() | dict(URL_MIGRACION=url_su()), capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=900, stdin=subprocess.DEVNULL)
    linea = next((l for l in r.stdout.splitlines() if l.startswith('FOTO=')), None)
    if r.returncode or linea is None: raise SystemExit('FOTO_FALLO: ' + ocultar(r.stderr[-300:]))
    return json.loads(linea[5:])


def general_estados(): return {u: h.get('/api/compras/catalogos/productos?paginado=true&pagina=1&limite=5').status_code for u, h in (('almacen', alm), ('contabilidad', cont), ('jefe', jefe), ('admin', adm))}


def seleccion(h, config): return h.crudo('GET', f'/api/requerimientos/catalogos/productos?area_codigo={config}&almacen_codigo=ALM-GEN&limite=50')
abierta = {u: seleccion(h, 'ALMACEN').status_code for u, h in (('almacen', alm), ('contabilidad', cont), ('jefe', jefe))}
caso('seleccion_area_abierta_igual_que_antes', set(abierta.values()) == {200}, estados=abierta)
items = j(seleccion(alm, 'ALMACEN')) or []
caso('seleccion_sin_existencias_ni_costos', items and all(set(i) <= CAMPOS_SELECCION for i in items), campos=sorted({k for i in items for k in i}))
general_antes, foto_antes = general_estados(), foto()
assert adm.put(f'/api/areas/{LOG}/configuracion/alcance', dict(solo_usuarios_area=True, motivo='Prueba de catálogo restringido')).status_code == 200
caso('seleccion_restringida_ajeno_403', seleccion(cont, 'ALMACEN').status_code == 403 and seleccion(jefe, 'ALMACEN').status_code == 403)
caso('seleccion_restringida_admin_no_exento_403', seleccion(adm, 'ALMACEN').status_code == 403)
caso('seleccion_restringida_miembro_200', seleccion(alm, 'ALMACEN').status_code == 200)
adm.post(f'/api/areas/{LOG}/excepciones', dict(usuario_id=int(U['jefe.uat']), toda_la_empresa=False, motivo='Prueba de catálogo con excepción'))
caso('seleccion_con_excepcion_200', seleccion(jefe, 'ALMACEN').status_code == 200)
caso('seleccion_otra_area_abierta_sigue_200', seleccion(cont, 'OPE-NORTE').status_code == 200)
general = general_estados()
caso('catalogo_general_no_depende_de_la_politica', general == general_antes and 200 in general.values(), con_politica=general, sin_politica=general_antes)
foto_despues = foto()
caso('politica_y_excepcion_no_cambian_permisos', foto_despues == foto_antes,
     diferencias={u: sorted(set(foto_despues.get(u, [])) ^ set(foto_antes.get(u, []))) for u in foto_antes if foto_despues.get(u) != foto_antes.get(u)})
stock = {}
for u, h in (('admin.uat', adm), ('admin2.uat', adm2), ('almacen.uat', alm), ('jefe.uat', jefe), ('contabilidad.uat', cont), ('consulta.uat', con), ('hse.uat', hse), ('proveedor.uat', prov)):
    concedido = any(c == 'stock.ver' or c.startswith('stock.ver@') for c in foto_despues.get(u, []))
    stock[u] = dict(listado=h.get('/api/stock').status_code, almacenes=h.get('/api/stock/almacenes').status_code, stock_ver=concedido)
# Propiedad de seguridad (intento 2): quien recibe existencias tiene stock.ver y quien no lo tiene recibe 403. Que una concesión limitada a
# un almacén HSE no abra el listado general es una restricción previa más estricta, no una exposición (intento 1 lo exigía por error).
caso('existencias_solo_con_stock_ver', all(v['stock_ver'] for v in stock.values() if 200 in (v['listado'], v['almacenes']))
     and all(v['listado'] == 403 and v['almacenes'] == 403 for v in stock.values() if not v['stock_ver'])
     and any(not v['stock_ver'] for v in stock.values()), por_usuario=stock)
caso('excepcion_no_da_existencias', any(c.startswith('stock.ver') for c in foto_antes.get('jefe.uat', [])) == stock['jefe.uat']['stock_ver'])

(RAIZ / 'resultados').mkdir(exist_ok=True)
(RAIZ / 'resultados' / 'RIESGOS_UAT010B.json').write_text(json.dumps(R, ensure_ascii=False, indent=1, default=str), encoding='utf-8')
fallos = [k for k, v in R.items() if not v['ok']]
print('TOTAL', len(R) - len(fallos), '/', len(R), 'FALLOS', fallos)
