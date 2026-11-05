"""S04 actual inspection, FIFO reposition and persisted HSE replay."""
import pytest,json
from sqlalchemy import text,event,select
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError
from fastapi import HTTPException
from fastapi.routing import iter_route_contexts
from app.main import app
from app.models.reposicion_hse import ReposicionHSE
from app.models.inventario_fisico import OperacionPendienteInventario
from app.services.proyecto_scope import MT10_S04_ENDPOINTS,contexto_operativo_verificado
from app.services.cierre_inventario import _aplicar_operacion_pendiente
from test_multi_tenant_hse_assets import assets,create,request as asset_request
from test_multi_tenant_hse_catalogues import hse
from test_multi_tenant_warehouse import companies,call

def request(resources,name,side='A',role='ADMIN',body=None,**ids):
    c=next(c for c in iter_route_contexts(app.routes) if (c.endpoint.__module__,c.endpoint.__name__) in MT10_S04_ENDPOINTS and c.endpoint.__name__==name)
    path=c.path
    for k,v in ids.items():path=path.replace('{'+k+'}',str(v))
    assert '{' not in path
    return call(resources,side,role,path=path,method=next(iter(c.methods-{'HEAD','OPTIONS'})),body=body)

@pytest.fixture
def inspections(assets):
    db,users,ids=assets
    for i,side in enumerate(('A','B')):
        warehouse=948900000+i;stock=948800000+i;ids[side]['hse_warehouse']=warehouse;ids[side]['hse_stock']=stock
        db.execute(text("INSERT INTO almacenes(id,codigo,nombre,tenant_id) VALUES(:id,'HSE-BOT',:name,:tenant)"),dict(id=warehouse,name='Synthetic BOT '+side,tenant=ids[side]['tenant']))
        db.execute(text('INSERT INTO stock_almacen(id,almacen_id,producto_id,cantidad) VALUES(:id,:warehouse,:product,5)'),dict(id=stock,warehouse=warehouse,product=ids[side]['product_positive']))
        db.execute(text("INSERT INTO lotes(id,almacen_id,producto_id,fecha_entrada,tipo_entrada,cantidad_inicial,cantidad_disponible,costo_unitario) VALUES(:id,:warehouse,:product,'2026-10-14','COMPRA',5,5,3)"),dict(id=stock,warehouse=warehouse,product=ids[side]['product_positive']))
        for j,role in enumerate(('ADMIN','HSE')):
            db.execute(text("INSERT INTO asignaciones_permiso(id,usuario_id,permiso_id,scope_mode,activo) SELECT :id,:user,id,'GLOBAL',TRUE FROM permisos WHERE codigo='reposiciones.crear'"),dict(id=-2048300-i*10000-j,user=users[side,role].id))
    counter=[948000000]
    def assign(session,ctx,instances):
        for obj in session.new:
            if isinstance(obj,ReposicionHSE) and obj.id is None:counter[0]+=1;obj.id=counter[0]
    event.listen(Session,'before_flush',assign)
    try:yield assets
    finally:event.remove(Session,'before_flush',assign)

def create_inspection(resources,side='A',role='ADMIN',assigned=True):
    own=create(resources,side,role)
    if assigned:
        status,data=asset_request(resources,'asignar_o_trasladar_activo',side,role,activo_id=own['asset'],body=dict(proyecto_id=resources[2][side]['project'],fecha_desde='2026-10-14'))
        assert status==201,data
    status,data=request(resources,'crear_inspeccion',side,role,body=dict(activo_hse_id=own['asset'],fecha='2026-10-14',inspector_trabajador_id=own['worker'],detalles=[dict(checklist_item_id=own['item'],cantidad_actual=0)]));assert status==201,data
    assert data['checklist_id']==own['checklist'] and float(data['detalles'][0]['cantidad_reponer'])==2
    return dict(**own,inspection=data['id'],inspection_detail=data['detalles'][0]['id'])

def snapshot(resources):
    return {t:resources[0].execute(text('SELECT to_jsonb(t)::text FROM '+t+' t ORDER BY id')).scalars().all() for t in ('inspecciones_hse','inspeccion_hse_detalles','reposiciones_hse','movimientos','movimiento_detalles','consumos_fifo','stock_almacen','lotes','auditoria','operaciones_pendientes_inventario')}

