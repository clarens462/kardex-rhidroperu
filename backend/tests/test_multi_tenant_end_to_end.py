"""MT-12 composed ERP journeys with real ASGI, real PostgreSQL and rollback."""
import hashlib,json,os
from pathlib import Path
from decimal import Decimal
import pytest
from sqlalchemy import text,inspect,select
from sqlalchemy.orm import Session
from fastapi import HTTPException
from fastapi.routing import iter_route_contexts
from test_multi_tenant_warehouse import companies,call,raw_call,transaction_projects,transaction_payload,upload_body
from test_multi_tenant_purchasing import finance,multipart,oc_body,pay_body
from test_multi_tenant_inventory import inventory,create_inventory
from test_multi_tenant_internal_files import internal
from test_multi_tenant_hse_catalogues import hse
from test_multi_tenant_hse_assets import assets,create as create_asset,request as asset_request
from test_multi_tenant_hse_inspections import inspections,request as inspection_request
from test_multi_tenant_hse_maar import maars,request as maar_request,body as maar_body,upload,download
from test_multi_tenant_hse_epp import epp,request as epp_request,body as epp_body
from app.services.proyecto_scope import MT02_WAREHOUSE_ENDPOINTS,contexto_operativo_verificado,_fronteras
from app.services.cierre_inventario import _aplicar_operacion_pendiente
from app.models.inventario_fisico import OperacionPendienteInventario
LIVE_REGISTRY=dict(MT02_WAREHOUSE_ENDPOINTS)

class Trace:
    def __init__(self,resources,root,name):
        self.resources=resources;self.root=root;self.name=name;self.rows=[]
        self.tables=inspect(resources[0].bind).get_table_names()
        self.columns={t:{c['name'] for c in inspect(resources[0].bind).get_columns(t)} for t in self.tables}
    def snapshot(self):
        db=self.resources[0]
        return ({t:db.execute(text('SELECT to_jsonb(t)::text FROM '+t+' t ORDER BY to_jsonb(t)::text')).scalars().all() for t in self.tables},
                {p.relative_to(self.root).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in self.root.rglob('*') if p.is_file()})
    def foreign_snapshot(self,side):
        db,users,ids=self.resources;other='B' if side=='A' else 'A';tenant=ids[other]['tenant']
        models,criteria=_fronteras(tenant,users[other,'ADMIN'].id,'ADMIN');rows={}
        for table in self.tables:
            if 'tenant_id' in self.columns[table]:
                rows[table]=db.execute(text('SELECT to_jsonb(t)::text FROM '+table+' t WHERE tenant_id=:tenant ORDER BY to_jsonb(t)::text'),dict(tenant=tenant)).scalars().all()
            elif table in criteria:
                rows[table]=sorted(str(tuple(r)) for r in db.execute(select(models[table].__table__).where(criteria[table])).all())
        rows['files']={p.relative_to(self.root).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in self.root.rglob('*') if p.is_file() and f'tenant_{tenant}' in p.parts}
        return rows
    def run(self,entry,side,expected,action,target=None):
        before=self.snapshot();foreign=self.foreign_snapshot(side)
        result=action();actual=result[0]
        after=self.snapshot()
        assert actual==expected,(entry,expected,actual,result[1])
        if expected>=400:assert after==before,('DENIED_WITH_EFFECTS',entry)
        assert self.foreign_snapshot(side)==foreign,('FOREIGN_EFFECT',entry)
        self.rows.append(dict(CASE_ID=f'{self.name}-{len(self.rows)+1:03}',ENTRYPOINT=entry,RESOURCE=entry,SOURCE_TENANT=side,TARGET_TENANT=target or side,EXPECTED=expected,ACTUAL=actual,DB_EFFECT='NONE' if before==after else 'AUTHORIZED_SYNTHETIC_CHANGE',CLASSIFICATION='CROSS_TENANT' if target and target!=side else 'SAME_TENANT',RESULT='PASS'))
        return result[1]
    def http(self,side,path,expected=200,role='ADMIN',target=None,**kwargs):
        return self.run(kwargs.get('method','GET')+' '+path,side,expected,lambda:call(self.resources,side,role,path=path,**kwargs),target)
    def binary(self,side,path,expected=200,target=None,**kwargs):
        return self.run(kwargs.get('method','GET')+' '+path,side,expected,lambda:raw_call(self.resources,side,path=path,**kwargs),target)
    def save(self):
        path=os.environ.get('MT12_TRACE_FILE')
        if path:
            dest=Path(path);rows=json.loads(dest.read_text()) if dest.exists() else []
            dest.write_text(json.dumps(rows+self.rows,indent=2)+'\n',encoding='utf-8')

