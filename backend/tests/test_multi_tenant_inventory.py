"""MT-08 complete physical inventory with synthetic A/B, no real stock writes."""
import ast,json
from pathlib import Path
from decimal import Decimal
import pytest
from sqlalchemy import text,event,select,delete
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError
from fastapi import HTTPException
from app.models.usuario import Usuario
from app.models.inventario_fisico import InventarioFisico,InventarioFisicoDetalle,OperacionPendienteInventario
from app.services.proyecto_scope import MT02_WAREHOUSE_ENDPOINTS,contexto_operativo_verificado
from test_multi_tenant_warehouse import companies,call

@pytest.fixture
def inventory(companies,monkeypatch):
    db,users,_=companies
    root=Path(__file__).resolve().parents[1]
    codes=set()
    for module in ('inventarios_fisicos','ajustes'):
        tree=ast.parse((root/f'app/api/{module}.py').read_text(encoding='utf-8-sig'))
        for fn in tree.body:
            if not isinstance(fn,ast.FunctionDef) or not fn.decorator_list:continue
            calls=[n for n in ast.walk(fn) if isinstance(n,ast.Call) and isinstance(n.func,ast.Name) and n.func.id=='requerir_permiso']
            assert len(calls)==1;code=calls[0].args[0].value;codes.add(code)
            monkeypatch.setitem(MT02_WAREHOUSE_ENDPOINTS,('app.api.'+module,fn.name),code)
    for side in ('A','B'):
        for role in ('ADMIN','ALMACEN'):
            uid=users[side,role].id
            for j,code in enumerate(sorted(codes)):
                db.execute(text("INSERT INTO asignaciones_permiso(id,usuario_id,permiso_id,scope_mode,activo) SELECT :id,:user,id,'GLOBAL',TRUE FROM permisos WHERE codigo=:code"),dict(id=uid*100-20000-j,user=uid,code=code))
    sequence=[-949000]
    def ids(session,ctx,instances):
        if session.info.get('project_principal',(None,))[0] not in (-81001,-81002):return
        for obj in session.new:
            if hasattr(obj,'id') and obj.id is None:sequence[0]-=1;obj.id=sequence[0]
    event.listen(Session,'before_flush',ids)
    try:yield companies
    finally:event.remove(Session,'before_flush',ids)

def create_inventory(resources,side='A',role='ADMIN'):
    status,data=call(resources,side,role,method='POST',path='/api/inventarios-fisicos',body=dict(almacen_codigo='ALM-001',fecha_ajuste='2026-10-13',responsable_nombre='Synthetic '+side,tenant_id=resources[2]['B']['tenant']))
    assert status==201,data
    assert data['almacen_id']==resources[2][side]['warehouse']
    return data['id']

def prepare_count(resources,side='A',role='ADMIN',count=12):
    ident=create_inventory(resources,side,role)
    prefix=f'/api/inventarios-fisicos/{ident}'
    status,data=call(resources,side,role,method='POST',path=prefix+'/iniciar',body={})
    assert status==200 and len(data['detalles'])==1,data
    assert data['detalles'][0]['producto_id']==resources[2][side]['product']
    payload=dict(detalles=[dict(detalle_id=data['detalles'][0]['id'],conteo_fisico=count)])
    status,data=call(resources,side,role,method='PUT',path=prefix+'/conteos',body=payload)
    assert status==200 and Decimal(str(data['detalles'][0]['conteo_fisico']))==count,data
    assert call(resources,side,role,method='POST',path=prefix+'/analizar',body={})[0]==200
    return ident