@pytest.mark.parametrize('side,role',[('A','ADMIN'),('B','ADMIN'),('A','HSE'),('B','HSE')])
def test_five_operations_and_fifo_valuation_are_company_local(inspections,side,role):
    own=create_inspection(inspections,side,role);other='B' if side=='A' else 'A';create_inspection(inspections,other)
    status,data=request(inspections,'consultar_inspeccion',side,role,inspeccion_id=own['inspection']);assert status==200 and data['id']==own['inspection']
    status,data=request(inspections,'consultar_inspecciones_activo',side,role,activo_id=own['asset']);assert status==200 and data['total_inspecciones']==1
    assert request(inspections,'consultar_estado_reposicion',side,role,inspeccion_detalle_id=own['inspection_detail'])[0]==200
    status,data=request(inspections,'crear_reposicion_hse',side,role,body=dict(inspeccion_detalle_id=own['inspection_detail'],fecha='2026-10-14',cantidad=1));assert status==201,data
    assert float(data['stock_anterior'])==5 and float(data['stock_nuevo'])==4 and float(data['costo_total'])==3
    assert data['almacen_id']==inspections[2][side]['hse_warehouse'] and data['fifo'][0]['lote_id']==inspections[2][side]['hse_stock']
    status,data=request(inspections,'crear_reposicion_hse',side,role,body=dict(inspeccion_detalle_id=own['inspection_detail'],fecha='2026-10-14'));assert status==201 and data['completa'] is True,data
    status,data=request(inspections,'consultar_estado_reposicion',side,role,inspeccion_detalle_id=own['inspection_detail']);assert status==200 and float(data['cantidad_pendiente'])==0
    before=snapshot(inspections);assert request(inspections,'crear_reposicion_hse',side,role,body=dict(inspeccion_detalle_id=own['inspection_detail'],fecha='2026-10-14'))[0]==409;assert snapshot(inspections)==before
    assert inspections[0].scalar(text('SELECT cantidad FROM stock_almacen WHERE id=:id'),dict(id=inspections[2][other]['hse_stock']))==5

@pytest.mark.parametrize('missing',[False,True])
@pytest.mark.parametrize('name,key,param',[
 ('consultar_inspeccion','inspection','inspeccion_id'),('consultar_inspecciones_activo','asset','activo_id'),('consultar_estado_reposicion','inspection_detail','inspeccion_detalle_id'),
 ('crear_reposicion_hse','inspection_detail','inspeccion_detalle_id'),('crear_inspeccion','asset','activo_hse_id')])
def test_foreign_and_missing_operations_have_no_side_effects(inspections,name,key,param,missing):
    foreign=create_inspection(inspections,'B');target=999999999 if missing else foreign[key];before=snapshot(inspections)
    if name=='crear_reposicion_hse':body=dict(inspeccion_detalle_id=target,fecha='2026-10-14');params={}
    elif name=='crear_inspeccion':body=dict(activo_hse_id=target,fecha='2026-10-14',detalles=[dict(checklist_item_id=foreign['item'],cantidad_actual=0)]);params={}
    else:body=None;params={param:target}
    status,data=request(inspections,name,body=body,**params);assert status==404,data;assert snapshot(inspections)==before

@pytest.mark.parametrize('kind',['worker','item','unassigned_project','historical_assignment','grant','tenant','area'])
def test_inspection_references_and_revocations_are_denied_atomically(inspections,kind):
    own=create_inspection(inspections);foreign=create_inspection(inspections,'B');db,users,ids=inspections
    body=dict(activo_hse_id=own['asset'],fecha='2026-10-14',detalles=[dict(checklist_item_id=own['item'],cantidad_actual=0)])
    role='ADMIN';expected=(400,404)
    if kind=='worker':body['inspector_trabajador_id']=foreign['worker']
    elif kind=='item':body['detalles'][0]['checklist_item_id']=foreign['item']
    elif kind in ('unassigned_project','historical_assignment'):
        role='HSE';db.execute(text('UPDATE usuarios_proyectos SET activo=FALSE WHERE usuario_id=:id'),dict(id=users['A','HSE'].id));expected=(404,)
        if kind=='historical_assignment':assert asset_request(inspections,'cerrar_asignacion',activo_id=own['asset'],body=dict(fecha_hasta='2026-10-14'))[0]==200
    elif kind=='grant':db.execute(text("UPDATE asignaciones_permiso SET activo=FALSE WHERE usuario_id=:id AND permiso_id=(SELECT id FROM permisos WHERE codigo='inspecciones.crear')"),dict(id=users['A','ADMIN'].id));expected=(403,)
    elif kind=='tenant':db.execute(text('UPDATE tenants SET activo=FALSE WHERE id=:id'),dict(id=ids['A']['tenant']));expected=(403,)
    else:db.execute(text('UPDATE areas_organizacionales SET activo=FALSE WHERE id=:id'),dict(id=users['A','ADMIN'].area_organizacional_id));expected=(403,)
    before=snapshot(inspections);status,data=request(inspections,'crear_inspeccion',role=role,body=body);assert status in expected,data;assert snapshot(inspections)==before

