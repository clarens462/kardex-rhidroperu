"""UAT-009: histórico FICTICIO de 7 meses (mayo-noviembre 2026) para revisar el dashboard de Reportes. Solo por la API real de la instancia
desechable (SQL solo para leer), después de sembrar_uat.py demo. Usa productos propios del histórico para que el FIFO avance en orden
cronológico sin tocar los lotes de la semilla. Cada mes: compras a varios proveedores, entregas a cuatro obras y alguna devolución.
Determinista (sin azar). Resultado sin secretos: SEMILLA_UAT009.json."""
import json, sys, uuid
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from uat import *
from cliente_http import entrar, lista

SALIDA = RAIZ / 'SEMILLA_UAT009.json'; assert not SALIDA.exists(), 'YA_SEMBRADA'
R = {}


def paso(n, r, *esp):
    c = r.status_code in (esp or (200, 201)); R[n] = dict(ok=c, estado=r.status_code, **({} if c else dict(detalle=r.text[:300])))
    if not c: print('FAIL', n, r.status_code, r.text[:300], flush=True)
    return r.json() if c and r.body[:1] in b'{[' else None


h = entrar('admin.uat')
obras = {p['nombre']: p['id'] for p in lista(h.get('/api/proyectos').json())}
EMPRESA = next(e for e in lista(h.get('/api/empresas-gestionadas').json()) if e['tipo'] == 'PRINCIPAL')['id']
for nombre in ('Obra Ficticia Valle Verde', 'Obra Ficticia Puerto Sol'):
    if nombre not in obras:
        x = paso(f'obra_{nombre}', h.post('/api/proyectos', dict(nombre=nombre, empresa_id=EMPRESA)))
        obras[nombre] = x['id']
u = {x['username']: x['id'] for x in lista(h.get('/api/usuarios').json())}
for o in (obras['Obra Ficticia Valle Verde'], obras['Obra Ficticia Puerto Sol']):
    for nom in ('almacen.uat', 'jefe.uat', 'contabilidad.uat', 'consulta.uat'):
        if nom in u: paso(f'asigna_{nom}_{o}', h.put(f'/api/proyectos/{o}/usuarios/{u[nom]}', dict(activo=True)))
prov = {p['razon_social']: p['id'] for p in lista(h.get('/api/compras/catalogos/proveedores').json())}
for razon, ruc in (('Aceros Ficticios del Sur (prueba)', '20999999930'), ('Concretos Ficticios Andinos (prueba)', '20999999949')):
    if razon not in prov:
        prov[razon] = paso(f'proveedor_{ruc}', h.post('/api/compras/catalogos/proveedores', dict(razon_social=razon, ruc=ruc)))['id']
PV = list(prov.values())
P = {}
for cod, des, und in (('HIS-ACE', 'Acero corrugado ficticio 3/8', 'UND'), ('HIS-LAD', 'Ladrillo ficticio King Kong', 'MLL'), ('HIS-CON', 'Concreto premezclado ficticio f\'c 210', 'M3'),
                      ('HIS-MAD', 'Madera ficticia para encofrado', 'P2'), ('HIS-ALA', 'Alambre ficticio N.° 16', 'KG'), ('HIS-YES', 'Yeso ficticio 25 kg', 'BLS')):
    P[cod] = paso(f'producto_{cod}', h.post('/api/compras/catalogos/productos', dict(codigo=cod, descripcion=des, unidad=und, marca='FICTICIA')))['id']
