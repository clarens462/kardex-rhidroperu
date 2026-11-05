"""S06: actual EPP FIFO, corporate worker lifecycle and project event boundary."""
from datetime import date,timedelta
from types import SimpleNamespace
import pytest,json
from sqlalchemy import text,event,select
from sqlalchemy.orm import Session
from fastapi import HTTPException
from fastapi.routing import iter_route_contexts
from app.main import app
from app.models.entrega_epp import EntregaEPP,EntregaEPPDetalle
from app.models.inventario_fisico import OperacionPendienteInventario
from app.services.proyecto_scope import MT10_S06_ENDPOINTS,contexto_operativo_verificado
from app.services.cierre_inventario import _aplicar_operacion_pendiente
from test_multi_tenant_hse_assets import assets
from test_multi_tenant_hse_catalogues import hse,create
from test_multi_tenant_warehouse import companies,call

def request(resources,name,side='A',role='ADMIN',body=None,**ids):
    c=next(c for c in iter_route_contexts(app.routes) if (c.endpoint.__module__,c.endpoint.__name__) in MT10_S06_ENDPOINTS and c.endpoint.__name__==name)
    path=c.path
    for k,v in ids.items():path=path.replace('{'+k+'}',str(v))
    assert '{' not in path
    return call(resources,side,role,path=path,method=next(iter(c.methods-{'HEAD','OPTIONS'})),body=body)

@pytest.fixture
def epp(assets):
    db,users,ids=assets
    for i,side in enumerate(('A','B')):
        for j,role in enumerate(('ADMIN','HSE')):
            for k,code in enumerate(sorted(set(MT10_S06_ENDPOINTS.values()))):
                db.execute(text("INSERT INTO asignaciones_permiso(id,usuario_id,permiso_id,scope_mode,activo) SELECT :id,:user,id,'GLOBAL',TRUE FROM permisos WHERE codigo=:code"),dict(id=-4068300-i*10000-j*1000-k,user=users[side,role].id,code=code))
    counter=[950000000]
    def assign(session,ctx,instances):
        if session.info.get('project_principal',(None,))[0] not in (-81001,-81002):return
        for obj in session.new:
            if isinstance(obj,(EntregaEPP,EntregaEPPDetalle)) and obj.id is None:counter[0]+=1;obj.id=counter[0]
    event.listen(Session,'before_flush',assign)
    try:yield assets
    finally:event.remove(Session,'before_flush',assign)

def body(own,project=None,qty=2,**extra):
    return dict(fecha=date.today().isoformat(),trabajador_id=own['worker'],proyecto_id=project,numero_documento='S06-DOC',detalles=[dict(producto_epp_id=own['product'],cantidad=qty)],**extra)

def snapshot(resources):
    return {t:resources[0].execute(text('SELECT to_jsonb(t)::text FROM '+t+' t ORDER BY id')).scalars().all() for t in ('entregas_epp','entregas_epp_detalles','movimientos','movimiento_detalles','stock_almacen','lotes','consumos_fifo','auditoria','operaciones_pendientes_inventario')}

@pytest.mark.parametrize('side,role',[('A','ADMIN'),('B','ADMIN'),('A','HSE'),('B','HSE')])
def test_three_operations_legitimate_with_local_fifo_and_lifetime(epp,side,role):
    own=create(epp,side,role);other='B' if side=='A' else 'A';foreign=create(epp,other)
    before=snapshot(epp);status,data=request(epp,'crear_entrega_epp',side,role,body=body(own,epp[2][side]['project']));assert status==201,data
    d=data['detalles'][0];qty=6 if side=='A' else 999
    assert float(d['stock_anterior'])==qty and float(d['stock_nuevo'])==qty-2 and float(d['costo_total'])==10
    assert d['fifo'][0]['lote_id']==946800000+(side=='B')
    assert d['motivo_entrega']=='DOTACION_INICIAL' and d['vida_util_valor_aplicada']==6
    assert epp[0].scalar(text('SELECT usuario_id FROM movimientos WHERE id=:id'),dict(id=data['movimiento_id']))==epp[1][side,role].id
    status,h=request(epp,'obtener_historial_epp',side,role,trabajador_id=own['worker']);assert status==200 and h['total_entregas']==1 and float(h['gasto_total'])==10
    status,dotation=request(epp,'obtener_dotacion_epp',side,role,trabajador_id=own['worker']);assert status==200 and dotation['dotacion_completa'] is True and dotation['items'][0]['tiene_entrega_previa'] is True
    assert dotation['items'][0]['vida_util_valor_ultima_entrega']==6
    assert epp[0].scalar(text('SELECT cantidad FROM stock_almacen WHERE id=:id'),dict(id=946800000+(other=='B')))==(6 if other=='A' else 999)
    after=snapshot(epp);assert request(epp,'crear_entrega_epp',side,role,body=body(own,epp[2][side]['project']))[0]==409;assert snapshot(epp)==after

