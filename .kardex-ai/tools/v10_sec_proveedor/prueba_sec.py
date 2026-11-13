"""DEV_SEC_PROVEEDOR: pruebas de la corrección pre-integración sobre kx_sec (dos organizaciones ficticias), comparando la API certificada
740155b (8151) con la rama corregida (8152) sobre los mismos datos. Resultado: resultados/PRUEBA_SEC.json.
1. Matriz de acceso de /api/almacenes/operativos y /modulos por cuenta, sin sesión y con token falso.
2. Contenido: cada cuenta interna recibe solo los almacenes y módulos de su organización.
3. Barrido de todas las rutas GET sin parámetros con las 11 cuentas en ambas API: solo cambian las 4 celdas del proveedor (A y B en las dos rutas).
4. Aislamiento: ninguna respuesta 200 de una organización contiene identificadores de la otra.
5. Regresiones en Compras, Requerimientos, Stock, Entregas y GRE con la API corregida, contrastadas con la certificada.
6. Existencias, lotes, movimientos y permisos sin cambios durante las pruebas; el caso 30/31 del ensayo, repetido."""
import hashlib, json, sys, urllib.error, urllib.request
from datetime import date
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from uat import *

R = {}; HOY = date.today().isoformat()
def caso(n, ok, **d):
    R[n] = dict(ok=bool(ok), **d); print('PASS' if ok else 'FAIL', n, '' if ok else json.dumps(d, ensure_ascii=False, default=str)[:600], flush=True)
def http(puerto, m, ruta, token=None, cuerpo=None):
    q = urllib.request.Request(f'http://127.0.0.1:{puerto}{ruta}', data=json.dumps(cuerpo).encode() if cuerpo is not None else None, method=m,
                               headers={'Content-Type': 'application/json', **({'Authorization': 'Bearer ' + token} if token else {})})
    try:
        with urllib.request.urlopen(q, timeout=120) as x: return x.status, x.read()
    except urllib.error.HTTPError as e: return e.code, e.read()
def entrar(puerto, u):
    s, b = http(puerto, 'POST', '/api/auth/login', cuerpo=dict(username=u, password=leer(u))); assert s == 200, (u, s); return json.loads(b)['access_token']
def q(sql): return psql('BEGIN TRANSACTION READ ONLY;\n' + sql + ';\nCOMMIT;').removeprefix('BEGIN').removesuffix('COMMIT').strip()
HISTORICAS = ('stock_almacen', 'lotes', 'movimientos', 'movimiento_detalles', 'consumos_fifo', 'permisos', 'asignaciones_permiso', 'alcances_permiso', 'roles', 'usuarios', 'almacenes', 'tenant_modulos')
def huella(): return {t: q(f"SELECT count(*)||':'||coalesce(md5(string_agg(to_jsonb(t)::text, '|' ORDER BY to_jsonb(t)::text)),'') FROM {t} t") for t in HISTORICAS}


codigo_certificado(); verificar_identidad(); assert abierto(API) and abierto(API_BASE)
antes = huella()
CUENTAS = {'admin.uat': 'A', 'admin2.uat': 'A', 'almacen.uat': 'A', 'jefe.uat': 'A', 'contabilidad.uat': 'A', 'hse.uat': 'A', 'consulta.uat': 'A', 'proveedor.uat': 'A',
           'admin.b': 'B', 'almacen.b': 'B', 'proveedor.b': 'B'}
ROL = dict(l.split('|') for l in q("SELECT string_agg(username||'|'||rol, E'\\n') FROM usuarios").splitlines())
TOK = {p: {u: entrar(p, u) for u in CUENTAS} for p in (API_BASE, API)}
ALM = {o: set(q(f"SELECT string_agg(codigo, ',') FROM almacenes WHERE tenant_id=(SELECT id FROM tenants WHERE codigo='{c}')").split(','))
       for o, c in (('A', 'UAT_PROPIETARIO_V10'), ('B', 'ORG_B_SINTETICA'))}
RUTAS = ('/api/almacenes/operativos', '/api/almacenes/modulos')

# 1-2. Matriz y contenido
matriz = {}
for p, nombre in ((API_BASE, '740155b'), (API, 'corregida')):
    for u, o in CUENTAS.items():
        for r in RUTAS:
            s, b = http(p, 'GET', r, TOK[p][u]); matriz[f'{nombre}|{u}|{r}'] = dict(estado=s, cuerpo=b.decode('utf-8', 'replace')[:300])
    for r in RUTAS:
        matriz[f'{nombre}|sin_sesion|{r}'] = dict(estado=http(p, 'GET', r)[0]); matriz[f'{nombre}|token_falso|{r}'] = dict(estado=http(p, 'GET', r, 'x.y.z')[0])