@pytest.mark.parametrize('side,role,count',[('A','ADMIN',14),('A','ALMACEN',10),('B','ADMIN',10001),('B','ALMACEN',9997)])
def test_inventory_full_lifecycle_adjustment_fifo_and_simulation_rollback(inventory,side,role,count):
    db,_,ids=inventory;other='B' if side=='A' else 'A';original=12 if side=='A' else 9999
    ident=prepare_count(inventory,side,role,count);prefix=f'/api/inventarios-fisicos/{ident}'
    before=db.execute(text('SELECT id,cantidad FROM stock_almacen ORDER BY id')).all()
    lots=db.execute(text('SELECT id,cantidad_disponible FROM lotes ORDER BY id')).all()
    status,data=call(inventory,side,role,method='POST',path=prefix+'/cerrar/simular',body=dict(fecha='2026-10-13'))
    assert status==200 and data['estado']=='CERRADO',data
    assert db.execute(text('SELECT id,cantidad FROM stock_almacen ORDER BY id')).all()==before
    assert db.execute(text('SELECT id,cantidad_disponible FROM lotes ORDER BY id')).all()==lots
    assert db.scalar(text('SELECT estado FROM inventarios_fisicos WHERE id=:id'),dict(id=ident))=='EN_REVISION'
    status,data=call(inventory,side,role,method='POST',path=prefix+'/cerrar',body=dict(fecha='2026-10-13'))
    assert status==200 and data['estado']=='CERRADO',data
    assert db.scalar(text('SELECT cantidad FROM stock_almacen WHERE id=:id'),dict(id=ids[side]['stock']))==count
    assert db.scalar(text('SELECT cantidad FROM stock_almacen WHERE id=:id'),dict(id=ids[other]['stock']))==(9999 if side=='A' else 12)
    if count<original:
        assert db.scalar(text('SELECT cantidad_disponible FROM lotes WHERE id=:id'),dict(id=ids[side]['stock']))==count
    movement=data['movimiento_ajuste_positivo_id'] if count>original else data['movimiento_ajuste_negativo_id']
    assert movement is not None
    assert db.scalar(text('SELECT sum(costo_total) FROM movimiento_detalles WHERE movimiento_id=:id'),dict(id=movement))==abs(count-original)*(5 if side=='A' else 99)
    status,data=call(inventory,side,role,path='/api/inventarios-fisicos')
    assert status==200 and data['total']==1 and data['items'][0]['id']==ident
    assert call(inventory,other,role,path=prefix)[0]==404

@pytest.mark.parametrize('action,method,body',[('iniciar','POST',{}),('conteos','PUT',{'detalles':[{'detalle_id':-1,'conteo_fisico':3}]}),('analizar','POST',{}),('volver-conteo','POST',{}),('cancelar','POST',{}),('cerrar','POST',{'fecha':'2026-10-13'}),('cerrar/simular','POST',{'fecha':'2026-10-13'})])
def test_foreign_inventory_mutations_do_not_reveal_or_modify_state(inventory,action,method,body):
    db,_,_=inventory;ident=create_inventory(inventory,'B')
    status,data=call(inventory,method=method,path=f'/api/inventarios-fisicos/{ident}/{action}',body=body)
    assert status==404 and 'Synthetic B' not in json.dumps(data)
    assert db.scalar(text('SELECT estado FROM inventarios_fisicos WHERE id=:id'),dict(id=ident))=='BORRADOR'

def test_inventory_recount_cancel_and_foreign_count_detail(inventory):
    db,_,_=inventory
    a=prepare_count(inventory,count=12);b=prepare_count(inventory,'B',count=9999)
    assert call(inventory,method='POST',path=f'/api/inventarios-fisicos/{a}/volver-conteo',body={})[0]==200
    foreign=db.scalar(text('SELECT id FROM inventario_fisico_detalles WHERE inventario_id=:id'),dict(id=b))
    payload=dict(detalles=[dict(detalle_id=foreign,conteo_fisico=999)])
    status,data=call(inventory,method='PUT',path=f'/api/inventarios-fisicos/{a}/conteos',body=payload)
    assert status==404,data
    assert db.scalar(text('SELECT conteo_fisico FROM inventario_fisico_detalles WHERE id=:id'),dict(id=foreign))==9999
    assert call(inventory,method='POST',path=f'/api/inventarios-fisicos/{a}/cancelar',body={})[0]==200
    assert db.scalar(text('SELECT estado FROM inventarios_fisicos WHERE id=:id'),dict(id=a))=='CANCELADO'

