"""Warehouse administration through HTTP on verified QA, rollback per test."""
import os
from datetime import datetime, timezone
from decimal import Decimal

import pytest
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.database.connection import engine
from app.main import app
from app.models.authorization import Rol
from app.models.proveedor import Proveedor
from app.models.usuario import Usuario
from test_onboarding_inventario_m05 import http, workbook

pytestmark = pytest.mark.skipif(os.environ.get('KARDEX_M06_QA') != '1', reason='Verified M06 QA required')
BASE = '/api/almacenes'
DATA = dict(codigo='M06-TX', nombre='Almacén QA transaccional', activo=True)


@pytest.fixture
def qa():
    assert engine.url.database == 'kardex_rhidroperu_qa_m05' and engine.url.port == 55435
    with engine.connect() as c:
        tx = c.begin()
        db = Session(bind=c, autoflush=False, expire_on_commit=False, join_transaction_mode='create_savepoint')
        db.connection()
        users = {s: db.scalar(select(Usuario).where(Usuario.username == name)) for s, name in
                 [('a', 'qa_m05_a'), ('b', 'qa_m05_b'), ('denied', 'qa_m05_sin_permiso')]}
        try: yield db, users
        finally:
            app.dependency_overrides.clear(); db.close(); tx.rollback()


def call(qa, method, path=BASE, body=None, side='a', raw=None):
    db, users = qa
    return http(db, method, path, body, raw, user=users[side].id)


def create(qa):
    status, row = call(qa, 'POST', body=DATA)
    assert status == 201, row
    return row


def edit(row, **values):
    return {k: values.get(k, row[k]) for k in ('codigo', 'nombre', 'actualizado_en')}


def grant(db, user, code, kind, keys):
    from app.models.authorization import AsignacionPermiso, AlcancePermiso
    permission = db.scalar(text('SELECT id FROM permisos WHERE codigo=:code'), {'code': code})
    assignment = db.scalar(select(AsignacionPermiso).where(AsignacionPermiso.usuario_id==user, AsignacionPermiso.permiso_id==permission))
    if assignment is None:
        assignment = AsignacionPermiso(usuario_id=user, permiso_id=permission, scope_mode='RESTRICTED', activo=True)
        db.add(assignment)
    assignment.activo = True
    db.flush()
    for key in keys:
        db.add(AlcancePermiso(asignacion_permiso_id=assignment.id, permiso_id=permission, tipo_recurso=kind, recurso_clave=str(key)))
    db.flush()


def test_create_edit_state_version_audit_and_preserve_ids(qa):
    db, users = qa
    before = {t: db.scalar(text('SELECT count(*) FROM '+t)) for t in ('stock_almacen', 'movimientos', 'lotes')}
    row = create(qa)
    assert row['editar'] and row['cambiar_estado']
    status, saved = call(qa, 'PATCH', BASE+'/'+str(row['id']), edit(row, nombre='Nombre editado'))
    assert status == 200 and saved['id'] == row['id'] and saved['nombre'] == 'Nombre editado', saved
    assert call(qa, 'PATCH', BASE+'/'+str(row['id']), edit(row, nombre='Sobrescritura obsoleta'))[0] == 409
    for active in (False, True):
        status, saved = call(qa, 'PATCH', BASE+'/'+str(row['id'])+'/estado', dict(activo=active, actualizado_en=saved['actualizado_en']))
        assert status == 200 and saved['activo'] == active, saved
    assert before == {t: db.scalar(text('SELECT count(*) FROM '+t)) for t in before}
    assert db.scalar(text("SELECT count(*) FROM auditoria WHERE entidad='ALMACEN' AND entidad_id=:id"), {'id': row['id']}) >= 4


