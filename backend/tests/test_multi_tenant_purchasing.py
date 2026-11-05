"""MT-07 actual financial/OC flows: synthetic tenants, rolled-back DB and files."""
import ast,json
from pathlib import Path
from decimal import Decimal
from types import SimpleNamespace
import pytest
from sqlalchemy import text,event,select,delete
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError
from app.database.base import Base
from app.models.usuario import Usuario
from app.models.movimiento_financiero import MovimientoFinanciero,MovimientoFinancieroDetalle
from app.models.orden_compra import OrdenCompra
from app.services.proyecto_scope import MT02_WAREHOUSE_ENDPOINTS,configurar_scope_proyectos
from test_multi_tenant_warehouse import companies,call,raw_call

@pytest.fixture
def finance(companies,monkeypatch,tmp_path):
    db,users,ids=companies
    root=Path(__file__).resolve().parents[1]
    registry={}
    for module in ('ordenes_compra','pagos_orden_compra','movimientos_financieros','cotizaciones','portal_proveedor'):
        source=(root/'app/api'/f'{module}.py').read_text(encoding='utf-8-sig')
        for fn in ast.parse(source).body:
            if not isinstance(fn,(ast.FunctionDef,ast.AsyncFunctionDef)) or not fn.decorator_list:continue
            guards=[n for n in ast.walk(fn) if isinstance(n,ast.Call) and isinstance(n.func,ast.Name) and n.func.id=='requerir_permiso']
            if guards:assert len(guards)==1;code=guards[0].args[0].value
            elif module=='portal_proveedor':code='__supplier_portal__'
            else:continue
            registry['app.api.'+module,fn.name]=code
    registry.update({('app.api.compras','crear_compra_desde_cotizacion_pagada'):'compras.crear',('app.api.compras','crear_compra_desde_pago_oc'):'compras.crear'})
    for key,value in registry.items():monkeypatch.setitem(MT02_WAREHOUSE_ENDPOINTS,key,value)
    from app.services import movimiento_financiero as fin,cotizacion as cot
    monkeypatch.setattr(fin,'STORAGE_FINANZAS',tmp_path/'finanzas')
    monkeypatch.setattr(cot,'STORAGE_COTIZACIONES',tmp_path/'cotizaciones')
    profiles={}
    for side in ('A','B'):
        tenant=ids[side]['tenant'];base=tenant*10
        for index,role in enumerate(('CONTABILIDAD','PROVEEDOR')):
            rid=base-80-index;uid=base-90-index
            db.execute(text('INSERT INTO roles(id,tenant_id,codigo,nombre,activo) VALUES(:id,:tenant,:role,:role,TRUE)'),dict(id=rid,tenant=tenant,role=role))
            db.execute(text("INSERT INTO usuarios(id,username,nombre,password_hash,rol,rol_id,tenant_id,area_organizacional_id,proveedor_id,activo) VALUES(:id,:name,:name,'not-a-password',:role,:rid,:tenant,:area,:supplier,TRUE)"),dict(id=uid,name='mt_'+side+'_'+role,role=role,rid=rid,tenant=tenant,area=users[side,'ADMIN'].area_organizacional_id,supplier=ids[side]['supplier'] if role=='PROVEEDOR' else None))
            users[side,role]=SimpleNamespace(id=uid,rol=role,rol_id=rid,tenant_id=tenant,area_organizacional_id=users[side,'ADMIN'].area_organizacional_id,activo=True)
        for role in ('ADMIN','ALMACEN','CONTABILIDAD','PROVEEDOR'):
            uid=users[side,role].id
            # Explicit synthetic grants only. PROVEEDOR cannot enter internal
            # routes even with these direct GLOBAL grants.
            for j,code in enumerate(sorted(set(registry.values())-{'__supplier_portal__'})):
                db.execute(text("INSERT INTO asignaciones_permiso(id,usuario_id,permiso_id,scope_mode,activo) SELECT :id,:user,id,'GLOBAL',TRUE FROM permisos WHERE codigo=:code AND NOT EXISTS(SELECT 1 FROM asignaciones_permiso ap WHERE ap.usuario_id=:user AND ap.permiso_id=permisos.id)"),dict(id=uid*100-10000-j,user=uid,code=code))
        area=base-100;req=base-200;detail=base-201;quote=base-300;qd=base-301
        ids[side].update(area_req=area,req=req,req_detail=detail,quote=quote,quote_detail=qd)
        db.execute(text("INSERT INTO areas_requerimiento(id,tenant_id,codigo,nombre,habilitada) VALUES(:id,:tenant,'MT','Synthetic area',TRUE)"),dict(id=area,tenant=tenant))
        db.execute(text("INSERT INTO requerimientos(id,tenant_id,codigo,area_requerimiento_id,almacen_destino_id,solicitante_usuario_id,fecha,estado_actual) VALUES(:id,:tenant,'REQ-2026-00001',:area,:warehouse,:user,'2026-10-13','APROBADO_PAGO')"),dict(id=req,tenant=tenant,area=area,warehouse=ids[side]['warehouse'],user=users[side,'ALMACEN'].id))
        db.execute(text("INSERT INTO requerimiento_detalles(id,requerimiento_id,producto_id,cantidad,descripcion_snapshot,unidad_snapshot) VALUES(:id,:req,:product,10,:name,'UND')"),dict(id=detail,req=req,product=ids[side]['product'],name='FIN_PRODUCT_'+side))
        db.execute(text("INSERT INTO cotizaciones(id,requerimiento_id,proveedor_id,numero,fecha,importe_total,estado,usuario_cotizador_id) VALUES(:id,:req,:supplier,'MT-COT','2026-10-13',40,'APROBADA_PAGO',:user)"),dict(id=quote,req=req,supplier=ids[side]['supplier'],user=users[side,'ADMIN'].id))
        db.execute(text('INSERT INTO cotizacion_detalles(id,cotizacion_id,requerimiento_detalle_id,cantidad,precio_unitario,subtotal) VALUES(:id,:quote,:detail,10,4,40)'),dict(id=qd,quote=quote,detail=detail))
        profiles['RHIDROPERU_TEST' if side=='A' else 'EMPRESA_TEST']=dict(nombre='LEGAL_'+side,ruc='20999999991' if side=='A' else '20999999992',domicilio='ADDRESS_'+side,direccion_documentos='DOC_ADDRESS_'+side)
    monkeypatch.setenv('KARDEX_EMPRESAS_DOCUMENTOS',json.dumps(profiles))
    sequence=[-939000]
    def assign_ids(session,ctx,instances):
        if session.info.get('project_principal',(None,))[0] not in (-81001,-81002):return
        for obj in session.new:
            if hasattr(obj,'id') and obj.id is None:
                sequence[0]-=1;obj.id=sequence[0]
    event.listen(Session,'before_flush',assign_ids)
    try:yield companies
    finally:event.remove(Session,'before_flush',assign_ids)