@pytest.mark.parametrize('name,key,param',[
 ('consultar_inspeccion','inspection','inspeccion_id'),('consultar_inspecciones_activo','asset','activo_id'),('consultar_estado_reposicion','inspection_detail','inspeccion_detalle_id'),('crear_reposicion_hse','inspection_detail','inspeccion_detalle_id')])
def test_each_permission_denied_before_business_or_audit_write(inspections,name,key,param):
    own=create_inspection(inspections);db,users,_=inspections;code=next(v for k,v in MT10_S04_ENDPOINTS.items() if k[1]==name)
    db.execute(text('UPDATE asignaciones_permiso SET activo=FALSE WHERE usuario_id=:id AND permiso_id=(SELECT id FROM permisos WHERE codigo=:code)'),dict(id=users['A','ADMIN'].id,code=code))
    before=snapshot(inspections);body=dict(inspeccion_detalle_id=own[key],fecha='2026-10-14') if name=='crear_reposicion_hse' else None
    assert request(inspections,name,body=body,**({} if body else {param:own[key]}))[0]==403;assert snapshot(inspections)==before

def enqueue(resources,own,role='HSE'):
    db,users,ids=resources
    db.execute(text("INSERT INTO inventarios_fisicos(id,codigo,almacen_id,estado,creado_por_id,fecha_ajuste,responsable_nombre) VALUES(948600000,'S04-QUEUE',:warehouse,'EN_CONTEO',:actor,'2026-10-14','Synthetic')"),dict(warehouse=ids['A']['hse_warehouse'],actor=users['A','ADMIN'].id))
    status,data=request(resources,'crear_reposicion_hse',role=role,body=dict(inspeccion_detalle_id=own['inspection_detail'],fecha='2026-10-14'));assert status==201 and data['estado']=='PENDIENTE',data
    return data['id']

def test_real_hse_queue_replay_retains_actor_and_is_idempotent(inspections):
    own=create_inspection(inspections);before=snapshot(inspections);pid=enqueue(inspections,own)
    assert snapshot(inspections)['stock_almacen']==before['stock_almacen']
    db,users,ids=inspections;contexto_operativo_verificado(db,users['A','ADMIN'].id,'ADMIN')
    pending=db.scalar(select(OperacionPendienteInventario).where(OperacionPendienteInventario.id==pid))
    mid=_aplicar_operacion_pendiente(db,pending);after=snapshot(inspections)
    assert db.scalar(text('SELECT usuario_id FROM movimientos WHERE id=:id'),dict(id=mid))==users['A','HSE'].id
    assert db.scalar(text('SELECT cantidad FROM stock_almacen WHERE id=:id'),dict(id=ids['A']['hse_stock']))==3
    assert _aplicar_operacion_pendiente(db,pending)==mid;assert snapshot(inspections)==after
    assert db.scalar(text('SELECT intentos FROM operaciones_pendientes_inventario WHERE id=:id'),dict(id=pid))==1

@pytest.mark.parametrize('cause',['actor_assignment','actor_grant','foreign_detail','warehouse'])
def test_queue_domain_denial_under_admin_processor_has_no_attempt_or_side_effect(inspections,cause):
    own=create_inspection(inspections);foreign=create_inspection(inspections,'B');pid=enqueue(inspections,own);db,users,ids=inspections
    if cause=='actor_assignment':db.execute(text('UPDATE usuarios_proyectos SET activo=FALSE WHERE usuario_id=:id'),dict(id=users['A','HSE'].id))
    elif cause=='actor_grant':db.execute(text("UPDATE asignaciones_permiso SET activo=FALSE WHERE usuario_id=:id AND permiso_id=(SELECT id FROM permisos WHERE codigo='reposiciones.crear')"),dict(id=users['A','HSE'].id))
    elif cause=='foreign_detail':db.execute(text("UPDATE operaciones_pendientes_inventario SET payload=jsonb_set(payload,'{inspeccion_detalle_id}',CAST(:id AS jsonb)) WHERE id=:pid"),dict(id=str(foreign['inspection_detail']),pid=pid))
    else:
        db.execute(text('UPDATE inventarios_fisicos SET almacen_id=:id WHERE id=948600000'),dict(id=ids['A']['warehouse']))
        db.execute(text('UPDATE operaciones_pendientes_inventario SET almacen_id=:id WHERE id=:pid'),dict(id=ids['A']['warehouse'],pid=pid))
    contexto_operativo_verificado(db,users['A','ADMIN'].id,'ADMIN');pending=db.scalar(select(OperacionPendienteInventario).where(OperacionPendienteInventario.id==pid));before=snapshot(inspections)
    with pytest.raises(HTTPException) as e:_aplicar_operacion_pendiente(db,pending)
    assert e.value.status_code in (403,404,409);assert snapshot(inspections)==before