def test_tenant_duplicates_foreign_ids_and_no_implicit_opening_grant(qa):
    db, users = qa
    row = create(qa)
    assert call(qa, 'POST', body=DATA)[0] == 409
    status, other = call(qa, 'POST', body=DATA, side='b')
    assert status == 201 and other['id'] != row['id']
    for side, target in [('a', other), ('b', row)]:
        assert call(qa, 'PATCH', BASE+'/'+str(target['id']), edit(target), side=side)[0] == 403
        status, rows = call(qa, 'GET', side=side)
        assert status == 200 and target['id'] not in {r['id'] for r in rows}
    assert db.scalar(text("SELECT count(*) FROM alcances_permiso s JOIN asignaciones_permiso a ON a.id=s.asignacion_permiso_id JOIN permisos p ON p.id=a.permiso_id WHERE p.codigo='stock.apertura.crear' AND s.tipo_recurso='almacen' AND s.recurso_clave=:id"), {'id': str(row['id'])}) == 0


@pytest.mark.parametrize('bad', [{ 'codigo': '' }, {'codigo': 'a b'}, {'codigo': 'X'*21}, {'nombre': ' '}, {'nombre': 'x'*151}, {'nombre': 'Bad\nName'}, {'tenant_id': 2}, {'empresa_id': 1}, {'proyecto_id': 1}])
def test_validation_no_client_ownership(qa, bad):
    assert call(qa, 'POST', body={**DATA, **bad})[0] == 422


@pytest.mark.parametrize('method,path,body', [('GET', BASE, None), ('POST', BASE, DATA), ('PATCH', BASE+'/999', dict(codigo='X', nombre='Changed', actualizado_en=datetime.now(timezone.utc).isoformat())), ('PATCH', BASE+'/999/estado', dict(activo=False, actualizado_en=datetime.now(timezone.utc).isoformat()))])
def test_missing_capability_denied(qa, method, path, body):
    assert call(qa, method, path, body, side='denied')[0] == 403


@pytest.mark.parametrize('role', ['ADMIN', 'ALMACEN', 'CONSULTA', 'HSE', 'CONTABILIDAD', 'PROVEEDOR'])
def test_six_role_boundary(qa, role):
    db, users = qa; actor = users['a']
    r = db.scalar(select(Rol).where(Rol.tenant_id == actor.tenant_id, Rol.codigo == role))
    if r is None:
        r = Rol(tenant_id=actor.tenant_id, codigo=role, nombre=role, es_sistema=True, activo=True); db.add(r); db.flush()
    if role == 'PROVEEDOR':
        p = Proveedor(tenant_id=actor.tenant_id, razon_social='QA M06 Proveedor', estado='ACTIVO'); db.add(p); db.flush(); actor.proveedor_id=p.id
    actor.rol = role; actor.rol_id = r.id; db.flush()
    assert call(qa, 'GET')[0] == (200 if role in {'ADMIN','ALMACEN','CONSULTA'} else 403)
    assert call(qa, 'POST', body=DATA)[0] == (201 if role in {'ADMIN','ALMACEN'} else 403)


def test_restricted_resource_scope_revocation_and_module(qa):
    db, users = qa; row = create(qa); second = {**DATA, 'codigo': 'M06-SECOND'}
    status, other = call(qa, 'POST', body=second); assert status == 201
    db.execute(text("UPDATE asignaciones_permiso SET activo=false WHERE usuario_id=:u AND permiso_id=(SELECT id FROM permisos WHERE codigo='almacenes.editar')"), {'u':users['a'].id})
    db.execute(text("DELETE FROM alcances_permiso WHERE asignacion_permiso_id IN (SELECT a.id FROM asignaciones_permiso a JOIN permisos p ON p.id=a.permiso_id WHERE a.usuario_id=:u AND p.codigo='almacenes.editar')"), {'u':users['a'].id})
    grant(db, users['a'].id, 'almacenes.editar', 'almacen', [row['id']])
    assert call(qa, 'PATCH', BASE+'/'+str(row['id']), edit(row, nombre='Permitido'))[0] == 200
    assert call(qa, 'PATCH', BASE+'/'+str(other['id']), edit(other))[0] == 403
    db.execute(text('UPDATE tenant_modulos SET habilitado=false WHERE tenant_id=:t'), {'t': users['a'].tenant_id})
    assert call(qa, 'GET')[0] == 403


