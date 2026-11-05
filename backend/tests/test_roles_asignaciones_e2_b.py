"""Real E2-B PostgreSQL contracts. No shared DB, JWT conversion or public API."""
from datetime import timedelta
from contextlib import contextmanager
import os
import pytest
from fastapi import HTTPException
from sqlalchemy import text
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError

pytestmark=pytest.mark.skipif(os.getenv('KARDEX_E2_B_ISOLATED')!='1',reason='Guarded E2-B PostgreSQL required')


@pytest.fixture
def db():
    from app.database.connection import engine
    with engine.connect() as c:
        assert c.exec_driver_sql('SELECT current_database()').scalar_one()=='e2_b_fixture'
        assert c.exec_driver_sql('SELECT inet_server_port()').scalar_one()==int(os.environ['KARDEX_E2_B_PORT'])
        assert c.exec_driver_sql('SELECT system_identifier::text FROM pg_control_system()').scalar_one()==os.environ['KARDEX_E2_B_SERVER']
        c.rollback();tx=c.begin()
        try:
            with Session(bind=c) as s:yield s
        finally:tx.rollback()


def sql(db,statement,**params):return db.execute(text(statement),params)


@pytest.fixture
def clock(db,monkeypatch):
    from app.services import permission as pdp
    now=sql(db,'SELECT clock_timestamp()').scalar_one()
    monkeypatch.setattr(pdp,'_ahora_v2',lambda db:now)
    P=pdp.PoliticaPermisoV2
    policies={c:P(contextos=frozenset({'tenant'})) for c in ('roles.asignar','roles.revocar','roles.denegar')}
    policies.update({
        'e2b.ver':P(modulo='warehouse',delegable=True,contextos=frozenset({'proyecto'})),
        'e2b.aprobar':P(modulo='warehouse',delegable=True,requiere_personal=True,contextos=frozenset({'proyecto'})),
        'e2b.recurso':P(modulo='warehouse',delegable=True),
        'e2b.compuesto':P(modulo='warehouse',delegable=True,contextos=frozenset({'proyecto','almacen'})),
        'e2b.no_delegable':P(delegable=False,contextos=frozenset({'proyecto'})),
    })
    monkeypatch.setattr(pdp,'POLITICAS_ROLES_V2',policies)
    return now


@contextmanager
def session_for(db):
    with Session(bind=db.connection(),join_transaction_mode='create_savepoint') as s,s.begin():yield s


def decide(db,code='e2b.ver',uid=7,tenant=1,pair=('proyecto','101'),extra=()):
    from app.services.permission import evaluar_permiso_v2
    with session_for(db) as s:
        return evaluar_permiso_v2(s,usuario_id=uid,tenant_id=tenant,permiso_codigo=code,
            recurso_tipo=pair[0],recurso_clave=pair[1],recursos_adicionales=extra)


def assign(db,clock,role=1001,uid=7,actor=1,scopes=(('proyecto','101'),),start=None,end=None):
    from app.services.roles_asignaciones import asignar_rol
    with session_for(db) as s:
        row=asignar_rol(s,actor_id=actor,usuario_id=uid,rol_id=role,alcances=scopes,
            vigente_desde=clock if start is None else start,vigente_hasta=clock+timedelta(hours=1) if end is None else end,motivo='Synthetic E2-B')
        return row.id


def grant_user(db,uid,code,pairs):
    pid=sql(db,'SELECT id FROM permisos WHERE codigo=:c',c=code).scalar_one()
    aid=sql(db,"INSERT INTO asignaciones_permiso(permiso_id,usuario_id,scope_mode,activo) VALUES(:p,:u,'RESTRICTED',true) RETURNING id",p=pid,u=uid).scalar_one()
    for t,k in pairs:sql(db,'INSERT INTO alcances_permiso(asignacion_permiso_id,permiso_id,tipo_recurso,recurso_clave) VALUES(:a,:p,:t,:k)',a=aid,p=pid,t=t,k=k)


