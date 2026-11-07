"""Small adapter to the existing installer and real API client, no alternate framework."""
import importlib.util,json,os,sys,hashlib
from datetime import date
from pathlib import Path
BASE=Path('D:/KardexIntegracionV10');OUT=Path('D:/KardexEppReturnsV10')

def contexto(tag,head='e8f9a0b1c2d3'):
    driver=BASE/'.kardex-ai/tools/v10_consolidacion/instalacion_limpia_v10.py';sys.argv=[str(driver),tag]
    spec=importlib.util.spec_from_file_location('epp_clean',driver);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);m.ENV0['KARDEX_CABEZA']=head;os.environ.update(m.ENV0)
    ns={'__name__':'epp_fixture_adapter'};exec(compile((m.H/'ab_v10.py').read_text(encoding='utf-8').split('accion = sys.argv[1]')[0],str(m.H/'ab_v10.py'),'exec'),ns)
    return m,ns['a9']

def data(r):
    assert r.status_code in (200,201),(r.status_code,r.text[:450])
    return r.json()

def historial_hashes(c):
    return {t:hashlib.sha256(c.q(f"SELECT coalesce(json_agg(x ORDER BY x::text),'[]'::json)::text FROM(SELECT row_to_json(t) x FROM {t} t)s").encode()).hexdigest() for t in ('entregas_epp','entregas_epp_detalles','movimientos','movimiento_detalles','consumos_fifo','lotes','stock_almacen','trabajadores')}

def preparar(c,a9,grupo=0):
    suffix="" if grupo==0 else "-"+str(grupo)
    h=a9.entrar(c.api,c.cfg['administrador']['usuario'],c.leer('admin.txt'));hoy=date.today().isoformat();warehouse=next(a['codigo'] for a in c.cfg['almacenes'] if a['rol_operativo']=='EPP');project=data(h.get('/api/proyectos'))[0]['id']
    prefix=str(2099400000+grupo);ruc=next(prefix+str(i) for i in range(10) if c.q(f"SELECT kardex_ruc_valido('{prefix}{i}')")=='t')
    prov=data(h.post('/api/compras/catalogos/proveedores',dict(razon_social='Proveedor sintético EPP retornable'+suffix,ruc=ruc)))
    tipo=data(h.post('/api/epp/tipos',dict(codigo='RETORNO'+suffix,nombre='Equipo sintético retornable'+suffix,categoria='Ensayo controlado')))
    producto=data(h.post('/api/epp/productos',dict(codigo='EPP-RET-001'+suffix,descripcion='Equipo sintético con trazabilidad FIFO',unidad='UND',tipo_epp_id=tipo['id'],stock_minimo=0)))
    for qty,cost,doc in [(2,10,'EPP-IN-10'),(2,20,'EPP-IN-20')]:data(h.post('/api/compras',dict(fecha=hoy,proveedor_id=prov['id'],almacen_codigo=warehouse,tipo_documento='FACTURA',numero_documento=doc+suffix,detalles=[dict(producto_id=producto['producto_id'],cantidad=qty,costo_unitario=cost)])))
    cargo=data(h.post('/api/epp/cargos',dict(nombre='Puesto sintético de retorno'+suffix)))
    data(h.post('/api/epp/matrices',dict(cargo_id=cargo['id'],nombre='Matriz sintética retorno'+suffix,vigencia_desde=hoy,detalles=[dict(tipo_epp_id=tipo['id'],cantidad_requerida=4)])))
    workers=[data(h.post('/api/epp/trabajadores',dict(documento=doc+suffix,nombre_completo=name+suffix,cargo_id=cargo['id']))) for doc,name in [('SINT-RET-A','Trabajador sintético A'),('SINT-RET-B','Trabajador sintético B')]]
    entrega=data(h.post('/api/epp/entregas',dict(fecha=hoy,trabajador_id=workers[0]['id'],proyecto_id=project,tipo_documento='FICHA_EPP',numero_documento='EPP-ORIGEN-RET'+suffix,detalles=[dict(producto_epp_id=producto['producto_epp_id'],cantidad=4)])))
    return dict(warehouse=warehouse,project=project,provider=prov['id'],product=producto,workers=workers,delivery=entrega,hoy=hoy)
