"""E1 PostgreSQL contracts; never run against a shared or default database."""
import os
from contextlib import contextmanager

import pytest
from fastapi import HTTPException
from sqlalchemy import text, select
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError

pytestmark = pytest.mark.skipif(os.getenv('KARDEX_E1_ISOLATED') != '1', reason='Guarded E1 isolated runner required')
PASSWORD = 'synthetic-e1-password'


@pytest.fixture
def db():
    from app.database.connection import engine
    with engine.connect() as c:
        assert c.exec_driver_sql('SELECT current_database()').scalar_one() == 'e1_fixture'
        assert c.exec_driver_sql('SELECT inet_server_port()').scalar_one() == int(os.environ['KARDEX_E1_PORT'])
        assert c.exec_driver_sql('SELECT system_identifier::text FROM pg_control_system()').scalar_one() == os.environ['KARDEX_E1_SERVER']
        c.rollback()
        tx = c.begin()
        try:
            with Session(bind=c) as session:
                yield session
        finally:
            tx.rollback()


def sql(db, statement, **params):
    return db.execute(text(statement), params)


def anchor(db):
    from app.services.identidad import crear_identidad
    return crear_identidad(db, actor_id=1, password_actual=PASSWORD)


@contextmanager
def tenant_two(db):
    # One request context per tenant; no rebinding of the first tenant's Session.
    with Session(bind=db.connection(), join_transaction_mode='create_savepoint') as other:
        with other.begin():
            yield other


def link_other(db, identity):
    from app.services.identidad import vincular_identidad
    with tenant_two(db) as other:
        vincular_identidad(other, actor_id=20, usuario_id=20, identidad_id=identity.id,
            password_control=PASSWORD, password_destino=PASSWORD)


def test_identity_one_tenant_and_audit(db):
    from app.services.identidad import verificar_vinculo
    identity = anchor(db)
    user = verificar_vinculo(db, usuario_id=1, identidad_id=identity.id, tenant_id=1)
    assert user.rol == 'ADMIN' and user.rol_id == 1
    assert user.identidad_control
    assert sql(db,"SELECT count(*) FROM auditoria WHERE tenant_id=1 AND usuario_id=1 AND accion='VINCULAR_IDENTIDAD'").scalar_one() == 1


def test_two_explicit_tenants_same_identity_independent_principals(db):
    from app.services.identidad import verificar_vinculo
    identity = anchor(db)
    link_other(db, identity)
    assert sql(db,'SELECT count(*) FROM usuarios WHERE identidad_id=:i AND identidad_vinculo_activo',i=identity.id).scalar_one() == 2
    with tenant_two(db) as other:
        user = verificar_vinculo(other, usuario_id=20, identidad_id=identity.id, tenant_id=2)
        assert user.id == 20 and user.rol_id == 20
    assert verificar_vinculo(db, usuario_id=1, identidad_id=identity.id, tenant_id=1).id == 1
    assert sql(db,"SELECT count(DISTINCT tenant_id) FROM auditoria WHERE accion='VINCULAR_IDENTIDAD'").scalar_one() == 2


def test_identity_without_links_confers_nothing(db):
    from app.models.identidad import IdentidadAcceso
    from app.services.identidad import verificar_vinculo
    identity = IdentidadAcceso()
    db.add(identity);db.flush()
    with pytest.raises(HTTPException):
        verificar_vinculo(db, usuario_id=7, identidad_id=identity.id, tenant_id=1)


@pytest.mark.parametrize('case',['inactive_user','inactive_identity','revoked_link','inactive_tenant','inactive_role','inactive_area'])
def test_revocation_and_activity_checks(db, case):
    from app.services.identidad import verificar_vinculo, revocar_vinculo
    identity = anchor(db)
    statements = {
        'inactive_user':'UPDATE usuarios SET activo=false WHERE id=1',
        'inactive_identity':'UPDATE identidades_acceso SET activo=false WHERE id=:id',
        'inactive_tenant':'UPDATE tenants SET activo=false WHERE id=1',
        'inactive_role':'UPDATE roles SET activo=false WHERE id=1',
        'inactive_area':'UPDATE areas_organizacionales SET activo=false WHERE id=1'}
    if case=='revoked_link':revocar_vinculo(db,actor_id=1,usuario_id=1)
    else:sql(db,statements[case],id=identity.id)
    db.expire_all()
    with pytest.raises(HTTPException):
        verificar_vinculo(db,usuario_id=1,identidad_id=identity.id,tenant_id=1)


