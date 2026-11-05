"""M03 on a controlled temporary PostgreSQL cluster only."""
import ast
import os
from pathlib import Path
import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from test_multi_tenant_warehouse import companies, call
from test_maestros_proyectos_m01 import add_role

pytestmark = pytest.mark.skipif(os.environ.get('KARDEX_M03_ISOLATED') != '1', reason='Requires M03 isolated runner')
BASE = '/api/empresas-gestionadas'


def grant(resources, role='ADMIN'):
    db, users, _ = resources
    uid = users['A', role].id
    db.execute(text("""INSERT INTO asignaciones_permiso(usuario_id,permiso_id,scope_mode,activo)
        SELECT :uid,id,'GLOBAL',TRUE FROM permisos WHERE codigo IN
        ('empresas.crear','empresas.editar','empresas.estado.editar')"""), {'uid': uid})


def create(resources, name='Empresa principal', tipo='VINCULADA', **kwargs):
    return call(resources, path=BASE, method='POST', body=dict(nombre=name, tipo=tipo, **kwargs))


def test_company_crud_uniqueness_normalization_and_audit(companies):
    grant(companies)
    status, empresa = create(companies, '  Empresa   principal ', 'PRINCIPAL', codigo=' aa ')
    assert status == 201 and empresa['nombre'] == 'Empresa principal' and empresa['codigo'] == 'AA'
    assert create(companies, 'empresa principal')[0] == 409
    assert create(companies, 'Otra', codigo='AA')[0] == 409
    assert create(companies, 'Otra', 'PRINCIPAL')[0] == 409
    path = BASE + '/' + str(empresa['id'])
    assert call(companies, method='PATCH', path=path, body=dict(nombre='Renombrada', codigo='NEW', tipo='PRINCIPAL'))[0] == 200
    assert call(companies, method='PATCH', path=path + '/estado', body={'activo': False})[0] == 200
    assert call(companies, path=BASE, query=b'solo_activos=true')[1] == []
    assert call(companies, path=BASE)[1][0]['nombre'] == 'Renombrada'
    assert call(companies, method='PATCH', path=path + '/estado', body={'activo': True})[0] == 200
    assert companies[0].scalar(text("SELECT count(*) FROM auditoria WHERE entidad='EMPRESA_GESTIONADA'")) == 4


@pytest.mark.parametrize('body', [dict(nombre='  '), dict(nombre='X'), dict(nombre='Correcta', tipo='TENANT'), dict(nombre='Correcta', tenant_id=123)])
def test_invalid_company_input(companies, body):
    grant(companies)
    assert call(companies, method='POST', path=BASE, body=body)[0] == 422


def test_project_company_required_valid_active_and_filter(companies):
    grant(companies)
    assert call(companies, method='POST', path='/api/proyectos', body={'nombre': 'Legacy no catalogue'})[0] == 201
    _, empresa = create(companies)
    assert call(companies, method='POST', path='/api/proyectos', body={'nombre': 'Missing company'})[0] == 422
    status, project = call(companies, method='POST', path='/api/proyectos', body={'nombre': 'Obra correcta', 'empresa_id': empresa['id']})
    assert status == 201 and project['empresa_id'] == empresa['id']
    assert call(companies, path='/api/proyectos', query=f"empresa_id={empresa['id']}".encode())[1] == [project]
    assert call(companies, path='/api/proyectos', query=b'empresa_id=99999999')[1] == []
    assert call(companies, path='/api/proyectos', query=b'empresa_id=0')[0] == 422
    assert call(companies, method='POST', path='/api/proyectos', body={'nombre': 'Missing', 'empresa_id': 99999999})[0] == 422
    assert call(companies, method='PATCH', path=BASE + f"/{empresa['id']}/estado", body={'activo': False})[0] == 200
    assert call(companies, method='POST', path='/api/proyectos', body={'nombre': 'Inactive', 'empresa_id': empresa['id']})[0] == 422
    assert call(companies, method='PATCH', path=f"/api/proyectos/{project['id']}", body={'nombre': 'Rename historical'})[0] == 200