COSTO = {'HIS-ACE': 32, 'HIS-LAD': 780, 'HIS-CON': 290, 'HIS-MAD': 4.2, 'HIS-ALA': 6.5, 'HIS-YES': 18}
# Compras por mes: (día, proveedor, {producto: cantidad}); el costo sube un poco cada mes para que el FIFO tenga capas distintas.
MESES = ['2026-05', '2026-06', '2026-07', '2026-08', '2026-09', '2026-10', '2026-11']
COMPRAS = [
    {'HIS-ACE': 300, 'HIS-LAD': 6, 'HIS-CON': 25, 'HIS-MAD': 600, 'HIS-ALA': 120, 'HIS-YES': 60},
    {'HIS-ACE': 220, 'HIS-LAD': 4, 'HIS-CON': 30, 'HIS-MAD': 300, 'HIS-ALA': 80},
    {'HIS-ACE': 400, 'HIS-LAD': 8, 'HIS-CON': 40, 'HIS-YES': 80},
    {'HIS-ACE': 180, 'HIS-CON': 20, 'HIS-MAD': 500, 'HIS-ALA': 60},
    {'HIS-ACE': 350, 'HIS-LAD': 6, 'HIS-CON': 45, 'HIS-YES': 40},
    {'HIS-ACE': 260, 'HIS-LAD': 5, 'HIS-CON': 35, 'HIS-MAD': 400, 'HIS-ALA': 90},
    {'HIS-ACE': 120, 'HIS-CON': 15, 'HIS-YES': 30},
]
# Entregas por mes a cada obra (fracción de lo comprado ese mes); las obras se alternan para que el ranking cambie.
OBRAS = list(obras.values())
REPARTO = [(0, .35), (1, .25), (2, .2), (3, .1)]
DEVOLUCION = {'2026-06': ('HIS-MAD', 40), '2026-08': ('HIS-ACE', 25), '2026-10': ('HIS-YES', 6)}
n = 0
for i, mes in enumerate(MESES):
    compra = COMPRAS[i]
    items = list(compra.items())
    for j, mitad in enumerate((items[: (len(items) + 1) // 2], items[(len(items) + 1) // 2:])):
        if not mitad: continue
        n += 1
        paso(f'compra_{mes}_{j}', h.post('/api/compras', dict(fecha=f'{mes}-{3 + 4 * j:02d}', proveedor_id=PV[(i + j) % len(PV)], almacen_codigo='ALM-GEN', tipo_documento='FACTURA',
                                                              numero_documento=f'F-HIS-{n:03d}', detalles=[dict(producto_id=P[c], cantidad=q, costo_unitario=f'{COSTO[c] * (1 + .015 * i):.2f}') for c, q in mitad])))
    for k, (o, frac) in enumerate(REPARTO):
        obra = OBRAS[(o + i) % len(OBRAS)]
        det = [dict(producto_id=P[c], cantidad=max(1, int(q * frac))) for c, q in items]
        paso(f'entrega_{mes}_{k}', h.post('/api/entregas', dict(fecha=f'{mes}-{12 + 3 * k:02d}', proyecto_id=obra, detalles=det, clave_idempotencia=str(uuid.uuid4()),
                                                              excepcion_gre=dict(codigo='SIN_TRASLADO_EXTERNO', motivo='Entrega en el mismo local (histórico ficticio UAT-009)'))), 201)
    if mes in DEVOLUCION:
        c, q = DEVOLUCION[mes]
        paso(f'devolucion_{mes}', h.post('/api/devoluciones', dict(fecha=f'{mes}-25', proyecto_id=OBRAS[i % len(OBRAS)], tipo_documento='GUIA_INGRESO', numero_documento=f'DEV-HIS-{mes}',
                                                                   detalles=[dict(producto_id=P[c], cantidad=q)])))
fallos = [k for k, v in R.items() if not v['ok']]
resumen = dict(obras=len(OBRAS), proveedores=len(PV), meses=MESES, movimientos=psql("SELECT count(*) FROM movimientos"), por_tipo=psql("SELECT string_agg(tipo || ':' || c, ', ') FROM (SELECT tipo, count(*) c FROM movimientos GROUP BY 1) x"),
               pasos=len(R), fallos=fallos)
SALIDA.write_text(json.dumps(resumen, ensure_ascii=False, indent=1), encoding='utf-8')
print('TOTAL', len(R), '/', len(R) - len(fallos), 'FALLOS', fallos); print(json.dumps(resumen, ensure_ascii=False))
