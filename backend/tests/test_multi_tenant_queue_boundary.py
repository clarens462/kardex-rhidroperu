"""MT-10-S01: real PostgreSQL synthetic queue rows, rollback-only fixtures.

HSE is deliberately unreleased: these cases prove shared dispatch denial, not
HSE business ownership. All IDs and writes are synthetic; no sequences advance.
"""
from types import SimpleNamespace
import pytest
from sqlalchemy import text, select
from fastapi import HTTPException
from app.models.inventario_fisico import OperacionPendienteInventario
from app.services.cierre_inventario import _aplicar_operacion_pendiente
from app.services.proyecto_scope import contexto_operativo_verificado
from test_multi_tenant_warehouse import companies, transaction_payload


@pytest.fixture
def queued(companies):
    db, users, ids = companies
    payload = dict(fecha='2026-10-13', proveedor_id=ids['A']['supplier'],
        almacen_codigo='ALM-001', tipo_documento='FACTURA',
        numero_documento='MT10-S01-QUEUE', detalles=[dict(
            producto_id=ids['A']['product'], cantidad=2, costo_unitario=3)])
    db.execute(text("INSERT INTO inventarios_fisicos(id,codigo,almacen_id,estado,creado_por_id,fecha_ajuste,responsable_nombre) VALUES(-947001,'MT10-S01',:warehouse,'EN_CONTEO',:actor,'2026-10-13','Synthetic')"),
        dict(warehouse=ids['A']['warehouse'], actor=users['A','ADMIN'].id))
    import json
    db.execute(text("INSERT INTO operaciones_pendientes_inventario(id,inventario_id,almacen_id,tipo,fecha,usuario_id,proveedor_id,payload) VALUES(-947002,-947001,:warehouse,'COMPRA','2026-10-13',:actor,:supplier,CAST(:payload AS jsonb))"),
        dict(warehouse=ids['A']['warehouse'], actor=users['A','ALMACEN'].id,
            supplier=ids['A']['supplier'], payload=json.dumps(payload)))
    return companies, payload


def bind(resources):
    db, users, _ = resources
    contexto_operativo_verificado(db, users['A','ADMIN'].id, 'ADMIN')
    return db


def row(db):
    return db.scalar(select(OperacionPendienteInventario).where(
        OperacionPendienteInventario.id == -947002))


def unchanged(db, resources):
    assert db.execute(text('SELECT estado,intentos,movimiento_id FROM operaciones_pendientes_inventario WHERE id=-947002')).one() == ('PENDIENTE',0,None)
    for side, qty in [('A',12),('B',9999)]:
        assert db.scalar(text('SELECT cantidad FROM stock_almacen WHERE id=:id'), dict(id=resources[2][side]['stock'])) == qty


def test_worker_uses_persisted_message_instead_of_forged_object(queued):
    resources, payload = queued
    db = bind(resources)
    forged = SimpleNamespace(id=-947002, tipo='COMPRA', usuario_id=resources[1]['A','ALMACEN'].id,
        estado='PENDIENTE', intentos=0, payload={**payload, 'detalles':[dict(
            producto_id=resources[2]['B']['product'], cantidad=100, costo_unitario=1)]})
    mid = _aplicar_operacion_pendiente(db, forged)
    assert mid == db.scalar(text('SELECT movimiento_id FROM operaciones_pendientes_inventario WHERE id=-947002'))
    assert db.scalar(text('SELECT cantidad FROM stock_almacen WHERE id=:id'),dict(id=resources[2]['A']['stock'])) == 14
    assert db.scalar(text('SELECT cantidad FROM stock_almacen WHERE id=:id'),dict(id=resources[2]['B']['stock'])) == 9999