@pytest.fixture
def trace(companies,tmp_path,request):
    assert os.environ.get('KARDEX_ISOLATED_MT10')=='1'
    assert MT02_WAREHOUSE_ENDPOINTS==LIVE_REGISTRY,'FIXTURE_WIDENED_LIVE_REGISTRY'
    t=Trace(companies,tmp_path,request.node.name)
    try:yield t
    finally:t.save()

def grants(resources,codes,offset):
    db,users,_=resources
    for i,side in enumerate(('A','B')):
        for j,code in enumerate(sorted(codes)):
            db.execute(text("INSERT INTO asignaciones_permiso(id,usuario_id,permiso_id,scope_mode,activo) SELECT :id,:user,id,'GLOBAL',TRUE FROM permisos WHERE codigo=:code AND NOT EXISTS(SELECT 1 FROM asignaciones_permiso ap WHERE ap.usuario_id=:user AND ap.permiso_id=permisos.id)"),dict(id=offset-i*1000-j,user=users[side,'ADMIN'].id,code=code))

def test_mt12_composed_credentials_requisition_oc_payment_fifo_inventory_documents(finance,inventory,internal,trace,monkeypatch,tmp_path):
    from app.main import app
    from app.services import documento_compra as documents
    from app.core import security
    monkeypatch.setattr(documents,'STORAGE_COMPRAS',tmp_path/'compras')
    db,users,ids=finance;transaction_projects(finance)
    # Reuse the existing requisition provisioning contract, with the already
    # provisioned finance area, avoiding a second onboarding path.
    grants(finance,{v for k,v in MT02_WAREHOUSE_ENDPOINTS.items() if k[0]=='app.api.requerimientos'}|{'usuarios.ver'},-1212000)
    for side in ('A','B'):
        area=ids[side]['area_req']
        db.execute(text('INSERT INTO areas_requerimiento_almacenes(id,area_requerimiento_id,almacen_id,activo) VALUES(:id,:area,:warehouse,TRUE)'),dict(id=area-1,area=area,warehouse=ids[side]['warehouse']))
        db.execute(text('INSERT INTO catalogo_requerimiento_productos(id,area_requerimiento_id,almacen_id,producto_id,activo) VALUES(:id,:area,:warehouse,:product,TRUE)'),dict(id=area-2,area=area,warehouse=ids[side]['warehouse'],product=ids[side]['product']))
    token_by_id={};original=security.crear_access_token
    for side in ('A','B'):
        uid=users[side,'ADMIN'].id;password='Synthetic-MT12-Password'
        db.execute(text('UPDATE usuarios SET username=:name,password_hash=:hash WHERE id=:id'),dict(name=('mt_'+side+'_ADMIN').lower(),hash=security.generar_hash_password(password),id=uid))
        login=trace.http(side,'/api/auth/login',method='POST',body=dict(username=('mt_'+side+'_ADMIN').lower(),password=password))
        assert login['usuario']['id']==uid;token_by_id[uid]=login['access_token']
    monkeypatch.setattr(security,'crear_access_token',lambda uid,*args: (token_by_id[uid],None) if uid in token_by_id else original(uid,*args))
    routes={c.endpoint.__name__:c.path for c in iter_route_contexts(app.routes) if c.endpoint.__module__=='app.api.cotizaciones'}
    for side in ('A','B'):
        other='B' if side=='A' else 'A';own=ids[side];foreign=ids[other]
        assert {u['tenant_id'] for u in trace.http(side,'/api/usuarios')}=={own['tenant']}
        assert {p['id'] for p in trace.http(side,'/api/proyectos',role='ALMACEN')}=={own['project']}
        trace.http(other,f'/api/proyectos/{own["project"]}',404,method='PATCH',body=dict(nombre='Forbidden'),target=side)
        trace.http(side,f'/api/proyectos/{own["project"]}/usuarios/{users[side,"ALMACEN"].id}',method='PUT',body=dict(activo=True))
        assert trace.http(side,'/api/compras/catalogos/almacenes')[0]['id']==own['warehouse']
        assert trace.http(side,'/api/compras/catalogos/productos')[0]['id']==own['product']
        req=trace.http(side,'/api/requerimientos',201,method='POST',body=dict(area_codigo='MT',almacen_codigo='ALM-001',fecha='2026-10-13',proyecto_id=own['project'],tenant_id=foreign['tenant'],detalles=[dict(producto_id=own['product'],cantidad=10)]))
        assert db.scalar(text('SELECT tenant_id FROM requerimientos WHERE id=:id'),dict(id=req['id']))==own['tenant']
        own.update(req=req['id'],req_detail=req['detalles'][0]['id'])
        trace.http(other,f'/api/requerimientos/{req["id"]}/enviar',404,method='POST',body={},target=side)
        trace.http(side,f'/api/requerimientos/{req["id"]}/enviar',method='POST',body={})
        quote=trace.http(side,f'/api/requerimientos/{req["id"]}/cotizaciones',201,method='POST',body=dict(proveedor_id=own['supplier'],numero='MT12-COT',fecha='2026-10-13',detalles=[dict(requerimiento_detalle_id=own['req_detail'],cantidad=10,precio_unitario=4)]))
        own.update(quote=quote['id'],quote_detail=quote['detalles'][0]['id'])
        trace.http(other,f'/api/cotizaciones/{quote["id"]}',404,target=side)
        body,ctype=multipart({})
        trace.binary(side,f'/api/cotizaciones/{quote["id"]}/archivo',201,method='POST',body=body,content_type=ctype)
        assert trace.binary(side,f'/api/cotizaciones/{quote["id"]}/archivo')==b'%PDF-1.4\nMT-PAYMENT'
        trace.binary(other,f'/api/cotizaciones/{quote["id"]}/archivo',404,target=side)
        trace.http(side,routes['enviar_revision'].replace('{requerimiento_id}',str(req['id'])),method='POST',body={})
        trace.http(side,routes['aprobar_para_pago'].replace('{cotizacion_id}',str(quote['id'])),method='POST',body={})
        oc=trace.http(side,f'/api/cotizaciones/{quote["id"]}/orden-compra',201,method='POST',body=oc_body(finance,side));order=oc['id']
        assert Decimal(str(oc['total']))==Decimal('23.60')
        assert trace.binary(side,f'/api/ordenes-compra/{order}/pdf').startswith(b'%PDF-')
        trace.binary(other,f'/api/ordenes-compra/{order}/pdf',404,target=side)
        for action in ('enviar-aprobacion','aprobar','enviar-proveedor'):
            trace.http(other,f'/api/ordenes-compra/{order}/{action}',404,method='POST',body={},target=side)
            trace.http(side,f'/api/ordenes-compra/{order}/{action}',method='POST',body={})
        # The portal keeps the independent project scope. Its explicit synthetic
        # assignment is performed through the existing administrative endpoint.
        trace.http(side,f'/api/proyectos/{own["project"]}/usuarios/{users[side,"PROVEEDOR"].id}',method='PUT',body=dict(activo=True))
        trace.http(side,f'/api/proveedor/ordenes-compra/{order}/ver',role='PROVEEDOR',method='POST',body={})
        trace.http(side,f'/api/proveedor/ordenes-compra/{order}/responder',role='PROVEEDOR',method='POST',body=dict(accion='ACEPTAR',comentario='Synthetic'))
        body,ctype=pay_body(finance,side)
        payment_path=f'/api/ordenes-compra/{order}/pagos'
        trace.binary(other,payment_path,404,method='POST',body=body,content_type=ctype,target=side)
        payment=json.loads(trace.binary(side,payment_path,201,method='POST',body=body,content_type=ctype));mid=payment['movimiento']['id']
        trace.binary(side,payment_path,409,method='POST',body=body,content_type=ctype)
        assert trace.binary(side,f'/api/contabilidad/movimientos/{mid}/evidencia')==b'%PDF-1.4\nMT-PAYMENT'
        trace.binary(other,f'/api/contabilidad/movimientos/{mid}/evidencia',404,target=side)
        before=db.scalar(text('SELECT cantidad FROM stock_almacen WHERE id=:id'),dict(id=own['stock']))
        purchase_path=f'/api/compras/desde-pago/{mid}';data=dict(fecha='2026-10-13',tipo_documento='FACTURA',numero_documento='MT12-'+side)
        trace.http(other,purchase_path,404,method='POST',body=data,target=side)
        purchase=trace.http(side,purchase_path,201,method='POST',body=data);movement=purchase['movimiento_id']
        assert db.scalar(text('SELECT cantidad FROM stock_almacen WHERE id=:id'),dict(id=own['stock']))==before+5
        body,ctype=upload_body();upload_path=f'/api/compras/{movement}/documentos'
        trace.binary(other,upload_path,404,method='POST',body=body,content_type=ctype,target=side)
        doc=json.loads(trace.binary(side,upload_path,201,method='POST',body=body,content_type=ctype))['id']
        assert trace.binary(side,f'/api/compras/documentos/{doc}/archivo')==b'%PDF-1.4\nMT-SYNTHETIC'
        trace.binary(other,f'/api/compras/documentos/{doc}/archivo',404,target=side)
        data=transaction_payload(finance,side,'MT12-FIFO-'+side)
        bad={**data,'proyecto_id':foreign['project']}
        trace.http(side,'/api/entregas',404,method='POST',body=bad,target=other)
        delivery=trace.http(side,'/api/entregas',201,role='ALMACEN',method='POST',body=data)
        assert delivery['detalles'][0]['fifo'][0]['lote_id']==own['stock']
        assert Decimal(str(delivery['costo_total']))==3*(5 if side=='A' else 99)
        trace.http(side,'/api/devoluciones',201,role='ALMACEN',method='POST',body=data)
        # Full physical inventory closes using actual post-purchase FIFO stock.
        inv=trace.http(side,'/api/inventarios-fisicos',201,method='POST',body=dict(almacen_codigo='ALM-001',fecha_ajuste='2026-10-13',responsable_nombre='Synthetic'))['id']
        prefix=f'/api/inventarios-fisicos/{inv}'
        trace.http(other,prefix+'/iniciar',404,method='POST',body={},target=side)
        counted=trace.http(side,prefix+'/iniciar',method='POST',body={})
        trace.http(side,prefix+'/conteos',method='PUT',body=dict(detalles=[dict(detalle_id=d['id'],conteo_fisico=d['stock_sistema']) for d in counted['detalles']]))
        trace.http(side,prefix+'/analizar',method='POST',body={})
        assert trace.http(side,prefix+'/cerrar',method='POST',body=dict(fecha='2026-10-13'))['estado']=='CERRADO'
        assert trace.http(side,'/api/stock',query=b'pagina=2&limite=1')['items']==[]
        trace.http(side,'/api/reportes/inventario',query=b'fecha_desde=2026-10-12&fecha_hasta=2026-10-13')
        audit=trace.http(side,'/api/auditoria');assert audit['items'] and all(r['usuario_id'] in {u.id for (s,_),u in users.items() if s==side} for r in audit['items'])

