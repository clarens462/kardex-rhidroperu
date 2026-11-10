"""DEV_UAT005: escenarios ficticios de UAT-005 por la API real (SQL solo para leer), sobre la semilla demo de UAT-004:
- Almacenes: ALM-GEN (principal) con establecimiento 0001; ALM-PAT, patio de despacho sin código de establecimiento.
- Proyectos: Río Claro con una dirección y establecimiento 0002; Cerro Azul con varios puntos (Frente Norte con dirección propia,
  Torre A que hereda la del principal); Obra Ficticia Sin Ubicación (sin dirección ni ubigeo).
- Transporte (mismo maestro de conductores y vehículos): dos conductores válidos, uno con licencia que no cumple el formato GRE,
  un vehículo con conductor habitual y otro sin él; un proveedor de transporte con RUC válido.
- Pesos: unos productos con peso bruto unitario en KGM o TNE (arena en M3, fierro en TNE) y otros sin peso (clavos en KG, válvulas).
Resultado sin secretos: resultados/SEMILLA_UAT005.json."""
import json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from uat import *
from cliente_http import entrar, lista

R = {}


def paso(n, r, *esp):
    c = r.status_code in (esp or (200, 201)); R[n] = dict(ok=c, estado=r.status_code, **({} if c else dict(detalle=r.text[:300])))
    print('PASS' if c else 'FAIL', n, '' if c else (r.status_code, r.text[:300]), flush=True)
    return r.json() if c and r.body[:1] in b'{[' else None


def ruc(base10):
    resto = sum(int(d) * w for d, w in zip(base10, (5, 4, 3, 2, 7, 6, 5, 4, 3, 2))) % 11
    return base10 + str((11 - resto) % 10)


iniciar_pg(); verificar_identidad(); iniciar_api()
h = entrar('admin.uat')
alm = {a['codigo']: a for a in h.get('/api/almacenes').json()}
g = alm['ALM-GEN']
paso('almacen_gen_establecimiento', h.crudo('PATCH', f"/api/almacenes/{g['id']}", json.dumps(dict(codigo=g['codigo'], nombre=g['nombre'], rol_operativo=g['rol_operativo'], direccion=g['direccion'],
                                                                                                ubigeo=g['ubigeo'], codigo_establecimiento_sunat='0001', actualizado_en=g['actualizado_en'])).encode()))
paso('almacen_patio', h.post('/api/almacenes', dict(codigo='ALM-PAT', nombre='Patio de despacho (ficticio)', direccion='Av. Ficticia de Prueba 130', ubigeo='150103')))

proyectos = {p['nombre']: p for p in lista(h.get('/api/proyectos').json())}
rio, cerro = proyectos['Obra Ficticia Río Claro'], proyectos['Obra Ficticia Cerro Azul']
paso('proyecto_rio_establecimiento', h.put(f"/api/maestros-gre/proyectos/{rio['id']}/establecimiento", dict(codigo_establecimiento_sunat='0002')))
norte = paso('punto_frente_norte', h.post('/api/proyectos', dict(nombre='Cerro Azul · Frente Norte', tipo='FRENTE', padre_id=cerro['id'], empresa_id=cerro['empresa_id'],
                                                                 direccion='Jr. Ficticio 310 (frente norte)', ubigeo='150101')))
torre = paso('punto_torre_a', h.post('/api/proyectos', dict(nombre='Cerro Azul · Torre A', tipo='TORRE', padre_id=cerro['id'], empresa_id=cerro['empresa_id'])))
sin = paso('proyecto_sin_ubicacion', h.post('/api/proyectos', dict(nombre='Obra Ficticia Sin Ubicación', empresa_id=cerro['empresa_id'])))
usuarios = {u['username']: u['id'] for u in lista(h.get('/api/usuarios').json())}
for p in (x for x in (norte, torre, sin) if x):
    for u in ('almacen.uat', 'jefe.uat', 'consulta.uat'):
        paso(f"asigna_{u}_{p['id']}", h.put(f"/api/proyectos/{p['id']}/usuarios/{usuarios[u]}", dict(activo=True)))

prods = {p['codigo']: p['id'] for p in lista(h.get('/api/compras/catalogos/productos?limite=100').json())}
for cod, peso, unidad in (('MAT-CEM', '42.75', 'KGM'), ('MAT-TUB', '1.2', 'KGM'), ('MAT-GUA', '0.15', 'KGM'), ('MAT-ARE', '1.6', 'TNE'), ('MAT-FIE', '0.0089', 'TNE')):
    paso(f'peso_{cod}', h.put(f'/api/maestros-gre/productos/{prods[cod]}/peso', dict(peso_bruto_unitario=peso, unidad_peso_bruto=unidad)))

c1 = paso('conductor_carlos', h.post('/api/gre-simulada/maestro/conductores', dict(tipo_documento='1', numero_documento='99000911', nombres='Carlos', apellidos='Ficticio Ramos', licencia='Q99000911')))
paso('conductor_lucia', h.post('/api/gre-simulada/maestro/conductores', dict(tipo_documento='1', numero_documento='99000912', nombres='Lucía', apellidos='Ficticia Torres', licencia='Q99000912')))
paso('conductor_licencia_no_gre', h.post('/api/gre-simulada/maestro/conductores', dict(tipo_documento='1', numero_documento='99000913', nombres='Pedro', apellidos='Ficticio Soto', licencia='L-12345')))
paso('vehiculo_habitual', h.post('/api/gre-simulada/maestro/vehiculos', dict(placa='ZZZ998', descripcion='Camión ficticio 4 t', conductor_habitual_id=c1['id'] if c1 else None)))
paso('vehiculo_sin_habitual', h.post('/api/gre-simulada/maestro/vehiculos', dict(placa='ZZZ997', descripcion='Furgoneta ficticia')))
paso('transportista', h.post('/api/compras/catalogos/proveedores', dict(razon_social='Transportes Ficticios del Sur (prueba)', ruc=ruc('2099999993'), categorias_oferta=['TRANSPORTE'])))

R['_resumen'] = dict(almacenes=psql("SELECT string_agg(codigo||':'||coalesce(codigo_establecimiento_sunat,'-'),', ' ORDER BY codigo) FROM almacenes"),
                     proyectos=psql("SELECT string_agg(nombre||':'||coalesce(ubigeo,'-')||':'||coalesce(codigo_establecimiento_sunat,'-'),', ' ORDER BY id) FROM proyectos"),
                     pesos=psql("SELECT string_agg(codigo||':'||coalesce(peso_bruto_unitario::text||' '||unidad_peso_bruto,'sin peso'),', ' ORDER BY codigo) FROM productos"),
                     conductores=psql('SELECT count(*) FROM conductores'), vehiculos=psql('SELECT count(*) FROM vehiculos'))
(RAIZ / 'resultados').mkdir(exist_ok=True)
(RAIZ / 'resultados' / 'SEMILLA_UAT005.json').write_text(json.dumps(R, ensure_ascii=False, indent=1), encoding='utf-8')
fallos = [k for k, v in R.items() if k != '_resumen' and not v.get('ok')]
print('TOTAL', len(R) - 1 - len(fallos), '/', len(R) - 1, 'FALLOS', fallos); print(json.dumps(R['_resumen'], ensure_ascii=False))
if fallos: raise SystemExit(1)
