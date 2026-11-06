"""Continuation of the receipted migration rehearsal: concurrency, annulment and real inventory queue."""
import importlib.util,json,os,sys,uuid
from decimal import Decimal
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
OUT=Path('D:/KardexCierreFuncionalV10');BASE=Path('D:/KardexIntegracionV10');script=BASE/'.kardex-ai/tools/v10_consolidacion/instalacion_limpia_v10.py';sys.argv=[str(script),'partial-concurrency'];spec=importlib.util.spec_from_file_location('partial_clean',script);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);m.ENV0['KARDEX_CABEZA']='d7e8f9a0b1c2';os.environ.update(m.ENV0)
ns={'__name__':'partial_fixture_adapter'};exec(compile((m.H/'ab_v10.py').read_text(encoding='utf-8').split('accion = sys.argv[1]')[0],str(m.H/'ab_v10.py'),'exec'),ns);a9=ns['a9'];checks=[];c=None;completed=False
def check(name,value):checks.append(dict(name=name,passed=bool(value)));print('PASS' if value else 'FAIL',name,flush=True);assert value,name
def data(r):assert r.status_code in (200,201),(r.status_code,r.text[:700]);return r.json()
try:
 assert not m.abierto(8041);legacy=json.loads((OUT/'LEGACY_C6_FIXTURE.json').read_text());c=a9.Cliente('a');c.arrancar();h=a9.entrar(c.api,c.cfg['administrador']['usuario'],c.leer('admin.txt'));oid=legacy['order_id'];pid=legacy['payment_pending_id'];product=legacy['product_id'];warehouse=next(x['codigo'] for x in c.cfg['almacenes'] if x['rol_operativo']=='PRINCIPAL')
 stock=lambda:Decimal(m.q('a',f'SELECT coalesce(sum(cantidad),0) FROM stock_almacen WHERE producto_id={product}'))
 summary=lambda:data(h.get(f'/api/ordenes-compra/{oid}/pagos'))
 p=next(x for x in summary()['pagos'] if x['id']==pid);line=p['detalles_pagados'][0];check('precondition_pending_two_stock_eight',Decimal(line['cantidad_pendiente'])==2 and stock()==8)
 def body(doc,qty=2):return dict(fecha=a9.HOY,tipo_documento='FACTURA',numero_documento=doc,observacion='Entrega física parcial de ensayo',clave_idempotencia=str(uuid.uuid4()),detalles=[dict(pago_detalle_id=line['id'],cantidad=qty)])
 b1,b2=body('CONCURRENTE-A'),body('CONCURRENTE-B')
 with ThreadPoolExecutor(max_workers=2) as pool:results=list(pool.map(lambda b:h.post(f'/api/compras/desde-pago/{pid}',b),(b1,b2)))
 check('concurrent_receipts_only_one_accepted',sorted(r.status_code for r in results)==[201,422] and stock()==10);winner=next((b,r.json()) for b,r in zip((b1,b2),results) if r.status_code==201);newmid=winner[1]['movimiento_id']
 annul=lambda mid:h.post(f'/api/anulaciones/movimiento/{mid}?motivo=Ensayo_sintetico_de_recepcion')
 data(annul(newmid));check('annul_reopens_only_two_units',stock()==8 and Decimal(next(x for x in summary()['pagos'] if x['id']==pid)['detalles_pagados'][0]['cantidad_pendiente'])==2)
 r=annul(newmid);check('repeated_annul_no_double_reversal',r.status_code==400 and stock()==8)
 r=h.post(f'/api/compras/desde-pago/{pid}',winner[0]);check('retry_annulled_receipt_never_reapplies',r.status_code==200 and stock()==8)
 original=int(m.q('a',f"SELECT min(movimiento_id) FROM recepciones_pago WHERE pago_id={pid}"));b3=body('RECEPCION-CON-ANULACION')
 with ThreadPoolExecutor(max_workers=2) as pool:
  f1=pool.submit(lambda:h.post(f'/api/compras/desde-pago/{pid}',b3));f2=pool.submit(annul,original);r1,r2=f1.result(),f2.result()
 check('receipt_and_annul_preserve_stock',r1.status_code==201 and r2.status_code==200 and stock()==8)
 recid=int(m.q('a',f'SELECT max(id) FROM recepciones_pago WHERE pago_id={pid}'))
 for name,sql in [('immutable_receipt_header',f"UPDATE recepciones_pago SET solicitud_hash='ALTERADA' WHERE id={recid}"),('immutable_receipt_detail',f'DELETE FROM recepcion_pago_detalles WHERE recepcion_id={recid}'),('database_quantity_cap',f'INSERT INTO recepcion_pago_detalles(recepcion_id,pago_detalle_id,cantidad) VALUES({recid},{line["id"]},5)')]:
  try:m.q('a',sql);blocked=False
  except RuntimeError:blocked=True
  check(name,blocked)
 inv=data(h.post('/api/inventarios-fisicos',dict(almacen_codigo=warehouse,fecha_ajuste=a9.HOY,responsable_nombre='Responsable sintético')));data(h.post(f"/api/inventarios-fisicos/{inv['id']}/iniciar",{}));queuedbody=body('RECEPCION-COLA-D7');queued=data(h.post(f'/api/compras/desde-pago/{pid}',queuedbody));check('queue_no_early_stock',queued.get('inventario_codigo') is not None and stock()==8)
 during=next(x for x in summary()['pagos'] if x['id']==pid);check('queue_reserves_remaining_units',Decimal(during['detalles_pagados'][0]['cantidad_reservada'])==2 and Decimal(during['detalles_pagados'][0]['cantidad_pendiente'])==0)
 r=h.post(f'/api/compras/desde-pago/{pid}',queuedbody);check('queued_retry_same_operation',r.status_code==200 and r.json()['id']==queued['id'] and stock()==8)
 view=data(h.get(f"/api/inventarios-fisicos/{inv['id']}"));data(h.put(f"/api/inventarios-fisicos/{inv['id']}/conteos",dict(detalles=[dict(detalle_id=d['id'],conteo_fisico=d['stock_teorico'] if 'stock_teorico' in d else d['stock_sistema']) for d in view['detalles']])));data(h.post(f"/api/inventarios-fisicos/{inv['id']}/analizar",{}))
 from secrets import token_urlsafe
 password=token_urlsafe(24);area_org=int(c.q('SELECT min(id) FROM areas_organizacionales'));reviewer=data(h.post('/api/usuarios',dict(username='cierre.parcial',nombre='Revisor de cierre sintético',password=password,rol='ADMIN',area_organizacional_id=area_org)));project=data(h.get(f'/api/ordenes-compra/{oid}'))['proyecto_id'];data(h.put(f"/api/proyectos/{project}/usuarios/{reviewer['id']}",dict(activo=True)));hr=a9.entrar(c.api,'cierre.parcial',password)
 data(hr.post(f"/api/inventarios-fisicos/{inv['id']}/cerrar",dict(fecha=a9.HOY)))
 check('queue_applies_once_stock_ten',stock()==10)
 final=next(x for x in summary()['pagos'] if x['id']==pid);check('queue_ledger_links_actual_movement',final['recepcion_completa'] and final['recepciones'][-1]['movimiento_id'] is not None and Decimal(final['detalles_pagados'][0]['cantidad_reservada'])==0)
 check('queue_preserves_original_actor_with_other_processor',m.q('a',f"SELECT usuario_id FROM movimientos WHERE id={final['recepciones'][-1]['movimiento_id']}")==str(queued['usuario_id']))
 r=h.post(f'/api/compras/desde-pago/{pid}',queuedbody);check('post_close_retry_no_double_stock',r.status_code==200 and stock()==10)
 completed=True
except BaseException as error:
 (OUT/'PARTIAL_CONCURRENCY_ERROR.txt').write_text(type(error).__name__+': '+str(error)[:1600],encoding='utf-8');raise
finally:
 if c:c.parar()
 (OUT/'PARTIAL_CONCURRENCY.json').write_text(json.dumps(dict(completed=completed,checks=checks,pass_count=sum(x['passed'] for x in checks),fail_count=sum(not x['passed'] for x in checks),cluster='RETAINED_BY_RECEIPT_FOR_FOCUSED_TESTS'),ensure_ascii=False,indent=1),encoding='utf-8')
