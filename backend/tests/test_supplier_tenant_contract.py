"""Official PDP/dependency with controlled SQL-result adapter; no QA connections.

Live PostgreSQL read-only PDP checks are a separate activation gate.
"""
from types import SimpleNamespace
import pytest
from fastapi import HTTPException
from app.services.permission import evaluar_permiso, contexto_permiso_catalogo
from app.core.dependencies import requerir_permiso

CODE = 'catalogos.proveedores.crear'
ROLES = ['ADMIN','ALMACEN','HSE','CONTABILIDAD','CONSULTA','PROVEEDOR']


class Result:
    def __init__(self, value): self.value = value
    def mappings(self): return self
    def one(self): return self.value
    def one_or_none(self): return self.value
    def scalar_one(self): return self.value
    def __iter__(self): return iter(self.value)


class PDPDatabase:
    """Supply explicit fixture SQL results; execute the actual evaluator unchanged."""
    def __init__(self, actor, granted=True, declared=True, scope='2'):
        self.actor, self.granted, self.declared, self.scope = actor, granted, declared, scope
    def execute(self, statement, params):
        sql = ' '.join(str(statement).split())
        if 'AS tenant_active' in sql:
            return Result(dict(tenant_active=True,area_active=True,role_active=True,role_code=self.actor.rol))
        if 'FROM public.permisos' in sql:
            return Result(dict(id=17,activo=True) if params['code']==CODE else None)
        if 'FROM public.asignaciones_permiso' in sql:
            return Result([dict(id=81,rol_id=None,usuario_id=self.actor.id,scope_mode='RESTRICTED',fuente='USER')] if self.granted else [])
        if 'FROM public.permiso_tipos_alcance' in sql:
            return Result(self.declared and params['resource_type']=='tenant')
        if 'COUNT(*)' in sql and 'alcances_permiso' in sql:
            return Result(1 if self.granted else 0)
        if 'FROM public.alcances_permiso' in sql:
            return Result(params['resource_type']=='tenant' and params['resource_key']==self.scope)
        if 'SELECT id FROM public.tenants' in sql:
            return Result(int(params['id']) if int(params['id']) in (1,2) else None)
        raise AssertionError('Unexpected SQL '+sql)
    def scalar(self, statement, params): return self.execute(statement,params).value


def actor(role='ADMIN'):
    return SimpleNamespace(id=3,tenant_id=2,rol_id=2,rol=role,area_organizacional_id=2,activo=True)


@pytest.mark.parametrize('role',ROLES)
@pytest.mark.parametrize('granted',[True,False])
def test_official_pdp_and_internal_route_keep_role_boundary(role,granted):
    user=actor(role);db=PDPDatabase(user,granted=granted)
    decision=evaluar_permiso(db,user,CODE,**contexto_permiso_catalogo(db,user,CODE))
    assert decision.permitido is granted
    dependency=requerir_permiso(CODE)
    if granted and role!='PROVEEDOR':
        assert dependency(db=db,usuario=user) is user
    else:
        with pytest.raises(HTTPException) as exc: dependency(db=db,usuario=user)
        assert exc.value.status_code==403


@pytest.mark.parametrize('role',ROLES)
def test_foreign_tenant_resource_is_denied(role):
    user=actor(role);db=PDPDatabase(user)
    context=contexto_permiso_catalogo(db,user,CODE)
    context['recurso_clave']=1
    assert not evaluar_permiso(db,user,CODE,**context).permitido
    # Even a wrongly scoped grant cannot authorize resources in a foreign tenant.
    db.scope='1'
    assert not evaluar_permiso(db,user,CODE,**context).permitido


def test_undeclared_type_or_absent_resource_remains_closed():
    user=actor();db=PDPDatabase(user,declared=False)
    assert not evaluar_permiso(db,user,CODE,**contexto_permiso_catalogo(db,user,CODE)).permitido
    db.declared=True
    assert not evaluar_permiso(db,user,CODE).permitido


def test_provider_other_endpoint_permission_is_not_silently_changed():
    user=actor();db=PDPDatabase(user)
    assert contexto_permiso_catalogo(db,user,'cotizaciones.catalogos.proveedores.crear')=={}