def oc_body(finance,side='A',version=False):
    data=dict(fecha_emision='2026-10-13',igv_porcentaje=18,datos_pdf={},detalles=[dict(cotizacion_detalle_id=finance[2][side]['quote_detail'],cantidad=5)],condiciones_pago='MT terms')
    if version:data['comentario_version']='MT verified version'
    return data

def create_oc(finance,side='A'):
    status,body=call(finance,side,method='POST',path=f'/api/cotizaciones/{finance[2][side]["quote"]}/orden-compra',body=oc_body(finance,side))
    assert status==201,body
    finance[2][side]['order']=body['id']
    return body

def multipart(fields,content=b'%PDF-1.4\nMT-PAYMENT'):
    boundary='MTFinancialBoundary';body=b''
    for name,value in fields.items():
        body+=f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"\r\n\r\n{value}\r\n'.encode()
    body+=f'--{boundary}\r\nContent-Disposition: form-data; name="archivo"; filename="synthetic.pdf"\r\nContent-Type: application/pdf\r\n\r\n'.encode()+content+f'\r\n--{boundary}--\r\n'.encode()
    return body,('multipart/form-data; boundary='+boundary).encode()

def pay_body(finance,side='A',qty=5):
    return multipart(dict(fecha='2026-10-13',medio_pago='TEST ONLY',numero_operacion='MT-SIMULATED',detalles_json=json.dumps([dict(cotizacion_detalle_id=finance[2][side]['quote_detail'],cantidad=qty)])))

