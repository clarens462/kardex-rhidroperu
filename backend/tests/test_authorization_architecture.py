"""Owner-approved 2026-10-13 identity and project resource contracts.

Real PostgreSQL transactions, rolled back; no historical assignments invented.
"""
from types import SimpleNamespace
from datetime import date

import pytest
from fastapi import HTTPException
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session, aliased

from app.database.connection import engine
from app.models.proyecto import Proyecto
from app.models.usuario_proyecto import UsuarioProyecto
from app.models.movimiento import Movimiento
from app.services.permission import resolver_rol_efectivo
from app.services.proyecto_scope import configurar_scope_proyectos, proyectos_visibles


@pytest.fixture
def resources():
    with engine.connect() as conn:
        tx = conn.begin()
        db = Session(bind=conn, autoflush=False, expire_on_commit=False)
        try:
            owner = conn.execute(text("SELECT id FROM tenants WHERE codigo='RHIDROPERU' AND activo")).scalar_one()
            conn.execute(text("INSERT INTO tenants(id,codigo,nombre,activo) VALUES (-94001,'AUTH_TEST_OTHER','Independent company',TRUE)"))
            conn.execute(text("INSERT INTO areas_organizacionales(id,tenant_id,codigo,nombre,activo) VALUES (-94002,-94001,'AUTH_TEST','Independent area',TRUE)"))
            conn.execute(text("INSERT INTO roles(id,tenant_id,codigo,nombre,activo) VALUES (-94003,-94001,'ADMIN','Administrator',TRUE)"))
            role = conn.execute(text("SELECT id FROM roles WHERE tenant_id=:tenant AND codigo='CONSULTA' AND activo"),dict(tenant=owner)).scalar_one()
            area = conn.execute(text('SELECT min(id) FROM areas_organizacionales WHERE tenant_id=:tenant AND activo'),dict(tenant=owner)).scalar_one()
            conn.execute(text("INSERT INTO usuarios(id,username,nombre,password_hash,rol,rol_id,tenant_id,area_organizacional_id,activo) VALUES (-94004,'auth_scope_fixture','Scope fixture','not-a-password','CONSULTA',:role,:tenant,:area,TRUE)"),dict(role=role,tenant=owner,area=area))
            for key, tenant in ((-94011,owner),(-94012,owner),(-94013,-94001)):
                conn.execute(Proyecto.__table__.insert().values(id=key,nombre='AUTH_SCOPE_'+str(key),estado='ACTIVO',tenant_id=tenant))
            conn.execute(UsuarioProyecto.__table__.insert(),[dict(usuario_id=-94004,proyecto_id=k,tenant_id=owner,activo=True) for k in (-94011,-94012)])
            user = SimpleNamespace(id=-94004,rol='CONSULTA',rol_id=role,tenant_id=owner,area_organizacional_id=area,activo=True)
            foreign_admin = SimpleNamespace(id=-94005,rol='ADMIN',rol_id=-94003,tenant_id=-94001,area_organizacional_id=-94002,activo=True)
            conn.execute(text("INSERT INTO usuarios(id,username,nombre,password_hash,rol,rol_id,tenant_id,area_organizacional_id,activo) VALUES (-94005,'auth_scope_other_admin','Other admin','not-a-password','ADMIN',-94003,-94001,-94002,TRUE)"))
            yield db, user, foreign_admin
        finally:
            db.close()
            if tx.is_active: tx.rollback()


@pytest.mark.parametrize('role', ['CONSULTA','ALMACEN','HSE','CONTABILIDAD','ADMIN'])
def test_project_membership_intersects_tenant_even_for_global_capability(resources, role):
    db, user, _ = resources
    # The capability/role gate is independent; test its resource intersection.
    configurar_scope_proyectos(db,user,role)
    ids = set(db.scalars(select(Proyecto.id)).all())
    assert -94013 not in ids
    assert {-94011,-94012}.issubset(ids)
    if role!='ADMIN': assert ids=={-94011,-94012}