@pytest.mark.parametrize('missing',[False,True])
@pytest.mark.parametrize('name',['crear_entrega_epp','obtener_historial_epp','obtener_dotacion_epp'])
def test_foreign_and_missing_worker_operations_are_atomic(epp,name,missing):
    foreign=create(epp,'B');worker=999999999 if missing else foreign['worker'];before=snapshot(epp)
    if name=='crear_entrega_epp':data=body(foreign);data['trabajador_id']=worker;status,payload=request(epp,name,body=data)
    else:status,payload=request(epp,name,trabajador_id=worker)
    assert status==404,payload;assert snapshot(epp)==before

@pytest.mark.parametrize('kind',['epp','project','unassigned_project'])
def test_foreign_product_project_and_nonparticipant_are_denied_without_stock_or_audit(epp,kind):
    own=create(epp);foreign=create(epp,'B');data=body(own,epp[2]['A']['project']);role='ADMIN'
    if kind=='epp':data['detalles'][0]['producto_epp_id']=foreign['product']
    elif kind=='project':data['proyecto_id']=epp[2]['B']['project']
    else:
        role='HSE';epp[0].execute(text('UPDATE usuarios_proyectos SET activo=FALSE WHERE usuario_id=:id'),dict(id=epp[1]['A','HSE'].id))
    before=snapshot(epp);status,payload=request(epp,'crear_entrega_epp',role=role,body=data);assert status==404,payload;assert snapshot(epp)==before

@pytest.mark.parametrize('name',['crear_entrega_epp','obtener_historial_epp','obtener_dotacion_epp'])
def test_each_capability_is_required_for_own_worker(epp,name):
    own=create(epp);code=next(v for k,v in MT10_S06_ENDPOINTS.items() if k[1]==name)
    epp[0].execute(text('UPDATE asignaciones_permiso SET activo=FALSE WHERE usuario_id=:id AND permiso_id=(SELECT id FROM permisos WHERE codigo=:code)'),dict(id=epp[1]['A','ADMIN'].id,code=code))
    before=snapshot(epp);status,payload=request(epp,name,body=body(own)) if name=='crear_entrega_epp' else request(epp,name,trabajador_id=own['worker'])
    assert status==403,payload;assert snapshot(epp)==before

@pytest.mark.parametrize('cause',['tenant','area','module','worker_inactive','future','quantity'])
def test_security_and_business_validation_preserved(epp,cause):
    own=create(epp);db,users,ids=epp;user=users['A','ADMIN'];data=body(own);expected=403
    if cause=='tenant':db.execute(text('UPDATE tenants SET activo=FALSE WHERE id=:id'),dict(id=user.tenant_id))
    elif cause=='area':db.execute(text('UPDATE areas_organizacionales SET activo=FALSE WHERE id=:id'),dict(id=user.area_organizacional_id))
    elif cause=='module':db.execute(text('UPDATE tenant_modulos SET habilitado=FALSE WHERE tenant_id=:id'),dict(id=user.tenant_id))
    elif cause=='worker_inactive':db.execute(text('UPDATE trabajadores SET activo=FALSE WHERE id=:id'),dict(id=own['worker']));expected=400
    elif cause=='future':data['fecha']=(date.today()+timedelta(days=1)).isoformat();expected=400
    else:data['detalles'][0]['cantidad']=1000;expected=(400,409)
    before=snapshot(epp);status,payload=request(epp,'crear_entrega_epp',body=data);assert status in (expected if isinstance(expected,tuple) else (expected,)),payload;assert snapshot(epp)==before

