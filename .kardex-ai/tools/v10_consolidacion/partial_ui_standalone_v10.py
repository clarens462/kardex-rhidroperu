"""Continuation of the receipted migration rehearsal: concurrency, annulment and real inventory queue."""
import importlib.util,json,os,sys,uuid
from decimal import Decimal
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
OUT=Path('D:/KardexCierreFuncionalV10');BASE=Path('D:/KardexIntegracionV10');script=BASE/'.kardex-ai/tools/v10_consolidacion/instalacion_limpia_v10.py';sys.argv=[str(script),'partial-ui-standalone'];spec=importlib.util.spec_from_file_location('partial_clean',script);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);m.ENV0['KARDEX_CABEZA']='d7e8f9a0b1c2';os.environ.update(m.ENV0)
ns={'__name__':'partial_fixture_adapter'};exec(compile((m.H/'ab_v10.py').read_text(encoding='utf-8').split('accion = sys.argv[1]')[0],str(m.H/'ab_v10.py'),'exec'),ns);a9=ns['a9'];checks=[];c=None;completed=False
def check(name,value):checks.append(dict(name=name,passed=bool(value)));print('PASS' if value else 'FAIL',name,flush=True);assert value,name
def data(r):assert r.status_code in (200,201),(r.status_code,r.text[:700]);return r.json()
try:
 assert not m.raiz('a').exists() and not m.abierto(55481);assert m.instalar('a');c=a9.Cliente('a');c.arrancar();h=a9.entrar(c.api,c.cfg['administrador']['usuario'],c.leer('admin.txt'));warehouse=next(x['codigo'] for x in c.cfg['almacenes'] if x['rol_operativo']=='PRINCIPAL')
 product=data(h.post('/api/compras/catalogos/productos',dict(codigo='UI-PARCIAL-6',descripcion='Material sintético para recepción parcial',unidad='UND')))['id'];data(h.post('/api/compras/catalogos/proveedores',dict(razon_social='Proveedor parcial sintético',ruc='20100000006')))
 stock=lambda:Decimal(m.q('a',f'SELECT coalesce(sum(cantidad),0) FROM stock_almacen WHERE producto_id={product}'))
 from secrets import token_urlsafe
 company=data(h.get('/api/empresas-gestionadas'))[0];project=data(h.get('/api/proyectos'))[0];provider=data(h.get('/api/compras/catalogos/proveedores'))[0];area=c.cfg['areas_requerimiento'][0]['codigo']
 req=data(h.post('/api/requerimientos',dict(area_codigo=area,almacen_codigo=warehouse,fecha=a9.HOY,proyecto_id=project['id'],detalles=[dict(producto_id=product,cantidad=6)])));data(h.post(f"/api/requerimientos/{req['id']}/enviar",{}));quote=data(h.post(f"/api/requerimientos/{req['id']}/cotizaciones",dict(proveedor_id=provider['id'],numero='PARCIAL-UI-6',fecha=a9.HOY,detalles=[dict(requerimiento_detalle_id=req['detalles'][0]['id'],cantidad=6,precio_unitario=4)])));data(h.multipart(f"/api/cotizaciones/{quote['id']}/archivo",{}));data(h.post(f"/api/requerimientos/{req['id']}/cotizaciones/enviar-revision",{}));data(h.post(f"/api/cotizaciones/{quote['id']}/aprobar-pago",{}));qd=quote['detalles'][0]['id']
 order=data(h.post(f"/api/cotizaciones/{quote['id']}/orden-compra",dict(empresa_compradora_id=company['id'],fecha_emision=a9.HOY,igv_porcentaje=18,datos_pdf={},detalles=[dict(cotizacion_detalle_id=qd,cantidad=6)])))
 for action in ('enviar-aprobacion','aprobar','enviar-proveedor'):data(h.post(f"/api/ordenes-compra/{order['id']}/{action}",{}))
 pw=token_urlsafe(24);org=int(c.q('SELECT min(id) FROM areas_organizacionales'));user=data(h.post('/api/usuarios',dict(username='prov.partial',nombre='Proveedor ensayo parcial',password=pw,rol='PROVEEDOR',area_organizacional_id=org,proveedor_id=provider['id'])));data(h.put(f"/api/proyectos/{project['id']}/usuarios/{user['id']}",dict(activo=True)));hp=a9.entrar(c.api,'prov.partial',pw);data(hp.post(f"/api/proveedor/ordenes-compra/{order['id']}/responder",dict(accion='ACEPTAR',comentario='Ensayo parcialidad física')))
 pay=data(h.multipart(f"/api/ordenes-compra/{order['id']}/pagos",dict(fecha=a9.HOY,medio_pago='SINTETICO',numero_operacion='PAGO-UNICO-6',detalles_json=json.dumps([dict(cotizacion_detalle_id=qd,cantidad=6)]))))['movimiento']
 from partial_browser_v10 import run
 run(c,h,check,order,pay,product,stock());completed=True
except BaseException as error:
 (OUT/'PARTIAL_UI_ERROR.txt').write_text(type(error).__name__+': '+str(error)[:1600],encoding='utf-8');raise
finally:
 if c:c.parar()
 (OUT/'PARTIAL_UI.json').write_text(json.dumps(dict(completed=completed,checks=checks,pass_count=sum(x['passed'] for x in checks),fail_count=sum(not x['passed'] for x in checks),cleanup=m.detener_y_borrar('a')),ensure_ascii=False,indent=1),encoding='utf-8')
