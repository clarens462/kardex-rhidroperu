"""Upgrade the receipted C6 synthetic cluster, then check real API partial receipt semantics."""
import importlib.util, json, os, sys, subprocess, hashlib, uuid
from decimal import Decimal
from pathlib import Path
from urllib.parse import quote
OUT=Path('D:/KardexCierreFuncionalV10');BASE=Path('D:/KardexIntegracionV10');script=BASE/'.kardex-ai/tools/v10_consolidacion/instalacion_limpia_v10.py';sys.argv=[str(script),'partial-upgrade'];spec=importlib.util.spec_from_file_location('partial_clean',script);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);m.ENV0['KARDEX_CABEZA']='d7e8f9a0b1c2';os.environ.update(m.ENV0)
ns={'__name__':'partial_fixture_adapter'};exec(compile((m.H/'ab_v10.py').read_text(encoding='utf-8').split('accion = sys.argv[1]')[0],str(m.H/'ab_v10.py'),'exec'),ns);a9=ns['a9'];checks=[];c=None;completed=False
def check(name,value):checks.append(dict(name=name,passed=bool(value)));print('PASS' if value else 'FAIL',name,flush=True);assert value,name
def data(r):assert r.status_code in (200,201),(r.status_code,r.text[:700]);return r.json()
try:
 legacy=json.loads((OUT/'LEGACY_C6_FIXTURE.json').read_text());receipt=json.loads((m.raiz('a')/'RECIBO_LIMPIO.json').read_text());check('owned_cluster_identity',m.q('a','SELECT system_identifier FROM pg_control_system()')==receipt['system_identifier']);assert not m.abierto(8041)
 head=m.q('a','SELECT version_num FROM alembic_version');assert head=='c6d7e8f9a0b1','LEGACY_FIXTURE_MUST_REALLY_BE_C6'
 if head=='c6d7e8f9a0b1':
  env=dict(m.ENV0,DATABASE_URL='postgresql+psycopg://postgres:'+quote((m.raiz('a')/'su.txt').read_text().strip(),safe='')+'@127.0.0.1:55481/kardex_cliente_a',JWT_SECRET_KEY=(m.raiz('a')/'jwt.txt').read_text().strip())
  result=subprocess.run([sys.executable,'-m','alembic','upgrade','head'],cwd=BASE/'backend',env=env,capture_output=True,text=True,encoding='utf-8');(OUT/'MIGRATION_D7.log').write_text(result.stdout+result.stderr,encoding='utf-8');assert result.returncode==0,result.stderr[-1600:]
 check('additive_head_d7',m.q('a','SELECT version_num FROM alembic_version')=='d7e8f9a0b1c2')
 if m.q('a','SELECT count(*) FROM recepciones_pago')=='0':
  for table,expected in legacy['tables_sha256'].items():check('legacy_unchanged_'+table,hashlib.sha256(m.q('a',f"SELECT coalesce(json_agg(x ORDER BY x::text),'[]'::json)::text FROM(SELECT row_to_json(t) x FROM {table} t)s").encode()).hexdigest()==expected)
 c=a9.Cliente('a');c.arrancar();h=a9.entrar(c.api,c.cfg['administrador']['usuario'],c.leer('admin.txt'));oid=legacy['order_id'];pid=legacy['payment_pending_id'];product=legacy['product_id'];summary=data(h.get(f'/api/ordenes-compra/{oid}/pagos'));payment=next(x for x in summary['pagos'] if x['id']==pid);line=payment['detalles_pagados'][0]
 check('historical_receipt_visible',next(x for x in summary['pagos'] if x['id']==legacy['payment_received_id'])['recepcion_completa']);check('pending_units_four',Decimal(line['cantidad_pendiente'])==4)
 stock=lambda:Decimal(m.q('a',f'SELECT coalesce(sum(cantidad),0) FROM stock_almacen WHERE producto_id={product}'))
 body=dict(fecha=a9.HOY,tipo_documento='FACTURA',numero_documento='PARCIAL-D7-1',observacion='Faltan dos unidades del proveedor sintético',clave_idempotencia=str(uuid.uuid4()),detalles=[dict(pago_detalle_id=line['id'],cantidad='2')])
 check('missing_key_rejected',h.post(f'/api/compras/desde-pago/{pid}',{k:v for k,v in body.items() if k!='clave_idempotencia'}).status_code==422)
 check('wrong_detail_rejected',h.post(f'/api/compras/desde-pago/{pid}',{**body,'detalles':[dict(pago_detalle_id=99999,cantidad=1)]}).status_code==422)
 check('excess_rejected',h.post(f'/api/compras/desde-pago/{pid}',{**body,'detalles':[dict(pago_detalle_id=line['id'],cantidad=5)]}).status_code==422)
 check('partial_reason_required',h.post(f'/api/compras/desde-pago/{pid}',{**body,'observacion':None}).status_code==422)
 before=stock();first=data(h.post(f'/api/compras/desde-pago/{pid}',body));check('partial_stock_only_two',stock()==before+2)
 retry=h.post(f'/api/compras/desde-pago/{pid}',body);check('retry_same_result_no_stock',retry.status_code==200 and retry.json()['movimiento_id']==first['movimiento_id'] and stock()==before+2)
 check('key_payload_conflict',h.post(f'/api/compras/desde-pago/{pid}',{**body,'numero_documento':'DIFERENTE'}).status_code==409)
 check('legacy_full_api_cannot_duplicate_partial',h.post(f'/api/compras/desde-pago/{pid}',dict(fecha=a9.HOY,tipo_documento='FACTURA',numero_documento='INDEBIDA')).status_code==409)
 after=data(h.get(f'/api/ordenes-compra/{oid}/pagos'));current=next(x for x in after['pagos'] if x['id']==pid);check('received_two_pending_two',Decimal(current['detalles_pagados'][0]['cantidad_recibida'])==2 and Decimal(current['detalles_pagados'][0]['cantidad_pendiente'])==2);check('financial_balance_unchanged',after['importe_pagado']==summary['importe_pagado'] and after['saldo_pendiente']==summary['saldo_pendiente'])
 completed=True
except BaseException as error:
 (OUT/'PARTIAL_ERROR.txt').write_text(type(error).__name__+': '+str(error)[:1600],encoding='utf-8');raise
finally:
 if c:c.parar()
 (OUT/'PARTIAL_FOCUS.json').write_text(json.dumps(dict(completed=completed,checks=checks,pass_count=sum(x['passed'] for x in checks),fail_count=sum(not x['passed'] for x in checks),cluster='RETAINED_BY_RECEIPT_FOR_FOCUSED_TESTS'),ensure_ascii=False,indent=1),encoding='utf-8')
