"""S03: actual ASGI operations, two synthetic companies, isolated PostgreSQL."""
import json,os
import pytest
from sqlalchemy import text,event,select
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError
from fastapi import HTTPException
from fastapi.routing import iter_route_contexts
from app.main import app
from app.models.activo_hse import ActivoHSE,ActivoHSEAsignacion
from app.models.inspeccion_hse import ChecklistHSE,ChecklistHSEItem,InspeccionHSE,InspeccionHSEDetalle
from app.services.proyecto_scope import MT10_S03_ENDPOINTS,contexto_operativo_verificado
from test_multi_tenant_hse_catalogues import hse,create as personnel
from test_multi_tenant_warehouse import companies,call

def request(resources,name,side='A',role='ADMIN',body=None,**ids):
    contexts=[c for c in iter_route_contexts(app.routes) if (c.endpoint.__module__,c.endpoint.__name__) in MT10_S03_ENDPOINTS and c.endpoint.__name__==name]
    assert len(contexts)==1;c=contexts[0];path=c.path
    for k,v in ids.items():path=path.replace('{'+k+'}',str(v))
    assert '{' not in path
    return call(resources,side,role,path=path,method=next(iter(c.methods-{'HEAD','OPTIONS'})),body=body)

@pytest.fixture
def assets(hse):
    assert os.environ.get('KARDEX_ISOLATED_MT10')=='1'
    db,users,ids=hse
    for i,side in enumerate(('A','B')):
        # Positive identifiers satisfy existing HTTP schemas. No production IDs.
        ids[side]['project']=947900000+i
        db.execute(text("INSERT INTO proyectos(id,nombre,tenant_id) VALUES(:id,:name,:tenant)"),dict(id=ids[side]['project'],name='S03 project '+side,tenant=ids[side]['tenant']))
        ids[side]['product_positive']=947800000+i
        db.execute(text("INSERT INTO productos(id,codigo,descripcion,unidad,tenant_id) VALUES(:id,'S03-P','Synthetic positive product','UND',:tenant)"),dict(id=ids[side]['product_positive'],tenant=ids[side]['tenant']))
        ids[side]['lot']=947700000+i
        db.execute(text("INSERT INTO lotes(id,almacen_id,producto_id,fecha_entrada,tipo_entrada,cantidad_inicial,cantidad_disponible,costo_unitario) VALUES(:id,:warehouse,:product,'2026-10-14','COMPRA',10,10,2)"),dict(id=ids[side]['lot'],warehouse=ids[side]['warehouse'],product=ids[side]['product_positive']))
        for role in ('ADMIN','HSE'):
            if role=='HSE':db.execute(text('INSERT INTO usuarios_proyectos(tenant_id,usuario_id,proyecto_id,activo) VALUES(:tenant,:user,:project,TRUE)'),dict(tenant=ids[side]['tenant'],user=users[side,role].id,project=ids[side]['project']))
            for j,code in enumerate(sorted(set(MT10_S03_ENDPOINTS.values()) | {"inspecciones.crear", "inspecciones.ver", "activos.inspecciones.ver", "detalles.ver"})):
                db.execute(text("INSERT INTO asignaciones_permiso(id,usuario_id,permiso_id,scope_mode,activo) SELECT :id,:user,id,'GLOBAL',TRUE FROM permisos WHERE codigo=:code"),dict(id=-1047300-i*10000-(1000 if role=='HSE' else 0)-j,user=users[side,role].id,code=code))
    counter=[947000000]
    def assign(session,ctx,instances):
        if session.info.get('project_principal',(None,))[0] not in (-81001,-81002):return
        for obj in session.new:
            if isinstance(obj,(ActivoHSE,ActivoHSEAsignacion,ChecklistHSE,ChecklistHSEItem,InspeccionHSE,InspeccionHSEDetalle)) and obj.id is None:counter[0]+=1;obj.id=counter[0]
    event.listen(Session,'before_flush',assign)
    try:yield hse
    finally:event.remove(Session,'before_flush',assign)