def test_foreign_admin_sees_only_own_company(resources):
    db, _, user = resources
    configurar_scope_proyectos(db,user,resolver_rol_efectivo(db,user))
    assert db.scalars(select(Proyecto.id)).all()==[-94013]
    assert db.get(Proyecto,-94011) is None


def test_revocation_and_no_assignment_never_fallback_to_all(resources):
    db,user,_=resources
    configurar_scope_proyectos(db,user,'CONSULTA')
    db.execute(UsuarioProyecto.__table__.update().where(UsuarioProyecto.usuario_id==user.id).values(activo=False))
    assert db.scalars(select(Proyecto.id)).all()==[]
    assert db.get(Proyecto,-94011) is None


def test_alias_column_count_and_direct_id_cannot_bypass_project_scope(resources):
    db,user,_=resources
    configurar_scope_proyectos(db,user,'CONSULTA')
    p=aliased(Proyecto)
    assert set(db.scalars(select(p.id)).all())=={-94011,-94012}
    assert db.scalar(select(func.count()).select_from(Proyecto))==2
    assert db.scalar(select(Proyecto.nombre).where(Proyecto.id==-94013)) is None
    assert db.get(Proyecto,-94013) is None


def test_movement_reference_and_count_filtered_and_foreign_write_denied(resources):
    db,user,_=resources
    warehouse=db.scalar(text('SELECT min(id) FROM almacenes'))
    assert warehouse is not None
    for key,project in ((-94021,-94011),(-94022,-94013)):
        db.execute(Movimiento.__table__.insert().values(id=key,tipo='ENTREGA',fecha=date(2026,10,13),almacen_id=warehouse,proyecto_id=project,estado='CONFIRMADO',origen='SISTEMA'))
    configurar_scope_proyectos(db,user,'CONSULTA')
    assert set(db.scalars(select(Movimiento.id).where(Movimiento.id.in_([-94021,-94022]))))=={-94021}
    assert db.get(Movimiento,-94022) is None
    obj=db.get(Movimiento,-94021)
    obj.proyecto_id=-94013
    with pytest.raises(HTTPException) as denied: db.flush()
    assert denied.value.status_code==403


def test_scope_session_cannot_switch_principal_or_reuse_prefetched_resources(resources):
    db,user,other=resources
    configurar_scope_proyectos(db,user,'CONSULTA')
    with pytest.raises(HTTPException): configurar_scope_proyectos(db,other,'ADMIN')


def test_project_owner_cannot_be_changed_by_loaded_record(resources):
    db,user,_=resources
    configurar_scope_proyectos(db,user,'CONSULTA')
    obj=db.get(Proyecto,-94011)
    obj.tenant_id=-94001
    with pytest.raises(HTTPException): db.flush()


def test_provider_direct_global_grants_cannot_enter_internal_permission_operations(resources):
    from app.core.dependencies import requerir_permiso
    from app.models.usuario import Usuario
    from app.services.permission import evaluar_permiso
    db,_,_=resources
    provider=db.scalar(select(Usuario).where(Usuario.username=='alfaco_test'))
    assert provider is not None and provider.activo
    codes=db.execute(text('SELECT id,codigo FROM permisos WHERE activo ORDER BY codigo')).all()
    for index,(permission,code) in enumerate(codes):
        db.execute(text("INSERT INTO asignaciones_permiso(id,permiso_id,usuario_id,scope_mode,activo) VALUES (:id,:permission,:user,'GLOBAL',TRUE)"),dict(id=-97000-index,permission=permission,user=provider.id))
        # Engine remains additive. The operation boundary rejects the external
        # role independently, preserving legitimate internal direct grants.
        assert evaluar_permiso(db,provider,code).permitido
        with pytest.raises(HTTPException) as error:
            requerir_permiso(code)(db=db,usuario=provider)
        assert error.value.status_code==403