def test_mt12_composed_hse_asset_inspection_reposition_maar_epp(inspections,maars,epp,trace):
    db,users,ids=inspections
    own={side:create_asset(inspections,side) for side in ('A','B')}
    for side in ('A','B'):
        other='B' if side=='A' else 'A';o=own[side]
        trace.run('HSE asset assignment',side,201,lambda:asset_request(inspections,'asignar_o_trasladar_activo',side,activo_id=o['asset'],body=dict(proyecto_id=ids[side]['project'],fecha_desde='2026-10-14')))
        trace.run('HSE foreign asset update',other,404,lambda:asset_request(inspections,'modificar_activo_hse',other,activo_id=o['asset'],body=dict(nombre='Forbidden')),side)
        inspection=trace.run('HSE inspection',side,201,lambda:inspection_request(inspections,'crear_inspeccion',side,body=dict(activo_hse_id=o['asset'],fecha='2026-10-14',inspector_trabajador_id=o['worker'],detalles=[dict(checklist_item_id=o['item'],cantidad_actual=0)])))
        detail=inspection['detalles'][0]['id']
        trace.run('HSE foreign reposition',other,404,lambda:inspection_request(inspections,'crear_reposicion_hse',other,body=dict(inspeccion_detalle_id=detail,fecha='2026-10-14',cantidad=1)),side)
        reposition=trace.run('HSE reposition FIFO',side,201,lambda:inspection_request(inspections,'crear_reposicion_hse',side,body=dict(inspeccion_detalle_id=detail,fecha='2026-10-14',cantidad=1)))
        assert Decimal(str(reposition['costo_total']))==3
        maar=trace.run('MAAR create',side,201,lambda:maar_request(maars,'registrar_maar',side,body=maar_body(maars,side,o['worker'])))['id']
        evidence=trace.run('MAAR upload',side,201,lambda:upload(maars,maar,side))['id']
        assert trace.run('MAAR download',side,200,lambda:download(maars,maar,evidence,side))==b'%PDF-1.4\nS05 own evidence'
        trace.run('MAAR foreign download',other,404,lambda:download(maars,maar,evidence,other),side)
        trace.run('MAAR foreign overwrite',other,404,lambda:upload(maars,maar,other),side)
        trace.run('MAAR followup',side,201,lambda:maar_request(maars,'registrar_seguimiento',side,maar_id=maar,body=dict(fecha='2026-10-14',comentario='Synthetic',responsable_id=o['worker'],porcentaje_avance=50)))
        trace.run('MAAR close',side,200,lambda:maar_request(maars,'cerrar_reporte_maar',side,maar_id=maar,body=dict(fecha_cierre='2026-10-14',resultado_cierre='Synthetic corrected')))
        delivery=trace.run('EPP delivery',side,201,lambda:epp_request(epp,'crear_entrega_epp',side,body=epp_body(o,ids[side]['project'])))
        assert Decimal(str(delivery['detalles'][0]['costo_total']))==10
        trace.run('EPP own history',side,200,lambda:epp_request(epp,'obtener_historial_epp',side,trabajador_id=o['worker']))
        trace.run('EPP foreign history',other,404,lambda:epp_request(epp,'obtener_historial_epp',other,trabajador_id=o['worker']),side)
        trace.run('EPP dotation',side,200,lambda:epp_request(epp,'obtener_dotacion_epp',side,trabajador_id=o['worker']))

