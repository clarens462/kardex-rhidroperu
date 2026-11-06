"""Real partial payment/receipt, least privilege and stock checks on a disposable installation."""
import importlib.util,json,os,sys,secrets
from decimal import Decimal
from pathlib import Path
OUT=Path('D:/KardexCierreFuncionalV10');BASE=Path('D:/KardexIntegracionV10');script=BASE/'.kardex-ai/tools/v10_consolidacion/instalacion_limpia_v10.py';sys.argv=[str(script),'orders-volume-focus'];spec=importlib.util.spec_from_file_location('receipt_clean',script);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);m.ENV0['KARDEX_CABEZA']='c6d7e8f9a0b1';os.environ.update(m.ENV0)
ns={'__name__':'receipt_fixture_adapter'};exec(compile((m.H/'ab_v10.py').read_text(encoding='utf-8').split('accion = sys.argv[1]')[0],str(m.H/'ab_v10.py'),'exec'),ns);a9=ns['a9'];checks=[];c=None;completed=False
def check(name,value):checks.append(dict(name=name,passed=bool(value)));print('PASS' if value else 'FAIL',name,flush=True);assert value,name
def data(r):assert r.status_code in (200,201),(r.status_code,r.text[:250]);return r.json()
try:
 assert not m.raiz('a').exists() and not m.abierto(55481);assert m.instalar('a')
 c=a9.Cliente('a');c.arrancar();h=a9.entrar(c.api,c.cfg['administrador']['usuario'],c.leer('admin.txt'));warehouse=next(x['codigo'] for x in c.cfg['almacenes'] if x['rol_operativo']=='PRINCIPAL');area=c.cfg['areas_requerimiento'][0]['codigo'];today=a9.HOY
 company=data(h.get('/api/empresas-gestionadas'))[0];project=data(h.get('/api/proyectos'))[0];product=data(h.post('/api/compras/catalogos/productos',dict(codigo='REC-001',descripcion='Material sintético para recepción parcial',unidad='UND')));provider=data(h.post('/api/compras/catalogos/proveedores',dict(razon_social='Proveedor de ensayo recepción',ruc='20100000006')))
 req=data(h.post('/api/requerimientos',dict(area_codigo=area,almacen_codigo=warehouse,fecha=today,proyecto_id=project['id'],detalles=[dict(producto_id=product['id'],cantidad=10)])));data(h.post(f"/api/requerimientos/{req['id']}/enviar",{}));quote=data(h.post(f"/api/requerimientos/{req['id']}/cotizaciones",dict(proveedor_id=provider['id'],numero='REC-COT-1',fecha=today,detalles=[dict(requerimiento_detalle_id=req['detalles'][0]['id'],cantidad=10,precio_unitario=4)])));data(h.multipart(f"/api/cotizaciones/{quote['id']}/archivo",{}));data(h.post(f"/api/requerimientos/{req['id']}/cotizaciones/enviar-revision",{}));data(h.post(f"/api/cotizaciones/{quote['id']}/aprobar-pago",{}));qd=quote['detalles'][0]['id']
 order=data(h.post(f"/api/cotizaciones/{quote['id']}/orden-compra",dict(empresa_compradora_id=company['id'],fecha_emision=today,igv_porcentaje=18,datos_pdf={},detalles=[dict(cotizacion_detalle_id=qd,cantidad=10)])))
 from concurrent.futures import ThreadPoolExecutor
 def create(i):return data(h.post('/api/requerimientos',dict(area_codigo=area,almacen_codigo=warehouse,fecha=today,proyecto_id=project['id'],observacion=f'Requerimiento sintético de volumen {i}',detalles=[dict(producto_id=product['id'],cantidad=1)])))
 with ThreadPoolExecutor(max_workers=4) as pool:list(pool.map(create,range(104)))
 firstpage=data(h.get('/api/requerimientos?limite=100&offset=0'));check('reproduced_original_order_outside_first_100',firstpage['total']==105 and req['id'] not in {x['id'] for x in firstpage['items']})
 from orders_browser_v10 import run
 run(c,h,check,order);completed=True
except BaseException as error:
 (OUT/'ORDERS_ERROR.txt').write_text(type(error).__name__+': '+str(error)[:1000],encoding='utf-8');raise
finally:
 if c:c.parar()
 cleanup=m.detener_y_borrar('a');(OUT/'ORDERS_FOCUS.json').write_text(json.dumps(dict(completed=completed,checks=checks,pass_count=sum(x['passed'] for x in checks),fail_count=sum(not x['passed'] for x in checks),cleanup=cleanup),ensure_ascii=False,indent=1),encoding='utf-8');print('CLEANUP',cleanup,flush=True)