def test_inherited_project_child_fk_scope_and_bulk_orm_update(resources):
    from app.models.movimiento import MovimientoDetalle
    from app.models.producto import Producto
    from sqlalchemy import update
    db,user,_=resources
    warehouse=db.scalar(text('SELECT min(id) FROM almacenes'))
    db.execute(Producto.__table__.insert().values(id=-94030,codigo='AUTH_SCOPE_PRODUCT',descripcion='Synthetic scope proof',unidad='UND',activo=True))
    for key,project in ((-94021,-94011),(-94022,-94013)):
        db.execute(Movimiento.__table__.insert().values(id=key,tipo='ENTREGA',fecha=date(2026,10,13),almacen_id=warehouse,proyecto_id=project,estado='CONFIRMADO',origen='SISTEMA'))
        db.execute(MovimientoDetalle.__table__.insert().values(id=key,movimiento_id=key,producto_id=-94030,cantidad=1,descripcion_snapshot='Synthetic',unidad_snapshot='UND'))
    configurar_scope_proyectos(db,user,'CONSULTA')
    assert db.get(MovimientoDetalle,-94022) is None
    assert set(db.scalars(select(MovimientoDetalle.id).where(MovimientoDetalle.id.in_([-94021,-94022]))))=={-94021}
    changed=db.execute(update(MovimientoDetalle).where(MovimientoDetalle.id==-94022).values(descripcion_snapshot='FORBIDDEN'))
    assert changed.rowcount==0
    detail=db.get(MovimientoDetalle,-94021)
    detail.descripcion_snapshot='ALLOWED_OWN_PROJECT_UPDATE'
    db.flush()
    assert detail.movimiento_id==-94021
    with pytest.raises(HTTPException):
        db.execute(update(MovimientoDetalle).where(MovimientoDetalle.id==-94021).values(movimiento_id=-94022))
    detail.movimiento_id=-94022
    with pytest.raises(HTTPException): db.flush()


# ASGI transport adapted from get-resolution-20261013/proof.py::request.
# No httpx/new dependency; real auth, FastAPI parsing, router and PostgreSQL.
def http(resources, *, user_id=None, method='GET', path='/api/proyectos', query=b'', body=None, full_app=False):
    import asyncio
    import json
    from fastapi import FastAPI
    from app.api.proyectos import router
    from app.api.reportes import router as report_router
    from app.database.connection import get_db
    from app.core.security import crear_access_token
    db,_,_=resources
    app=FastAPI(); app.include_router(router); app.include_router(report_router)
    if full_app:
        from app.main import app
    def session():
        with Session(bind=db.bind,autoflush=False,expire_on_commit=False,join_transaction_mode='create_savepoint') as request_db:
            yield request_db
    app.dependency_overrides[get_db]=session
    headers=[(b'content-type',b'application/json')]
    if user_id is not None:
        token,_=crear_access_token(user_id,'authorization-test','JWT_ROLE_IS_NOT_AUTHORITY')
        headers.append((b'authorization',('Bearer '+token).encode()))
    async def request():
        messages=[]; sent=False
        async def receive():
            nonlocal sent
            if not sent:
                sent=True
                return dict(type='http.request',body=json.dumps(body).encode() if body is not None else b'',more_body=False)
            return dict(type='http.disconnect')
        async def send(message): messages.append(message)
        await app(dict(type='http',asgi=dict(version='3.0',spec_version='2.3'),http_version='1.1',method=method,scheme='http',path=path,raw_path=path.encode(),query_string=query,headers=headers,client=('127.0.0.1',12345),server=('testserver',80),root_path=''),receive,send)
        starts=[x for x in messages if x['type']=='http.response.start']; assert len(starts)==1
        return starts[0]['status'],json.loads(b''.join(x.get('body',b'') for x in messages if x['type']=='http.response.body'))
    return asyncio.run(request())


