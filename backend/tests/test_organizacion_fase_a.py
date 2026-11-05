"""Real PostgreSQL constraints/PDP, only through the guarded isolated runner."""
import os
import pytest
from fastapi import HTTPException
from sqlalchemy import select, text
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError

pytestmark = pytest.mark.skipif(os.getenv('KARDEX_ORG_FASE_A_ISOLATED') != '1', reason='Isolated FASE-A PostgreSQL required')


@pytest.fixture
def db():
    from app.database.connection import engine
    with engine.connect() as c:
        assert c.exec_driver_sql('SELECT current_database()').scalar_one() == 'org_fase_a'
        assert c.exec_driver_sql('SELECT inet_server_port()').scalar_one() == int(os.environ['KARDEX_ORG_PORT'])
        assert c.exec_driver_sql('SELECT system_identifier::text FROM pg_control_system()').scalar_one() == os.environ['KARDEX_ORG_SERVER']
        c.rollback()
        tx = c.begin()
        with Session(bind=c) as session:
            yield session
        tx.rollback()


def execute(db, sql, **params):
    return db.execute(text(sql), params)


def rejected(db, sql, *, constraint=None, **params):
    with pytest.raises(IntegrityError) as error:
        with db.begin_nested(): execute(db, sql, **params)
    if constraint:
        assert error.value.orig.diag.constraint_name == constraint


@pytest.mark.parametrize('case', ['duplicate','foreign_area','foreign_user','wrong_member_area','wrong_sub_area','user_area_update','user_tenant_update','delete_sub'])
def test_sql_boundaries(db, case):
    statements = {
        'duplicate': "INSERT INTO subunidades_organizacionales(id,tenant_id,area_organizacional_id,codigo,nombre) VALUES(10,1,1,'OFICINA_TECNICA','Duplicate')",
        'foreign_area': "INSERT INTO subunidades_organizacionales(id,tenant_id,area_organizacional_id,codigo,nombre) VALUES(10,1,2,'OT','Cross')",
        'foreign_user': "INSERT INTO usuarios_subunidades(usuario_id,subunidad_id,tenant_id,area_organizacional_id) VALUES(20,1,1,1)",
        'wrong_member_area': "INSERT INTO usuarios_subunidades(usuario_id,subunidad_id,tenant_id,area_organizacional_id) VALUES(1,3,1,3)",
        'wrong_sub_area': "INSERT INTO usuarios_subunidades(usuario_id,subunidad_id,tenant_id,area_organizacional_id) VALUES(1,3,1,1)",
        'user_area_update': 'UPDATE usuarios SET area_organizacional_id=3 WHERE id=1',
        'user_tenant_update': 'UPDATE usuarios SET tenant_id=2 WHERE id=1',
        'delete_sub': 'DELETE FROM subunidades_organizacionales WHERE id=1',
    }
    rejected(db, statements[case])


def test_valid_subunit_membership_and_tenant_namespaces(db):
    assert execute(db,"SELECT count(DISTINCT tenant_id) FROM subunidades_organizacionales WHERE codigo='OFICINA_TECNICA'").scalar_one() == 2
    execute(db,'INSERT INTO usuarios_subunidades(usuario_id,subunidad_id,tenant_id,area_organizacional_id) VALUES(7,1,1,1)')
    assert execute(db,'SELECT count(*) FROM usuarios_subunidades').scalar_one() == 8


@pytest.mark.parametrize('role', ['ADMIN','ALMACEN','HSE','CONTABILIDAD','CONSULTA','PROVEEDOR'])
def test_actual_role_pdp_equivalence(db, monkeypatch, role):
    from app.services import organizacion as service
    # Simulate a future approved operation using an EXISTING read permission;
    # real PDP and PostgreSQL grants remain in use, no D-05 permission installed.
    monkeypatch.setattr(service, 'CAPACIDADES_OT_APROBADAS', frozenset({'proyectos.ver'}))
    uid = {'ADMIN':1,'ALMACEN':2,'HSE':3,'CONTABILIDAD':4,'CONSULTA':5,'PROVEEDOR':6}[role]
    actor = service.autorizar_contexto_ot(db, usuario_id=uid, subunidad_id=1, proyecto_id=1, permiso_codigo='proyectos.ver')
    assert actor.id == uid and actor.tenant_id == 1