def approve_accept(finance,side,order):
    prefix=f'/api/ordenes-compra/{order}'
    for action in ('enviar-aprobacion','aprobar','enviar-proveedor'):
        assert call(finance,side,method='POST',path=prefix+'/'+action,body={})[0]==200
    own=f'/api/proveedor/ordenes-compra/{order}'
    assert call(finance,side,'PROVEEDOR',path=own)[0]==200
    assert call(finance,side,'PROVEEDOR',method='POST',path=own+'/ver',body={})[0]==200
    assert call(finance,side,'PROVEEDOR',method='POST',path=own+'/responder',body=dict(accion='ACEPTAR',comentario='Synthetic accept'))[0]==200

@pytest.mark.parametrize('side',['A','B'])
def test_oc_approval_supplier_payment_derived_purchase_and_pdf_complete(finance,side):
    db,_,ids=finance;other='B' if side=='A' else 'A'
    oc=create_oc(finance,side);order=oc['id']
    assert Decimal(str(oc['subtotal']))==20 and Decimal(str(oc['igv_monto']))==Decimal('3.60') and Decimal(str(oc['total']))==Decimal('23.60')
    assert db.scalar(text('SELECT correlativo FROM ordenes_compra WHERE id=:id'),dict(id=order))==1
    assert oc['condiciones_pago']=='MT terms'
    status,pdf,headers=raw_call(finance,side,path=f'/api/ordenes-compra/{order}/pdf')
    assert status==200 and pdf.startswith(b'%PDF-') and headers[b'cache-control']==b'private, no-store'
    assert raw_call(finance,other,path=f'/api/ordenes-compra/{order}/pdf')[0]==404
    assert call(finance,other,path=f'/api/ordenes-compra/{order}')[0]==404
    approve_accept(finance,side,order)
    body,ctype=pay_body(finance,side)
    assert raw_call(finance,other,method='POST',path=f'/api/ordenes-compra/{order}/pagos',body=body,content_type=ctype)[0]==404
    status,response,_=raw_call(finance,side,method='POST',path=f'/api/ordenes-compra/{order}/pagos',body=body,content_type=ctype)
    assert status==201,response
    payment=json.loads(response);mid=payment['movimiento']['id'];ids[side]['payment']=mid
    assert Decimal(str(payment['movimiento']['monto']))==Decimal('23.60')
    assert raw_call(finance,side,method='POST',path=f'/api/ordenes-compra/{order}/pagos',body=body,content_type=ctype)[0]==409
    assert call(finance,other,path=f'/api/contabilidad/movimientos/{mid}')[0]==404
    assert raw_call(finance,other,path=f'/api/contabilidad/movimientos/{mid}/evidencia')[0]==404
    assert raw_call(finance,side,path=f'/api/contabilidad/movimientos/{mid}/evidencia')[1]==b'%PDF-1.4\nMT-PAYMENT'
    before=db.scalar(text('SELECT cantidad FROM stock_almacen WHERE id=:id'),dict(id=ids[side]['stock']))
    data=dict(fecha='2026-10-13',tipo_documento='FACTURA',numero_documento='MT-PAID-'+side)
    assert call(finance,other,method='POST',path=f'/api/compras/desde-pago/{mid}',body=data)[0]==404
    status,compra=call(finance,side,method='POST',path=f'/api/compras/desde-pago/{mid}',body=data)
    assert status==201,compra
    assert Decimal(str(compra['cantidad_total']))==5
    assert db.scalar(text('SELECT cantidad FROM stock_almacen WHERE id=:id'),dict(id=ids[side]['stock']))==before+5
    assert db.scalar(text('SELECT tenant_id FROM movimientos_financieros WHERE id=:id'),dict(id=mid))==ids[side]['tenant']

@pytest.mark.parametrize('action',['enviar-aprobacion','aprobar','enviar-proveedor','nueva-version'])
def test_foreign_oc_mutations_have_no_state_or_financial_effect(finance,action):
    db,_,_=finance;oc=create_oc(finance,'B');body=oc_body(finance,'A',True) if action=='nueva-version' else {}
    status,response=call(finance,method='POST',path=f'/api/ordenes-compra/{oc["id"]}/{action}',body=body)
    assert status==404 and 'SUPPLIER_B' not in json.dumps(response)
    assert db.scalar(text('SELECT estado FROM ordenes_compra WHERE id=:id'),dict(id=oc['id']))=='BORRADOR'
    assert db.scalar(text('SELECT count(*) FROM movimientos_financieros WHERE tenant_id=-81001'))==0

