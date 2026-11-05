"""M04 real PostgreSQL/ASGI; controlled isolated runner only."""
import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor
import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from test_multi_tenant_warehouse import companies, call
from test_maestros_empresas_m03 import grant, create
from test_maestros_proyectos_m01 import add_role
from app.database.connection import engine

pytestmark = pytest.mark.skipif(os.environ.get('KARDEX_M04_ISOLATED') != '1', reason='Controlled M04 cluster required')
BASE = '/api/proyectos'


@pytest.fixture
def catalogo(companies):
    grant(companies)
    status, empresa = create(companies)
    assert status == 201
    _, otra = create(companies, 'Segunda empresa')
    db, _, ids = companies
    for pid, company in ((910001, empresa['id']), (910002, empresa['id']), (910003, otra['id'])):
        db.execute(text("INSERT INTO proyectos(id,tenant_id,nombre,empresa_id) VALUES(:id,:tenant,:name,:company)"), dict(id=pid, tenant=ids['A']['tenant'], name='Principal '+str(pid), company=company))
    return companies, empresa['id'], otra['id']


def nuevo(catalogo, tipo='TORRE', **overrides):
    resources, empresa, _ = catalogo
    body = dict(nombre='Manual '+tipo, empresa_id=empresa, tipo=tipo, padre_id=910001)
    body.update(overrides)
    return call(resources, method='POST', path=BASE, body=body)


@pytest.mark.parametrize('tipo', ['PROYECTO','TORRE','FRENTE','ETAPA'])
def test_manual_create_types_and_audit(catalogo, tipo):
    status, p = nuevo(catalogo, tipo, padre_id=None if tipo == 'PROYECTO' else 910001)
    assert status == 201 and p['tipo'] == tipo
    assert p['estado'] == 'ACTIVO' and p['empresa_id'] == catalogo[1]
    assert catalogo[0][0].scalar(text("SELECT count(*) FROM auditoria WHERE accion='CREAR_PROYECTO'")) == 1


@pytest.mark.parametrize('overrides', [dict(padre_id=None),dict(padre_id=99999999),dict(padre_id=910003),dict(empresa_id=None),dict(tipo='PROYECTO'),dict(tipo='EDIFICIO'),dict(tipo=''),dict(padre_id=0)])
def test_invalid_hierarchy(catalogo, overrides):
    assert nuevo(catalogo, **overrides)[0] in (404,409,422)


def test_reorganize_and_old_patch_preserves_relationship(catalogo):
    resources = catalogo[0]
    status, p = nuevo(catalogo)
    assert status == 201
    path = BASE+'/'+str(p['id'])
    status, updated = call(resources, method='PATCH', path=path, body=dict(nombre='Frente reorganizado', tipo='FRENTE', padre_id=910002))
    assert status == 200 and updated['padre_id'] == 910002 and updated['id'] == p['id']
    status, renamed = call(resources, method='PATCH', path=path, body=dict(nombre='Nombre compatible'))
    assert status == 200 and renamed['padre_id'] == 910002 and renamed['tipo'] == 'FRENTE'
    assert call(resources, method='PATCH', path=path, body=dict(nombre='Sin padre', tipo='PROYECTO', padre_id=None))[1]['padre_id'] is None
    assert nuevo(catalogo, nombre='Sin padre')[0] == 409
    assert len(call(resources, path=BASE, query=f'empresa_id={catalogo[1]}'.encode())[1]) == 3


def test_cycles_self_parent_company_and_active_children(catalogo):
    resources, empresa, otra = catalogo
    assert nuevo(catalogo)[0] == 201
    for body in (dict(nombre='Cycle',tipo='TORRE',padre_id=910001), dict(nombre='With children',tipo='TORRE',padre_id=910002),dict(nombre='Transfer',empresa_id=otra)):
        assert call(resources, method='PATCH', path=BASE+'/910001', body=body)[0] in (409,422)
    assert call(resources, method='PATCH', path=BASE+'/910001/estado', body={'activo':False})[0] == 409
    children = [p for p in call(resources, path=BASE)[1] if p['padre_id'] == 910001]
    child = children[0]
    assert call(resources, method='PATCH', path=BASE+f"/{child['id']}/estado", body={'activo':False})[0] == 200
    assert call(resources, method='PATCH', path=BASE+'/910001/estado', body={'activo':False})[0] == 200
    assert nuevo(catalogo, nombre='Inactive parent')[0] == 409
    assert call(resources, method='PATCH', path=BASE+f"/{child['id']}/estado", body={'activo':True})[0] == 409
    assert call(resources, method='PATCH', path=BASE+'/910001/estado', body={'activo':True})[0] == 200
    assert call(resources, method='PATCH', path=BASE+f"/{child['id']}", body=dict(nombre='Transfer child',empresa_id=otra))[0] == 409


