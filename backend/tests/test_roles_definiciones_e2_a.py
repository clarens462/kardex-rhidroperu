"""Role definitions only, on the identity-guarded synthetic E2-A cluster."""
from datetime import datetime, timedelta
import json
import os

import pytest
from fastapi import HTTPException
from sqlalchemy import text
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError

pytestmark = pytest.mark.skipif(os.getenv('KARDEX_E2_A_ISOLATED') != '1', reason='Guarded synthetic E2-A PostgreSQL required')


@pytest.fixture
def db():
    from app.database.connection import engine
    with engine.connect() as c:
        assert c.exec_driver_sql('SELECT current_database()').scalar_one() == 'e2_a_fixture'
        assert c.exec_driver_sql('SELECT inet_server_port()').scalar_one() == int(os.environ['KARDEX_E2_A_PORT'])
        assert c.exec_driver_sql('SELECT system_identifier::text FROM pg_control_system()').scalar_one() == os.environ['KARDEX_E2_A_SERVER']
        c.rollback(); tx = c.begin()
        try:
            with Session(bind=c) as session:
                yield session
        finally:
            tx.rollback()


def sql(db, statement, **params):
    return db.execute(text(statement), params)


def crear(db, codigo='REVISOR', actor=1):
    from app.services.roles_definiciones import crear_rol
    return crear_rol(db, actor_id=actor, codigo=codigo, nombre='Revisión técnica', motivo='Definición aislada')


def actualizar(db, rol, **kwargs):
    from app.services.roles_definiciones import actualizar_rol
    return actualizar_rol(db, actor_id=1, rol_id=rol['id'],
        esperado_actualizado_en=datetime.fromisoformat(rol['actualizado_en']), motivo='Revisión aislada', **kwargs)


def digest(db, table):
    return sql(db,"SELECT md5(coalesce(string_agg(row_to_json(t)::text,'|' ORDER BY row_to_json(t)::text),'')) FROM "+table+' t').scalar_one()


def test_two_tenants_same_code_independent_roles(db):
    from app.services.roles_definiciones import crear_rol, listar_roles
    own=crear(db)
    with Session(bind=db.connection(),join_transaction_mode='create_savepoint') as other,other.begin():
        foreign=crear_rol(other,actor_id=20,codigo='REVISOR',nombre='Otro proceso',motivo='Definición tenant2')
        assert foreign['tenant_id']==2 and own['tenant_id']==1 and foreign['id']!=own['id']
        assert all(r['tenant_id']==2 for r in listar_roles(other,actor_id=20))
    assert all(r['tenant_id']==1 for r in listar_roles(db,actor_id=1))


def test_duplicate_normalized_code_does_not_abort_caller(db):
    crear(db,' REVISOR ')
    with pytest.raises(HTTPException) as exc:crear(db,'revisor')
    assert exc.value.status_code==409
    assert crear(db,'OTRO')['codigo']=='OTRO'


def test_custom_empty_role_creates_no_capabilities_grants_or_assignment(db):
    from app.services.roles_definiciones import consultar_capacidades_rol
    names=['usuarios','permisos','asignaciones_permiso','alcances_permiso','usuarios_proyectos','identidades_acceso']
    before={t:digest(db,t) for t in names}
    rol=crear(db)
    assert rol['origen']=='PERSONALIZADO' and rol['activo']
    assert consultar_capacidades_rol(db,actor_id=1,rol_id=rol['id'])==[]
    assert {t:digest(db,t) for t in names}==before


def test_state_revocation_audit_and_noop(db):
    from app.services.roles_definiciones import listar_roles
    rol=crear(db)
    changed=actualizar(db,rol,activo=False)
    assert not changed['activo'] and changed['id']==rol['id'] and changed['codigo']==rol['codigo']
    assert changed['actualizado_en']!=rol['actualizado_en']
    assert changed in listar_roles(db,actor_id=1,activo=False)
    before=sql(db,"SELECT count(*) FROM auditoria WHERE entidad='ROL'").scalar_one()
    assert actualizar(db,changed,activo=False)==changed
    assert sql(db,"SELECT count(*) FROM auditoria WHERE entidad='ROL'").scalar_one()==before
    enabled=actualizar(db,changed,activo=True,nombre='Nombre actualizado')
    assert enabled['activo'] and enabled['nombre']=='Nombre actualizado'
    event=json.loads(sql(db,"SELECT detalle FROM auditoria WHERE entidad='ROL' ORDER BY id DESC LIMIT 1").scalar_one())
    assert event['antes']['activo'] is False and event['despues']['activo'] is True