def test_financial_root_without_parent_and_company_aggregation_no_leak(finance):
    _,_,ids=finance
    for side,amount in (('A',7),('B',999)):
        payload=dict(tipo='INGRESO',fecha='2026-10-13',categoria='TEST',descripcion='PRIVATE_'+side,tipo_tercero='OTRO',tercero_nombre='PRIVATE_'+side,medio_pago='TEST',monto=amount,tenant_id=ids['B']['tenant'])
        status,response=call(finance,side,method='POST',path='/api/contabilidad/movimientos',body=payload)
        assert status==201,response
        ids[side]['free_fin']=response['id']
    status,listing=call(finance,path='/api/contabilidad/movimientos',query=b'limite=1&offset=0&tenant_id=-81002')
    assert status==200 and listing['total']==1 and 'PRIVATE_B' not in json.dumps(listing)
    assert call(finance,path='/api/contabilidad/movimientos',query=b'buscar=PRIVATE_B')[1]['total']==0
    assert call(finance,path='/api/contabilidad/movimientos/'+str(ids['B']['free_fin']))[0]==404
    status,saldos=call(finance,path='/api/contabilidad/movimientos/saldos')
    assert status==200 and '999' not in json.dumps(saldos)
    assert saldos['items']==[dict(moneda='PEN',ingresos='7.00',salidas='0.00',saldo='7.00')]
    assert call(finance,role='PROVEEDOR',path='/api/contabilidad/movimientos')[0]==403

def test_foreign_financial_supplier_reference_and_unbound_service_denied(finance):
    from app.services.movimiento_financiero import obtener_saldos_financieros
    from fastapi import HTTPException
    db,_,ids=finance
    with pytest.raises(HTTPException) as err:obtener_saldos_financieros(db,usuario_rol='ADMIN',fecha_desde=None,fecha_hasta=None)
    assert err.value.status_code==403
    payload=dict(tipo='SALIDA',fecha='2026-10-13',categoria='TEST',descripcion='Synthetic',tipo_tercero='PROVEEDOR',tercero_nombre='Synthetic',proveedor_id=ids['B']['supplier'],medio_pago='TEST',monto=1)
    denied=call(finance,method='POST',path='/api/contabilidad/movimientos',body=payload)
    missing=call(finance,method='POST',path='/api/contabilidad/movimientos',body={**payload,'proveedor_id':-999999999})
    assert denied==missing and denied[0]==422
    assert db.scalar(text('SELECT count(*) FROM movimientos_financieros WHERE tenant_id=-81001'))==0
    conn=db.connection();sp=conn.begin_nested()
    try:
        with pytest.raises(IntegrityError):conn.execute(text("INSERT INTO movimientos_financieros(id,tenant_id,tipo,fecha,categoria,descripcion,tipo_tercero,tercero_nombre,proveedor_id,medio_pago,monto) VALUES(-939800,-81001,'SALIDA','2026-10-13','TEST','Synthetic','PROVEEDOR','Synthetic',:supplier,'TEST',1)"),dict(supplier=ids['B']['supplier']))
    finally:sp.rollback()