def create(resources,side='A',role='ADMIN'):
    base=personnel(resources,side,role)
    status,a=request(resources,'registrar_activo_hse',side,role,body=dict(codigo='S03-ASSET',nombre='S03 asset '+side,tipo='BOTIQUIN',producto_id=resources[2][side]['product_positive'],lote_origen_id=resources[2][side]['lot'],fecha_alta='2026-10-14'))
    assert status==201,a
    status,c=request(resources,'registrar_checklist',side,role,body=dict(codigo='S03-CHECK',nombre='S03 checklist '+side,tipo_activo='BOTIQUIN',items=[dict(codigo='I1',descripcion='Count supplies',tipo_control='CANTIDAD',producto_id=resources[2][side]['product_positive'],cantidad_requerida=2,orden=1,permite_reposicion=True)]))
    assert status==201,c
    return dict(**base,asset=a['id'],checklist=c['id'],item=c['items'][0]['id'])

def snapshot(resources):
    db=resources[0]
    return {t:db.execute(text('SELECT to_jsonb(t)::text FROM '+t+' t ORDER BY id')).scalars().all() for t in ('activos_hse','activos_hse_asignaciones','checklists_hse','checklist_hse_items','auditoria','stock_almacen','lotes')}

@pytest.mark.parametrize('side,role',[('A','ADMIN'),('B','ADMIN'),('A','HSE'),('B','HSE')])
def test_all_thirteen_operations_authorized_and_no_stock_effect(assets,side,role):
    other='B' if side=='A' else 'A';own=create(assets,side,role);create(assets,other)
    for name,key in [('consultar_activos_hse','asset'),('consultar_checklists','checklist')]:
        status,data=request(assets,name,side,role);assert status==200 and [v['id'] for v in data]==[own[key]],data
    for name,key in [('consultar_activo_hse','asset'),('consultar_checklist','checklist')]:
        status,data=request(assets,name,side,role,**{('activo_id' if key=='asset' else 'checklist_id'):own[key]});assert status==200 and data['id']==own[key]
    before=snapshot(assets)
    for name,body,params,expected in [
      ('modificar_activo_hse',dict(estado='OBSERVADO',nombre='Own updated'),dict(activo_id=own['asset']),200),
      ('asignar_o_trasladar_activo',dict(proyecto_id=assets[2][side]['project'],responsable_trabajador_id=own['worker'],fecha_desde='2026-10-14'),dict(activo_id=own['asset']),201),
      ('cerrar_asignacion',dict(fecha_hasta='2026-10-14'),dict(activo_id=own['asset']),200),
      ('modificar_checklist',dict(nombre='Own updated checklist'),dict(checklist_id=own['checklist']),200),
      ('registrar_item',dict(codigo='I2',descripcion='Inspect condition',tipo_control='ESTADO',orden=2),dict(checklist_id=own['checklist']),201),
      ('modificar_item',dict(descripcion='Own updated item'),dict(item_id=own['item']),200)]:
        status,data=request(assets,name,side,role,body=body,**params);assert status==expected,data
    status,data=request(assets,'consultar_historial_activo',side,role,activo_id=own['asset']);assert status==200 and data['total_asignaciones']==1
    assert data['historial'][0]['vigente'] is False
    after=snapshot(assets);assert after['stock_almacen']==before['stock_almacen'] and after['lotes']==before['lotes']
    for t,key in [('activos_hse','asset'),('checklists_hse','checklist')]:assert assets[0].scalar(text('SELECT tenant_id FROM '+t+' WHERE id=:id'),dict(id=own[key]))==assets[2][side]['tenant']

CASES=[
 ('consultar_activo_hse','asset','activo_id',None),('consultar_historial_activo','asset','activo_id',None),
 ('modificar_activo_hse','asset','activo_id',dict(nombre='Forbidden')),
 ('asignar_o_trasladar_activo','asset','activo_id',dict(ubicacion='Forbidden',fecha_desde='2026-10-14')),
 ('cerrar_asignacion','asset','activo_id',dict(fecha_hasta='2026-10-14')),
 ('consultar_checklist','checklist','checklist_id',None),('modificar_checklist','checklist','checklist_id',dict(nombre='Forbidden')),
 ('registrar_item','checklist','checklist_id',dict(codigo='I2',descripcion='Forbidden',tipo_control='TEXTO',orden=2)),
 ('modificar_item','item','item_id',dict(descripcion='Forbidden'))]