def deny(db,clock,code='e2b.ver',uid=7,role=None,start=None,end=None,pair=('proyecto','101')):
    from app.services.roles_asignaciones import denegar_permiso
    with session_for(db) as s:
        row=denegar_permiso(s,actor_id=1,usuario_id=uid,rol_id=role,permiso_codigo=code,
            recurso_tipo=pair[0],recurso_clave=pair[1],vigente_desde=clock if start is None else start,
            vigente_hasta=clock+timedelta(hours=1) if end is None else end,motivo='Synthetic DENY')
        return row.id


def test_two_roles_no_cartesian_operation_scope_mix(db,clock):
    assign(db,clock,1001,scopes=(('proyecto','101'),))
    assign(db,clock,1002,scopes=(('proyecto','102'),))
    assert decide(db).permitido
    assert not decide(db,'e2b.aprobar',pair=('proyecto','101')).permitido
    assert not decide(db,'e2b.aprobar',pair=('proyecto','102')).permitido
    grant_user(db,7,'e2b.aprobar',[('proyecto','102')])
    assert decide(db,'e2b.aprobar',pair=('proyecto','102')).permitido
    assert not decide(db,'e2b.aprobar',pair=('proyecto','101')).permitido
    assert sql(db,'SELECT count(*) FROM asignaciones_rol WHERE usuario_id=7').scalar_one()==2


def test_identity_two_tenants_roles_independent_no_session_switch(db,clock):
    from app.services.permission import evaluar_permiso_v2
    assign(db,clock)
    assign(db,clock,2001,uid=21,actor=20,scopes=(('proyecto','201'),))
    assert decide(db).permitido and decide(db,uid=21,tenant=2,pair=('proyecto','201')).permitido
    assert not decide(db,tenant=2).permitido
    with session_for(db) as s:
        assert evaluar_permiso_v2(s,usuario_id=7,tenant_id=1,permiso_codigo='e2b.ver',recurso_tipo='proyecto',recurso_clave=101).permitido
        assert not evaluar_permiso_v2(s,usuario_id=21,tenant_id=2,permiso_codigo='e2b.ver',recurso_tipo='proyecto',recurso_clave=201).permitido


@pytest.mark.parametrize('case',['role','membership','tenant','area','identity','identity_link','project','project_assignment','module','grant','scope','assignment'])
def test_effective_revocation_and_mandatory_contexts(db,clock,case):
    aid=assign(db,clock)
    statements={
        'role':'UPDATE roles SET activo=false WHERE id=1001',
        'membership':'UPDATE usuarios SET activo=false WHERE id=7',
        'tenant':'UPDATE tenants SET activo=false WHERE id=1',
        'area':'UPDATE areas_organizacionales SET activo=false WHERE id=1',
        'identity':'UPDATE identidades_acceso SET activo=false WHERE id=4001',
        'identity_link':'UPDATE usuarios SET identidad_vinculo_activo=false WHERE id=7',
        'project':"UPDATE proyectos SET estado='INACTIVO' WHERE id=101",
        'project_assignment':'UPDATE usuarios_proyectos SET activo=false WHERE usuario_id=7 AND proyecto_id=101',
        'module':'UPDATE tenant_modulos SET habilitado=false WHERE tenant_id=1',
        'grant':'UPDATE asignaciones_permiso SET activo=false WHERE rol_id=1001',
        'scope':'DELETE FROM alcances_asignacion_rol WHERE asignacion_rol_id=:id',
        'assignment':'UPDATE asignaciones_rol SET activo=false WHERE id=:id',
    }
    sql(db,statements[case],id=aid)
    assert not decide(db).permitido


@pytest.mark.parametrize('offset,expected',[(-1,False),(0,True),(1,True),(2,False),(3,False)])
def test_half_open_validity(db,clock,monkeypatch,offset,expected):
    from app.services import permission as pdp
    assign(db,clock,start=clock,end=clock+timedelta(seconds=2))
    monkeypatch.setattr(pdp,'_ahora_v2',lambda _:clock+timedelta(seconds=offset))
    assert decide(db).permitido is expected