def test_every_unisolated_get_and_mutation_route_rejects_other_company_even_with_direct_grants(resources):
    import re
    from app.main import app
    from fastapi.routing import iter_route_contexts
    from app.services.permission import evaluar_permiso
    db,_,other=resources
    codes=db.execute(text('SELECT id,codigo FROM permisos WHERE activo ORDER BY codigo')).all()
    for index,(permission,code) in enumerate(codes):
        db.execute(text("INSERT INTO asignaciones_permiso(id,permiso_id,usuario_id,scope_mode,activo) VALUES (:id,:permission,:user,'GLOBAL',TRUE)"),dict(id=-98100-index,permission=permission,user=other.id))
        assert evaluar_permiso(db,other,code).permitido
    tested=[]
    previous=dict(app.dependency_overrides)
    try:
        for ctx in iter_route_contexts(app.routes):
            module=getattr(ctx.endpoint,'__module__','')
            if not module.startswith('app.api.') or module in {'app.api.auth','app.api.usuarios','app.api.proyectos'}:
                continue
            path=re.sub(r'\{[^}]+\}','1',ctx.path)
            for method in sorted(ctx.methods-{'OPTIONS','HEAD'}):
                status,_=http(resources,user_id=other.id,method=method,path=path,full_app=True)
                assert status==403,(ctx.path,method,status)
                tested.append((ctx.path,method))
        assert len(tested)>130 and any(method!='GET' for _,method in tested)
    finally:
        app.dependency_overrides.clear(); app.dependency_overrides.update(previous)


def test_http_admin_and_assigned_user_resource_visibility(resources):
    db,user,other=resources
    status,data=http(resources,user_id=user.id)
    assert status==200 and {p['id'] for p in data}=={-94011,-94012}
    # Synthetic company has no project read grant: ADMIN is not a bypass.
    assert http(resources,user_id=other.id)[0]==403
    permission=db.scalar(text("SELECT id FROM permisos WHERE codigo='proyectos.ver'"))
    db.execute(text("INSERT INTO asignaciones_permiso(id,rol_id,permiso_id,scope_mode,activo) VALUES (-97501,:role,:permission,'GLOBAL',TRUE)"),dict(role=other.rol_id,permission=permission))
    status,data=http(resources,user_id=other.id)
    assert status==200 and {p['id'] for p in data}=={-94013}
    assert http(resources,user_id=user.id,query=b'tenant_id=-94001')[1]==http(resources,user_id=user.id)[1]


def test_http_revoked_assignment_and_no_assignments_return_empty(resources):
    db,user,_=resources
    db.execute(UsuarioProyecto.__table__.update().where(UsuarioProyecto.usuario_id==user.id).values(activo=False))
    assert http(resources,user_id=user.id)==(200,[])


@pytest.mark.parametrize('cause',['permission','grant','tenant','area','identity','user'])
def test_http_approved_security_denials_and_validation_precedence(resources,cause):
    db,user,_=resources
    if cause=='permission': db.execute(text("UPDATE permisos SET activo=FALSE WHERE codigo='proyectos.ver'"))
    elif cause=='grant': db.execute(text("UPDATE asignaciones_permiso SET activo=FALSE WHERE rol_id=:role AND permiso_id=(SELECT id FROM permisos WHERE codigo='proyectos.ver')"),dict(role=user.rol_id))
    elif cause=='tenant': db.execute(text('UPDATE tenants SET activo=FALSE WHERE id=:id'),dict(id=user.tenant_id))
    elif cause=='area': db.execute(text('UPDATE areas_organizacionales SET activo=FALSE WHERE id=:id'),dict(id=user.area_organizacional_id))
    elif cause=='identity': db.execute(text("UPDATE usuarios SET rol_id=(SELECT id FROM roles WHERE tenant_id=:tenant AND codigo='ADMIN') WHERE id=:id"),dict(id=user.id,tenant=user.tenant_id))
    else: db.execute(text('UPDATE usuarios SET activo=FALSE WHERE id=:id'),dict(id=user.id))
    assert http(resources,user_id=user.id)[0]==403
    status,body=http(resources,user_id=user.id,query=b'buscar='+b'x'*101)
    assert status==(422 if cause in ('permission','grant') else 403)
    if status==422:
        assert len(body['detail'])==1 and body['detail'][0]['loc']==['query','buscar']