def test_retry_applied_message_is_idempotent_for_stock_and_audit(queued):
    resources, _ = queued
    db = bind(resources)
    pending = row(db)
    first = _aplicar_operacion_pendiente(db, pending)
    counts = db.execute(text('SELECT (SELECT count(*) FROM movimientos), (SELECT count(*) FROM auditoria), (SELECT sum(cantidad) FROM stock_almacen)')).one()
    assert _aplicar_operacion_pendiente(db, pending) == first
    assert db.execute(text('SELECT (SELECT count(*) FROM movimientos), (SELECT count(*) FROM auditoria), (SELECT sum(cantidad) FROM stock_almacen)')).one() == counts
    assert db.scalar(text('SELECT intentos FROM operaciones_pendientes_inventario WHERE id=-947002')) == 1
    assert db.scalar(text('SELECT usuario_id FROM movimientos WHERE id=:id'), dict(id=first)) == resources[1]['A','ALMACEN'].id


@pytest.mark.parametrize('state', ['CANCELADO','APLICANDO'])
def test_non_replayable_state_rejected_before_business_write(queued,state):
    resources, _ = queued
    db = resources[0]
    db.execute(text('UPDATE operaciones_pendientes_inventario SET estado=:state WHERE id=-947002'),dict(state=state))
    bind(resources)
    with pytest.raises(HTTPException) as err:
        _aplicar_operacion_pendiente(db,row(db))
    assert err.value.status_code == 409
    assert db.execute(text('SELECT estado,intentos FROM operaciones_pendientes_inventario WHERE id=-947002')).one() == (state,0)


@pytest.mark.parametrize('cause', ['processor_tenant','actor_tenant','processor_area','actor_area','actor_grant','processor_grant','module'])
def test_revoked_context_denied_without_attempt_or_stock_change(queued,cause):
    resources, _ = queued
    db, users, ids = resources
    bind(resources)
    pending = row(db)
    actor = users['A','ALMACEN'] if cause.startswith('actor') else users['A','ADMIN']
    if cause.endswith('tenant'):
        db.execute(text('UPDATE tenants SET activo=FALSE WHERE id=:id'),dict(id=ids['A']['tenant']))
    elif cause.endswith('area'):
        db.execute(text('UPDATE areas_organizacionales SET activo=FALSE WHERE id=:id'),dict(id=actor.area_organizacional_id))
    elif cause.endswith('grant'):
        db.execute(text("UPDATE asignaciones_permiso SET activo=FALSE WHERE usuario_id=:id AND permiso_id=(SELECT id FROM permisos WHERE codigo='compras.crear')"),dict(id=actor.id))
    else:
        db.execute(text('UPDATE tenant_modulos SET habilitado=FALSE WHERE tenant_id=:id'),dict(id=ids['A']['tenant']))
    with pytest.raises(HTTPException) as err:
        _aplicar_operacion_pendiente(db,pending)
    assert err.value.status_code == 403
    unchanged(db,resources)


@pytest.mark.parametrize('kind',['COMPRA','ENTREGA_EPP','REPOSICION_HSE'])
def test_message_without_processor_context_is_rejected(queued,kind):
    resources, _ = queued
    db = resources[0]
    db.execute(text('UPDATE operaciones_pendientes_inventario SET tipo=:kind WHERE id=-947002'),dict(kind=kind))
    with pytest.raises(HTTPException) as err:
        _aplicar_operacion_pendiente(db,row(db))
    assert err.value.status_code == 403
    unchanged(db,resources)


@pytest.mark.parametrize('kind',['ENTREGA_EPP','REPOSICION_HSE'])
def test_unreleased_hse_queue_is_denied_even_with_global_grant(queued,kind):
    resources, _ = queued
    db, users, _ = resources
    code = 'entregas.crear' if kind == 'ENTREGA_EPP' else 'reposiciones.crear'
    db.execute(text('UPDATE operaciones_pendientes_inventario SET tipo=:kind WHERE id=-947002'),dict(kind=kind))
    for i, role in enumerate(['ADMIN','ALMACEN']):
        db.execute(text("INSERT INTO asignaciones_permiso(id,usuario_id,permiso_id,scope_mode,activo) SELECT :id,:actor,id,'GLOBAL',TRUE FROM permisos WHERE codigo=:code"),dict(id=-947020-i,actor=users['A',role].id,code=code))
    bind(resources)
    with pytest.raises(HTTPException) as err:
        _aplicar_operacion_pendiente(db,row(db))
    assert err.value.status_code == 403
    unchanged(db,resources)