@pytest.mark.parametrize('name,key,param,body',CASES)
@pytest.mark.parametrize('missing',[False,True])
def test_foreign_and_missing_ids_preserve_every_business_and_audit_row(assets,name,key,param,body,missing):
    foreign=create(assets,'B');before=snapshot(assets)
    status,data=request(assets,name,body=body,**{param:999999999 if missing else foreign[key]});assert status==404,data
    assert snapshot(assets)==before

@pytest.mark.parametrize('kind',['product','lot','project','worker','item_product','update_item'])
def test_foreign_references_have_no_business_or_audit_effect(assets,kind):
    own=create(assets);foreign=create(assets,'B');ids=assets[2];before=snapshot(assets)
    if kind in ('product','lot'):
        name='registrar_activo_hse';params={};body=dict(codigo='CROSS',nombre='Forbidden',tipo='BOTIQUIN',**{('producto_id' if kind=='product' else 'lote_origen_id'):ids['B']['product_positive' if kind=='product' else 'lot']})
    elif kind in ('project','worker'):
        name='asignar_o_trasladar_activo';params=dict(activo_id=own['asset']);body=dict(fecha_desde='2026-10-14',**{('proyecto_id' if kind=='project' else 'responsable_trabajador_id'):ids['B']['project'] if kind=='project' else foreign['worker']})
    elif kind=='item_product':
        name='registrar_item';params=dict(checklist_id=own['checklist']);body=dict(codigo='I2',descripcion='Forbidden',orden=2,tipo_control='TEXTO',producto_id=ids['B']['product_positive'])
    else:name='modificar_item';params=dict(item_id=own['item']);body=dict(producto_id=ids['B']['product_positive'])
    status,data=request(assets,name,body=body,**params);assert status==404,data;assert snapshot(assets)==before

@pytest.mark.parametrize('name,key,param,body',CASES)
def test_own_resource_without_operation_permission_is_denied(assets,name,key,param,body):
    own=create(assets);db,users,_=assets;code=next(v for k,v in MT10_S03_ENDPOINTS.items() if k[1]==name)
    db.execute(text('UPDATE asignaciones_permiso SET activo=FALSE WHERE usuario_id=:user AND permiso_id=(SELECT id FROM permisos WHERE codigo=:code)'),dict(user=users['A','ADMIN'].id,code=code))
    before=snapshot(assets);status,data=request(assets,name,body=body,**{param:own[key]});assert status==403,data;assert snapshot(assets)==before

@pytest.mark.parametrize('cause',['tenant','area','grant','module'])
def test_revocation_before_write_preserves_business_and_audit(assets,cause):
    own=create(assets);db,users,ids=assets;user=users['A','ADMIN']
    if cause=='tenant':db.execute(text('UPDATE tenants SET activo=FALSE WHERE id=:id'),dict(id=user.tenant_id))
    elif cause=='area':db.execute(text('UPDATE areas_organizacionales SET activo=FALSE WHERE id=:id'),dict(id=user.area_organizacional_id))
    elif cause=='module':db.execute(text('UPDATE tenant_modulos SET habilitado=FALSE WHERE tenant_id=:id'),dict(id=user.tenant_id))
    else:db.execute(text("UPDATE asignaciones_permiso SET activo=FALSE WHERE usuario_id=:id AND permiso_id=(SELECT id FROM permisos WHERE codigo='checklists.editar')"),dict(id=user.id))
    before=snapshot(assets);assert request(assets,'modificar_checklist',checklist_id=own['checklist'],body=dict(nombre='Denied'))[0]==403;assert snapshot(assets)==before