def test_db_constraints_and_nonprincipal_parent(catalogo):
    resources, empresa, otra = catalogo
    db = resources[0]
    db.execute(text("INSERT INTO proyectos(id,tenant_id,nombre,empresa_id,tipo,padre_id) SELECT 910004,tenant_id,'Direct child',empresa_id,'TORRE',id FROM proyectos WHERE id=910001"))
    statements = [
        "UPDATE proyectos SET padre_id=id,tipo='TORRE' WHERE id=910002",
        "UPDATE proyectos SET padre_id=910004,tipo='FRENTE' WHERE id=910002",
        "UPDATE proyectos SET padre_id=910003 WHERE id=910004",
        "UPDATE proyectos SET padre_id=99999999 WHERE id=910004",
        "UPDATE proyectos SET tipo='TORRE',padre_id=910002 WHERE id=910001",
        "UPDATE proyectos SET estado='INACTIVO' WHERE id=910001",
        "UPDATE proyectos SET empresa_id=NULL WHERE id=910004",
        "UPDATE proyectos SET tenant_id=-81002 WHERE id=910004",
    ]
    for sql in statements:
        with pytest.raises(IntegrityError), db.begin_nested():
            db.execute(text(sql))


@pytest.mark.parametrize('role', ['ADMIN','ALMACEN','HSE','CONTABILIDAD','CONSULTA','PROVEEDOR'])
def test_six_roles_scope_no_parent_child_inheritance(catalogo, role):
    resources, empresa, _ = catalogo
    db, users, _ = resources
    if role not in ('ADMIN','ALMACEN','CONSULTA'):
        add_role(resources, role, 80+len(role))
    db.execute(text("INSERT INTO proyectos(id,tenant_id,nombre,empresa_id,tipo,padre_id) SELECT 910004,tenant_id,'Assigned child',empresa_id,'TORRE',id FROM proyectos WHERE id=910001"))
    uid = users['A',role].id
    db.execute(text("INSERT INTO usuarios_proyectos(usuario_id,tenant_id,proyecto_id,activo) SELECT :uid,tenant_id,id,true FROM proyectos WHERE id=910004"), {'uid':uid})
    status, rows = call(resources, role=role, path=BASE)
    if role == 'PROVEEDOR':
        assert status == 403
    else:
        assert status == 200
        assert {p['id'] for p in rows} == ({910001,910002,910003,910004} if role == 'ADMIN' else {910004})
    assert call(resources, 'B', path=BASE)[1] == []
    assert call(resources, 'B', method='POST', path=BASE, body=dict(nombre='Foreign parent',tipo='TORRE',padre_id=910001))[0] == 404
    if role != 'ADMIN':
        assert call(resources, role=role, method='POST', path=BASE, body=dict(nombre='Denied',tipo='TORRE',padre_id=910001,empresa_id=empresa))[0] == 403


def test_authorized_child_edit_does_not_require_hidden_parent(catalogo):
    resources, _, _ = catalogo
    db, users, _ = resources
    _, child = nuevo(catalogo)
    uid = users['A','ALMACEN'].id
    db.execute(text("INSERT INTO usuarios_proyectos(usuario_id,tenant_id,proyecto_id,activo) VALUES(:uid,-81001,:pid,true)"), dict(uid=uid,pid=child['id']))
    db.execute(text("INSERT INTO asignaciones_permiso(usuario_id,permiso_id,scope_mode,activo) SELECT :uid,id,'GLOBAL',true FROM permisos WHERE codigo IN ('proyectos.editar','proyectos.estado.editar')"), {'uid':uid})
    assert call(resources, role='ALMACEN', method='PATCH', path=BASE+f"/{child['id']}", body=dict(nombre='Authorized rename'))[0] == 200
    assert call(resources, role='ALMACEN', method='PATCH', path=BASE+f"/{child['id']}/estado", body=dict(activo=False))[0] == 200
    assert call(resources, role='ALMACEN', method='PATCH', path=BASE+f"/{child['id']}", body=dict(nombre='Forbidden reparent',tipo='FRENTE',padre_id=910002))[0] == 404


@pytest.mark.parametrize('role', ['ALMACEN','HSE','CONTABILIDAD','CONSULTA'])
def test_parent_assignment_never_inherits_children(catalogo, role):
    resources, _, _ = catalogo
    db, users, _ = resources
    if role not in ('ALMACEN','CONSULTA'):add_role(resources, role, 150+len(role))
    _, child = nuevo(catalogo)
    db.execute(text("INSERT INTO usuarios_proyectos(usuario_id,tenant_id,proyecto_id,activo) VALUES(:uid,-81001,910001,true)"),dict(uid=users['A',role].id))
    status, rows = call(resources, role=role, path=BASE)
    assert status == 200 and {p['id'] for p in rows} == {910001}
    assert child['id'] not in {p['id'] for p in rows}


def test_company_transfer_blocked_by_operational_history(catalogo):
    resources, _, otra = catalogo
    db, _, ids = resources
    db.execute(text("INSERT INTO movimientos(id,tipo,fecha,almacen_id,proyecto_id) VALUES(-999411,'ENTREGA','2026-10-19',:id,910002)"),dict(id=ids['A']['warehouse']))
    status, error = call(resources, method='PATCH', path=BASE+'/910002', body=dict(nombre='No transfer',empresa_id=otra))
    assert status == 409 and 'históricas' in error['detail']
    assert db.scalar(text('SELECT proyecto_id FROM movimientos WHERE id=-999411')) == 910002