def test_user_deny_over_all_role_and_personal_allow(db,clock):
    assign(db,clock)
    grant_user(db,7,'e2b.ver',[('proyecto','101')])
    did=deny(db,clock)
    assert decide(db).razon=='V2_EXPLICIT_DENY'
    from app.services.roles_asignaciones import revocar_denegacion
    with session_for(db) as s:revocar_denegacion(s,actor_id=1,denegacion_id=did,motivo='Authorized restoration')
    assert decide(db).permitido


def test_role_deny_applies_across_other_role_allow_only_in_scope(db,clock):
    assign(db,clock)
    assign(db,clock,1003,scopes=(('proyecto','101'),))
    deny(db,clock,uid=None,role=1003)
    assert decide(db).razon=='V2_EXPLICIT_DENY'
    assert not decide(db,pair=('proyecto','102')).permitido


@pytest.mark.parametrize('delta,denied',[(0,True),(1,True),(2,False)])
def test_deny_expiration_boundaries(db,clock,monkeypatch,delta,denied):
    from app.services import permission as pdp
    assign(db,clock)
    deny(db,clock,end=clock+timedelta(seconds=2))
    monkeypatch.setattr(pdp,'_ahora_v2',lambda _:clock+timedelta(seconds=delta))
    assert (not decide(db).permitido) is denied


@pytest.mark.parametrize('pair',[('area','1'),('subunidad','301'),('almacen','501'),('empresa','1'),('usuario','7')])
def test_typed_resource_scopes(db,clock,pair):
    assign(db,clock,1003,scopes=(pair,))
    assert decide(db,'e2b.recurso',pair=pair).permitido


def test_compound_context_requires_single_assignment_and_grant(db,clock):
    # Same role, separate assignments: cannot mix project scope and warehouse scope.
    with pytest.raises(HTTPException):assign(db,clock,1005,scopes=(('proyecto','101'),))
    for i,t,k in [(99001,'proyecto','101'),(99002,'almacen','501')]:
        sql(db,'INSERT INTO asignaciones_rol(id,tenant_id,usuario_id,rol_id,otorgado_por_usuario_id,vigente_desde) VALUES(:i,1,7,1005,1,:s)',i=i,s=clock)
        sql(db,'INSERT INTO alcances_asignacion_rol VALUES(:i,1,:t,:k)',i=i,t=t,k=k)
    assert not decide(db,'e2b.compuesto',extra=(('almacen','501'),)).permitido
    assign(db,clock,1005,scopes=(('proyecto','101'),('almacen','501')))
    assert decide(db,'e2b.compuesto',extra=(('almacen','501'),)).permitido
    assert not decide(db,'e2b.compuesto').permitido


@pytest.mark.parametrize('case',['foreign_user','foreign_role','inactive_role','no_admin','self','nondelegable','excess_scope','empty_scope','foreign_resource'])
def test_assignment_delegation_safety(db,clock,case):
    kwargs={}
    if case=='foreign_user':kwargs['uid']=21
    if case=='foreign_role':kwargs['role']=2001
    if case=='inactive_role':sql(db,'UPDATE roles SET activo=false WHERE id=1001')
    if case=='no_admin':kwargs.update(actor=2,uid=7)
    if case=='self':kwargs['uid']=1
    if case=='nondelegable':kwargs['role']=1004
    if case=='excess_scope':sql(db,"DELETE FROM alcances_permiso WHERE tipo_recurso='proyecto' AND recurso_clave='101' AND asignacion_permiso_id IN (SELECT ap.id FROM asignaciones_permiso ap JOIN permisos p ON p.id=ap.permiso_id WHERE usuario_id=1 AND p.codigo='e2b.ver')")
    if case=='empty_scope':kwargs['scopes']=()
    if case=='foreign_resource':kwargs['scopes']=(('proyecto','201'),)
    with pytest.raises(HTTPException):assign(db,clock,**kwargs)
    assert sql(db,'SELECT count(*) FROM asignaciones_rol').scalar_one()==0