@pytest.mark.parametrize('side',['A','B'])
def test_mt12_real_queue_producer_worker_and_idempotent_retry(inventory,trace,side):
    db,users,ids=inventory;other='B' if side=='A' else 'A'
    ident=create_inventory(inventory,side)
    trace.http(side,f'/api/inventarios-fisicos/{ident}/iniciar',method='POST',body={})
    payload=dict(fecha='2026-10-13',proveedor_id=ids[side]['supplier'],almacen_codigo='ALM-001',tipo_documento='FACTURA',numero_documento='MT12-QUEUE',detalles=[dict(producto_id=ids[side]['product'],cantidad=2,costo_unitario=3)])
    before=db.scalar(text('SELECT cantidad FROM stock_almacen WHERE id=:id'),dict(id=ids[side]['stock']))
    trace.http(side,'/api/compras',201,role='ALMACEN',method='POST',body=payload)
    assert db.scalar(text('SELECT cantidad FROM stock_almacen WHERE id=:id'),dict(id=ids[side]['stock']))==before
    pid=db.scalar(text('SELECT id FROM operaciones_pendientes_inventario WHERE inventario_id=:id'),dict(id=ident));assert pid is not None
    for processor,expected in ((other,404),(side,200),(side,200)):
        def work():
            with Session(bind=db.bind,autoflush=False,expire_on_commit=False,join_transaction_mode='create_savepoint') as worker:
                contexto_operativo_verificado(worker,users[processor,'ADMIN'].id,'ADMIN')
                try:result=_aplicar_operacion_pendiente(worker,type('Message',(),{'id':pid})())
                except HTTPException as exc:return exc.status_code,{}
                worker.commit();return 200,result
        before_retry=trace.snapshot()
        already_applied=db.scalar(text('SELECT estado FROM operaciones_pendientes_inventario WHERE id=:id'),dict(id=pid))=='APLICADO'
        trace.run('queue dispatch/retry',processor,expected,work,side)
        if already_applied:assert trace.snapshot()==before_retry
    assert db.scalar(text('SELECT cantidad FROM stock_almacen WHERE id=:id'),dict(id=ids[side]['stock']))==before+2
    assert db.scalar(text('SELECT intentos FROM operaciones_pendientes_inventario WHERE id=:id'),dict(id=pid))==1