@pytest.mark.parametrize('kind',['positivos','negativos'])
def test_direct_adjustment_simulation_and_cross_product_reference(inventory,kind):
    db,_,ids=inventory
    data=dict(fecha='2026-10-13',motivo='Synthetic adjustment',numero_documento='MT08_ADJUST',detalles=[dict(producto_id=ids['A']['product'],cantidad=2)])
    status,response=call(inventory,method='POST',path='/api/ajustes/'+kind+'/simular',body=data)
    assert status==200,response
    assert Decimal(str(response['costo_total']))==10
    assert db.scalar(text('SELECT cantidad FROM stock_almacen WHERE id=:id'),dict(id=ids['A']['stock']))==12
    bad={**data,'detalles':[dict(producto_id=ids['B']['product'],cantidad=2)]}
    assert call(inventory,method='POST',path='/api/ajustes/'+kind,body=bad)[0]==404
    assert call(inventory,method='POST',path='/api/ajustes/'+kind,body=data)[0]==201
    assert db.scalar(text('SELECT cantidad FROM stock_almacen WHERE id=:id'),dict(id=ids['A']['stock']))==(14 if kind=='positivos' else 10)

def test_direct_simulation_only_capability_cannot_commit_close(inventory):
    from app.services.cierre_inventario import cerrar_inventario_fisico
    from app.schemas.inventario_fisico import InventarioCerrarCrear
    db,users,ids=inventory;ident=prepare_count(inventory,count=14)
    db.execute(text("UPDATE asignaciones_permiso SET activo=FALSE WHERE usuario_id=:id AND permiso_id=(SELECT id FROM permisos WHERE codigo='inventarios_fisicos.cerrar')"),dict(id=users['A','ADMIN'].id))
    result=cerrar_inventario_fisico(db,ident,InventarioCerrarCrear(fecha='2026-10-13'),users['A','ADMIN'].id,'ADMIN',simular=True)
    assert result['estado']=='CERRADO'
    db.commit()
    assert db.scalar(text('SELECT estado FROM inventarios_fisicos WHERE id=:id'),dict(id=ident))=='EN_REVISION'
    assert db.scalar(text('SELECT cantidad FROM stock_almacen WHERE id=:id'),dict(id=ids['A']['stock']))==12
    with pytest.raises(HTTPException) as err:cerrar_inventario_fisico(db,ident,InventarioCerrarCrear(fecha='2026-10-13'),users['A','ADMIN'].id,'ADMIN')
    assert err.value.status_code==403

def test_metadata_only_principal_installs_real_scope_and_unbound_reads_fail(inventory):
    from app.services.inventario_fisico import listar_inventarios_fisicos
    db,users,ids=inventory
    with pytest.raises(HTTPException):listar_inventarios_fisicos(db,usuario_rol='ADMIN',almacen_codigo=None,estado=None)
    # A tuple alone is not proof that the Session's ORM resource boundary exists.
    db.info['project_principal']=(ids['A']['tenant'],users['A','ADMIN'].id,'ADMIN')
    contexto_operativo_verificado(db,users['A','ADMIN'].id,'ADMIN')
    from app.models.almacen import Almacen
    assert db.get(Almacen,ids['B']['warehouse']) is None
    assert db.info.get('project_scope_handlers')

def test_database_inventory_cross_references_and_scope_delete_denied(inventory):
    db,users,ids=inventory;a=create_inventory(inventory);b=create_inventory(inventory,'B')
    conn=db.connection();sp=conn.begin_nested()
    try:
        with pytest.raises(IntegrityError) as err:
            conn.execute(text("INSERT INTO inventario_fisico_detalles(id,inventario_id,producto_id,codigo_snapshot,descripcion_snapshot,unidad_snapshot,stock_sistema) VALUES(-948001,:inventory,:product,'MT','Synthetic','UND',1)"),dict(inventory=a,product=ids['B']['product']))
        assert err.value.orig.sqlstate=='23514'
    finally:sp.rollback()
    contexto_operativo_verificado(db,users['A','ADMIN'].id,'ADMIN')
    assert db.execute(delete(InventarioFisico).where(InventarioFisico.id==b)).rowcount==0
    assert db.scalar(text('SELECT count(*) FROM inventarios_fisicos WHERE id=:id'),dict(id=b))==1