def test_http_anonymous_and_invalid_query_contract(resources):
    _,user,_=resources
    assert http(resources)[0]==401
    assert http(resources,user_id=user.id,query=b'buscar='+b'x'*101)[0]==422
    assert http(resources,user_id=user.id,query=b'solo_activos=invalid')[0]==422


def test_http_provider_direct_grant_cannot_bypass_project_role_boundary(resources):
    db,_,_=resources
    provider=db.scalar(text("SELECT id FROM usuarios WHERE username='alfaco_test'"))
    db.execute(text("INSERT INTO asignaciones_permiso(id,usuario_id,permiso_id,scope_mode,activo) VALUES (-97502,:user,(SELECT id FROM permisos WHERE codigo='proyectos.ver'),'GLOBAL',TRUE)"),dict(user=provider))
    assert http(resources,user_id=provider)[0]==403
    # Preserve role rejection before invalid query even with a direct grant.
    assert http(resources,user_id=provider,query=b'buscar='+b'x'*101)[0]==403


def test_report_catalog_cannot_bypass_assignments_and_unisolated_modules_deny_new_tenants(resources):
    from app.services.permission import evaluar_permiso
    db,user,other=resources
    status,data=http(resources,user_id=user.id,path='/api/reportes/inventario/catalogos')
    assert status==200 and {p['id'] for p in data['proyectos']}=={-94011,-94012}
    permission=db.scalar(text("SELECT id FROM permisos WHERE codigo='inventario.catalogos.ver'"))
    db.execute(text("INSERT INTO asignaciones_permiso(id,rol_id,permiso_id,scope_mode,activo) VALUES (-97503,:role,:permission,'GLOBAL',TRUE)"),dict(role=other.rol_id,permission=permission))
    assert evaluar_permiso(db,other,'inventario.catalogos.ver').permitido
    status,data=http(resources,user_id=other.id,path='/api/reportes/inventario/catalogos')
    assert status==403 and 'aislamiento empresarial' in data['detail']


def test_http_project_mutation_by_foreign_id_is_denied_without_write(resources):
    db,user,other=resources
    role=db.scalar(text("SELECT id FROM roles WHERE tenant_id=:tenant AND codigo='ALMACEN'"),dict(tenant=user.tenant_id))
    db.execute(text("UPDATE usuarios SET rol='ALMACEN',rol_id=:role WHERE id=:id"),dict(role=role,id=user.id))
    assert http(resources,user_id=user.id,method='PATCH',path='/api/proyectos/-94013',body=dict(nombre='MUST NOT CHANGE'))[0]==404
    assert db.scalar(select(Proyecto.nombre).where(Proyecto.id==-94013))=='AUTH_SCOPE_-94013'
    assert http(resources,user_id=user.id,method='PATCH',path='/api/proyectos/-94011',body=dict(nombre='AUTH_SCOPE_RENAMED'))[0]==200


def test_admin_configures_and_revokes_membership_atomically_without_role_change(resources):
    db,user,_=resources
    admin=db.scalar(text("SELECT id FROM usuarios WHERE username='admin'"))
    data=dict(activo=False)
    path='/api/proyectos/-94011/usuarios/'+str(user.id)
    assert http(resources,user_id=user.id,method='PUT',path=path,body=data)[0]==403
    assert http(resources,user_id=admin,method='PUT',path=path,body=data)[0]==200
    assert {p['id'] for p in http(resources,user_id=user.id)[1]}=={-94012}
    assert db.scalar(text('SELECT rol FROM usuarios WHERE id=:id'),dict(id=user.id))=='CONSULTA'
    assert http(resources,user_id=admin,method='PUT',path=path,body=dict(activo=True))[0]==200
    assert len(http(resources,user_id=user.id)[1])==2
    assert db.scalar(text('SELECT count(*) FROM usuarios_proyectos WHERE usuario_id=:id AND proyecto_id=-94011'),dict(id=user.id))==1
    assert http(resources,user_id=admin,method='PUT',path='/api/proyectos/-94013/usuarios/'+str(user.id),body=dict(activo=True))[0]==404
    assert http(resources,user_id=admin,path='/api/proyectos/asignaciones')[0]==200
