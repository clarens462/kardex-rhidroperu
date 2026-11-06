"""SQLite query/creation contracts; real HTTP 401/403 use the V10 browser runner."""
import inspect
from types import SimpleNamespace
import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session
from app.api.usuarios import listar_areas_usuario
from app.services.usuario import _resolver_area_organizacional

@pytest.fixture
def ctx():
    engine=create_engine('sqlite://')
    with engine.begin() as connection:
        connection.execute(text('CREATE TABLE areas_organizacionales (id INTEGER PRIMARY KEY, tenant_id INTEGER, codigo TEXT, nombre TEXT, activo BOOLEAN)'))
        connection.execute(text("INSERT INTO areas_organizacionales VALUES (1,11,'ADM','Administración Alfa',1),(2,11,'ALM','Almacén Alfa',1),(3,22,'HSE','Seguridad Beta',1),(4,11,'OLD','Inactiva Alfa',0)"))
    with Session(engine) as db:
        yield db
        assert not db.new and not db.dirty and not db.deleted
    engine.dispose()

def test_uses_existing_account_creation_permission():
    guard=inspect.signature(listar_areas_usuario).parameters['usuario_actual'].default.dependency
    assert 'usuarios.crear' in inspect.getclosurevars(guard).nonlocals.values()

@pytest.mark.parametrize('tenant,ids',[(11,[1,2]),(22,[3])])
def test_only_active_areas_of_actor_tenant(ctx,tenant,ids):
    rows=listar_areas_usuario(ctx,SimpleNamespace(tenant_id=tenant))
    assert [row['id'] for row in rows]==ids
    assert all(set(row)=={'id','codigo','nombre'} for row in rows)

def test_request_cannot_choose_tenant():
    assert list(inspect.signature(listar_areas_usuario).parameters)==['db','usuario_actual']

def test_no_assigned_tenant_keeps_existing_409_contract(ctx):
    with pytest.raises(HTTPException) as failure:
        listar_areas_usuario(ctx,SimpleNamespace(tenant_id=None))
    assert failure.value.status_code==409

def test_empty_tenant_is_empty_catalogue(ctx):
    assert listar_areas_usuario(ctx,SimpleNamespace(tenant_id=33))==[]

@pytest.mark.parametrize('area',[3,4,999])
def test_creation_rejects_foreign_inactive_and_missing(ctx,area):
    with pytest.raises(HTTPException) as failure:
        _resolver_area_organizacional(ctx,tenant_id=11,area_organizacional_id=area)
    assert failure.value.status_code==422

def test_catalogue_choices_satisfy_existing_creation_resolver(ctx):
    for area in listar_areas_usuario(ctx,SimpleNamespace(tenant_id=11)):
        assert _resolver_area_organizacional(ctx,tenant_id=11,area_organizacional_id=area['id'])==area['id']