def test_active_assignment_participation_and_business_states(assets):
    own=create(assets);assert request(assets,'asignar_o_trasladar_activo',activo_id=own['asset'],body=dict(proyecto_id=assets[2]['A']['project'],fecha_desde='2026-10-14'))[0]==201
    assert request(assets,'consultar_activo_hse',role='HSE',activo_id=own['asset'])[0]==200
    assets[0].execute(text('UPDATE usuarios_proyectos SET activo=FALSE WHERE usuario_id=:id'),dict(id=assets[1]['A','HSE'].id))
    before=snapshot(assets)
    for name in ('consultar_activo_hse','consultar_historial_activo'):assert request(assets,name,role='HSE',activo_id=own['asset'])[0]==404
    assert request(assets,'asignar_o_trasladar_activo',role='HSE',activo_id=own['asset'],body=dict(ubicacion='Bypass',fecha_desde='2026-10-14'))[0]==404
    assert request(assets,'consultar_activos_hse',role='HSE')==(200,[]);assert snapshot(assets)==before
    assert request(assets,'cerrar_asignacion',activo_id=own['asset'],body=dict(fecha_hasta='2026-10-13'))[0]==400
    assert request(assets,'modificar_activo_hse',activo_id=own['asset'],body=dict(estado='BAJA',fecha_baja='2026-10-14'))[0]==200
    assert request(assets,'asignar_o_trasladar_activo',activo_id=own['asset'],body=dict(ubicacion='Denied',fecha_desde='2026-10-14'))[0]==409

def test_unbound_services_and_stale_permission(assets):
    from app.services.activo_hse import listar_activos_hse,crear_activo_hse
    from app.services.checklist_hse import listar_checklists_hse
    from app.schemas.activo_hse import ActivoHSECrear
    db,users,_=assets
    for fn in (listar_activos_hse,listar_checklists_hse):
        with pytest.raises(HTTPException) as e:fn(db)
        assert e.value.status_code==403
    contexto_operativo_verificado(db,users['A','ADMIN'].id,'ADMIN')
    db.execute(text("UPDATE asignaciones_permiso SET activo=FALSE WHERE usuario_id=:id AND permiso_id=(SELECT id FROM permisos WHERE codigo='activos.crear')"),dict(id=users['A','ADMIN'].id))
    before=snapshot(assets)
    with pytest.raises(HTTPException) as e:crear_activo_hse(db,ActivoHSECrear(codigo='Denied',nombre='Denied',tipo='BOTIQUIN'),users['A','ADMIN'].id)
    assert e.value.status_code==403;assert snapshot(assets)==before

def test_sql_root_immutability_and_all_derived_references(assets):
    a=create(assets);b=create(assets,'B');db=assets[0];c=db.connection()
    for sql,params in [
      ('UPDATE activos_hse SET tenant_id=:foreign WHERE id=:own',dict(foreign=assets[2]['B']['tenant'],own=a['asset'])),
      ('UPDATE checklists_hse SET tenant_id=:foreign WHERE id=:own',dict(foreign=assets[2]['B']['tenant'],own=a['checklist'])),
      ('UPDATE activos_hse SET producto_id=:foreign WHERE id=:own',dict(foreign=assets[2]['B']['product_positive'],own=a['asset'])),
      ('UPDATE activos_hse SET lote_origen_id=:foreign WHERE id=:own',dict(foreign=assets[2]['B']['lot'],own=a['asset'])),
      ('UPDATE checklist_hse_items SET checklist_id=:foreign WHERE id=:own',dict(foreign=b['checklist'],own=a['item'])),
      ('UPDATE checklist_hse_items SET producto_id=:foreign WHERE id=:own',dict(foreign=assets[2]['B']['product_positive'],own=a['item']))]:
        before=snapshot(assets);sp=c.begin_nested()
        try:
            with pytest.raises(IntegrityError) as e:c.execute(text(sql),params)
            assert e.value.orig.sqlstate=='23514'
        finally:sp.rollback()
        assert snapshot(assets)==before