@pytest.mark.parametrize('side',['A','B'])
def test_quote_create_files_revision_approval_and_legacy_payment_purchase(finance,side):
    db,_,ids=finance;other='B' if side=='A' else 'A';req=ids[side]['req']
    db.execute(text("UPDATE requerimientos SET estado_actual='ENVIADO' WHERE id=:id"),dict(id=req))
    data=dict(proveedor_id=ids[side]['supplier'],numero='MT-NEW-COT',fecha='2026-10-13',detalles=[dict(requerimiento_detalle_id=ids[side]['req_detail'],cantidad=4,precio_unitario=3)])
    path=f'/api/requerimientos/{req}/cotizaciones'
    bad={**data,'proveedor_id':ids[other]['supplier']}
    denied=call(finance,side,method='POST',path=path,body=bad)
    assert denied==call(finance,side,method='POST',path=path,body={**data,'proveedor_id':-999999999}) and denied[0]==422
    assert call(finance,other,method='POST',path=path,body=data)[0]==404
    status,quote=call(finance,side,method='POST',path=path,body=data)
    assert status==201,quote
    assert Decimal(str(quote['importe_total']))==12
    q=quote['id'];ids[side]['quote']=q;ids[side]['quote_detail']=quote['detalles'][0]['id']
    assert call(finance,other,path=f'/api/cotizaciones/{q}')[0]==404
    assert call(finance,other,path=path)==(200,dict(total=0,items=[]))
    body,ctype=multipart({})
    assert raw_call(finance,other,method='POST',path=f'/api/cotizaciones/{q}/archivo',body=body,content_type=ctype)[0]==404
    status,response,_=raw_call(finance,side,method='POST',path=f'/api/cotizaciones/{q}/archivo',body=body,content_type=ctype)
    assert status==201,response
    assert raw_call(finance,side,path=f'/api/cotizaciones/{q}/archivo')[1]==b'%PDF-1.4\nMT-PAYMENT'
    assert raw_call(finance,other,path=f'/api/cotizaciones/{q}/archivo')[0]==404
    # Use the real registered revision endpoint rather than inventing a route.
    from app.main import app
    from fastapi.routing import iter_route_contexts
    routes={ctx.endpoint.__name__:ctx.path for ctx in iter_route_contexts(app.routes) if ctx.endpoint.__module__=='app.api.cotizaciones'}
    revision=routes['enviar_revision'].replace('{requerimiento_id}',str(req))
    assert call(finance,other,method='POST',path=revision,body={})[0]==404
    assert call(finance,side,method='POST',path=revision,body={})[0]==200
    approval=routes['aprobar_para_pago'].replace('{cotizacion_id}',str(q))
    assert call(finance,other,method='POST',path=approval,body={})[0]==404
    assert call(finance,side,method='POST',path=approval,body={})[0]==200
    body,ctype=pay_body(finance,side,qty=4)
    status,response,_=raw_call(finance,side,method='POST',path=f'/api/cotizaciones/{q}/pago',body=body,content_type=ctype)
    assert status==201,response
    payment=json.loads(response)
    assert Decimal(str(payment['movimiento']['monto']))==12
    assert call(finance,other,path=f'/api/cotizaciones/{q}/pago')[0]==404
    data=dict(fecha='2026-10-13',tipo_documento='FACTURA',numero_documento='MT-LEGACY-'+side)
    path=f'/api/compras/desde-cotizacion/{q}'
    assert call(finance,other,method='POST',path=path,body=data)[0]==404
    before=db.scalar(text('SELECT cantidad FROM stock_almacen WHERE id=:id'),dict(id=ids[side]['stock']))
    status,response=call(finance,side,method='POST',path=path,body=data)
    assert status==201,response
    assert db.scalar(text('SELECT cantidad FROM stock_almacen WHERE id=:id'),dict(id=ids[side]['stock']))==before+4

def test_order_version_supplier_callbacks_and_foreign_items(finance):
    db,_,ids=finance;oc=create_oc(finance);order=oc['id']
    for action in ('enviar-aprobacion','aprobar','enviar-proveedor'):
        assert call(finance,method='POST',path=f'/api/ordenes-compra/{order}/{action}',body={})[0]==200
    provider=f'/api/proveedor/ordenes-compra/{order}'
    for suffix,method,payload in (('','GET',None),('/ver','POST',{}),('/responder','POST',dict(accion='ACEPTAR'))):
        assert call(finance,'B','PROVEEDOR',method=method,path=provider+suffix,body=payload)[0]==404
    assert call(finance,role='PROVEEDOR',method='POST',path=provider+'/responder',body=dict(accion='OBSERVAR',comentario='MT observations'))[0]==200
    assert call(finance,role='PROVEEDOR',path='/api/proveedor/ordenes-compra')[1]['total']==1
    assert raw_call(finance,role='PROVEEDOR',path=provider+'/pdf')[0]==200
    bad=oc_body(finance,version=True);bad['detalles'][0]['cotizacion_detalle_id']=ids['B']['quote_detail']
    status,response=call(finance,method='POST',path=f'/api/ordenes-compra/{order}/nueva-version',body=bad)
    assert status==422,response
    assert db.scalar(text('SELECT es_actual FROM ordenes_compra WHERE id=:id'),dict(id=order)) is True
    status,new=call(finance,method='POST',path=f'/api/ordenes-compra/{order}/nueva-version',body=oc_body(finance,version=True))
    assert status==201,new
    assert new['codigo']==oc['codigo'] and new['version']==2 and new['total']==oc['total']
    assert db.scalar(text('SELECT es_actual FROM ordenes_compra WHERE id=:id'),dict(id=order)) is False
    listing=call(finance,path=f'/api/cotizaciones/{ids["A"]["quote"]}/ordenes-compra')[1]
    assert listing['total']==2
    assert call(finance,'B',path=f'/api/cotizaciones/{ids["A"]["quote"]}/ordenes-compra')[0]==404

