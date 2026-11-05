"""Execute reviewed source functions without importing app/settings or any DB.

Dependency unit tests use a controlled PDP/identity double. Handler predicates
execute against SQLite memory tables. This is not a PostgreSQL/ASGI certificate.
"""
import ast
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi import Depends, HTTPException
from sqlalchemy import Column, Integer, String, Boolean, ForeignKey, create_engine, select, or_
from sqlalchemy.orm import declarative_base, Session

ROOT = Path(__file__).resolve().parents[2]
ROLES = ('ADMIN', 'ALMACEN', 'CONSULTA', 'CONTABILIDAD', 'HSE', 'PROVEEDOR')


def load(relative, names, namespace):
    tree = ast.parse((ROOT / relative).read_text(encoding='utf-8-sig'))
    nodes = [ast.ImportFrom(module='__future__', names=[ast.alias(name='annotations')], level=0)]
    for node in tree.body:
        if isinstance(node, ast.FunctionDef) and node.name in names:
            node.decorator_list = []
            nodes.append(node)
    assert len(nodes) == len(names) + 1
    exec(compile(ast.fix_missing_locations(ast.Module(body=nodes, type_ignores=[])), relative, 'exec'), namespace)
    return namespace


@pytest.mark.parametrize('role', ROLES)
@pytest.mark.parametrize('granted', (False, True))
def test_real_permission_dependency_keeps_internal_role_and_revocation_boundary(role, granted):
    def resolver(db, user):
        if not user.activo:
            raise ValueError('inactive')
        return user.rol
    ns = dict(Depends=Depends, HTTPException=HTTPException, get_db=lambda: None,
              obtener_usuario_actual=lambda: None, resolver_rol_efectivo=resolver,
              tiene_permiso=lambda **kwargs: granted, contexto_permiso_catalogo=lambda *args: {})
    load('backend/app/core/dependencies.py', ('requerir_permiso', 'requerir_roles'), ns)
    user = SimpleNamespace(rol=role, activo=True, tenant_id=1)
    for permission in ('proyectos.ver', 'empresas.crear', 'empresas.editar', 'empresas.estado.editar', 'historial.ver'):
        # Includes the purchase route's uncomposed dependency and the six
        # composed routes. Explicit grants cannot admit PROVEEDOR.
        for bound in (None, ROLES[:-1]):
            dependency = ns['requerir_permiso'](permission, roles_permitidos=bound)
            def invoke():
                if bound is None:
                    return dependency(db=None, usuario=user)
                frontier = dependency.__defaults__[-1].dependency
                principal = frontier(db=None, usuario=user)
                return dependency(request=None, db=None, usuario=principal)
            if granted and role != 'PROVEEDOR':
                assert invoke() is user
            else:
                with pytest.raises(HTTPException) as error:
                    invoke()
                assert error.value.status_code == 403


def test_real_company_list_and_write_lookup_use_authenticated_tenant():
    base = declarative_base()
    class Company(base):
        __tablename__ = 'companies'
        id = Column(Integer, primary_key=True)
        tenant_id = Column(Integer)
        nombre = Column(String)
        activo = Column(Boolean)
    engine = create_engine('sqlite:///:memory:')
    base.metadata.create_all(engine)
    actor = SimpleNamespace(id=7, tenant_id=1)
    ns = dict(select=select, Depends=lambda *args: None, Query=lambda *args: None,
              get_db=lambda: None, requerir_permiso=lambda *args, **kwargs: None,
              LECTORES=ROLES[:-1], EmpresaGestionada=Company, HTTPException=HTTPException,
              contexto_operativo_verificado=lambda *args, **kwargs: actor)
    load('backend/app/api/empresas_gestionadas.py', ('listar_empresas',), ns)
    load('backend/app/services/empresa_gestionada.py', ('guardar_empresa',), ns)
    with Session(engine) as db:
        db.add_all([Company(id=1, tenant_id=1, nombre='own', activo=True),
                    Company(id=2, tenant_id=2, nombre='foreign', activo=True)])
        db.flush()
        assert [c.id for c in ns['listar_empresas'](False, db, actor)] == [1]
        for state in (False, True):
            with pytest.raises(HTTPException) as error:
                ns['guardar_empresa'](db, usuario_id=7, datos=None, empresa_id=2, estado=state)
            assert error.value.status_code == 404
    engine.dispose()


def test_capabilities_consult_only_current_principal_without_creating_grants():
    actor = SimpleNamespace(id=7, tenant_id=1)
    calls = []
    def allowed(db, principal, code):
        assert principal is actor
        calls.append(code)
        return code == 'proyectos.ver'
    ns = dict(Depends=lambda *args: None, get_db=lambda: None,
              requerir_permiso=lambda *args, **kwargs: None, LECTORES=ROLES[:-1], tiene_permiso=allowed)
    load('backend/app/api/empresas_gestionadas.py', ('capacidades_empresas',), ns)
    load('backend/app/api/proyectos.py', ('consultar_capacidades_proyectos',), ns)
    assert ns['capacidades_empresas'](None, actor) == dict(crear=False, editar=False, cambiar_estado=False)
    assert ns['consultar_capacidades_proyectos'](None, actor) == dict(ver=True, crear=False, editar=False, cambiar_estado=False)
    assert len(calls) == 7