@pytest.mark.parametrize('role',['ADMIN','HSE','ALMACEN','CONSULTA','CONTABILIDAD','PROVEEDOR'])
def test_six_roles_preserve_capability_and_external_boundary(assets,role):
    from types import SimpleNamespace
    db,users,ids=assets;own=create(assets)
    if ('A',role) not in users:
        rid=-947001;uid=-947002;provider=None
        db.execute(text('INSERT INTO roles(id,tenant_id,codigo,nombre,activo) VALUES(:id,:tenant,:role,:role,TRUE)'),dict(id=rid,tenant=ids['A']['tenant'],role=role))
        if role=='PROVEEDOR':
            provider=947600000
            db.execute(text("INSERT INTO proveedores(id,razon_social,tenant_id) VALUES(:id,'Synthetic external supplier',:tenant)"),dict(id=provider,tenant=ids['A']['tenant']))
        db.execute(text("INSERT INTO usuarios(id,username,nombre,password_hash,rol,rol_id,tenant_id,area_organizacional_id,proveedor_id,activo) VALUES(:id,:role,:role,'fixture',:role,:rid,:tenant,:area,:provider,TRUE)"),dict(id=uid,role=role,rid=rid,tenant=ids['A']['tenant'],area=users['A','ADMIN'].area_organizacional_id,provider=provider))
        users['A',role]=SimpleNamespace(id=uid,rol=role,rol_id=rid,tenant_id=ids['A']['tenant'],area_organizacional_id=users['A','ADMIN'].area_organizacional_id,activo=True)
    if role not in ('ADMIN','HSE'):
        db.execute(text("INSERT INTO asignaciones_permiso(id,usuario_id,permiso_id,scope_mode,activo) SELECT -947003,:user,id,'GLOBAL',TRUE FROM permisos WHERE codigo='activos.ver'"),dict(user=users['A',role].id))
    before=snapshot(assets);status,data=request(assets,'consultar_activo_hse',role=role,activo_id=own['asset']);assert status==(403 if role=='PROVEEDOR' else 200),data;assert snapshot(assets)==before

def test_inspection_and_reposition_consumers_and_hidden_used_template(assets):
    from app.services.inspeccion_hse import registrar_inspeccion_hse,obtener_inspeccion_hse,listar_inspecciones_activo_hse
    from app.services.reposicion_hse import obtener_estado_reposicion_hse
    from app.schemas.inspeccion_hse import InspeccionHSECrear
    own=create(assets);create(assets,'B');db,users,ids=assets
    assert request(assets,'asignar_o_trasladar_activo',activo_id=own['asset'],body=dict(proyecto_id=ids['A']['project'],fecha_desde='2026-10-14'))[0]==201
    with Session(bind=db.bind,autoflush=False,expire_on_commit=False,join_transaction_mode='create_savepoint') as service_db:
        contexto_operativo_verificado(service_db,users['A','ADMIN'].id,'ADMIN')
        inspection=registrar_inspeccion_hse(service_db,InspeccionHSECrear(activo_hse_id=own['asset'],fecha='2026-10-14',detalles=[dict(checklist_item_id=own['item'],cantidad_actual=0)]),users['A','ADMIN'].id,'ADMIN')
        assert inspection.checklist_id==own['checklist']
        assert inspection.detalles[0].cantidad_reponer==2
        assert obtener_inspeccion_hse(service_db,inspection.id).id==inspection.id
        assert listar_inspecciones_activo_hse(service_db,own['asset']).total_inspecciones==1
        assert obtener_estado_reposicion_hse(service_db,inspection.detalles[0].id).cantidad_pendiente==2
        service_db.commit()
    db.execute(text('UPDATE usuarios_proyectos SET activo=FALSE WHERE usuario_id=:id'),dict(id=users['A','HSE'].id))
    before=snapshot(assets)
    assert request(assets,'modificar_checklist',role='HSE',checklist_id=own['checklist'],body=dict(nombre='Hidden-use bypass'))[0]==409
    assert request(assets,'modificar_item',role='HSE',item_id=own['item'],body=dict(descripcion='Hidden-use bypass'))[0]==409
    assert snapshot(assets)==before

@pytest.mark.parametrize('name,body',[
    ('registrar_activo_hse',dict(codigo='DENIED',nombre='Denied',tipo='BOTIQUIN')),
    ('registrar_checklist',dict(codigo='DENIED',nombre='Denied',tipo_activo='BOTIQUIN',items=[dict(codigo='I',descripcion='Denied',tipo_control='TEXTO',orden=1)])),
    ('consultar_activos_hse',None),('consultar_checklists',None)])
def test_create_and_list_without_permission(assets,name,body):
    db,users,_=assets;code=next(v for k,v in MT10_S03_ENDPOINTS.items() if k[1]==name)
    db.execute(text('UPDATE asignaciones_permiso SET activo=FALSE WHERE usuario_id=:user AND permiso_id=(SELECT id FROM permisos WHERE codigo=:code)'),dict(user=users['A','ADMIN'].id,code=code))
    before=snapshot(assets);assert request(assets,name,body=body)[0]==403;assert snapshot(assets)==before
