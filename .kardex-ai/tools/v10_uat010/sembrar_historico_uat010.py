"""DEV_UAT010: datos históricos ficticios ANTES de UAT-010, con el código 329b3eb (UAT010_FASE=BASE) y solo por la API real.
- Trabajadores con el texto libre «area» (algunos parecidos a nombres de áreas futuras: nunca deben asignarse solos), sin texto, e inactivos.
- Una tercera configuración de requerimientos (OPERACIONES) con catálogo restringido, además de ALMACEN y SEGURIDAD del instalador.
- Un segundo ADMIN (admin2.uat) SIN almacenes.editar: no debe recibir areas.gestionar al migrar.
Resultado sin secretos: SEMILLA_HISTORICO_UAT010.json."""
import json, secrets, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from uat import *
from cliente_http import entrar, lista

assert FASE_BASE, 'EJECUTAR_CON_UAT010_FASE=BASE (código histórico)'
SALIDA = RAIZ / 'SEMILLA_HISTORICO_UAT010.json'; assert not SALIDA.exists(), 'YA_SEMBRADA'
R = {}


def paso(n, r, *esp):
    ok = r.status_code in (esp or (200, 201)); R[n] = dict(ok=ok, estado=r.status_code, **({} if ok else dict(detalle=r.text[:300])))
    print('PASS' if ok else 'FAIL', n, '' if ok else r.text[:200], flush=True)
    return r.json() if ok and r.body[:1] in b'{[' else None


h = entrar('admin.uat')
cargos = {}
for nombre in ('Supervisor de campo', 'Operario', 'Capataz', 'Soldador', 'Almacenero', 'Prevencionista'):
    cargos[nombre] = (paso(f'cargo_{nombre}', h.post('/api/epp/cargos', dict(nombre=f'{nombre} (ficticio)'))) or {}).get('id')
# (nombre, cargo, texto libre histórico del campo «area»)
TRABAJADORES = [('Luis Paredes Ficticio', 'Supervisor de campo', 'Operaciones'), ('Marco Cáceres Ficticio', 'Operario', 'operaciones'), ('Elena Vargas Ficticia', 'Operario', 'OPERACIONES DE CAMPO'),
                ('Pedro Rojas Ficticio', 'Capataz', 'Logística'), ('Julia Ramos Ficticia', 'Operario', 'obra sur'), ('Raúl Chávez Ficticio', 'Soldador', None),
                ('Sonia Lima Ficticia', 'Almacenero', 'almacen'), ('Ana Mendoza Ficticia', 'Almacenero', 'Logistica y almacen'), ('Jorge Ticona Ficticio', 'Capataz', 'Mantenimiento norte'),
                ('Rosa Quispe Ficticia', 'Supervisor de campo', 'Administración'), ('Carmen Huamán Ficticia', 'Prevencionista', 'SSOMA'), ('Diego Salas Ficticio', 'Operario', 'seguridad')]
ids = {}
for i, (nombre, cargo, area) in enumerate(TRABAJADORES, 10):
    x = paso(f'trabajador_{i}', h.post('/api/epp/trabajadores', dict(documento=f'4{i:07d}', nombre_completo=nombre, cargo_id=cargos.get(cargo), area=area)))
    if x: ids[nombre] = x['id']
# Dos trabajadores inactivos (uno con texto parecido a un área): deben conservar su historia sin moverse.
for nombre, area in (('Tomás Inactivo Ficticio', 'Operaciones'), ('Lucía Retirada Ficticia', None)):
    x = paso(f'inactivo_{nombre}', h.post('/api/epp/trabajadores', dict(documento=f'5{len(ids):07d}', nombre_completo=nombre, cargo_id=cargos.get('Operario'), area=area)))
    if x:
        ids[nombre] = x['id']; paso(f'desactiva_{nombre}', h.crudo('PATCH', f"/api/epp/trabajadores/{x['id']}", json.dumps(dict(activo=False)).encode()))

alm = {a['codigo']: a['id'] for a in lista(h.get('/api/almacenes').json())}
cfg = paso('config_operaciones', h.post('/api/almacenes/areas-requerimiento', dict(codigo='OPERACIONES', nombre='Operaciones (configuración previa)')))
if cfg:
    paso('config_operaciones_almacen', h.put(f"/api/almacenes/areas-requerimiento/{cfg['id']}/almacenes/{alm['ALM-GEN']}", dict(activo=True, catalogo_abierto=False)))
    productos = lista(h.get('/api/compras/catalogos/productos?pagina=1&limite=50&paginado=true').json())[:4]
    paso('config_operaciones_lista', h.put(f"/api/almacenes/areas-requerimiento/{cfg['id']}/almacenes/{alm['ALM-GEN']}/productos", dict(producto_ids=[p['id'] for p in productos])))

area_org = lista(h.get('/api/usuarios').json())[0]['area_organizacional_id']
u = 'admin2.uat'
if not (SEC / f'{u}.dpapi').exists(): guardar(u, secrets.token_urlsafe(15))
paso('usuario_admin2', h.post('/api/usuarios', dict(username=u, nombre='Admin2 UAT (ficticio, sin almacenes.editar)', password=leer(u), rol='ADMIN', area_organizacional_id=area_org)))
usuarios = json.loads((RAIZ / 'USUARIOS.json').read_text(encoding='utf-8')); usuarios[u] = 'ADMIN sin almacenes.editar — ve áreas por su rol, no las gestiona'
(RAIZ / 'USUARIOS.json').write_text(json.dumps(usuarios, ensure_ascii=False, indent=1), encoding='utf-8')

fallos = [k for k, v in R.items() if not v['ok']]
R['_resumen'] = dict(trabajadores=psql('SELECT count(*) FROM trabajadores'), inactivos=psql('SELECT count(*) FROM trabajadores WHERE NOT activo'),
                     con_texto=psql("SELECT count(*) FROM trabajadores WHERE coalesce(area,'')<>''"), configuraciones=psql('SELECT string_agg(codigo, \',\' ORDER BY codigo) FROM areas_requerimiento'),
                     usuarios=psql('SELECT count(*) FROM usuarios'), fallos=fallos)
SALIDA.write_text(json.dumps(R, ensure_ascii=False, indent=1), encoding='utf-8')
print('TOTAL', sum(v['ok'] for k, v in R.items() if not k.startswith('_')), '/', len(R) - 1, 'FALLOS', fallos); print(json.dumps(R['_resumen'], ensure_ascii=False))