def test_delegation_cannot_outlive_source_role_assignment(db,clock):
    sql(db,"UPDATE asignaciones_permiso SET activo=false WHERE usuario_id=1 AND permiso_id=(SELECT id FROM permisos WHERE codigo='e2b.ver')")
    sql(db,"INSERT INTO asignaciones_rol(id,tenant_id,usuario_id,rol_id,otorgado_por_usuario_id,vigente_desde,vigente_hasta) VALUES(99001,1,1,1001,1,:s,:e)",s=clock,e=clock+timedelta(minutes=5))
    sql(db,"INSERT INTO alcances_asignacion_rol VALUES(99001,1,'proyecto','101')")
    with pytest.raises(HTTPException):assign(db,clock,end=clock+timedelta(hours=1))
    assign(db,clock,end=clock+timedelta(minutes=5))
    assert decide(db).permitido


def test_delegation_does_not_join_disjoint_actor_proofs(db,clock):
    sql(db,"UPDATE asignaciones_permiso SET activo=false WHERE usuario_id=1 AND permiso_id=(SELECT id FROM permisos WHERE codigo='e2b.compuesto')")
    for i,p,w in [(99001,'101','501'),(99002,'102','502')]:
        sql(db,'INSERT INTO asignaciones_rol(id,tenant_id,usuario_id,rol_id,otorgado_por_usuario_id,vigente_desde) VALUES(:i,1,1,1005,1,:s)',i=i,s=clock)
        for t,k in [('proyecto',p),('almacen',w)]:sql(db,'INSERT INTO alcances_asignacion_rol VALUES(:i,1,:t,:k)',i=i,t=t,k=k)
    with pytest.raises(HTTPException):assign(db,clock,1005,scopes=(('proyecto','101'),('proyecto','102'),('almacen','501'),('almacen','502')))


def test_revocation_audit_and_definition_guard(db,clock):
    from app.services.roles_asignaciones import revocar_asignacion
    from app.services.roles_definiciones import actualizar_rol,obtener_rol
    aid=assign(db,clock)
    with session_for(db) as s:
        role=obtener_rol(s,actor_id=1,rol_id=1001)
        from datetime import datetime
        with pytest.raises(HTTPException):actualizar_rol(s,actor_id=1,rol_id=1001,esperado_actualizado_en=datetime.fromisoformat(role['actualizado_en']),motivo='Must not bypass B',activo=False)
    with session_for(db) as s:revocar_asignacion(s,actor_id=1,asignacion_id=aid,motivo='Revoke access')
    assert not decide(db).permitido
    assert sql(db,"SELECT count(*) FROM auditoria WHERE accion='ASIGNAR_ROL'").scalar_one()==1
    assert sql(db,"SELECT count(*) FROM auditoria WHERE accion='REVOCAR_ASIGNACION_ROL'").scalar_one()==1
    assert sql(db,'SELECT otorgado_por_usuario_id FROM asignaciones_rol WHERE id=:id',id=aid).scalar_one()==1


def test_restrictive_role_revocation_requires_restoration_authority(db,clock):
    from app.services.roles_asignaciones import revocar_asignacion
    aid=assign(db,clock,1003)
    assign(db,clock,1001)
    deny(db,clock,uid=None,role=1003)
    sql(db,"UPDATE asignaciones_permiso SET activo=false WHERE usuario_id=1 AND permiso_id=(SELECT id FROM permisos WHERE codigo='e2b.ver')")
    with session_for(db) as s:
        with pytest.raises(HTTPException):revocar_asignacion(s,actor_id=1,asignacion_id=aid,motivo='Cannot restore')
    assert decide(db).razon=='V2_EXPLICIT_DENY'