def test_purchase_detail_intersects_purchase_type_and_authenticated_warehouse_owner():
    base = declarative_base()
    class Warehouse(base):
        __tablename__ = 'almacenes'
        id = Column(Integer, primary_key=True)
        tenant_id = Column(Integer)
        codigo = Column(String)
        nombre = Column(String)
    class Supplier(base):
        __tablename__ = 'proveedores'
        id = Column(Integer, primary_key=True)
        razon_social = Column(String)
    class Movement(base):
        __tablename__ = 'movimientos'
        id = Column(Integer, primary_key=True)
        almacen_id = Column(Integer)
        proveedor_id = Column(Integer)
        tipo = Column(String)
        fecha = '2026-10-25'
        tipo_documento = numero_documento = estado = observacion = None
    class Line(base):
        __tablename__ = 'detalles'
        id = Column(Integer, primary_key=True)
        movimiento_id = Column(Integer)
        producto_id = Column(Integer)
    class Product(base):
        __tablename__ = 'productos'
        id = Column(Integer, primary_key=True)
        codigo = Column(String)
    engine = create_engine('sqlite:///:memory:')
    base.metadata.create_all(engine)
    ns = dict(select=select, Depends=lambda *args: None, get_db=lambda: None,
              requerir_permiso=lambda *args, **kwargs: None, HTTPException=HTTPException,
              Movimiento=Movement, Almacen=Warehouse, Proveedor=Supplier,
              MovimientoDetalle=Line, Producto=Product, Decimal=Decimal,
              CompraHistorialDetalle=lambda **kwargs: kwargs, CompraHistorialLinea=lambda **kwargs: kwargs)
    load('backend/app/api/compras.py', ('consultar_detalle_historial_compra',), ns)
    with Session(engine) as db:
        db.add_all([Warehouse(id=1, tenant_id=1), Warehouse(id=2, tenant_id=2),
                    Movement(id=1, almacen_id=1, tipo='COMPRA'),
                    Movement(id=2, almacen_id=2, tipo='COMPRA'),
                    Movement(id=3, almacen_id=1, tipo='ENTREGA')])
        db.flush()
        detail = ns['consultar_detalle_historial_compra']
        actor = SimpleNamespace(tenant_id=1)
        assert detail(1, db, actor)['id'] == 1
        for movement in (2, 3, 999):
            with pytest.raises(HTTPException) as error:
                detail(movement, db, actor)
            assert error.value.status_code == 404
    engine.dispose()


@pytest.mark.parametrize('role', ROLES)
def test_real_scope_derivation_intersects_owner_and_active_project_assignment(role):
    base = declarative_base()
    class Project(base):
        __tablename__ = 'proyectos'
        id = Column(Integer, primary_key=True)
        tenant_id = Column(Integer)
    class Assignment(base):
        __tablename__ = 'usuarios_proyectos'
        id = Column(Integer, primary_key=True)
        tenant_id = Column(Integer)
        usuario_id = Column(Integer)
        proyecto_id = Column(Integer)
        activo = Column(Boolean)
    class Warehouse(base):
        __tablename__ = 'almacenes'
        id = Column(Integer, primary_key=True)
        tenant_id = Column(Integer)
    class Movement(base):
        __tablename__ = 'movimientos'
        id = Column(Integer, primary_key=True)
        almacen_id = Column(Integer, ForeignKey('almacenes.id'))
        proyecto_id = Column(Integer, ForeignKey('proyectos.id'))
    engine = create_engine('sqlite:///:memory:')
    base.metadata.create_all(engine)
    ns = dict(Base=base, Proyecto=Project, UsuarioProyecto=Assignment, select=select, or_=or_,
              EMPRESARIAL_ROOTS=('almacenes',))
    load('backend/app/services/proyecto_scope.py', ('proyectos_visibles', '_fronteras'), ns)
    with Session(engine) as db:
        db.add_all([Project(id=1, tenant_id=1), Project(id=2, tenant_id=1), Project(id=3, tenant_id=2),
                    Warehouse(id=1, tenant_id=1), Warehouse(id=2, tenant_id=2),
                    Assignment(id=1, tenant_id=1, usuario_id=7, proyecto_id=1, activo=True),
                    Assignment(id=2, tenant_id=1, usuario_id=7, proyecto_id=2, activo=False),
                    Movement(id=1, almacen_id=1, proyecto_id=1),
                    Movement(id=2, almacen_id=1, proyecto_id=2),
                    Movement(id=3, almacen_id=2, proyecto_id=1),
                    Movement(id=4, almacen_id=1, proyecto_id=3)])
        db.flush()
        _, criteria = ns['_fronteras'](1, 7, role)
        visible = db.scalars(select(Movement.id).where(criteria['movimientos']).order_by(Movement.id)).all()
        assert visible == ([1, 2] if role == 'ADMIN' else [1])
    engine.dispose()