@pytest.mark.parametrize('cause',['grant','tenant','area','user','module'])
def test_financial_revocations_and_missing_fiscal_profile_fail_closed(finance,monkeypatch,cause):
    db,users,_=finance;user=users['A','ADMIN'];oc=create_oc(finance)
    monkeypatch.delenv('KARDEX_EMPRESAS_DOCUMENTOS')
    assert raw_call(finance,path=f'/api/ordenes-compra/{oc["id"]}/pdf')[0]==503
    if cause=='grant':db.execute(text("UPDATE asignaciones_permiso SET activo=FALSE WHERE usuario_id=:id AND permiso_id=(SELECT id FROM permisos WHERE codigo='ordenes_compra.ver')"),dict(id=user.id))
    elif cause=='tenant':db.execute(text('UPDATE tenants SET activo=FALSE WHERE id=:id'),dict(id=user.tenant_id))
    elif cause=='area':db.execute(text('UPDATE areas_organizacionales SET activo=FALSE WHERE id=:id'),dict(id=user.area_organizacional_id))
    elif cause=='user':db.execute(text('UPDATE usuarios SET activo=FALSE WHERE id=:id'),dict(id=user.id))
    else:db.execute(text('UPDATE tenant_modulos SET habilitado=FALSE WHERE tenant_id=:id'),dict(id=user.tenant_id))
    assert call(finance,path=f'/api/ordenes-compra/{oc["id"]}')[0] in (401,403)

def test_payment_failure_after_file_save_rolls_back_financial_state_and_files(finance,tmp_path):
    from app.models.movimiento_financiero import MovimientoFinancieroArchivo
    from fastapi import HTTPException
    db,_,_=finance;oc=create_oc(finance);approve_accept(finance,'A',oc['id'])
    before=db.execute(text('SELECT id,estado_actual FROM requerimientos WHERE tenant_id=-81001 ORDER BY id')).all()
    def reject(session,ctx,instances):
        if any(isinstance(obj,MovimientoFinancieroArchivo) for obj in session.new):
            raise HTTPException(status_code=503,detail='Synthetic file metadata failure')
    event.listen(Session,'before_flush',reject)
    try:
        body,ctype=pay_body(finance)
        assert raw_call(finance,method='POST',path=f'/api/ordenes-compra/{oc["id"]}/pagos',body=body,content_type=ctype)[0]==503
    finally:event.remove(Session,'before_flush',reject)
    assert db.scalar(text('SELECT count(*) FROM movimientos_financieros WHERE tenant_id=-81001'))==0
    assert db.execute(text('SELECT id,estado_actual FROM requerimientos WHERE tenant_id=-81001 ORDER BY id')).all()==before
    assert not list(tmp_path.rglob('*.pdf')) and not list(tmp_path.rglob('*.tmp'))