def test_queue_savepoint_rolls_back_successful_hse_stock_and_audit_on_late_failure(inspections,monkeypatch):
    import app.services.cierre_inventario as service
    own=create_inspection(inspections);pid=enqueue(inspections,own);db,users,_=inspections
    contexto_operativo_verificado(db,users['A','ADMIN'].id,'ADMIN');pending=db.scalar(select(OperacionPendienteInventario).where(OperacionPendienteInventario.id==pid));before=snapshot(inspections)
    original=service.registrar_reposicion_hse
    def fail(*args,**kwargs):
        original(*args,**kwargs)
        raise HTTPException(status_code=409,detail='Synthetic late failure')
    monkeypatch.setattr(service,'registrar_reposicion_hse',fail)
    with pytest.raises(HTTPException):service._aplicar_operacion_pendiente(db,pending)
    after=snapshot(inspections)
    assert all(after[t]==before[t] for t in before if t!='operaciones_pendientes_inventario')
    assert db.execute(text('SELECT estado,intentos,movimiento_id FROM operaciones_pendientes_inventario WHERE id=:id'),dict(id=pid)).one()==('ERROR',1,None)

def test_unbound_inspection_and_reposition_reads_denied(inspections):
    from app.services.inspeccion_hse import obtener_inspeccion_hse
    from app.services.reposicion_hse import obtener_estado_reposicion_hse
    for fn in (obtener_inspeccion_hse,obtener_estado_reposicion_hse):
        with pytest.raises(HTTPException) as e:fn(inspections[0],999999999)
        assert e.value.status_code==403

@pytest.mark.parametrize('role',['ADMIN','HSE','ALMACEN','CONSULTA','CONTABILIDAD','PROVEEDOR'])
def test_six_role_read_and_write_frontiers(inspections,role):
    from types import SimpleNamespace
    db,users,ids=inspections;own=create_inspection(inspections,assigned=False)
    if ('A',role) not in users:
        rid=-2480001;uid=-2480002;provider=None
        db.execute(text('INSERT INTO roles(id,tenant_id,codigo,nombre,activo) VALUES(:id,:tenant,:role,:role,TRUE)'),dict(id=rid,tenant=ids['A']['tenant'],role=role))
        if role=='PROVEEDOR':
            provider=948500000
            db.execute(text("INSERT INTO proveedores(id,razon_social,tenant_id) VALUES(:id,'Synthetic external supplier',:tenant)"),dict(id=provider,tenant=ids['A']['tenant']))
        db.execute(text("INSERT INTO usuarios(id,username,nombre,password_hash,rol,rol_id,tenant_id,area_organizacional_id,proveedor_id,activo) VALUES(:id,:role,:role,'fixture',:role,:rid,:tenant,:area,:provider,TRUE)"),dict(id=uid,role=role,rid=rid,tenant=ids['A']['tenant'],area=users['A','ADMIN'].area_organizacional_id,provider=provider))
        users['A',role]=SimpleNamespace(id=uid,rol=role,rol_id=rid,tenant_id=ids['A']['tenant'],area_organizacional_id=users['A','ADMIN'].area_organizacional_id,activo=True)
    if role not in ('ADMIN','HSE'):
        for i,code in enumerate(('inspecciones.ver','inspecciones.crear')):
            db.execute(text("INSERT INTO asignaciones_permiso(id,usuario_id,permiso_id,scope_mode,activo) SELECT :id,:user,id,'GLOBAL',TRUE FROM permisos WHERE codigo=:code"),dict(id=-2480100-i,user=users['A',role].id,code=code))
    assert request(inspections,'consultar_inspeccion',role=role,inspeccion_id=own['inspection'])[0]==(403 if role=='PROVEEDOR' else 200)
    before=snapshot(inspections);status,data=request(inspections,'crear_inspeccion',role=role,body=dict(activo_hse_id=own['asset'],fecha='2026-10-14',detalles=[dict(checklist_item_id=own['item'],cantidad_actual=2)]))
    assert status==(201 if role in ('ADMIN','HSE') else 403),data
    if role not in ('ADMIN','HSE'):assert snapshot(inspections)==before