@pytest.mark.parametrize('isolation', ['READ COMMITTED','REPEATABLE READ'])
@pytest.mark.parametrize('scenario', ['cycle','inactive_first','child_first','company_first'])
def test_concurrent_graph_changes(isolation, scenario):
    idx = ['cycle','inactive_first','child_first','company_first'].index(scenario) * 10 + (1 if isolation == 'READ COMMITTED' else 2)
    tenant = -92000-idx
    parent, other, child = 920000+idx*10, 920001+idx*10, 920002+idx*10
    with engine.begin() as c:
        c.execute(text("INSERT INTO tenants(id,codigo,nombre,activo) VALUES(:id,:code,'Concurrency isolated',true)"),dict(id=tenant,code='M04_CONCURRENT_'+str(idx)))
        company = c.execute(text("INSERT INTO empresas_gestionadas(tenant_id,nombre,tipo,activo) VALUES(:tenant,'One','VINCULADA',true) RETURNING id"),dict(tenant=tenant)).scalar_one()
        company2 = c.execute(text("INSERT INTO empresas_gestionadas(tenant_id,nombre,tipo,activo) VALUES(:tenant,'Two','VINCULADA',true) RETURNING id"),dict(tenant=tenant)).scalar_one()
        for pid in (parent,other):
            c.execute(text("INSERT INTO proyectos(id,tenant_id,empresa_id,nombre) VALUES(:id,:tenant,:company,:name)"),dict(id=pid,tenant=tenant,company=company,name='Root '+str(pid)))
    child_sql = text("INSERT INTO proyectos(id,tenant_id,empresa_id,nombre,tipo,padre_id) VALUES(:id,:tenant,:company,'Concurrent child','TORRE',:parent)")
    params = dict(id=child,tenant=tenant,company=company,parent=parent)
    if scenario == 'cycle':
        barrier = threading.Barrier(2)
        def update(pid, target):
            try:
                with engine.connect().execution_options(isolation_level=isolation) as c, c.begin():
                    c.execute(text('SELECT id FROM proyectos WHERE id=:id FOR UPDATE'),dict(id=pid))
                    barrier.wait(timeout=8)
                    c.execute(text("UPDATE proyectos SET tipo='TORRE',padre_id=:parent WHERE id=:id"),dict(id=pid,parent=target))
                return 'COMMITTED'
            except Exception as exc:
                assert getattr(getattr(exc,'orig',None),'sqlstate',None) in ('40P01','40001','23514')
                return 'REJECTED'
        with ThreadPoolExecutor(2) as pool:
            a=pool.submit(update,parent,other);b=pool.submit(update,other,parent)
            results=[a.result(timeout=15),b.result(timeout=15)]
        assert results.count('COMMITTED') <= 1 and 'REJECTED' in results
    else:
        started = threading.Event(); worker_pid=[]
        def attempt():
            try:
                with engine.connect().execution_options(isolation_level=isolation) as c, c.begin():
                    worker_pid.append(c.exec_driver_sql('SELECT pg_backend_pid()').scalar_one());started.set()
                    if scenario == 'child_first':
                        c.execute(text("UPDATE proyectos SET estado='INACTIVO' WHERE id=:id"),dict(id=parent))
                    else:
                        c.execute(child_sql,params)
                return 'COMMITTED'
            except Exception as exc:
                assert getattr(getattr(exc,'orig',None),'sqlstate',None) in ('23514','23503','40001','40P01')
                return 'REJECTED'
        with engine.connect().execution_options(isolation_level=isolation) as first:
            tx=first.begin()
            if scenario == 'child_first': first.execute(child_sql,params)
            elif scenario == 'inactive_first': first.execute(text("UPDATE proyectos SET estado='INACTIVO' WHERE id=:id"),dict(id=parent))
            else: first.execute(text('UPDATE proyectos SET empresa_id=:company WHERE id=:id'),dict(id=parent,company=company2))
            with ThreadPoolExecutor(1) as pool:
                pending=pool.submit(attempt)
                assert started.wait(5)
                blocked=False
                with engine.connect() as monitor:
                    for _ in range(100):
                        blocked=monitor.execute(text("SELECT wait_event_type='Lock' FROM pg_stat_activity WHERE pid=:pid"),dict(pid=worker_pid[0])).scalar_one()
                        monitor.commit()
                        if blocked:break
                        time.sleep(.02)
                tx.commit()
                assert blocked and pending.result(timeout=10) == 'REJECTED'
    with engine.connect() as c:
        assert c.execute(text("SELECT count(*) FROM proyectos h JOIN proyectos p ON p.id=h.padre_id WHERE h.tenant_id=:tenant AND (p.tipo<>'PROYECTO' OR p.padre_id IS NOT NULL OR p.empresa_id<>h.empresa_id OR (h.estado='ACTIVO' AND p.estado<>'ACTIVO'))"),dict(tenant=tenant)).scalar_one() == 0