R['matriz'] = matriz
est = lambda api, u, r: matriz[f'{api}|{u}|{r}']['estado']
caso('reproduce_740155b_proveedor_recibe_200', all(est('740155b', u, r) == 200 for u in ('proveedor.uat', 'proveedor.b') for r in RUTAS))
caso('corregida_proveedor_403', all(est('corregida', u, r) == 403 for u in ('proveedor.uat', 'proveedor.b') for r in RUTAS))
internos = [u for u in CUENTAS if ROL[u] != 'PROVEEDOR']
caso('corregida_internos_conservan_acceso', all(est('corregida', u, r) == 200 for u in internos for r in RUTAS))
caso('autenticacion_401_ambas_api', all(matriz[f'{a}|{x}|{r}']['estado'] == 401 for a in ('740155b', 'corregida') for x in ('sin_sesion', 'token_falso') for r in RUTAS))
cont = {}
for u in internos:
    o = CUENTAS[u]; op = json.loads(matriz[f'corregida|{u}|/api/almacenes/operativos']['cuerpo'] or '{}')
    codigos = {v['codigo'] for v in op.values() if v}; cont[u] = sorted(codigos)
    if not codigos or not codigos <= ALM[o] or codigos & ALM['B' if o == 'A' else 'A']: cont[u] = ('FUERA_DE_SU_ORGANIZACION', sorted(codigos))
caso('operativos_solo_de_su_organizacion', not any(isinstance(v, tuple) for v in cont.values()), por_cuenta=cont)
mod = {u: json.loads(matriz[f'corregida|{u}|/api/almacenes/modulos']['cuerpo']) for u in internos}
caso('modulos_de_su_organizacion', all(m == mod['admin.uat'] for u, m in mod.items() if CUENTAS[u] == 'A') and all(m == mod['admin.b'] for u, m in mod.items() if CUENTAS[u] == 'B')
     and mod['admin.uat'] != mod['admin.b'] and mod['admin.b'].get('gre') is True and mod['admin.b'].get('hse') is False, A=mod['admin.uat'], B=mod['admin.b'])
caso('internos_mismo_contenido_que_740155b', all(matriz[f'corregida|{u}|{r}']['cuerpo'] == matriz[f'740155b|{u}|{r}']['cuerpo'] for u in internos for r in RUTAS))

# 3-4. Barrido completo en ambas API y aislamiento por contenido
o = json.loads(urllib.request.urlopen(f'http://127.0.0.1:{API}/openapi.json').read())
rutas = sorted(p for p, v in o['paths'].items() if 'get' in v and '{' not in p)
barrido, fugas = {}, []
marcas = {'A': ['UAT_PROPIETARIO_V10', *ALM['A']], 'B': ['ORG_B_SINTETICA', 'Organización B ficticia', 'PROVEEDOR B FICTICIO', *ALM['B']]}
for p, nombre in ((API_BASE, '740155b'), (API, 'corregida')):
    for u, org in CUENTAS.items():
        for r in rutas:
            s, b = http(p, 'GET', r, TOK[p][u]); barrido[f'{nombre}|{u}|{r}'] = s
            if s == 200 and nombre == 'corregida':
                txt = b.decode('utf-8', 'replace'); ajena = 'B' if org == 'A' else 'A'
                vistos = [m for m in marcas[ajena] if f'"{m}"' in txt or m in txt and len(m) > 12]
                if vistos: fugas.append((u, r, vistos[:3]))