def test_m05_template_opening_stock_lots_fifo_and_retirement_block(qa):
    db, users = qa; row = create(qa); user = users['a'].id; wh = row['id']
    grant(db, user, 'stock.apertura.crear', 'almacen', [wh])
    grant(db, user, 'stock.ver', 'almacen', [wh])
    status, cats = call(qa, 'GET', '/api/onboarding/productos/catalogos')
    assert status == 200 and any(w['id'] == wh and w['apertura'] for w in cats['almacenes']), cats
    raw = workbook([['M06-FIFO','Producto M06','UND',None]], [['M06-FIFO',row['codigo'],'7','2.5','2026-10-23']])
    status, batch = call(qa, 'POST', '/api/onboarding/productos/lotes', raw=raw)
    assert status == 201 and not batch['validacion']['errores_existencias'], batch
    confirm = dict(confirmar=True, contenido_hash=batch['contenido_hash'])
    path = '/api/onboarding/productos/lotes/'+batch['id']
    assert call(qa, 'POST', path+'/productos', confirm)[0] == 200
    status, result = call(qa, 'POST', path+'/apertura', {**confirm, 'motivo':'QA M06 prueba integrada'})
    assert status == 200, result
    status2, replay = call(qa, 'POST', path+'/apertura', {**confirm, 'motivo':'QA M06 prueba integrada'})
    assert status2 == 200 and replay['apertura'] == result['apertura']
    assert db.scalar(text('SELECT cantidad FROM stock_almacen WHERE almacen_id=:w'), {'w':wh}) == Decimal(7)
    assert db.scalar(text('SELECT cantidad_disponible FROM lotes WHERE almacen_id=:w'), {'w':wh}) == Decimal(7)
    assert call(qa, 'GET', '/api/stock')[0] == 200
    assert call(qa, 'PATCH', BASE+'/'+str(wh)+'/estado', dict(activo=False, actualizado_en=row['actualizado_en']))[0] == 409
    assert call(qa, 'PATCH', BASE+'/'+str(wh), edit(row, codigo='CAMBIO'))[0] == 409
    assert call(qa, 'PATCH', BASE+'/'+str(wh), edit(row, nombre='Nombre histórico conservado'))[0] == 200
    # General warehouses retain the official FIFO lot fields/order. The existing
    # adjustment consumer still has its historical code allowlist; its separate
    # regression verifies consumption without expanding that business contract.
    fifo = db.execute(text('SELECT cantidad_disponible,costo_unitario FROM lotes WHERE almacen_id=:w AND cantidad_disponible>0 ORDER BY fecha_entrada,id'), {'w':wh}).one()
    assert fifo.cantidad_disponible == 7 and fifo.costo_unitario == Decimal('2.5')


def test_global_does_not_authorize_management(qa):
    db, users = qa
    db.execute(text("UPDATE asignaciones_permiso SET scope_mode='GLOBAL' WHERE usuario_id=:u AND permiso_id IN (SELECT id FROM permisos WHERE codigo LIKE 'almacenes.%')"), {'u':users['a'].id})
    assert call(qa, 'GET')[0] == 403
    assert call(qa, 'POST', body=DATA)[0] == 403


@pytest.mark.parametrize('quantity,reserved', [(3,0),(3,1),(0,0)])
def test_stock_reservations_and_zero_historical_balance_block_retirement(qa, quantity, reserved):
    db, users = qa; row=create(qa)
    product=db.scalar(text("SELECT id FROM productos WHERE tenant_id=:t AND codigo='00042'"), {'t':users['a'].tenant_id})
    db.execute(text('INSERT INTO stock_almacen(almacen_id,producto_id,cantidad,reservado,stock_minimo) VALUES(:w,:p,:q,:r,0)'), {'w':row['id'],'p':product,'q':quantity,'r':reserved})
    assert call(qa,'PATCH',BASE+'/'+str(row['id'])+'/estado',dict(activo=False,actualizado_en=row['actualizado_en']))[0]==409
    assert db.scalar(text('SELECT cantidad FROM stock_almacen WHERE almacen_id=:w'),{'w':row['id']})==quantity