@pytest.mark.parametrize('case', ['no_member','revoked_member','no_project','revoked_project','inactive_project','inactive_user','inactive_sub','inactive_area','foreign_project','foreign_sub','missing_grant','missing_scope','unapproved','wrong_sub_identity'])
def test_default_deny(db, monkeypatch, case):
    from app.services import organizacion as service
    monkeypatch.setattr(service, 'CAPACIDADES_OT_APROBADAS', frozenset({'proyectos.ver'}))
    sql = {
        'no_member':'DELETE FROM usuarios_subunidades WHERE usuario_id=1',
        'revoked_member':'UPDATE usuarios_subunidades SET activo=false WHERE usuario_id=1',
        'no_project':'DELETE FROM usuarios_proyectos WHERE usuario_id=1',
        'revoked_project':'UPDATE usuarios_proyectos SET activo=false WHERE usuario_id=1',
        'inactive_project':"UPDATE proyectos SET estado='INACTIVO' WHERE id=1",
        'inactive_user':'UPDATE usuarios SET activo=false WHERE id=1',
        'inactive_sub':'UPDATE subunidades_organizacionales SET activo=false WHERE id=1',
        'inactive_area':'UPDATE areas_organizacionales SET activo=false WHERE id=1',
        'missing_grant':'UPDATE asignaciones_permiso SET activo=false WHERE usuario_id=1',
        'missing_scope':'DELETE FROM alcances_permiso WHERE asignacion_permiso_id=1001',
        'wrong_sub_identity':"UPDATE subunidades_organizacionales SET codigo='OTRA' WHERE id=1",
    }.get(case)
    if case == 'inactive_project':
        execute(db,"UPDATE proyectos SET estado='INACTIVO' WHERE padre_id=1")
    if sql: execute(db, sql)
    with pytest.raises(HTTPException) as error:
        service.autorizar_contexto_ot(db, usuario_id=1, subunidad_id=2 if case=='foreign_sub' else 1,
            proyecto_id=2 if case=='foreign_project' else 1,
            permiso_codigo='ot.revision.aprobar' if case=='unapproved' else 'proyectos.ver')
    assert error.value.status_code == 403


def test_no_capability_approved_and_job_does_not_grant(db):
    from app.services import organizacion as service
    assert not service.CAPACIDADES_OT_APROBADAS and not service.CAPACIDADES_GESTION_APROBADAS
    for code in ['proyectos.ver','ot.revision.aprobar','Coordinador','Supervisor']:
        with pytest.raises(HTTPException):
            service.autorizar_contexto_ot(db, usuario_id=1, subunidad_id=1, proyecto_id=1, permiso_codigo=code)
    with pytest.raises(HTTPException):
        service.establecer_pertenencia(db, actor_id=1, usuario_id=7, subunidad_id=1, activo=True, permiso_codigo='proyectos.ver')


def test_real_audit_activation_revocation_with_fixture_approval(db, monkeypatch):
    from app.services import organizacion as service
    monkeypatch.setattr(service, 'CAPACIDADES_GESTION_APROBADAS', frozenset({'proyectos.ver'}))
    for active in [True, False]:
        service.establecer_pertenencia(db, actor_id=1, usuario_id=7, subunidad_id=1, activo=active, permiso_codigo='proyectos.ver')
        assert execute(db,'SELECT activo FROM usuarios_subunidades WHERE usuario_id=7').scalar_one() is active
    actions=execute(db,"SELECT accion FROM auditoria WHERE entidad='USUARIO_SUBUNIDAD' ORDER BY id").scalars().all()
    assert actions == ['ACTIVAR_PERTENENCIA_SUBUNIDAD','REVOCAR_PERTENENCIA_SUBUNIDAD']


def test_restricted_requirement_without_global_assignment(db, monkeypatch):
    from app.services import organizacion as service
    from app.services.permission import DecisionPermiso
    monkeypatch.setattr(service, 'CAPACIDADES_OT_APROBADAS', frozenset({'proyectos.ver'}))
    # Controlled negative decision only; never insert a GLOBAL grant.
    monkeypatch.setattr(service, 'evaluar_permiso', lambda *a,**kw: DecisionPermiso(
        permitido=True, permiso_codigo='proyectos.ver', fuente='USER', asignacion_id=1, scope_mode='GLOBAL', razon='negative-fixture'))
    with pytest.raises(HTTPException):
        service.autorizar_contexto_ot(db, usuario_id=1, subunidad_id=1, proyecto_id=1, permiso_codigo='proyectos.ver')
    assert execute(db,"SELECT count(*) FROM asignaciones_permiso WHERE scope_mode='GLOBAL'").scalar_one() == 0


def test_orm_tenant_filter_and_existing_project_relations(db):
    from app.services.organizacion import contexto_organizativo_verificado
    from app.models.organizacion import SubunidadOrganizacional, UsuarioSubunidad
    contexto_organizativo_verificado(db, 1)
    assert {s.tenant_id for s in db.scalars(select(SubunidadOrganizacional))} == {1}
    assert {s.tenant_id for s in db.scalars(select(UsuarioSubunidad))} == {1}


def test_role_check_still_rejects_seventh_role(db):
    rejected(db,"UPDATE usuarios SET rol='OFICINA_TECNICA' WHERE id=1",constraint='ck_usuarios_rol_valido')


def test_local_session_blocks_foreign_orm_writes(db):
    from app.services.organizacion import contexto_organizativo_verificado
    from app.models.organizacion import SubunidadOrganizacional
    from sqlalchemy import update, delete
    contexto_organizativo_verificado(db, 1)
    assert db.execute(update(SubunidadOrganizacional).where(SubunidadOrganizacional.id==2).values(nombre='Forbidden')).rowcount == 0
    assert db.execute(delete(SubunidadOrganizacional).where(SubunidadOrganizacional.id==2)).rowcount == 0
    with pytest.raises(HTTPException):
        db.execute(update(SubunidadOrganizacional).where(SubunidadOrganizacional.id==1).values(tenant_id=2))
    with pytest.raises(HTTPException):
        with db.begin_nested():
            db.add(SubunidadOrganizacional(id=30,tenant_id=2,area_organizacional_id=2,codigo='FOREIGN',nombre='Foreign'))
            db.flush()