def test_hidden_project_does_not_reset_worker_lifetime_or_expose_event_history(epp):
    own=create(epp);db,users,ids=epp
    old=950900000
    db.execute(text("INSERT INTO proyectos(id,nombre,tenant_id) VALUES(:id,'Unassigned previous project',:tenant)"),dict(id=old,tenant=ids['A']['tenant']))
    status,first=request(epp,'crear_entrega_epp',body=body(own,old));assert status==201,first
    # HSE participates in the requested project, not in the old delivery event.
    status,h=request(epp,'obtener_historial_epp',role='HSE',trabajador_id=own['worker']);assert status==200 and h['total_entregas']==0
    status,d=request(epp,'obtener_dotacion_epp',role='HSE',trabajador_id=own['worker']);assert status==200 and d['items'][0]['tiene_entrega_previa'] is True and d['dotacion_completa'] is True
    assert 'movimiento_id' not in json.dumps(d) and 'Unassigned previous project' not in json.dumps(d)
    data=body(own,ids['A']['project'],qty=1);data['numero_documento']='S06-SECOND';data['detalles'][0]['motivo_entrega']='DOTACION_INICIAL'
    before=snapshot(epp);assert request(epp,'crear_entrega_epp',role='HSE',body=data)[0]==409;assert snapshot(epp)==before
    data['detalles'][0].update(motivo_entrega='REPOSICION_ANTICIPADA',justificacion='Synthetic authorized early replacement')
    assert request(epp,'crear_entrega_epp',role='HSE',body=data)[0]==201
    status,h=request(epp,'obtener_historial_epp',role='HSE',trabajador_id=own['worker']);assert status==200 and h['total_entregas']==1
    assert [r['movimiento_id'] for r in h['historial']]!=[first['movimiento_id']]

def test_lifetime_snapshot_unchanged_after_current_type_configuration_changes(epp):
    own=create(epp);assert request(epp,'crear_entrega_epp',body=body(own))[0]==201
    epp[0].execute(text('UPDATE tipos_epp SET vida_util_valor=1 WHERE id=:id'),dict(id=own['type']))
    status,d=request(epp,'obtener_dotacion_epp',trabajador_id=own['worker']);assert status==200 and d['items'][0]['vida_util_valor_ultima_entrega']==6
    from app.services.vida_util_epp import sumar_vida_util
    assert d['items'][0]['proxima_reposicion']==sumar_vida_util(date.today(),6,'MESES').isoformat()

def enqueue(resources,own):
    db,users,ids=resources
    db.execute(text("INSERT INTO inventarios_fisicos(id,codigo,almacen_id,estado,creado_por_id,fecha_ajuste,responsable_nombre) VALUES(950600000,'S06-QUEUE',946900000,'EN_CONTEO',:actor,:day,'Synthetic')"),dict(actor=users['A','ADMIN'].id,day=date.today()))
    status,data=request(resources,'crear_entrega_epp',role='HSE',body=body(own,ids['A']['project']));assert status==201 and data['estado']=='PENDIENTE',data
    return data['id']

def test_real_epp_queue_replay_retains_actor_and_retry_is_stock_audit_idempotent(epp):
    own=create(epp);before=snapshot(epp);pid=enqueue(epp,own);assert snapshot(epp)['stock_almacen']==before['stock_almacen']
    db,users,_=epp;contexto_operativo_verificado(db,users['A','ADMIN'].id,'ADMIN');pending=db.scalar(select(OperacionPendienteInventario).where(OperacionPendienteInventario.id==pid))
    mid=_aplicar_operacion_pendiente(db,pending);after=snapshot(epp)
    assert db.scalar(text('SELECT usuario_id FROM movimientos WHERE id=:id'),dict(id=mid))==users['A','HSE'].id
    assert db.scalar(text('SELECT cantidad FROM stock_almacen WHERE id=946800000'))==4
    assert _aplicar_operacion_pendiente(db,pending)==mid and snapshot(epp)==after
    assert db.scalar(text('SELECT intentos FROM operaciones_pendientes_inventario WHERE id=:id'),dict(id=pid))==1