def test_stale_version_rejected(db):
    rol=crear(db);actualizar(db,rol,nombre='Primera revisión')
    with pytest.raises(HTTPException) as exc:actualizar(db,rol,nombre='Sobrescritura perdida')
    assert exc.value.status_code==409


@pytest.mark.parametrize('codigo',['',' ','NO SPACE','_BAD','A'*51])
def test_invalid_codes(db,codigo):
    with pytest.raises(HTTPException) as exc:crear(db,codigo)
    assert exc.value.status_code==422


def test_name_and_reason_validation(db):
    from app.services.roles_definiciones import crear_rol
    for name,reason in [('', 'Motivo'),('A'*101,'Motivo'),('Nombre','')]:
        with pytest.raises(HTTPException) as exc:
            crear_rol(db,actor_id=1,codigo='VAL',nombre=name,motivo=reason)
        assert exc.value.status_code==422


@pytest.mark.parametrize('operation',['get','copy','edit','capabilities'])
def test_cross_tenant_reference_denied(db,operation):
    from app.services import roles_definiciones as service
    with pytest.raises(HTTPException) as exc:
        if operation=='get':service.obtener_rol(db,actor_id=1,rol_id=20)
        elif operation=='copy':service.copiar_definicion(db,actor_id=1,origen_rol_id=20,codigo='COPY',motivo='Prueba')
        elif operation=='capabilities':service.consultar_capacidades_rol(db,actor_id=1,rol_id=20)
        else:service.actualizar_rol(db,actor_id=1,rol_id=20,esperado_actualizado_en=datetime.now().astimezone(),motivo='Prueba',activo=False)
    assert exc.value.status_code==404


def test_copy_local_role_is_empty_template_with_audit_provenance(db):
    from app.services.roles_definiciones import copiar_definicion, consultar_capacidades_rol, obtener_rol
    source=obtener_rol(db,actor_id=1,rol_id=2)
    assert source['origen']=='LEGACY' and consultar_capacidades_rol(db,actor_id=1,rol_id=2)
    clone=copiar_definicion(db,actor_id=1,origen_rol_id=2,codigo='COPIA',motivo='Copia vacía')
    assert clone['nombre']==source['nombre'] and clone['origen']=='PERSONALIZADO'
    assert consultar_capacidades_rol(db,actor_id=1,rol_id=clone['id'])==[]
    event=json.loads(sql(db,"SELECT detalle FROM auditoria WHERE entidad_id=:id AND entidad='ROL'",id=clone['id']).scalar_one())
    assert event['plantilla_origen_id']==2


@pytest.mark.parametrize('role_id',range(1,7))
def test_six_legacy_role_definitions_protected(db,role_id):
    from app.services.roles_definiciones import actualizar_rol,obtener_rol
    rol=obtener_rol(db,actor_id=1,rol_id=role_id)
    assert rol['origen']=='LEGACY'
    with pytest.raises(HTTPException) as exc:
        actualizar_rol(db,actor_id=1,rol_id=role_id,esperado_actualizado_en=datetime.fromisoformat(rol['actualizado_en']),motivo='No autorizado',activo=False)
    assert exc.value.status_code==403


def test_assigned_custom_definition_is_protected(db):
    from app.services.roles_definiciones import crear_rol,actualizar_rol
    with Session(bind=db.connection(),join_transaction_mode='create_savepoint') as other,other.begin():
        rol=crear_rol(other,actor_id=20,codigo='CONSULTA',nombre='Referencia sintética',motivo='Fixture')
        # Fixture only: prove a legacy reference is protected, not an assignment API.
        sql(other,"UPDATE usuarios SET rol_id=:id,rol='CONSULTA' WHERE id=21",id=rol['id'])
        with pytest.raises(HTTPException) as exc:
            actualizar_rol(other,actor_id=20,rol_id=rol['id'],esperado_actualizado_en=datetime.fromisoformat(rol['actualizado_en']),motivo='Prueba',activo=False)
        assert exc.value.status_code==403