def test_falsified_payload_tenant_is_not_authority(queued):
    resources, _ = queued
    db = resources[0]
    db.execute(text("UPDATE operaciones_pendientes_inventario SET payload=payload || jsonb_build_object('tenant_id',:tenant) WHERE id=-947002"),dict(tenant=resources[2]['B']['tenant']))
    bind(resources)
    with pytest.raises(HTTPException) as err:
        _aplicar_operacion_pendiente(db,row(db))
    assert err.value.status_code == 403
    unchanged(db,resources)


def test_cross_product_in_payload_never_updates_foreign_stock(queued):
    resources, _ = queued
    db = resources[0]
    db.execute(text("UPDATE operaciones_pendientes_inventario SET payload=jsonb_set(payload,'{detalles,0,producto_id}',to_jsonb(CAST(:product AS integer))) WHERE id=-947002"),dict(product=resources[2]['B']['product']))
    bind(resources)
    with pytest.raises(HTTPException) as err:
        _aplicar_operacion_pendiente(db,row(db))
    assert err.value.status_code == 404
    assert db.scalar(text('SELECT cantidad FROM stock_almacen WHERE id=:id'),dict(id=resources[2]['B']['stock'])) == 9999


def test_message_header_and_payload_supplier_must_agree(queued):
    resources, _ = queued
    db, _, ids = resources
    db.execute(text("INSERT INTO proveedores(id,razon_social,tenant_id) VALUES(-947030,'Synthetic alternate',:tenant)"),dict(tenant=ids['A']['tenant']))
    db.execute(text("UPDATE operaciones_pendientes_inventario SET payload=jsonb_set(payload,'{proveedor_id}','-947030') WHERE id=-947002"))
    bind(resources)
    with pytest.raises(HTTPException) as err:
        _aplicar_operacion_pendiente(db,row(db))
    assert err.value.status_code == 409
    unchanged(db,resources)


def test_post_stock_failure_rollback_and_legitimate_retry(queued,monkeypatch):
    import app.services.cierre_inventario as worker
    resources, _ = queued
    db = bind(resources)
    pending = row(db)
    original = worker.finalizar_compra_requerimiento_desde_cola
    before = db.execute(text('SELECT (SELECT count(*) FROM movimientos),(SELECT count(*) FROM auditoria),(SELECT count(*) FROM lotes)')).one()
    def fail(*args,**kwargs):
        raise RuntimeError('Injected failure after stock and audit')
    monkeypatch.setattr(worker,'finalizar_compra_requerimiento_desde_cola',fail)
    with pytest.raises(RuntimeError):
        _aplicar_operacion_pendiente(db,pending)
    # A direct caller can commit after catching a failure; business rows must
    # already have rolled back inside the consumer's savepoint.
    db.commit()
    assert db.execute(text('SELECT (SELECT count(*) FROM movimientos),(SELECT count(*) FROM auditoria),(SELECT count(*) FROM lotes)')).one() == before
    assert db.scalar(text('SELECT cantidad FROM stock_almacen WHERE id=:id'),dict(id=resources[2]['A']['stock'])) == 12
    assert db.execute(text('SELECT estado,intentos FROM operaciones_pendientes_inventario WHERE id=-947002')).one() == ('ERROR',1)
    monkeypatch.setattr(worker,'finalizar_compra_requerimiento_desde_cola',original)
    mid = _aplicar_operacion_pendiente(db,pending)
    assert mid and db.scalar(text('SELECT cantidad FROM stock_almacen WHERE id=:id'),dict(id=resources[2]['A']['stock'])) == 14
    assert db.execute(text('SELECT estado,intentos FROM operaciones_pendientes_inventario WHERE id=-947002')).one() == ('APLICADO',2)