@pytest.mark.parametrize('cause',['actor_assignment','actor_grant','foreign_worker','foreign_product'])
def test_epp_queue_denials_do_not_modify_business_or_audit(epp,cause):
    own=create(epp);foreign=create(epp,'B');pid=enqueue(epp,own);db,users,ids=epp
    if cause=='actor_assignment':db.execute(text('UPDATE usuarios_proyectos SET activo=FALSE WHERE usuario_id=:id'),dict(id=users['A','HSE'].id))
    elif cause=='actor_grant':db.execute(text("UPDATE asignaciones_permiso SET activo=FALSE WHERE usuario_id=:id AND permiso_id=(SELECT id FROM permisos WHERE codigo='entregas.crear')"),dict(id=users['A','HSE'].id))
    else:
        field='{trabajador_id}' if cause=='foreign_worker' else '{detalles,0,producto_epp_id}';fid=foreign['worker'] if cause=='foreign_worker' else foreign['product']
        db.execute(text('UPDATE operaciones_pendientes_inventario SET payload=jsonb_set(payload,CAST(:field AS text[]),CAST(:value AS jsonb)) WHERE id=:id'),dict(field=field,value=str(fid),id=pid))
    contexto_operativo_verificado(db,users['A','ADMIN'].id,'ADMIN');pending=db.scalar(select(OperacionPendienteInventario).where(OperacionPendienteInventario.id==pid));before=snapshot(epp)
    with pytest.raises(HTTPException) as err:_aplicar_operacion_pendiente(db,pending)
    assert err.value.status_code in (403,404,409)
    after=snapshot(epp);assert all(before[t]==after[t] for t in before if t!='operaciones_pendientes_inventario')
    if cause in ('actor_assignment','actor_grant'):assert before==after
    else:assert db.execute(text('SELECT estado,intentos,movimiento_id FROM operaciones_pendientes_inventario WHERE id=:id'),dict(id=pid)).one()==('ERROR',1,None)

def test_late_epp_queue_failure_rolls_back_fifo_and_audit(epp,monkeypatch):
    import app.services.cierre_inventario as service
    own=create(epp);pid=enqueue(epp,own);db,users,_=epp;contexto_operativo_verificado(db,users['A','ADMIN'].id,'ADMIN')
    pending=db.scalar(select(OperacionPendienteInventario).where(OperacionPendienteInventario.id==pid));before=snapshot(epp);original=service.registrar_entrega_epp
    def fail(*args,**kwargs):
        original(*args,**kwargs);raise HTTPException(status_code=409,detail='Synthetic late EPP fault')
    monkeypatch.setattr(service,'registrar_entrega_epp',fail)
    with pytest.raises(HTTPException):service._aplicar_operacion_pendiente(db,pending)
    after=snapshot(epp);assert all(before[t]==after[t] for t in before if t!='operaciones_pendientes_inventario')
    assert db.execute(text('SELECT estado,intentos,movimiento_id FROM operaciones_pendientes_inventario WHERE id=:id'),dict(id=pid)).one()==('ERROR',1,None)

def test_unbound_reads_and_role_claim_or_foreign_actor_do_not_choose_context(epp):
    from app.services.historial_epp import listar_historial_epp_trabajador
    from app.services.dotacion_epp import consultar_dotacion_trabajador
    from app.services.entrega_epp import registrar_entrega_epp
    from app.schemas.entrega_epp import EntregaEPPCrear
    own=create(epp);db,users,_=epp
    for fn in (listar_historial_epp_trabajador,consultar_dotacion_trabajador):
        with pytest.raises(HTTPException) as e:fn(db,own['worker'],'ADMIN')
        assert e.value.status_code==403
    contexto_operativo_verificado(db,users['A','HSE'].id,'HSE');before=snapshot(epp)
    with pytest.raises(HTTPException) as e:consultar_dotacion_trabajador(db,own['worker'],'ADMIN')
    assert e.value.status_code==403
    with pytest.raises(HTTPException) as e:registrar_entrega_epp(db,EntregaEPPCrear(**body(own)),users['B','ADMIN'].id,'ADMIN')
    assert e.value.status_code==403;assert snapshot(epp)==before
    assert db.info['project_principal'][1]==users['A','HSE'].id