@pytest.mark.parametrize('statement',[
    "INSERT INTO asignaciones_rol(tenant_id,usuario_id,rol_id,otorgado_por_usuario_id,vigente_desde) VALUES(1,21,1001,1,:s)",
    "INSERT INTO asignaciones_rol(tenant_id,usuario_id,rol_id,otorgado_por_usuario_id,vigente_desde) VALUES(1,7,2001,1,:s)",
    "INSERT INTO asignaciones_rol(tenant_id,usuario_id,rol_id,otorgado_por_usuario_id,vigente_desde) VALUES(1,7,1001,20,:s)",
    "INSERT INTO asignaciones_rol(tenant_id,usuario_id,rol_id,otorgado_por_usuario_id,vigente_desde,vigente_hasta) VALUES(1,7,1001,1,:s,:s)",
    "INSERT INTO alcances_asignacion_rol VALUES(:id,2,'proyecto','101')",
    "INSERT INTO alcances_asignacion_rol VALUES(:id,1,'GLOBAL','101')",
    "INSERT INTO denegaciones_permiso(tenant_id,usuario_id,rol_id,permiso_id,tipo_recurso,recurso_clave,otorgado_por_usuario_id,vigente_desde) VALUES(1,7,1001,:p,'proyecto','101',1,:s)",
    "INSERT INTO denegaciones_permiso(tenant_id,usuario_id,permiso_id,tipo_recurso,recurso_clave,otorgado_por_usuario_id,vigente_desde) VALUES(1,21,:p,'proyecto','101',1,:s)",
])
def test_sql_integrity(db,clock,statement):
    aid=assign(db,clock);pid=sql(db,"SELECT id FROM permisos WHERE codigo='e2b.ver'").scalar_one()
    with pytest.raises(IntegrityError):
        with db.begin_nested():sql(db,statement,id=aid,p=pid,s=clock)


def test_tampered_polymorphic_scope_fails_ownership(db,clock):
    aid=assign(db,clock)
    sql(db,"UPDATE alcances_asignacion_rol SET recurso_clave='201' WHERE asignacion_rol_id=:id",id=aid)
    assert not decide(db,pair=('proyecto','201')).permitido


def test_default_policy_closed_and_v1_unchanged(db,clock,monkeypatch):
    from app.services import permission as pdp
    from app.services.auth import autenticar_usuario,obtener_usuario_sesion
    from app.core.security import crear_access_token,decodificar_access_token
    with session_for(db) as s:
        user=autenticar_usuario(s,'e1_7','synthetic-e1-password');before=obtener_usuario_sesion(s,user).model_dump(mode='json')
        token,_=crear_access_token(user.id,user.username,user.rol)
    assign(db,clock)
    with session_for(db) as s:
        after=obtener_usuario_sesion(s,autenticar_usuario(s,'e1_7','synthetic-e1-password')).model_dump(mode='json')
        assert after==before and decodificar_access_token(token)['rol']=='CONSULTA'
    monkeypatch.setattr(pdp,'POLITICAS_ROLES_V2',{})
    assert decide(db).razon=='V2_POLICY_UNAPPROVED'
    assert sql(db,"SELECT count(*) FROM asignaciones_permiso WHERE scope_mode='GLOBAL'").scalar_one()==0


def test_user_deny_with_text_principal_ids(db,clock):
    assign(db,clock);deny(db,clock)
    assert decide(db,uid='7',tenant='1').razon=='V2_EXPLICIT_DENY'


def test_text_id_cannot_self_assign(db,clock):
    with pytest.raises(HTTPException) as error:assign(db,clock,uid='1')
    assert error.value.status_code==403


@pytest.mark.parametrize('uid,tenant',[(True,1),(7,True),(7.0,1),(7,1.0)])
def test_noncanonical_principal_types_denied(db,clock,uid,tenant):
    assign(db,clock)
    assert not decide(db,uid=uid,tenant=tenant).permitido