cambios = sorted(f'{u}|{r}: {barrido[f"740155b|{u}|{r}"]}->{barrido[f"corregida|{u}|{r}"]}' for u in CUENTAS for r in rutas if barrido[f'740155b|{u}|{r}'] != barrido[f'corregida|{u}|{r}'])
esperados = sorted(f'{u}|{r}: 200->403' for u in ('proveedor.uat', 'proveedor.b') for r in RUTAS)
caso('barrido_solo_cambian_las_4_celdas_del_proveedor', cambios == esperados, rutas=len(rutas), cuentas=len(CUENTAS), cambios=cambios)
caso('barrido_sin_5xx', not [k for k, v in barrido.items() if v >= 500], con_5xx=[k for k, v in barrido.items() if v >= 500][:5])
caso('aislamiento_sin_identificadores_de_la_otra_organizacion', not fugas, fugas=fugas[:10])
prov200 = sorted(r for r in rutas if barrido[f'corregida|proveedor.uat|{r}'] == 200 and not r.startswith(('/api/proveedor', '/api/auth')))
R['caso_30_31_proveedor_200_fuera_de_su_portal'] = dict(antes=sorted(r for r in rutas if barrido[f'740155b|proveedor.uat|{r}'] == 200 and not r.startswith(('/api/proveedor', '/api/auth'))), despues=prov200)
sin_datos = all(r in ('/', '/api/estado') or r.endswith(('/capacidades', '/capacidad')) for r in prov200)
caso('caso_30_31_proveedor_sin_datos_internos', sin_datos and http(API, 'GET', '/api/stock', TOK[API]['proveedor.uat'])[0] == 403, despues=prov200)
caps = {r: json.loads(http(API, 'GET', r, TOK[API]['proveedor.uat'])[1]) for r in prov200 if r.endswith(('/capacidades', '/capacidad'))}
caso('caso_30_31_capacidades_del_proveedor_todas_falsas', all(v is False for c in caps.values() for v in c.values() if isinstance(v, bool)), capacidades=caps)

# 5. Regresiones funcionales (Compras, Requerimientos, Stock, Entregas, GRE) con la API corregida frente a la certificada
for p, nombre in ((API_BASE, '740155b'), (API, 'corregida')):
    t = TOK[p]['almacen.uat']
    prods = json.loads(http(p, 'GET', '/api/requerimientos/catalogos/productos?area_codigo=ALMACEN&almacen_codigo=ALM-GEN', t)[1] or b'{}')
    prods = prods if isinstance(prods, list) else prods.get('items', [])
    s, b = http(p, 'POST', '/api/requerimientos', t, dict(area_codigo='ALMACEN', almacen_codigo='ALM-GEN', fecha=HOY, observacion='Prueba de seguridad (sintética)',
                                                           detalles=[dict(producto_id=int(prods[0]['id']), cantidad='1')]))
    stock_prod = q("SELECT producto_id FROM stock_almacen s JOIN almacenes a ON a.id=s.almacen_id WHERE a.tenant_id=1 AND s.cantidad>=1 ORDER BY producto_id LIMIT 1")
    sim = http(p, 'POST', '/api/entregas/simular', t, dict(fecha=HOY, proyecto_id=int(q('SELECT min(id) FROM proyectos WHERE tenant_id=1')), detalles=[dict(producto_id=int(stock_prod), cantidad='1')]))
    R[f'funcional_{nombre}'] = dict(requerimiento=s, stock=http(p, 'GET', '/api/stock', t)[0], compras=http(p, 'GET', '/api/movimientos?tipo=COMPRA', t)[0],
        ordenes=http(p, 'GET', '/api/ordenes-compra', TOK[p]['admin.uat'])[0], entregas_simular=sim[0], gre_capacidad=json.loads(http(p, 'GET', '/api/gre-simulada/capacidad', t)[1]),
        stock_b_no_ve_a=http(p, 'GET', '/api/stock', TOK[p]['almacen.b'])[1].decode('utf-8', 'replace').count('ALM-GEN'))
fb, fc = R['funcional_740155b'], R['funcional_corregida']
caso('regresion_funcional_igual_a_740155b', {k: v for k, v in fb.items()} == {k: v for k, v in fc.items()} and fc['requerimiento'] == 201 and fc['stock'] == 200
     and fc['stock_b_no_ve_a'] == 0, certificada=fb, corregida=fc)
caso('gre_sin_despacho_real_ni_sunat', fc['gre_capacidad'].get('despacho_real') in (False, None) and fc['gre_capacidad'].get('sunat') in (False, None), gre=fc['gre_capacidad'])

# 6. Existencias, movimientos y permisos sin cambios; red solo local
despues = huella()
caso('historicos_y_permisos_sin_cambios', despues == antes, distintas=[t for t in HISTORICAS if antes[t] != despues[t]])
red = [json.loads(l) for l in (LOGS / 'red_api.jsonl').read_text(encoding='utf-8').splitlines() if l.strip()] if (LOGS / 'red_api.jsonl').exists() else []
caso('sin_red_externa', not [x for x in red if not any(k in x.get('destino', '') for k in ('127.0.0.1', "'::1'", 'localhost'))], eventos=len(red))
(RAIZ / 'resultados' / 'PRUEBA_SEC.json').write_text(json.dumps(R, ensure_ascii=False, indent=1, default=str), encoding='utf-8')
n = [v for v in R.values() if isinstance(v, dict) and 'ok' in v]; print('TOTAL', sum(v['ok'] for v in n), '/', len(n))