@pytest.mark.parametrize('role',['ADMIN','HSE','ALMACEN','CONSULTA','CONTABILIDAD','PROVEEDOR'])
def test_six_roles_keep_existing_epp_business_boundary(epp,role):
    own=create(epp);db,users,ids=epp
    if ('A',role) not in users:
        rid=-4500001;uid=-4500002;provider=None
        db.execute(text('INSERT INTO roles(id,tenant_id,codigo,nombre,activo) VALUES(:id,:tenant,:role,:role,TRUE)'),dict(id=rid,tenant=ids['A']['tenant'],role=role))
        if role=='PROVEEDOR':
            provider=950500000;db.execute(text("INSERT INTO proveedores(id,razon_social,tenant_id) VALUES(:id,'Synthetic external supplier',:tenant)"),dict(id=provider,tenant=ids['A']['tenant']))
        db.execute(text("INSERT INTO usuarios(id,username,nombre,password_hash,rol,rol_id,tenant_id,area_organizacional_id,proveedor_id,activo) VALUES(:id,:role,:role,'fixture',:role,:rid,:tenant,:area,:provider,TRUE)"),dict(id=uid,role=role,rid=rid,tenant=ids['A']['tenant'],area=users['A','ADMIN'].area_organizacional_id,provider=provider))
        users['A',role]=SimpleNamespace(id=uid,rol=role,rol_id=rid,tenant_id=ids['A']['tenant'],area_organizacional_id=users['A','ADMIN'].area_organizacional_id,activo=True)
    if role not in ('ADMIN','HSE'):
        for i,code in enumerate(sorted(set(MT10_S06_ENDPOINTS.values()))):db.execute(text("INSERT INTO asignaciones_permiso(id,usuario_id,permiso_id,scope_mode,activo) SELECT :id,:user,id,'GLOBAL',TRUE FROM permisos WHERE codigo=:code"),dict(id=-4500100-i,user=users['A',role].id,code=code))
    before=snapshot(epp)
    for name in ('obtener_historial_epp','obtener_dotacion_epp'):assert request(epp,name,role=role,trabajador_id=own['worker'])[0]==(200 if role in ('ADMIN','HSE') else 403)
    status,data=request(epp,'crear_entrega_epp',role=role,body=body(own));assert status==(201 if role in ('ADMIN','HSE') else 403),data
    if role not in ('ADMIN','HSE'):assert snapshot(epp)==before

def test_exact_original_hse_inventory_is_accounted_by_verified_verticals():
    import csv
    from pathlib import Path
    from app.services.proyecto_scope import MT10_S02_ENDPOINTS,MT10_S03_ENDPOINTS,MT10_S04_ENDPOINTS,MT10_S05_ENDPOINTS
    root=Path(__file__).resolve().parents[2]
    rows=list(csv.DictReader((root/'.kardex-ai/diagnostics/multi-tenant-isolation/MT10_HSE_OPERATION_COVERAGE.csv').open(encoding='utf-8')))
    declared=MT10_S02_ENDPOINTS|MT10_S03_ENDPOINTS|MT10_S04_ENDPOINTS|MT10_S05_ENDPOINTS|MT10_S06_ENDPOINTS
    modules={r['endpoint'].rsplit('.',1)[0] for r in rows}
    live={(c.endpoint.__module__+'.'+c.endpoint.__name__,m,c.path) for c in iter_route_contexts(app.routes) for m in c.methods-{'HEAD','OPTIONS'} if c.endpoint.__module__ in modules}
    assert len(rows)==len(live)==len(declared)==48
    assert live=={(r['endpoint'],r['method'],r['path']) for r in rows}
    assert {'.'.join(k):v for k,v in declared.items()}=={r['endpoint']:r['permission'] for r in rows}