def test_inventory_close_replays_queued_purchase_with_company_and_actor_preserved(inventory):
    db,users,ids=inventory;ident=create_inventory(inventory)
    prefix=f'/api/inventarios-fisicos/{ident}'
    status,started=call(inventory,method='POST',path=prefix+'/iniciar',body={});assert status==200
    data=dict(fecha='2026-10-13',proveedor_id=ids['A']['supplier'],almacen_codigo='ALM-001',tipo_documento='FACTURA',numero_documento='MT08_QUEUED',detalles=[dict(producto_id=ids['A']['product'],cantidad=2,costo_unitario=3)])
    status,pending=call(inventory,role='ALMACEN',method='POST',path='/api/compras',body=data)
    assert status==201 and pending['inventario_id']==ident
    assert db.scalar(text('SELECT cantidad FROM stock_almacen WHERE id=:id'),dict(id=ids['A']['stock']))==12
    payload=dict(detalles=[dict(detalle_id=started['detalles'][0]['id'],conteo_fisico=12)])
    assert call(inventory,method='PUT',path=prefix+'/conteos',body=payload)[0]==200
    assert call(inventory,method='POST',path=prefix+'/analizar',body={})[0]==200
    status,response=call(inventory,method='POST',path=prefix+'/cerrar',body=dict(fecha='2026-10-13'))
    assert status==200,response
    assert db.scalar(text('SELECT cantidad FROM stock_almacen WHERE id=:id'),dict(id=ids['A']['stock']))==14
    row=db.execute(text('SELECT estado,movimiento_id,usuario_id FROM operaciones_pendientes_inventario WHERE id=:id'),dict(id=pending['id'])).one()
    assert row.estado=='APLICADO' and row.usuario_id==users['A','ALMACEN'].id
    assert db.scalar(text('SELECT usuario_id FROM movimientos WHERE id=:id'),dict(id=row.movimiento_id))==users['A','ALMACEN'].id
    assert db.scalar(text('SELECT cantidad FROM stock_almacen WHERE id=:id'),dict(id=ids['B']['stock']))==9999

def test_queue_worker_rejects_unbound_or_foreign_operation_before_mutation(inventory):
    from app.services.cierre_inventario import _aplicar_operacion_pendiente
    db,users,ids=inventory
    ident=create_inventory(inventory,'B')
    db.execute(text("INSERT INTO operaciones_pendientes_inventario(id,inventario_id,almacen_id,tipo,fecha,usuario_id,payload) VALUES(-948020,:inventory,:warehouse,'COMPRA','2026-10-13',:user,'{}')"),dict(inventory=ident,warehouse=ids['B']['warehouse'],user=users['B','ADMIN'].id))
    # Detached metadata is not sufficient authority to mutate a queue record.
    from types import SimpleNamespace
    pending=SimpleNamespace(id=-948020,tipo='COMPRA',usuario_id=users['B','ADMIN'].id)
    with pytest.raises(HTTPException) as err:_aplicar_operacion_pendiente(db,pending)
    assert err.value.status_code==403
    contexto_operativo_verificado(db,users['A','ADMIN'].id,'ADMIN')
    with pytest.raises(HTTPException) as err:_aplicar_operacion_pendiente(db,pending,users['A','ADMIN'].id)
    assert err.value.status_code==404
    assert db.execute(text('SELECT estado,intentos FROM operaciones_pendientes_inventario WHERE id=-948020')).one()==('PENDIENTE',0)

def test_inventory_warehouse_code_cannot_select_foreign_owner(inventory):
    db,_,ids=inventory
    db.execute(text("UPDATE almacenes SET codigo='HSE-EPP' WHERE id=:id"),dict(id=ids['B']['warehouse']))
    status,response=call(inventory,method='POST',path='/api/inventarios-fisicos',body=dict(almacen_codigo='HSE-EPP',fecha_ajuste='2026-10-13',responsable_nombre='Synthetic'))
    assert status==404,response
    assert db.scalar(text('SELECT count(*) FROM inventarios_fisicos WHERE almacen_id=:id'),dict(id=ids['B']['warehouse']))==0
