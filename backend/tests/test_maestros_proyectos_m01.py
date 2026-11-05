"""M01: effective actions and the existing shared-project CRUD, synthetic tenants only."""
from types import SimpleNamespace
import os
import pytest
from sqlalchemy import text
from test_multi_tenant_warehouse import companies,call

pytestmark=pytest.mark.skipif(os.environ.get('KARDEX_M01_ISOLATED')!='1',reason='M01 writes require the isolated schema clone harness')


def add_role(resources,role,index):
    db,users,ids=resources
    tenant=ids['A']['tenant'];rid=-998100-index;uid=-998200-index
    db.execute(text("INSERT INTO roles(id,tenant_id,codigo,nombre,es_sistema,activo) VALUES(:id,:tenant,:code,:code,TRUE,TRUE)"),
               {'id':rid,'tenant':tenant,'code':role})
    db.execute(text("""INSERT INTO usuarios(id,username,nombre,password_hash,rol,rol_id,tenant_id,area_organizacional_id,proveedor_id,activo)
        VALUES(:id,:name,:name,'not-a-password',:role,:rid,:tenant,:area,:supplier,TRUE)"""),
        {'id':uid,'name':'m01_'+role,'role':role,'rid':rid,'tenant':tenant,'area':tenant*10,
         'supplier':ids['A']['supplier'] if role=='PROVEEDOR' else None})
    users['A',role]=SimpleNamespace(id=uid,rol=role,rol_id=rid,tenant_id=tenant,area_organizacional_id=tenant*10,activo=True)
    db.execute(text("INSERT INTO asignaciones_permiso(id,usuario_id,permiso_id,scope_mode,activo) SELECT :id,:uid,id,'GLOBAL',TRUE FROM permisos WHERE codigo='proyectos.ver'"),
               {'id':-998300-index,'uid':uid})


@pytest.mark.parametrize('role,index',[('ADMIN',None),('ALMACEN',None),('CONSULTA',None),('HSE',1),('CONTABILIDAD',2),('PROVEEDOR',3)])
def test_current_principal_capabilities_do_not_expand_roles_or_grants(companies,role,index):
    db,_,_=companies
    if index is not None:add_role(companies,role,index)
    before=db.scalar(text('SELECT count(*) FROM asignaciones_permiso'))
    status,data=call(companies,role=role,path='/api/proyectos/capacidades',query=b'tenant_id=-81002&usuario_id=1')
    if role=='PROVEEDOR':
        assert status==403
    else:
        assert status==200
        assert data==dict(ver=True,crear=role=='ADMIN',editar=role=='ADMIN',cambiar_estado=role=='ADMIN')
    assert db.scalar(text('SELECT count(*) FROM asignaciones_permiso'))==before


@pytest.mark.parametrize('action,path,method,body',[
    ('proyectos.crear','/api/proyectos','POST',{'nombre':'Forbidden project'}),
    ('proyectos.editar','/api/proyectos/{id}','PATCH',{'nombre':'Forbidden rename'}),
    ('proyectos.estado.editar','/api/proyectos/{id}/estado','PATCH',{'activo':False}),
])
def test_backend_denies_mutation_after_capability_revocation(companies,action,path,method,body):
    db,users,_=companies
    status,project=call(companies,method='POST',path='/api/proyectos',body={'nombre':'M01 unchanged'})
    assert status==201
    db.execute(text("UPDATE asignaciones_permiso SET activo=FALSE WHERE usuario_id=:uid AND permiso_id=(SELECT id FROM permisos WHERE codigo=:code)"),
               {'uid':users['A','ADMIN'].id,'code':action})
    status,access=call(companies,path='/api/proyectos/capacidades')
    assert status==200 and not access[{'proyectos.crear':'crear','proyectos.editar':'editar','proyectos.estado.editar':'cambiar_estado'}[action]]
    assert call(companies,method=method,path=path.format(id=project['id']),body=body)[0]==403
    assert db.execute(text('SELECT nombre,estado FROM proyectos WHERE id=:id'),{'id':project['id']}).one()==('M01 unchanged','ACTIVO')


def test_read_permission_and_http_validation_contract_remain_enforced(companies):
    db,users,_=companies
    assert call(companies,path='/api/proyectos',query=b'buscar='+b'x'*101)[0]==422
    assert call(companies,method='POST',path='/api/proyectos',body={'nombre':'   '})[0]==422
    db.execute(text("UPDATE asignaciones_permiso SET activo=FALSE WHERE usuario_id=:uid AND permiso_id=(SELECT id FROM permisos WHERE codigo='proyectos.ver')"),{'uid':users['A','ADMIN'].id})
    assert call(companies,path='/api/proyectos/capacidades')[0]==403
    assert call(companies,path='/api/proyectos')[0]==403


def test_hse_and_warehouse_use_one_shared_project_with_assignment_scope(companies):
    db,users,_=companies
    add_role(companies,'HSE',1)
    status,project=call(companies,method='POST',path='/api/proyectos',body={'nombre':'M01 shared work'})
    assert status==201
    for role in ('ALMACEN','HSE'):
        assert call(companies,role=role,path='/api/proyectos')[1]==[]
        assert call(companies,method='PUT',path=f'/api/proyectos/{project["id"]}/usuarios/{users["A",role].id}',body={'activo':True})[0]==200
        assert call(companies,role=role,path='/api/proyectos')[1][0]['id']==project['id']
    assert call(companies,method='PATCH',path=f'/api/proyectos/{project["id"]}',body={'nombre':'M01 shared renamed'})[0]==200
    for role in ('ALMACEN','HSE'):
        assert call(companies,role=role,path='/api/proyectos')[1][0]['nombre']=='M01 shared renamed'
    assert call(companies,'B',path='/api/proyectos')[1]==[]
    assert db.scalar(text('SELECT count(*) FROM proyectos'))==1