def test_foreign_company_denied_api_and_postgres(companies):
    grant(companies)
    _, empresa = create(companies)
    assert call(companies, 'B', path=BASE)[1] == []
    assert call(companies, 'B', method='POST', path='/api/proyectos', body={'nombre': 'Foreign company', 'empresa_id': empresa['id']})[0] == 422
    db, _, ids = companies
    with pytest.raises(IntegrityError), db.begin_nested():
        db.execute(text("INSERT INTO proyectos(id,tenant_id,nombre,empresa_id) VALUES(-99221,:tenant,'Illegal',:empresa)"), {'tenant': ids['B']['tenant'], 'empresa': empresa['id']})
    grant(companies, 'CONSULTA')
    assert call(companies, 'B', method='PATCH', path=BASE + f"/{empresa['id']}", body={'nombre': 'Foreign edit'})[0] == 403
    db.execute(text("INSERT INTO asignaciones_permiso(usuario_id,permiso_id,scope_mode,activo) SELECT :uid,id,'GLOBAL',TRUE FROM permisos WHERE codigo='empresas.editar'"), {'uid': companies[1]['B', 'ADMIN'].id})
    assert call(companies, 'B', method='PATCH', path=BASE + f"/{empresa['id']}", body={'nombre': 'Foreign edit'})[0] == 404


def test_company_reassignment_never_changes_participation(companies):
    grant(companies)
    _, first = create(companies, 'Empresa uno')
    _, second = create(companies, 'Empresa dos')
    _, project = call(companies, method='POST', path='/api/proyectos', body={'nombre': 'Compartida', 'empresa_id': first['id']})
    uid = companies[1]['A', 'ALMACEN'].id
    assert call(companies, role='ALMACEN', path='/api/proyectos')[1] == []
    assert call(companies, method='PUT', path=f"/api/proyectos/{project['id']}/usuarios/{uid}", body={'activo': True})[0] == 200
    assert call(companies, method='PATCH', path=f"/api/proyectos/{project['id']}", body={'nombre': 'Compartida', 'empresa_id': second['id']})[1]['empresa_id'] == second['id']
    assert call(companies, role='ALMACEN', path='/api/proyectos')[1][0]['id'] == project['id']
    assert call(companies, role='CONSULTA', path='/api/proyectos')[1] == []
    assert call(companies, role='CONSULTA', path='/api/proyectos', query=f"empresa_id={second['id']}".encode())[1] == []
    assert call(companies, method='POST', path='/api/proyectos', body={'nombre': 'Compartida', 'empresa_id': first['id']})[0] == 409


def test_physical_company_constraints_and_delete_restrict(companies):
    grant(companies)
    _, empresa = create(companies, 'Physical company', 'PRINCIPAL', codigo='PHY')
    db, _, ids = companies
    statements = [
        ("INSERT INTO empresas_gestionadas(nombre) VALUES('Missing tenant')", {}),
        ("INSERT INTO empresas_gestionadas(tenant_id,nombre,tipo) VALUES(:tenant,'Invalid type','TENANT')", {'tenant': ids['A']['tenant']}),
        ("INSERT INTO empresas_gestionadas(tenant_id,nombre,tipo) VALUES(:tenant,'Second principal','PRINCIPAL')", {'tenant': ids['A']['tenant']}),
        ("INSERT INTO empresas_gestionadas(tenant_id,nombre) VALUES(:tenant,'physical company')", {'tenant': ids['A']['tenant']}),
    ]
    for sql, params in statements:
        with pytest.raises(IntegrityError), db.begin_nested():
            db.execute(text(sql), params)
    assert call(companies, method='POST', path='/api/proyectos', body={'nombre': 'Referenced', 'empresa_id': empresa['id']})[0] == 201
    with pytest.raises(IntegrityError), db.begin_nested():
        db.execute(text('DELETE FROM empresas_gestionadas WHERE id=:id'), {'id': empresa['id']})