@pytest.mark.parametrize('cause',['grant','tenant','area','assignment','no_permission'])
def test_mt12_adversarial_context_revocation_has_no_business_effect(companies,trace,cause):
    db,users,ids=companies;transaction_projects(companies)
    actor=users['A','ALMACEN']
    if cause=='grant':db.execute(text("UPDATE asignaciones_permiso SET activo=FALSE WHERE usuario_id=:id AND permiso_id=(SELECT id FROM permisos WHERE codigo='stock.ver')"),dict(id=actor.id))
    elif cause=='tenant':db.execute(text('UPDATE tenants SET activo=FALSE WHERE id=:id'),dict(id=actor.tenant_id))
    elif cause=='area':db.execute(text('UPDATE areas_organizacionales SET activo=FALSE WHERE id=:id'),dict(id=actor.area_organizacional_id))
    elif cause=='assignment':db.execute(text('UPDATE usuarios_proyectos SET activo=FALSE WHERE usuario_id=:id'),dict(id=actor.id))
    if cause=='assignment':trace.http('A','/api/entregas',404,role='ALMACEN',method='POST',body=transaction_payload(companies))
    elif cause=='no_permission':trace.http('A','/api/compras',403,role='CONSULTA',method='POST',body={})
    else:trace.http('A','/api/stock',403,role='ALMACEN')