def test_financial_scope_tracks_indirect_project_assignment_and_foreign_delete(finance):
    db,users,ids=finance
    project=-938801;payment=-938802
    db.execute(text("INSERT INTO proyectos(id,nombre,tenant_id) VALUES(:id,'MT07_SCOPE_PROJECT',-81001)"),dict(id=project))
    db.execute(text('UPDATE requerimientos SET proyecto_id=:project WHERE id=:id'),dict(project=project,id=ids['A']['req']))
    db.execute(text("INSERT INTO movimientos_financieros(id,tenant_id,tipo,fecha,categoria,descripcion,tipo_tercero,tercero_nombre,medio_pago,monto,cotizacion_id) VALUES(:id,-81001,'SALIDA','2026-10-13','TEST','Synthetic','OTRO','Synthetic','TEST',5,:quote)"),dict(id=payment,quote=ids['A']['quote']))
    path=f'/api/contabilidad/movimientos/{payment}'
    assert call(finance,role='CONTABILIDAD',path=path)[0]==404
    db.execute(text('INSERT INTO usuarios_proyectos(usuario_id,proyecto_id,tenant_id,activo) VALUES(:user,:project,-81001,TRUE)'),dict(user=users['A','CONTABILIDAD'].id,project=project))
    assert call(finance,role='CONTABILIDAD',path=path)[0]==200
    db.execute(text('UPDATE usuarios_proyectos SET activo=FALSE WHERE usuario_id=:id'),dict(id=users['A','CONTABILIDAD'].id))
    assert call(finance,role='CONTABILIDAD',path=path)[0]==404
    actor=db.get(Usuario,users['B','ADMIN'].id);configurar_scope_proyectos(db,actor,'ADMIN')
    assert db.execute(delete(MovimientoFinanciero).where(MovimientoFinanciero.id==payment)).rowcount==0
    assert db.scalar(text('SELECT count(*) FROM movimientos_financieros WHERE id=:id'),dict(id=payment))==1

def test_supplier_catalogue_alias_and_financial_document_tamper_denied(finance,tmp_path):
    db,_,ids=finance
    assert call(finance,path='/api/cotizaciones/catalogos/proveedores',query=b'buscar=SUPPLIER_B')==(200,[])
    status,provider=call(finance,method='POST',path='/api/cotizaciones/catalogos/proveedores',body=dict(razon_social='MT07_NEW',ruc='20888888887',tenant_id=-81002))
    assert status==201,provider
    assert db.scalar(text('SELECT tenant_id FROM proveedores WHERE id=:id'),dict(id=provider['id']))==-81001
    data=dict(tipo='INGRESO',fecha='2026-10-13',categoria='TEST',descripcion='Synthetic',tipo_tercero='OTRO',tercero_nombre='Synthetic',medio_pago='TEST',monto=3)
    status,financial=call(finance,method='POST',path='/api/contabilidad/movimientos',body=data);assert status==201
    mid=financial['id'];body,ctype=multipart({})
    path=f'/api/contabilidad/movimientos/{mid}/evidencia'
    assert raw_call(finance,'B',method='POST',path=path,body=body,content_type=ctype)[0]==404
    status,response,_=raw_call(finance,method='POST',path=path,body=body,content_type=ctype);assert status==201,response
    doc=json.loads(response)
    db.execute(text("UPDATE movimiento_financiero_archivos SET ruta_relativa='finanzas/tenant_-81002/foreign.pdf' WHERE id=:id"),dict(id=doc['id']))
    foreign=tmp_path/'finanzas/tenant_-81002/foreign.pdf';foreign.parent.mkdir(parents=True,exist_ok=True);foreign.write_bytes(b'%PDF-FOREIGN-SECRET')
    status,payload,_=raw_call(finance,path=path)
    assert status==500 and b'FOREIGN-SECRET' not in payload and b'foreign.pdf' not in payload

def test_bound_internal_financial_service_checks_revoked_operation_grant(finance):
    from app.services.movimiento_financiero import obtener_saldos_financieros
    from fastapi import HTTPException
    db,users,_=finance
    actor=db.get(Usuario,users['A','ADMIN'].id);configurar_scope_proyectos(db,actor,'ADMIN')
    db.execute(text("UPDATE asignaciones_permiso SET activo=FALSE WHERE usuario_id=:id AND permiso_id=(SELECT id FROM permisos WHERE codigo='contabilidad.movimientos.saldos.ver')"),dict(id=actor.id))
    with pytest.raises(HTTPException) as err:obtener_saldos_financieros(db,usuario_rol='ADMIN',fecha_desde=None,fecha_hasta=None)
    assert err.value.status_code==403