@pytest.mark.parametrize('pending', [False, True])
def test_physical_inventory_and_pending_operations_block_retirement(qa, pending):
    db, users=qa;row=create(qa)
    inv=db.scalar(text("INSERT INTO inventarios_fisicos(codigo,almacen_id,estado,fecha_ajuste,responsable_nombre,creado_por_id) VALUES('M06-CONTEO',:w,'EN_CONTEO','2026-10-23','QA',:u) RETURNING id"),{'w':row['id'],'u':users['a'].id})
    if pending:
        db.execute(text("INSERT INTO operaciones_pendientes_inventario(inventario_id,almacen_id,tipo,estado,fecha,usuario_id,payload) VALUES(:inv,:w,'COMPRA','PENDIENTE','2026-10-23',:u,'{}'::jsonb)"),{'inv':inv,'w':row['id'],'u':users['a'].id})
    assert call(qa,'PATCH',BASE+'/'+str(row['id'])+'/estado',dict(activo=False,actualizado_en=row['actualizado_en']))[0]==409


def test_inactive_and_unknown_excel_never_create_warehouse(qa):
    db, users=qa
    status,row=call(qa,'POST',body={**DATA,'activo':False});assert status==201
    status,cats=call(qa,'GET','/api/onboarding/productos/catalogos')
    assert status==200 and row['id'] not in {w['id'] for w in cats['almacenes']}
    before=db.scalar(text('SELECT count(*) FROM almacenes'))
    raw=workbook([['M06-UNKNOWN','Producto QA','UND',None]],[['M06-UNKNOWN','ALMACEN-DESCONOCIDO','1','2','2026-10-23']])
    status,batch=call(qa,'POST','/api/onboarding/productos/lotes',raw=raw)
    assert status==201 and batch['validacion']['errores_existencias']
    assert db.scalar(text('SELECT count(*) FROM almacenes'))==before


def test_wrong_tenant_scope_and_revocation(qa):
    db,users=qa
    db.execute(text("UPDATE alcances_permiso SET recurso_clave=:t WHERE asignacion_permiso_id IN (SELECT a.id FROM asignaciones_permiso a JOIN permisos p ON p.id=a.permiso_id WHERE a.usuario_id=:u AND p.codigo='almacenes.crear')"),{'t':str(users['b'].tenant_id),'u':users['a'].id})
    assert call(qa,'POST',body=DATA)[0]==403
    db.execute(text("UPDATE asignaciones_permiso SET activo=false WHERE usuario_id=:u AND permiso_id IN (SELECT id FROM permisos WHERE codigo='almacenes.ver')"),{'u':users['a'].id})
    assert call(qa,'GET')[0]==403


def test_exact_m06_runtime_routes_use_lazy_route_contexts():
    from fastapi.routing import iter_route_contexts
    routes = [(r.path, tuple(sorted(r.methods or ())), r.endpoint.__name__) for r in iter_route_contexts(app.routes)
              if getattr(r.endpoint, '__module__', '')=='app.api.almacenes']
    assert set(routes)=={
        ('/api/almacenes', ('GET',), 'listar_almacenes'),
        ('/api/almacenes', ('POST',), 'crear_almacen'),
        ('/api/almacenes/capacidades', ('GET',), 'capacidades_almacenes'),
        ('/api/almacenes/{almacen_id}', ('PATCH',), 'editar_almacen'),
        ('/api/almacenes/{almacen_id}/estado', ('PATCH',), 'estado_almacen'),
    }
    assert len(routes)==5
