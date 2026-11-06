"""Real PostgreSQL/API fiscal tests, using the existing clean installer and client. Disposable only."""
import importlib.util,json,sys,os,subprocess,uuid
from pathlib import Path
OUT=Path('D:/KardexCierreFuncionalV10');BASE=Path('D:/KardexIntegracionV10');script=BASE/'.kardex-ai/tools/v10_consolidacion/instalacion_limpia_v10.py';sys.argv=[str(script),'fiscal-foco4'];spec=importlib.util.spec_from_file_location('fiscal_clean',script);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);m.ENV0['KARDEX_CABEZA']='c6d7e8f9a0b1';os.environ.update(m.ENV0)
ns={'__name__':'fiscal_fixture_adapter'};exec(compile((m.H/'ab_v10.py').read_text(encoding='utf-8').split('accion = sys.argv[1]')[0],str(m.H/'ab_v10.py'),'exec'),ns);a9=ns['a9'];checks=[];c=None;completed=False

def check(name,value,detail=''):
 checks.append(dict(name=name,passed=bool(value),detail=str(detail)[:300]));print('PASS' if value else 'FAIL',name,str(detail)[:100],flush=True)
def data(r):assert r.status_code in (200,201),(r.status_code,r.text[:300]);return r.json()
try:
 assert not m.raiz('a').exists() and not m.abierto(55481)
 assert m.instalar('a'),'CLEAN_INSTALL_FAILED'
 check('migration_head',m.q('a','SELECT version_num FROM alembic_version')=='c6d7e8f9a0b1')
 c=a9.Cliente('a');c.arrancar();h=a9.entrar(c.api,c.cfg['administrador']['usuario'],c.leer('admin.txt'));o=c.cfg['organizacion'];principal=next(x['codigo'] for x in c.cfg['almacenes'] if x['rol_operativo']=='PRINCIPAL');area=c.cfg['areas_requerimiento'][0]['codigo'];today=a9.HOY
 company=data(h.get('/api/empresas-gestionadas'))[0];project=data(h.get('/api/proyectos'))[0];product=data(h.post('/api/compras/catalogos/productos',dict(codigo='FISCAL-001',descripcion='Material fiscal sintético',unidad='UND')));provider=data(h.post('/api/compras/catalogos/proveedores',dict(razon_social='Proveedor fiscal ficticio',ruc='20100000006')))
 base='2099900000';ruc=next(base+str(i) for i in range(10) if c.q(f"SELECT kardex_ruc_valido('{base}{i}')")=='t')
 linked=data(h.post('/api/empresas-gestionadas/guardar-con-ruc',dict(nombre='Compradora vinculada ficticia',codigo='VINC-FISCAL',tipo='VINCULADA',ruc=ruc,razon_social='Compradora Legal Ficticia SAC',domicilio_fiscal='Domicilio original ficticio',direccion_documentos='Documentos originales ficticios')))
 check('linked_fiscal_fields_saved',linked.get('domicilio_fiscal')=='Domicilio original ficticio')
 req=data(h.post('/api/requerimientos',dict(area_codigo=area,almacen_codigo=principal,fecha=today,proyecto_id=project['id'],detalles=[dict(producto_id=product['id'],cantidad=10)])));data(h.post(f"/api/requerimientos/{req['id']}/enviar",{}));qd=req['detalles'][0]['id']
 quote=data(h.post(f"/api/requerimientos/{req['id']}/cotizaciones",dict(proveedor_id=provider['id'],numero='FISCAL-COT-1',fecha=today,detalles=[dict(requerimiento_detalle_id=qd,cantidad=10,precio_unitario=4)])));data(h.multipart(f"/api/cotizaciones/{quote['id']}/archivo",{}));data(h.post(f"/api/requerimientos/{req['id']}/cotizaciones/enviar-revision",{}));data(h.post(f"/api/cotizaciones/{quote['id']}/aprobar-pago",{}));detail=quote['detalles'][0]['id']
 catalog=data(h.get(f"/api/cotizaciones/{quote['id']}/empresas-compradoras"));check('explicit_choices_principal_and_linked',{x['id'] for x in catalog}=={company['id'],linked['id']} and all(x['completa'] for x in catalog))
 body=dict(fecha_emision=today,igv_porcentaje=18,datos_pdf={},detalles=[dict(cotizacion_detalle_id=detail,cantidad=10)],condiciones_pago='Crédito sintético30 días')
 check('missing_buyer_rejected',h.post(f"/api/cotizaciones/{quote['id']}/orden-compra",body).status_code==422)
 check('unknown_buyer_rejected',h.post(f"/api/cotizaciones/{quote['id']}/orden-compra",{**body,'empresa_compradora_id':999999}).status_code==422)
 order=data(h.post(f"/api/cotizaciones/{quote['id']}/orden-compra",{**body,'empresa_compradora_id':linked['id']}));photo=order['empresa_compradora'];check('buyer_not_inferred_from_project',photo['id']==linked['id'] and photo['id']!=company['id'])
 check('complete_snapshot',photo['razon_social']==linked['razon_social'] and photo['ruc']==ruc and photo['domicilio_fiscal']==linked['domicilio_fiscal'])
 def pdf_text():
  r=h.get(f"/api/ordenes-compra/{order['id']}/pdf");assert r.status_code==200,(r.status_code,r.text[:200]);p=c.raiz/'fiscal.pdf';p.write_bytes(r.body);return subprocess.check_output([a9.PDFTEXT,str(p),'-'],stdin=subprocess.DEVNULL).decode('utf-8','replace')
 before=pdf_text();check('pdf_selected_purchaser',linked['razon_social'] in before and ruc in before and linked['domicilio_fiscal'] in before and o['razon_social'] not in before)
 updated=data(h.post('/api/empresas-gestionadas/guardar-con-ruc',dict(empresa_id=linked['id'],esperado_actualizado_en=linked['actualizado_en'],nombre=linked['nombre'],codigo=linked['codigo'],tipo='VINCULADA',ruc=ruc,razon_social='Nuevo nombre ficticio',domicilio_fiscal='Nuevo domicilio ficticio',direccion_documentos='Nueva oficina ficticia')))
 after=pdf_text();check('pdf_unchanged_after_master_edit',before==after);check('snapshot_unchanged_after_master_edit',data(h.get(f"/api/ordenes-compra/{order['id']}"))['empresa_compradora']==photo)
 try:c.q(f"UPDATE ordenes_compra SET comprador_razon_social_snapshot='ALTERADO' WHERE id={order['id']}");blocked=False
 except subprocess.CalledProcessError:blocked=True
 check('database_snapshot_is_immutable',blocked)
 # Create a protected legacy fixture without a buyer snapshot; never alter an existing order.
 cols=c.q("SELECT string_agg(quote_ident(column_name),',' ORDER BY ordinal_position) FROM information_schema.columns WHERE table_schema='public' AND table_name='ordenes_compra' AND column_name NOT IN ('id','empresa_compradora_id','comprador_razon_social_snapshot','comprador_ruc_snapshot','comprador_domicilio_snapshot','comprador_direccion_documentos_snapshot')").split(',')
 selected=["'LEGACY-FISCAL'" if x=='codigo' else '99' if x=='version' else 'false' if x=='es_actual' else x for x in cols];legacy=c.q(f"INSERT INTO ordenes_compra({','.join(cols)}) SELECT {','.join(selected)} FROM ordenes_compra WHERE id={order['id']} RETURNING id")
 legacy_id=int(legacy.splitlines()[0]);legacy_before=c.q(f'SELECT row_to_json(o)::text FROM ordenes_compra o WHERE id={legacy_id}');r=h.get(f'/api/ordenes-compra/{legacy_id}/pdf');check('legacy_pdf_safe_409_no_inferred_identity',r.status_code==409 and 'histórica' in r.text);check('legacy_row_never_backfilled',legacy_before==c.q(f'SELECT row_to_json(o)::text FROM ordenes_compra o WHERE id={legacy_id}'))
 check('no_real_dispatch_authorized', 'DESPACHO_REAL_AUTORIZADO = False' in (BASE/'backend/app/services/gre_externa.py').read_text())
 req2=data(h.post('/api/requerimientos',dict(area_codigo=area,almacen_codigo=principal,fecha=today,proyecto_id=project['id'],detalles=[dict(producto_id=product['id'],cantidad=2)])));data(h.post(f"/api/requerimientos/{req2['id']}/enviar",{}))
 quote2=data(h.post(f"/api/requerimientos/{req2['id']}/cotizaciones",dict(proveedor_id=provider['id'],numero='FISCAL-UI-2',fecha=today,detalles=[dict(requerimiento_detalle_id=req2['detalles'][0]['id'],cantidad=2,precio_unitario=4)])));data(h.multipart(f"/api/cotizaciones/{quote2['id']}/archivo",{}));data(h.post(f"/api/requerimientos/{req2['id']}/cotizaciones/enviar-revision",{}));data(h.post(f"/api/cotizaciones/{quote2['id']}/aprobar-pago",{}))
 from fiscal_browser_v10 import run
 run(c,h,quote2,linked,check)
 completed=True
except BaseException as ex:
 (OUT/'FISCAL_ERROR.txt').write_text(type(ex).__name__+': '+str(ex)[:1200],encoding='utf-8');raise
finally:
 if c:c.parar()
 cleanup=m.detener_y_borrar('a');(OUT/'FISCAL_FOCUS.json').write_text(json.dumps(dict(completed=completed,checks=checks,pass_count=sum(x['passed'] for x in checks),fail_count=sum(not x['passed'] for x in checks),cleanup=cleanup),ensure_ascii=False,indent=1),encoding='utf-8');print('CLEANUP',cleanup,flush=True)
assert all(x['passed'] for x in checks)