def test_admin_cannot_link_foreign_tenant_user(db):
    from app.services.identidad import vincular_identidad
    identity = anchor(db)
    with pytest.raises(HTTPException):
        vincular_identidad(db,actor_id=1,usuario_id=20,identidad_id=identity.id,
            password_control=PASSWORD,password_destino=PASSWORD)
    assert sql(db,'SELECT identidad_id FROM usuarios WHERE id=20').scalar_one() is None


def test_admin_cannot_revoke_other_tenant(db):
    from app.services.identidad import revocar_vinculo
    identity = anchor(db);link_other(db,identity)
    with pytest.raises(HTTPException):revocar_vinculo(db,actor_id=1,usuario_id=20)
    assert sql(db,'SELECT identidad_vinculo_activo FROM usuarios WHERE id=20').scalar_one()


def test_same_identity_does_not_switch_tenant_or_session(db):
    from app.services.identidad import verificar_vinculo
    identity = anchor(db);link_other(db,identity)
    with pytest.raises(HTTPException):
        verificar_vinculo(db,usuario_id=1,identidad_id=identity.id,tenant_id=2)
    with pytest.raises(HTTPException):
        verificar_vinculo(db,usuario_id=20,identidad_id=identity.id,tenant_id=2)


@pytest.mark.parametrize('source,destination',[(PASSWORD,'wrong'),('wrong',PASSWORD),('e1_1@example.invalid',PASSWORD)])
def test_both_credential_proofs_required_email_insufficient(db,source,destination):
    from app.services.identidad import vincular_identidad
    identity = anchor(db)
    with tenant_two(db) as other:
        with pytest.raises(HTTPException):
            vincular_identidad(other,actor_id=20,usuario_id=20,identidad_id=identity.id,
                password_control=source,password_destino=destination)
    assert sql(db,'SELECT identidad_id FROM usuarios WHERE id=20').scalar_one() is None


def test_no_automatic_merge_or_identity_reassignment(db):
    from app.services.identidad import crear_identidad,vincular_identidad
    first = anchor(db)
    with tenant_two(db) as other:
        second = crear_identidad(other,actor_id=20,password_actual=PASSWORD)
        with pytest.raises(HTTPException):
            vincular_identidad(other,actor_id=20,usuario_id=20,identidad_id=first.id,
                password_control=PASSWORD,password_destino=PASSWORD)
        assert second.id != first.id
    assert sql(db,'SELECT count(*) FROM usuarios').scalar_one() == 9


@pytest.mark.parametrize('case',['missing_grant','role_only','missing_scope','revoked_grant','supplier'])
def test_management_requires_individual_restricted_grant(db,case):
    from app.services.identidad import crear_identidad
    uid=7
    if case=='role_only':
        pid=sql(db,"SELECT id FROM permisos WHERE codigo='identidades.gestionar'").scalar_one()
        aid=sql(db,"INSERT INTO asignaciones_permiso(permiso_id,rol_id,scope_mode,activo) VALUES(:p,5,'RESTRICTED',true) RETURNING id",p=pid).scalar_one()
        sql(db,"INSERT INTO alcances_permiso(asignacion_permiso_id,permiso_id,tipo_recurso,recurso_clave) VALUES(:a,:p,'tenant','1')",a=aid,p=pid)
    if case in {'missing_scope','revoked_grant'}:
        uid=1
        aid=sql(db,"SELECT ap.id FROM asignaciones_permiso ap JOIN permisos p ON p.id=ap.permiso_id WHERE p.codigo='identidades.gestionar' AND ap.usuario_id=1").scalar_one()
        if case=='missing_scope':sql(db,'DELETE FROM alcances_permiso WHERE asignacion_permiso_id=:a',a=aid)
        else:sql(db,'UPDATE asignaciones_permiso SET activo=false WHERE id=:a',a=aid)
    if case=='supplier':uid=6
    with pytest.raises(HTTPException):crear_identidad(db,actor_id=uid,password_actual=PASSWORD)