def test_financial_detail_intersects_all_parent_project_scopes(finance):
    db,users,ids=finance
    project=-938811;req=-938812;rd=-938813;quote=-938814;qd=-938815;fin=-938816;fd=-938817
    db.execute(text("INSERT INTO proyectos(id,nombre,tenant_id) VALUES(:id,'MT07_UNASSIGNED_DETAIL',-81001)"),dict(id=project))
    db.execute(text("INSERT INTO requerimientos(id,tenant_id,codigo,area_requerimiento_id,almacen_destino_id,fecha,proyecto_id) VALUES(:id,-81001,'MT07_OTHER_REQ',:area,:warehouse,'2026-10-13',:project)"),dict(id=req,area=ids['A']['area_req'],warehouse=ids['A']['warehouse'],project=project))
    db.execute(text("INSERT INTO requerimiento_detalles(id,requerimiento_id,producto_id,cantidad,descripcion_snapshot,unidad_snapshot) VALUES(:id,:req,:product,1,'Synthetic','UND')"),dict(id=rd,req=req,product=ids['A']['product']))
    db.execute(text("INSERT INTO cotizaciones(id,requerimiento_id,proveedor_id,fecha) VALUES(:id,:req,:supplier,'2026-10-13')"),dict(id=quote,req=req,supplier=ids['A']['supplier']))
    db.execute(text('INSERT INTO cotizacion_detalles(id,cotizacion_id,requerimiento_detalle_id,cantidad,precio_unitario,subtotal) VALUES(:id,:quote,:rd,1,1,1)'),dict(id=qd,quote=quote,rd=rd))
    db.execute(text("INSERT INTO movimientos_financieros(id,tenant_id,tipo,fecha,categoria,descripcion,tipo_tercero,tercero_nombre,medio_pago,monto,cotizacion_id) VALUES(:id,-81001,'SALIDA','2026-10-13','TEST','Synthetic','OTRO','Synthetic','TEST',1,:quote)"),dict(id=fin,quote=ids['A']['quote']))
    db.execute(text('INSERT INTO movimiento_financiero_detalles(id,movimiento_financiero_id,cotizacion_detalle_id,producto_id,cantidad,precio_unitario,subtotal) VALUES(:id,:fin,:qd,:product,1,1,1)'),dict(id=fd,fin=fin,qd=qd,product=ids['A']['product']))
    actor=db.get(Usuario,users['A','CONTABILIDAD'].id);configurar_scope_proyectos(db,actor,'CONTABILIDAD')
    assert db.get(MovimientoFinanciero,fin) is not None
    assert db.get(MovimientoFinancieroDetalle,fd) is None
    assert db.execute(delete(MovimientoFinancieroDetalle).where(MovimientoFinancieroDetalle.id==fd)).rowcount==0

def test_long_lived_service_session_rejects_revoked_cached_identity(finance):
    from app.services.movimiento_financiero import obtener_saldos_financieros
    from fastapi import HTTPException
    db,users,_=finance
    actor=db.get(Usuario,users['A','ADMIN'].id);configurar_scope_proyectos(db,actor,'ADMIN')
    assert actor.activo is True
    db.execute(text('UPDATE usuarios SET activo=FALSE WHERE id=:id'),dict(id=actor.id))
    with pytest.raises(HTTPException) as err:obtener_saldos_financieros(db,usuario_rol='ADMIN',fecha_desde=None,fecha_hasta=None)
    assert err.value.status_code==403

def test_internal_financial_service_cannot_bypass_disabled_company_module(finance):
    from app.services.movimiento_financiero import obtener_saldos_financieros
    from fastapi import HTTPException
    db,users,_=finance
    actor=db.get(Usuario,users['A','ADMIN'].id);configurar_scope_proyectos(db,actor,'ADMIN')
    db.execute(text('UPDATE tenant_modulos SET habilitado=FALSE WHERE tenant_id=:id'),dict(id=actor.tenant_id))
    with pytest.raises(HTTPException) as err:obtener_saldos_financieros(db,usuario_rol='ADMIN',fecha_desde=None,fecha_hasta=None)
    assert err.value.status_code==403