def test_processor_admin_cannot_replace_original_actor_project_assignment(queued):
    import json
    resources, _ = queued
    db, users, ids = resources
    ids['A']['project']=-947050
    db.execute(text("INSERT INTO proyectos(id,nombre,estado,tenant_id) VALUES(-947050,'MT10 actor project','ACTIVO',:tenant)"),dict(tenant=ids['A']['tenant']))
    db.execute(text('INSERT INTO usuarios_proyectos(usuario_id,proyecto_id,tenant_id,activo) VALUES(:actor,-947050,:tenant,TRUE)'),dict(actor=users['A','ALMACEN'].id,tenant=ids['A']['tenant']))
    data=transaction_payload(resources,number='MT10-S01-ACTOR')
    db.execute(text("UPDATE operaciones_pendientes_inventario SET tipo='ENTREGA',proveedor_id=NULL,proyecto_id=:project,payload=CAST(:payload AS jsonb) WHERE id=-947002"),dict(project=ids['A']['project'],payload=json.dumps(data)))
    db.execute(text('UPDATE usuarios_proyectos SET activo=FALSE WHERE usuario_id=:actor'),dict(actor=users['A','ALMACEN'].id))
    bind(resources)
    with pytest.raises(HTTPException) as err:
        _aplicar_operacion_pendiente(db,row(db))
    assert err.value.status_code == 403
    unchanged(db,resources)


def test_producer_binds_server_company_and_rejects_foreign_inventory(queued):
    from app.services.inventario_fisico import encolar_operacion_pendiente
    from app.models.inventario_fisico import InventarioFisico
    resources, payload = queued
    db, users, ids = resources
    bind(resources)
    original=row(db)
    own=db.get(InventarioFisico,original.inventario_id)
    params=dict(inventario=own,almacen_id=ids['A']['warehouse'],tipo='COMPRA',
        fecha=original.fecha,usuario_id=users['A','ADMIN'].id,payload=payload,
        proveedor_id=ids['A']['supplier'])
    pending=encolar_operacion_pendiente(db,**params)
    assert pending.payload['tenant_id']==ids['A']['tenant']
    assert 'tenant_id' not in payload
    for changes in [dict(almacen_id=ids['B']['warehouse']),
        dict(inventario=SimpleNamespace(id=-1)),
        dict(payload={**payload,'tenant_id':ids['B']['tenant']})]:
        with pytest.raises(HTTPException) as err:
            encolar_operacion_pendiente(db,**{**params,**changes})
        assert err.value.status_code == 403


def test_same_company_wrong_warehouse_payload_is_rejected(queued):
    resources, _ = queued
    db, _, ids = resources
    db.execute(text("INSERT INTO almacenes(id,codigo,nombre,tenant_id) VALUES(-947040,'HSE-EPP','Synthetic alternate',:tenant)"),dict(tenant=ids['A']['tenant']))
    db.execute(text("UPDATE operaciones_pendientes_inventario SET payload=jsonb_set(payload,'{almacen_codigo}','\"HSE-EPP\"') WHERE id=-947002"))
    bind(resources)
    with pytest.raises(HTTPException) as err:
        _aplicar_operacion_pendiente(db,row(db))
    assert err.value.status_code == 409
    unchanged(db,resources)


def test_dirty_cached_message_cannot_replace_persisted_envelope(queued):
    resources, payload=queued
    db=bind(resources)
    pending=row(db)
    pending.payload={**payload,'tenant_id':resources[2]['B']['tenant']}
    pending.estado='CANCELADO'
    mid=_aplicar_operacion_pendiente(db,pending)
    assert mid and pending.estado=='APLICADO'
    assert 'tenant_id' not in pending.payload  # The original verified legacy row.
    assert db.scalar(text('SELECT cantidad FROM stock_almacen WHERE id=:id'),dict(id=resources[2]['A']['stock'])) == 14


