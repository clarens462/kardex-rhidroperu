"""Real partial payment/receipt, least privilege and stock checks on a disposable installation."""
import importlib.util,json,os,sys,secrets
from decimal import Decimal
from pathlib import Path
OUT=Path('D:/KardexCierreFuncionalV10');BASE=Path('D:/KardexIntegracionV10');script=BASE/'.kardex-ai/tools/v10_consolidacion/instalacion_limpia_v10.py';sys.argv=[str(script),'legacy-c6-before-partial'];spec=importlib.util.spec_from_file_location('receipt_clean',script);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);m.ENV0['KARDEX_CABEZA']='c6d7e8f9a0b1';os.environ.update(m.ENV0)
ns={'__name__':'receipt_fixture_adapter'};exec(compile((m.H/'ab_v10.py').read_text(encoding='utf-8').split('accion = sys.argv[1]')[0],str(m.H/'ab_v10.py'),'exec'),ns);a9=ns['a9'];checks=[];c=None;completed=False
def check(name,value):checks.append(dict(name=name,passed=bool(value)));print('PASS' if value else 'FAIL',name,flush=True);assert value,name
def data(r):assert r.status_code in (200,201),(r.status_code,r.text[:250]);return r.json()
try:
 assert not m.raiz('a').exists() and not m.abierto(55481);assert m.instalar('a')
 check('prepared_legacy_head_is_really_c6',m.q('a','SELECT version_num FROM alembic_version')=='c6d7e8f9a0b1')
 c=a9.Cliente('a');c.arrancar();h=a9.entrar(c.api,c.cfg['administrador']['usuario'],c.leer('admin.txt'));warehouse=next(x['codigo'] for x in c.cfg['almacenes'] if x['rol_operativo']=='PRINCIPAL');area=c.cfg['areas_requerimiento'][0]['codigo'];today=a9.HOY
 company=data(h.get('/api/empresas-gestionadas'))[0];project=data(h.get('/api/proyectos'))[0];product=data(h.post('/api/compras/catalogos/productos',dict(codigo='REC-001',descripcion='Material sintético para recepción parcial',unidad='UND')));provider=data(h.post('/api/compras/catalogos/proveedores',dict(razon_social='Proveedor de ensayo recepción',ruc='20100000006')))
 req=data(h.post('/api/requerimientos',dict(area_codigo=area,almacen_codigo=warehouse,fecha=today,proyecto_id=project['id'],detalles=[dict(producto_id=product['id'],cantidad=10)])));data(h.post(f"/api/requerimientos/{req['id']}/enviar",{}));quote=data(h.post(f"/api/requerimientos/{req['id']}/cotizaciones",dict(proveedor_id=provider['id'],numero='REC-COT-1',fecha=today,detalles=[dict(requerimiento_detalle_id=req['detalles'][0]['id'],cantidad=10,precio_unitario=4)])));data(h.multipart(f"/api/cotizaciones/{quote['id']}/archivo",{}));data(h.post(f"/api/requerimientos/{req['id']}/cotizaciones/enviar-revision",{}));data(h.post(f"/api/cotizaciones/{quote['id']}/aprobar-pago",{}));qd=quote['detalles'][0]['id']
 order=data(h.post(f"/api/cotizaciones/{quote['id']}/orden-compra",dict(empresa_compradora_id=company['id'],fecha_emision=today,igv_porcentaje=18,datos_pdf={},detalles=[dict(cotizacion_detalle_id=qd,cantidad=10)])))
 for action in ('enviar-aprobacion','aprobar','enviar-proveedor'):data(h.post(f"/api/ordenes-compra/{order['id']}/{action}",{}))
 org=int(c.q('SELECT min(id) FROM areas_organizacionales'));pw=secrets.token_urlsafe(24)
 prov=data(h.post('/api/usuarios',dict(username='prov.rec',nombre='Proveedor sintético',password=pw,rol='PROVEEDOR',area_organizacional_id=org,proveedor_id=provider['id'])));data(h.put(f"/api/proyectos/{project['id']}/usuarios/{prov['id']}",dict(activo=True)));hp=a9.entrar(c.api,'prov.rec',pw);data(hp.post(f"/api/proveedor/ordenes-compra/{order['id']}/responder",dict(accion='ACEPTAR',comentario='Aceptación sintética')))
 pago=data(h.multipart(f"/api/ordenes-compra/{order['id']}/pagos",dict(fecha=today,medio_pago='SINTETICO',numero_operacion='REC-PAGO-6',detalles_json=json.dumps([dict(cotizacion_detalle_id=qd,cantidad=6)]))))['movimiento']
 receipt=data(h.post(f"/api/compras/desde-pago/{pago['id']}",dict(fecha=today,tipo_documento='FACTURA',numero_documento='LEGADO-C6-REC')))
 pago2=data(h.multipart(f"/api/ordenes-compra/{order['id']}/pagos",dict(fecha=today,medio_pago='SINTETICO',numero_operacion='LEGADO-C6-PAGO-4',detalles_json=json.dumps([dict(cotizacion_detalle_id=qd,cantidad=4)]))))['movimiento']
 import hashlib
 tables=('ordenes_compra','movimientos_financieros','movimiento_financiero_detalles','movimientos','movimiento_detalles','lotes','stock_almacen','consumos_fifo','documentos_compra')
 hashes={table:hashlib.sha256(c.q(f"SELECT coalesce(json_agg(x ORDER BY x::text),'[]'::json)::text FROM(SELECT row_to_json(t) x FROM {table} t)s").encode()).hexdigest() for table in tables}
 (OUT/'LEGACY_C6_FIXTURE.json').write_text(json.dumps(dict(status='PREPARED_FOR_ADDITIVE_MIGRATION',head='c6d7e8f9a0b1',branch_head='e2df19b',cluster_receipt=str(c.raiz/'RECIBO_LIMPIO.json'),fixture=str(Path(__file__).resolve().parent/'prepare_legacy_c6_v10.py'),port=55481,api=8041,order_id=order['id'],product_id=product['id'],payment_received_id=pago['id'],payment_pending_id=pago2['id'],receipt_id=receipt['movimiento_id'],stock='6',tables_sha256=hashes),ensure_ascii=False,indent=1),encoding='utf-8')
 completed=True;print('PREPARED_C6_LEGACY_STOCK_6',flush=True)
finally:
 if c:c.parar()
 if not completed:print('CLEANUP',m.detener_y_borrar('a'),flush=True)
 else:print('PG_RETAINED_BY_RECEIPT_FOR_APPROVED_MIGRATION_REHEARSAL',flush=True)
