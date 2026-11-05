"""Real service + SQLite persistence + official ORM scope; actor/audit adapters simulated.

No shared QA connection. Not a PostgreSQL/PDP end-to-end certification.
"""
from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app.models.proveedor import Proveedor, ProveedorCategoriaOferta
from app.schemas.compra import CompraProveedorCrear
from app.services import catalogos_compra as service
from app.services.proyecto_scope import configurar_scope_proyectos


@pytest.fixture
def isolated(monkeypatch):
    engine = create_engine('sqlite:///:memory:')
    # Disposable compatible table only; no migration and no application engine used.
    with engine.begin() as conn:
        conn.exec_driver_sql('CREATE TABLE proveedores (id INTEGER PRIMARY KEY, tenant_id BIGINT NOT NULL, razon_social VARCHAR(200) NOT NULL, ruc VARCHAR(11), detalle_oferta TEXT, estado VARCHAR(20) NOT NULL, creado_en DATETIME DEFAULT CURRENT_TIMESTAMP NOT NULL, actualizado_en DATETIME DEFAULT CURRENT_TIMESTAMP NOT NULL, UNIQUE(tenant_id,razon_social), UNIQUE(tenant_id,ruc), UNIQUE(tenant_id,id))')
    ProveedorCategoriaOferta.__table__.create(engine)
    monkeypatch.setattr(service, 'registrar_auditoria', lambda **kwargs: None)
    yield engine
    engine.dispose()


def bind(engine, monkeypatch, tenant, role='ADMIN'):
    actor = SimpleNamespace(id=tenant * 100, tenant_id=tenant)
    db = Session(engine)
    configurar_scope_proyectos(db, actor, role)
    def verified(actual_db, user_id, **kwargs):
        assert actual_db is db and user_id == actor.id
        assert kwargs == {'permiso_codigo': 'catalogos.proveedores.crear'}
        return actor
    monkeypatch.setattr(service, 'contexto_operativo_verificado', verified)
    return db, actor


@pytest.mark.parametrize('role', ['ADMIN','ALMACEN','HSE','CONTABILIDAD','CONSULTA','PROVEEDOR'])
def test_persistence_duplicate_and_tenant_scope(isolated, monkeypatch, role):
    for tenant in (1, 2):
        db, actor = bind(isolated, monkeypatch, tenant, role)
        with db:
            row = service.crear_proveedor_compra(db, CompraProveedorCrear(razon_social='  Proveedor   Sintético  ', ruc='12345678901'), actor.id)
            assert row.tenant_id == tenant and row.razon_social == 'Proveedor Sintético'
            db.commit()
    db, actor = bind(isolated, monkeypatch, 1, role)
    with db:
        rows = db.scalars(select(Proveedor)).all()
        assert len(rows) == 1 and rows[0].tenant_id == 1
        for datos in [CompraProveedorCrear(razon_social='proveedor sintético'), CompraProveedorCrear(razon_social='Otra razón social',ruc='12345678901')]:
            with pytest.raises(HTTPException) as exc:
                service.crear_proveedor_compra(db, datos, actor.id)
            assert exc.value.status_code == 409
        db.add(Proveedor(tenant_id=2, razon_social='Cruce denegado', estado='ACTIVO'))
        with pytest.raises(HTTPException) as exc:
            db.flush()
        assert exc.value.status_code == 403
        db.rollback()


@pytest.mark.parametrize('data', [dict(razon_social='A'),dict(razon_social='Valid',ruc='123'),dict(razon_social='Valid',ruc='abcdefghijk')])
def test_invalid_supplier_contract(data):
    with pytest.raises(ValidationError):
        CompraProveedorCrear(**data)


def test_service_failure_rolls_back(isolated, monkeypatch):
    db, actor = bind(isolated, monkeypatch, 1)
    def fail(**kwargs):
        raise RuntimeError('synthetic audit adapter failure')
    monkeypatch.setattr(service, 'registrar_auditoria', fail)
    with db:
        with pytest.raises(RuntimeError):
            service.crear_proveedor_compra(db, CompraProveedorCrear(razon_social='Rollback sintético'), actor.id)
        db.rollback()
        assert db.scalars(select(Proveedor)).all() == []