def test_database_error_inside_consumer_savepoint_can_be_retried(queued,monkeypatch):
    import app.services.cierre_inventario as worker
    from sqlalchemy.exc import IntegrityError
    resources,_=queued
    db=bind(resources)
    original=worker.finalizar_compra_requerimiento_desde_cola
    def fail(session,*args,**kwargs):
        session.execute(text("INSERT INTO stock_almacen(id,almacen_id,producto_id,cantidad) VALUES(-947060,:warehouse,:product,1)"),dict(warehouse=resources[2]['A']['warehouse'],product=resources[2]['B']['product']))
    monkeypatch.setattr(worker,'finalizar_compra_requerimiento_desde_cola',fail)
    with pytest.raises(IntegrityError) as err:
        _aplicar_operacion_pendiente(db,row(db))
    assert err.value.orig.sqlstate=='23514'
    assert db.scalar(text('SELECT cantidad FROM stock_almacen WHERE id=:id'),dict(id=resources[2]['A']['stock'])) == 12
    assert db.execute(text('SELECT estado,intentos FROM operaciones_pendientes_inventario WHERE id=-947002')).one()==('ERROR',1)
    monkeypatch.setattr(worker,'finalizar_compra_requerimiento_desde_cola',original)
    mid=_aplicar_operacion_pendiente(db,row(db))
    assert mid and db.execute(text('SELECT estado,intentos FROM operaciones_pendientes_inventario WHERE id=-947002')).one()==('APLICADO',2)


def test_wrong_dispatcher_result_warehouse_rolls_back_business_writes(queued,monkeypatch):
    import app.services.cierre_inventario as worker
    resources,_=queued
    db=resources[0]
    db.execute(text("INSERT INTO almacenes(id,codigo,nombre,tenant_id) VALUES(-947070,'HSE-BOT','Synthetic alternate',:tenant)"),dict(tenant=resources[2]['A']['tenant']))
    bind(resources)
    original=worker.registrar_compra
    def corrupt(*args,**kwargs):
        result=original(*args,**kwargs)
        db.execute(text('UPDATE movimientos SET almacen_id=-947070 WHERE id=:id'),dict(id=result.movimiento_id))
        return result
    monkeypatch.setattr(worker,'registrar_compra',corrupt)
    with pytest.raises(HTTPException) as err:
        _aplicar_operacion_pendiente(db,row(db))
    assert err.value.status_code == 409
    assert db.scalar(text('SELECT cantidad FROM stock_almacen WHERE id=:id'),dict(id=resources[2]['A']['stock']))==12
    assert db.execute(text('SELECT estado,intentos FROM operaciones_pendientes_inventario WHERE id=-947002')).one()==('ERROR',1)


def test_producer_processor_cannot_enqueue_unassigned_actor_project(queued):
    from app.services.inventario_fisico import encolar_operacion_pendiente
    from app.models.inventario_fisico import InventarioFisico
    resources,payload=queued
    db,users,ids=resources
    db.execute(text("INSERT INTO proyectos(id,nombre,estado,tenant_id) VALUES(-947080,'MT10 unassigned','ACTIVO',:tenant)"),dict(tenant=ids['A']['tenant']))
    bind(resources)
    original=row(db)
    count=db.scalar(text('SELECT count(*) FROM operaciones_pendientes_inventario'))
    with pytest.raises(HTTPException) as err:
        encolar_operacion_pendiente(db,inventario=db.get(InventarioFisico,original.inventario_id),
            almacen_id=ids['A']['warehouse'],tipo='ENTREGA',fecha=original.fecha,
            usuario_id=users['A','ALMACEN'].id,payload=payload,proyecto_id=-947080)
    assert err.value.status_code == 403
    assert db.scalar(text('SELECT count(*) FROM operaciones_pendientes_inventario'))==count