@pytest.mark.parametrize('case',['missing_permission','revoked_permission','wrong_tenant_scope','inactive_actor','supplier','copy_without_read'])
def test_default_deny_and_management_scope(db,case):
    from app.services.roles_definiciones import crear_rol,copiar_definicion
    uid=7 if case=='missing_permission' else 6 if case=='supplier' else 1
    if case in {'revoked_permission','wrong_tenant_scope','copy_without_read'}:
        code='roles.ver' if case=='copy_without_read' else 'roles.crear'
        aid=sql(db,"SELECT ap.id FROM asignaciones_permiso ap JOIN permisos p ON p.id=ap.permiso_id WHERE ap.usuario_id=1 AND p.codigo=:code",code=code).scalar_one()
        if case=='wrong_tenant_scope':sql(db,"UPDATE alcances_permiso SET recurso_clave='2' WHERE asignacion_permiso_id=:id",id=aid)
        else:sql(db,'UPDATE asignaciones_permiso SET activo=false WHERE id=:id',id=aid)
    if case=='inactive_actor':sql(db,'UPDATE usuarios SET activo=false WHERE id=1')
    with pytest.raises(HTTPException) as exc:
        if case=='copy_without_read':copiar_definicion(db,actor_id=uid,origen_rol_id=2,codigo='COPIA',motivo='Prueba')
        else:crear_rol(db,actor_id=uid,codigo='CERRADO',nombre='No crear',motivo='Prueba')
    assert exc.value.status_code==403


def test_role_grant_can_authorize_definition_read_without_multiple_assignments(db):
    from app.services.roles_definiciones import listar_roles
    pid=sql(db,"SELECT id FROM permisos WHERE codigo='roles.ver'").scalar_one()
    aid=sql(db,"INSERT INTO asignaciones_permiso(rol_id,permiso_id,scope_mode,activo) VALUES(5,:p,'RESTRICTED',true) RETURNING id",p=pid).scalar_one()
    sql(db,"INSERT INTO alcances_permiso(asignacion_permiso_id,permiso_id,tipo_recurso,recurso_clave) VALUES(:a,:p,'tenant','1')",a=aid,p=pid)
    assert all(r['tenant_id']==1 for r in listar_roles(db,actor_id=7))


def test_postgresql_fk_and_legacy_check_remain(db):
    for statement in ["UPDATE usuarios SET rol='REVISOR_CUSTOM' WHERE id=1",'UPDATE usuarios SET rol_id=1 WHERE id=21',"INSERT INTO roles(tenant_id,codigo,nombre) VALUES(999999,'INVALID','Invalid')"]:
        with pytest.raises(IntegrityError):
            with db.begin_nested():sql(db,statement)


def test_definition_and_audit_rollback_together(db):
    before=digest(db,'roles');audit=digest(db,'auditoria')
    with db.begin_nested() as nested:
        crear(db,'TEMPORAL');nested.rollback()
    assert digest(db,'roles')==before and digest(db,'auditoria')==audit


def test_pdp_and_v1_session_unchanged_by_unassigned_definitions(db):
    from types import SimpleNamespace
    from app.services.permission import evaluar_permiso
    from app.services.auth import autenticar_usuario,obtener_usuario_sesion
    from app.core.security import crear_access_token,decodificar_access_token
    user=autenticar_usuario(db,'e1_1','synthetic-e1-password')
    dto=obtener_usuario_sesion(db,user).model_dump(mode='json')
    token,_=crear_access_token(user.id,user.username,user.rol)
    def decisions():
        result=[]
        for row in sql(db,'SELECT id,tenant_id,area_organizacional_id,rol_id,rol,activo FROM usuarios ORDER BY id').mappings():
            actor=SimpleNamespace(**row)
            def resolver(s,t,k):return s.scalar(text('SELECT id FROM tenants WHERE id=:id'),{'id':int(k)}) if t=='tenant' else None
            for tid in (1,2):
                d=evaluar_permiso(db,actor,'proyectos.ver',recurso_tipo='tenant',recurso_clave=tid,resolver_tenant_recurso=resolver)
                result.append((d.permitido,d.fuente,d.scope_mode,d.razon))
        return result
    before=decisions();rol=crear(db);actualizar(db,rol,activo=False)
    assert decisions()==before
    assert obtener_usuario_sesion(db,autenticar_usuario(db,'e1_1','synthetic-e1-password')).model_dump(mode='json')==dto
    assert decodificar_access_token(token)['sub']=='1'


def test_no_global_no_new_policy_or_d05_activation(db):
    from app.services import organizacion
    assert sql(db,"SELECT count(*) FROM asignaciones_permiso WHERE scope_mode='GLOBAL'").scalar_one()==0
    assert not organizacion.CAPACIDADES_OT_APROBADAS and not organizacion.CAPACIDADES_GESTION_APROBADAS
