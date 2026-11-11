"""UAT-009B: complemento FICTICIO del histórico de UAT-009 para revisar los paneles nuevos (ranking de menor consumo, devoluciones por
proyecto y producto, movimientos por tipo con ajustes). Solo por la API real de la instancia desechable (SQL solo para leer), después de
sembrar_uat009.py. Determinista. Agrega: una obra de bajo consumo, tres devoluciones (una en noviembre, para el mes en curso), dos ajustes
positivos y dos negativos. Resultado sin secretos: SEMILLA_UAT009B.json."""
import json, sys, uuid
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from uat import *
from cliente_http import entrar, lista

SALIDA = RAIZ / 'SEMILLA_UAT009B.json'; assert not SALIDA.exists(), 'YA_SEMBRADA'
assert (RAIZ / 'SEMILLA_UAT009.json').exists(), 'FALTA_SEMBRAR_UAT009'
R = {}


def paso(n, r, *esp):
    c = r.status_code in (esp or (200, 201)); R[n] = dict(ok=c, estado=r.status_code, **({} if c else dict(detalle=r.text[:300])))
    if not c: print('FAIL', n, r.status_code, r.text[:300], flush=True)
    return r.json() if c and r.body[:1] in b'{[' else None


def producto(codigo): return int(psql(f"SELECT id FROM productos WHERE codigo='{codigo}'"))


def obra_que_recibio(codigo, desde, hasta):
    """Obra que más recibió el producto en el rango (para devolver a quien sí se le entregó)."""
    return int(psql(f"""SELECT m.proyecto_id FROM movimientos m JOIN movimiento_detalles d ON d.movimiento_id=m.id JOIN productos p ON p.id=d.producto_id
                        WHERE m.tipo='ENTREGA' AND m.estado='CONFIRMADO' AND p.codigo='{codigo}' AND m.fecha BETWEEN '{desde}' AND '{hasta}'
                        GROUP BY m.proyecto_id ORDER BY sum(d.cantidad) DESC, m.proyecto_id LIMIT 1"""))


h = entrar('admin.uat')
EMPRESA = next(e for e in lista(h.get('/api/empresas-gestionadas').json()) if e['tipo'] == 'PRINCIPAL')['id']
NOMBRE = 'Obra Ficticia Mantenimiento Norte'
obras = {p['nombre']: p['id'] for p in lista(h.get('/api/proyectos').json())}
if NOMBRE not in obras: obras[NOMBRE] = paso('obra_mantenimiento', h.post('/api/proyectos', dict(nombre=NOMBRE, empresa_id=EMPRESA)))['id']
NORTE = obras[NOMBRE]
u = {x['username']: x['id'] for x in lista(h.get('/api/usuarios').json())}
for nom in ('almacen.uat', 'jefe.uat', 'contabilidad.uat', 'consulta.uat'):
    if nom in u: paso(f'asigna_{nom}', h.put(f'/api/proyectos/{NORTE}/usuarios/{u[nom]}', dict(activo=True)))

# Obra de bajo consumo: dos entregas pequeñas (septiembre y principios de noviembre).
for fecha, det in (('2026-09-22', {'HIS-ALA': 4, 'HIS-YES': 2}), ('2026-11-04', {'HIS-ALA': 3})):
    paso(f'entrega_norte_{fecha}', h.post('/api/entregas', dict(fecha=fecha, proyecto_id=NORTE, detalles=[dict(producto_id=producto(c), cantidad=q) for c, q in det.items()],
                                                               clave_idempotencia=str(uuid.uuid4()), excepcion_gre=dict(codigo='SIN_TRASLADO_EXTERNO', motivo='Entrega en el mismo local (histórico ficticio UAT-009B)'))), 201)

# Devoluciones a obras que sí recibieron el producto.
for fecha, codigo, q, desde, hasta in (('2026-09-20', 'HIS-ALA', 5, '2026-08-01', '2026-08-31'), ('2026-11-08', 'HIS-ACE', 10, '2026-10-01', '2026-10-31'),
                                       ('2026-11-09', 'HIS-CON', 2, '2026-10-01', '2026-10-31')):
    paso(f'devolucion_{fecha}_{codigo}', h.post('/api/devoluciones', dict(fecha=fecha, proyecto_id=obra_que_recibio(codigo, desde, hasta), tipo_documento='GUIA_INGRESO',
                                                                          numero_documento=f'DEV-B-{fecha}-{codigo}', detalles=[dict(producto_id=producto(codigo), cantidad=q)])))

# Ajustes de inventario (sobrantes y faltantes de un conteo ficticio).
for signo, fecha, codigo, q in (('positivos', '2026-10-28', 'HIS-MAD', 50), ('negativos', '2026-08-29', 'HIS-ACE', 12),
                                ('positivos', '2026-11-03', 'HIS-YES', 4), ('negativos', '2026-11-05', 'HIS-LAD', 1)):
    paso(f'ajuste_{signo}_{fecha}', h.post(f'/api/ajustes/{signo}', dict(fecha=fecha, motivo=f'Conteo ficticio UAT-009B ({codigo})', numero_documento=f'AJ-B-{fecha}',
                                                                        detalles=[dict(producto_id=producto(codigo), cantidad=q)])), 201)

fallos = [k for k, v in R.items() if not v['ok']]
resumen = dict(movimientos=psql("SELECT count(*) FROM movimientos"), por_tipo=psql("SELECT string_agg(tipo || ':' || c, ', ' ORDER BY tipo) FROM (SELECT tipo, count(*) c FROM movimientos GROUP BY 1) x"),
               pasos=len(R), fallos=fallos)
SALIDA.write_text(json.dumps(resumen, ensure_ascii=False, indent=1), encoding='utf-8')
print('TOTAL', len(R), '/', len(R) - len(fallos), 'FALLOS', fallos); print(json.dumps(resumen, ensure_ascii=False))