@pytest.mark.parametrize('statement',[
    'UPDATE usuarios SET identidad_id=999999,identidad_vinculo_activo=true WHERE id=7',
    'UPDATE usuarios SET identidad_vinculo_activo=true WHERE id=7',
    'UPDATE usuarios SET identidad_id=:id,identidad_vinculo_activo=true WHERE id=7',
    'DELETE FROM identidades_acceso WHERE id=:id',
    "UPDATE usuarios SET rol='CUSTOM_ROLE' WHERE id=1",
    'UPDATE usuarios SET identidad_id=:id,identidad_control=true WHERE id=20'])
def test_actual_sql_integrity(db,statement):
    identity=anchor(db)
    with pytest.raises(IntegrityError):
        with db.begin_nested():sql(db,statement,id=identity.id)


def test_revoking_one_link_preserves_other_and_legacy_account(db):
    from app.services.identidad import revocar_vinculo,verificar_vinculo
    from app.services.auth import autenticar_usuario
    identity=anchor(db);link_other(db,identity)
    with tenant_two(db) as other:revocar_vinculo(other,actor_id=20,usuario_id=20)
    assert verificar_vinculo(db,usuario_id=1,identidad_id=identity.id,tenant_id=1).id==1
    # E1 does not replace V1 authentication or silently disable its account.
    with tenant_two(db) as other:assert autenticar_usuario(other,'e1_20',PASSWORD).id==20


@pytest.mark.parametrize('uid',range(1,7))
def test_six_legacy_roles_pdp_equivalence_after_link(db,uid):
    from types import SimpleNamespace
    from app.services.permission import evaluar_permiso
    def check():
        row=sql(db,'SELECT id,tenant_id,area_organizacional_id,rol_id,rol,activo FROM usuarios WHERE id=:i',i=uid).mappings().one()
        def resolver(session,t,k):return session.scalar(text('SELECT id FROM tenants WHERE id=:id'),{'id':int(k)}) if t=='tenant' else None
        d=evaluar_permiso(db,SimpleNamespace(**row),'proyectos.ver',recurso_tipo='tenant',recurso_clave=1,resolver_tenant_recurso=resolver)
        return d.permitido,d.fuente,d.scope_mode,d.razon
    before=check();anchor(db);assert check()==before
    assert before[0] and before[1]==('ROLE' if uid==2 else 'USER')


def test_v1_login_dto_and_existing_jwt_preserved(db):
    from types import SimpleNamespace
    from starlette.requests import Request
    from fastapi.security import HTTPAuthorizationCredentials
    from app.services.auth import autenticar_usuario,obtener_usuario_sesion
    from app.core.security import crear_access_token,decodificar_access_token
    from app.core.dependencies import obtener_usuario_actual
    user=autenticar_usuario(db,'e1_1',PASSWORD)
    before=obtener_usuario_sesion(db,user).model_dump(mode='json')
    token,_=crear_access_token(user.id,user.username,user.rol)
    anchor(db)
    request=Request({'type':'http','method':'GET','path':'/api/auth/me','headers':[],
                     'endpoint':SimpleNamespace(__module__='app.api.auth')})
    actual=obtener_usuario_actual(request,HTTPAuthorizationCredentials(scheme='Bearer',credentials=token),db)
    assert actual.id==1 and obtener_usuario_sesion(db,actual).model_dump(mode='json')==before
    assert decodificar_access_token(token)['sub']=='1'
    assert 'identidad_id' not in before


def test_no_global_or_d05_grants_and_no_d05_activation(db):
    from app.services import organizacion
    assert sql(db,"SELECT count(*) FROM asignaciones_permiso WHERE scope_mode='GLOBAL'").scalar_one()==0
    assert sql(db,"SELECT count(*) FROM permisos WHERE codigo LIKE 'ot.%' OR codigo LIKE 'obra.solicitud.%'").scalar_one()==0
    assert not organizacion.CAPACIDADES_OT_APROBADAS and not organizacion.CAPACIDADES_GESTION_APROBADAS