def test_mt12_user_creation_positive_identity_and_cross_area_rollback(tmp_path):
    # Positive synthetic IDs satisfy the actual public identity schema. No
    # existing company is reused, and no grants are inferred by user creation.
    from app.database.connection import engine
    from app.core.security import generar_hash_password
    from types import SimpleNamespace
    from app.main import app
    assert os.environ.get('KARDEX_ISOLATED_MT10')=='1'
    with engine.connect() as conn:
        tx=conn.begin();db=Session(bind=conn,autoflush=False,expire_on_commit=False)
        users={};ids={}
        try:
            for index,side in enumerate(('A','B')):
                tenant=991001+index;area=992001+index;uid=994001+index
                db.execute(text('INSERT INTO tenants(id,codigo,nombre,activo) VALUES(:id,:code,:name,TRUE)'),dict(id=tenant,code='MT12_IDENTITY_'+side,name='Synthetic '+side))
                db.execute(text("INSERT INTO areas_organizacionales(id,tenant_id,codigo,nombre,activo) VALUES(:id,:tenant,'TEST','Synthetic',TRUE)"),dict(id=area,tenant=tenant))
                for j,role in enumerate(('ADMIN','CONSULTA')):
                    db.execute(text('INSERT INTO roles(id,tenant_id,codigo,nombre,activo,es_sistema) VALUES(:id,:tenant,:code,:code,TRUE,TRUE)'),dict(id=993001+index*10+j,tenant=tenant,code=role))
                db.execute(text("INSERT INTO usuarios(id,username,nombre,password_hash,rol,rol_id,tenant_id,area_organizacional_id,activo) VALUES(:id,:name,:name,:hash,'ADMIN',:role,:tenant,:area,TRUE)"),dict(id=uid,name='mt12_identity_'+side.lower(),hash=generar_hash_password('Synthetic-Password'),role=993001+index*10,tenant=tenant,area=area))
                users[side,'ADMIN']=SimpleNamespace(id=uid)
                ids[side]=dict(tenant=tenant,area=area)
            resources=(db,users,ids);grants(resources,{'usuarios.ver','usuarios.crear','usuarios.estado.editar'},-1229000)
            t=Trace(resources,tmp_path,'IDENTITY')
            created={}
            for side in ('A','B'):
                other='B' if side=='A' else 'A'
                body=dict(username='mt12_new_'+side.lower(),nombre='Synthetic '+side,password='Synthetic-Password',rol='CONSULTA',area_organizacional_id=ids[side]['area'],tenant_id=ids[other]['tenant'])
                t.http(side,'/api/usuarios',422,method='POST',body={**body,'area_organizacional_id':ids[other]['area']},target=other)
                created[side]=t.http(side,'/api/usuarios',201,method='POST',body=body)['id']
                assert db.scalar(text('SELECT tenant_id FROM usuarios WHERE id=:id'),dict(id=created[side]))==ids[side]['tenant']
                assert db.scalar(text('SELECT count(*) FROM asignaciones_permiso WHERE usuario_id=:id'),dict(id=created[side]))==0
                t.http(other,f'/api/usuarios/{created[side]}/estado',404,method='PATCH',body=dict(activo=False),target=side)
                t.http(side,f'/api/usuarios/{created[side]}/estado',method='PATCH',body=dict(activo=False))
                assert {u['tenant_id'] for u in t.http(side,'/api/usuarios')}=={ids[side]['tenant']}
            t.save()
        finally:
            app.dependency_overrides.clear();db.close()
            if tx.is_active:tx.rollback()