def test_same_company_names_allowed_between_tenants(companies):
    grant(companies)
    assert create(companies, 'Mismo nombre', codigo='SAME')[0] == 201
    db, users, _ = companies
    db.execute(text("INSERT INTO asignaciones_permiso(usuario_id,permiso_id,scope_mode,activo) SELECT :uid,id,'GLOBAL',TRUE FROM permisos WHERE codigo='empresas.crear'"), {'uid': users['B', 'ADMIN'].id})
    assert call(companies, 'B', path=BASE, method='POST', body={'nombre': 'Mismo nombre', 'codigo': 'SAME'})[0] == 201
    assert len(call(companies, path=BASE)[1]) == len(call(companies, 'B', path=BASE)[1]) == 1


def test_inactive_company_reassignment_and_foreign_service_are_denied(companies):
    from fastapi import HTTPException
    from app.schemas.proyecto import ProyectoCrear
    from app.services.proyecto import crear_proyecto
    grant(companies)
    _, empresa = create(companies)
    _, project = call(companies, method='POST', path='/api/proyectos', body={'nombre': 'Local project', 'empresa_id': empresa['id']})
    _, inactive = create(companies, 'Inactive company')
    assert call(companies, method='PATCH', path=BASE + f"/{inactive['id']}/estado", body={'activo': False})[0] == 200
    assert call(companies, method='PATCH', path=f"/api/proyectos/{project['id']}", body={'nombre': 'Local project', 'empresa_id': inactive['id']})[0] == 422
    db, users, _ = companies
    with pytest.raises(HTTPException) as error:
        crear_proyecto(db, datos=ProyectoCrear(nombre='Foreign direct', empresa_id=empresa['id']), usuario_id=users['B', 'ADMIN'].id)
    assert error.value.status_code == 422


@pytest.mark.parametrize('role,index', [('ADMIN', None), ('ALMACEN', None), ('CONSULTA', None), ('HSE', 1), ('CONTABILIDAD', 2), ('PROVEEDOR', 3)])
def test_six_roles_require_explicit_company_capabilities(companies, role, index):
    if index is not None:
        add_role(companies, role, index)
    # Even ADMIN does not implicitly gain new writes.
    assert call(companies, role=role, method='POST', path=BASE, body={'nombre': 'Forbidden'})[0] == 403
    status, caps = call(companies, role=role, path=BASE + '/capacidades')
    assert status == (403 if role == 'PROVEEDOR' else 200)
    if role != 'PROVEEDOR':
        assert caps == dict(crear=False, editar=False, cambiar_estado=False)
    grant(companies, role)
    status, row = create(companies) if role == 'ADMIN' else call(companies, role=role, method='POST', path=BASE, body={'nombre': 'Explicit allowed'})
    assert status == (403 if role == 'PROVEEDOR' else 201)
    if role != 'PROVEEDOR':
        db, users, _ = companies
        db.execute(text("UPDATE asignaciones_permiso SET activo=FALSE WHERE usuario_id=:uid AND permiso_id IN (SELECT id FROM permisos WHERE codigo LIKE 'empresas.%')"), {'uid': users['A', role].id})
        assert call(companies, role=role, method='PATCH', path=BASE + f"/{row['id']}", body={'nombre': 'Revoked'})[0] == 403
        assert call(companies, role=role, method='PATCH', path=BASE + f"/{row['id']}/estado", body={'activo': False})[0] == 403


def test_m03_owns_exact_current_permission_route_inventory():
    # Same active contract as the local driver; M03 DB tests remain isolated.
    import runpy
    contract = runpy.run_path(str(Path(__file__).resolve().parents[2] / '.kardex-ai/tools/authorization_static_contract.py'))
    assert contract['validate']()['global_owner'] == 'POST_V121_M03'
