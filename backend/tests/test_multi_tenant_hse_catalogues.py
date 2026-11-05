"""MT-10-S02: independent PostgreSQL cluster, verified synthetic A/B fixtures."""
import os,json
from types import SimpleNamespace
import pytest
from sqlalchemy import event,text,select,delete
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError
from fastapi import HTTPException
from fastapi.routing import iter_route_contexts
from app.main import app
from app.models.cargo import Cargo
from app.models.trabajador import Trabajador
from app.models.tipo_epp import TipoEPP
from app.models.producto_epp import ProductoEPP
from app.models.matriz_epp import MatrizEPP,MatrizEPPDetalle
from app.services.proyecto_scope import MT10_S02_ENDPOINTS,contexto_operativo_verificado
from test_multi_tenant_warehouse import companies,call

def route(name,**ids):
    contexts=[c for c in iter_route_contexts(app.routes) if c.endpoint.__name__==name and c.endpoint.__module__ in {'app.api.maestros_epp','app.api.personal_matriz_epp'}]
    assert len(contexts)==1
    c=contexts[0];path=c.path
    for key,value in ids.items():path=path.replace('{'+key+'}',str(value))
    assert '{' not in path
    return path,next(iter(c.methods-{'HEAD','OPTIONS'}))
def request(resources,name,side='A',role='ADMIN',body=None,query=b'',**ids):
    path,method=route(name,**ids)
    return call(resources,side,role,path=path,method=method,body=body,query=query)

@pytest.fixture
def hse(companies):
    assert os.environ.get('KARDEX_ISOLATED_MT10')=='1','HSE SECURITY TESTS REQUIRE INDEPENDENT POSTGRESQL'
    db,users,ids=companies
    for index,side in enumerate(('A','B')):
        uid=-946100-index;rid=-946200-index;tenant=ids[side]['tenant'];area=users[side,'ADMIN'].area_organizacional_id
        db.execute(text("INSERT INTO roles(id,tenant_id,codigo,nombre,activo) VALUES(:rid,:tenant,'HSE','Synthetic HSE',TRUE)"),dict(rid=rid,tenant=tenant))
        db.execute(text("INSERT INTO usuarios(id,username,nombre,password_hash,rol,rol_id,tenant_id,area_organizacional_id,activo) VALUES(:uid,:name,:name,'fixture','HSE',:rid,:tenant,:area,TRUE)"),dict(uid=uid,name='s02_hse_'+side,rid=rid,tenant=tenant,area=area))
        users[side,'HSE']=SimpleNamespace(id=uid,rol='HSE',rol_id=rid,tenant_id=tenant,area_organizacional_id=area,activo=True)
        db.execute(text("INSERT INTO almacenes(id,codigo,nombre,tenant_id) VALUES(:id,'HSE-EPP','Synthetic EPP warehouse',:tenant)"),dict(id=946900000+index,tenant=tenant))
        for role in ('ADMIN','HSE'):
            for j,code in enumerate(sorted(set(MT10_S02_ENDPOINTS.values()))):
                db.execute(text("INSERT INTO asignaciones_permiso(id,usuario_id,permiso_id,scope_mode,activo) SELECT :id,:user,id,'GLOBAL',TRUE FROM permisos WHERE codigo=:code"),dict(id=-946300-index*10000-(1000 if role=='HSE' else 0)-j,user=users[side,role].id,code=code))
    counter=[946000000]
    def assign(session,ctx,instances):
        if session.info.get('project_principal',(None,))[0] not in (-81001,-81002):return
        for obj in session.new:
            if isinstance(obj,(Cargo,Trabajador,TipoEPP,ProductoEPP,MatrizEPP,MatrizEPPDetalle)) and obj.id is None:
                counter[0]+=1;obj.id=counter[0]
    event.listen(Session,'before_flush',assign)
    try:yield companies
    finally:event.remove(Session,'before_flush',assign)

def create(resources,side='A',role='ADMIN'):
    data={}
    for name,body,key in [
        ('registrar_cargo',dict(nombre='S02 shared cargo'),'cargo'),
        ('registrar_tipo_epp',dict(codigo='S02-TYPE',nombre='S02 shared type',vida_util_valor=6,vida_util_unidad='MESES'),'type')]:
        status,payload=request(resources,name,side,role,body={**body,'tenant_id':resources[2]['B']['tenant']});assert status==201,payload;data[key]=payload['id']
    status,payload=request(resources,'registrar_trabajador',side,role,body=dict(documento='S02-111111',nombre_completo='S02 worker '+side,cargo_id=data['cargo']));assert status==201,payload;data['worker']=payload['id']
    status,payload=request(resources,'registrar_producto_epp',side,role,body=dict(codigo='S02-PRODUCT',descripcion='S02 own product '+side,tipo_epp_id=data['type'],talla='M',stock_minimo=2));assert status==201,payload;data['product']=payload['producto_epp_id']
    resources[0].execute(text('INSERT INTO stock_almacen(id,almacen_id,producto_id,cantidad) VALUES(:id,:warehouse,:product,:quantity)'),dict(id=946800000+(side=='B'),warehouse=946900000+(side=='B'),product=payload['producto_id'],quantity=6 if side=='A' else 999))
    resources[0].execute(text("INSERT INTO lotes(id,almacen_id,producto_id,fecha_entrada,tipo_entrada,cantidad_inicial,cantidad_disponible,costo_unitario) VALUES(:id,:warehouse,:product,'2026-10-13','COMPRA',:quantity,:quantity,5)"),dict(id=946800000+(side=='B'),warehouse=946900000+(side=='B'),product=payload['producto_id'],quantity=6 if side=='A' else 999))
    status,payload=request(resources,'registrar_matriz',side,role,body=dict(cargo_id=data['cargo'],nombre='S02 matrix '+side,detalles=[dict(tipo_epp_id=data['type'],cantidad_requerida=2)]));assert status==201,payload;data['matrix']=payload['id'];data['detail']=payload['detalles'][0]['id']
    return data

@pytest.mark.parametrize('side,role',[('A','ADMIN'),('B','ADMIN'),('A','HSE'),('B','HSE')])
def test_all_seventeen_legitimate_operations_and_company_counts(hse,side,role):
    other='B' if side=='A' else 'A';own=create(hse,side,role);foreign=create(hse,other)
    for name,key in [('consultar_cargos','cargo'),('consultar_trabajadores','worker'),('consultar_tipos_epp','type'),('consultar_productos_epp','product'),('consultar_matrices','matrix')]:
        status,payload=request(hse,name,side,role);assert status==200 and len(payload)==1,payload;assert payload[0]['producto_epp_id' if key=='product' else 'id']==own[key]
        if key=='product':assert float(payload[0]['stock_actual'])==(6 if side=='A' else 999)
    status,cargos=request(hse,'consultar_cargos',side,role)
    assert cargos[0]['total_trabajadores_activos']==cargos[0]['total_matrices_activas']==1
    for name,key,param,body in [
        ('modificar_cargo','cargo','cargo_id',dict(descripcion='own updated')),
        ('modificar_trabajador','worker','trabajador_id',dict(telefono='fixture',activo=False)),
        ('modificar_tipo_epp','type','tipo_epp_id',dict(vida_util_valor=3,vida_util_unidad='MESES')),
        ('modificar_producto_epp','product','producto_epp_id',dict(stock_minimo=7)),
        ('modificar_matriz','matrix','matriz_id',dict(nombre='Own updated matrix')),
        ('modificar_detalle_matriz','detail','detalle_id',dict(cantidad_requerida=3))]:
        status,payload=request(hse,name,side,role,body=body,**{param:own[key]});assert status==200,payload
    assert request(hse,'consultar_cargos',side,role)[1][0]['total_trabajadores_activos']==0
    assert float(request(hse,'consultar_productos_epp',side,role)[1][0]['stock_actual'])==(6 if side=='A' else 999)
    status,newtype=request(hse,'registrar_tipo_epp',side,role,body=dict(codigo='S02-OTHER',nombre='S02 other type'));assert status==201
    status,payload=request(hse,'registrar_detalle_matriz',side,role,matriz_id=own['matrix'],body=dict(tipo_epp_id=newtype['id'],cantidad_requerida=1));assert status==201 and payload['total_detalles']==2,payload
    db=hse[0]
    assert db.scalar(text('SELECT tenant_id FROM trabajadores WHERE id=:id'),dict(id=own['worker']))==hse[2][side]['tenant']
    assert db.scalar(text('SELECT count(*) FROM auditoria WHERE tenant_id=:tenant AND accion LIKE :pattern'),dict(tenant=hse[2][side]['tenant'],pattern='%EPP%'))>0
    assert db.scalar(text('SELECT cantidad FROM stock_almacen WHERE id=:id'),dict(id=hse[2][side]['stock']))==(12 if side=='A' else 9999)

@pytest.mark.parametrize('name,key,param,body',[
    ('modificar_cargo','cargo','cargo_id',{'nombre':'cross'}),
    ('modificar_trabajador','worker','trabajador_id',{'nombre_completo':'cross'}),
    ('modificar_tipo_epp','type','tipo_epp_id',{'nombre':'cross'}),
    ('modificar_producto_epp','product','producto_epp_id',{'descripcion':'cross'}),
    ('modificar_matriz','matrix','matriz_id',{'nombre':'cross'}),
    ('modificar_detalle_matriz','detail','detalle_id',{'cantidad_requerida':100}),
    ('registrar_detalle_matriz','matrix','matriz_id',{'tipo_epp_id':946999999})])
def test_foreign_ids_cannot_modify_or_reveal_hse_resources(hse,name,key,param,body):
    foreign=create(hse,'B');before=hse[0].execute(text('SELECT id,nombre_completo,documento FROM trabajadores ORDER BY id')).all()
    status,payload=request(hse,name,body=body,**{param:foreign[key]});assert status==404,payload
    assert 'S02 worker B' not in json.dumps(payload)
    assert hse[0].execute(text('SELECT id,nombre_completo,documento FROM trabajadores ORDER BY id')).all()==before

@pytest.mark.parametrize('kind',['worker','matrix_cargo','matrix_type','product_type','update_worker','update_product','add_detail'])
def test_cross_company_references_are_rejected(hse,kind):
    a=create(hse);b=create(hse,'B')
    cases={
      'worker':('registrar_trabajador',dict(nombre_completo='Cross worker',cargo_id=b['cargo']),{}),
      'matrix_cargo':('registrar_matriz',dict(cargo_id=b['cargo'],nombre='Cross matrix',detalles=[dict(tipo_epp_id=a['type'])]),{}),
      'matrix_type':('registrar_matriz',dict(cargo_id=a['cargo'],nombre='Cross matrix',activo=False,detalles=[dict(tipo_epp_id=b['type'])]),{}),
      'product_type':('registrar_producto_epp',dict(codigo='CROSS-S02',descripcion='Cross product',tipo_epp_id=b['type']),{}),
      'update_worker':('modificar_trabajador',dict(cargo_id=b['cargo']),dict(trabajador_id=a['worker'])),
      'update_product':('modificar_producto_epp',dict(tipo_epp_id=b['type']),dict(producto_epp_id=a['product'])),
      'add_detail':('registrar_detalle_matriz',dict(tipo_epp_id=b['type']),dict(matriz_id=a['matrix']))}
    name,body,params=cases[kind]
    status,payload=request(hse,name,body=body,**params);assert status in (400,404),payload
    assert hse[0].scalar(text('SELECT cargo_id FROM trabajadores WHERE id=:id'),dict(id=a['worker']))==a['cargo']

def test_sql_reference_owner_transfer_and_foreign_orm_delete(hse):
    a=create(hse);b=create(hse,'B');db=hse[0];conn=db.connection()
    for sql,params in [
        ('UPDATE matrices_epp SET cargo_id=:foreign WHERE id=:own',dict(foreign=b['cargo'],own=a['matrix'])),
        ('UPDATE trabajadores SET cargo_id=:foreign WHERE id=:own',dict(foreign=b['cargo'],own=a['worker'])),
        ('UPDATE tipos_epp SET tenant_id=:tenant WHERE id=:own',dict(tenant=hse[2]['B']['tenant'],own=a['type'])),
        ('UPDATE matriz_epp_detalles SET tipo_epp_id=:foreign WHERE id=:own',dict(foreign=b['type'],own=a['detail'])),
        ('UPDATE productos_epp SET tipo_epp_id=:foreign WHERE id=:own',dict(foreign=b['type'],own=a['product']))]:
        sp=conn.begin_nested()
        try:
            with pytest.raises(IntegrityError) as err:conn.execute(text(sql),params)
            assert err.value.orig.sqlstate=='23514'
        finally:sp.rollback()
    contexto_operativo_verificado(db,hse[1]['A','ADMIN'].id,'ADMIN')
    assert db.execute(delete(Trabajador).where(Trabajador.id==b['worker'])).rowcount==0

@pytest.mark.parametrize('cause',['grant','tenant','area','module'])
def test_hse_catalogue_revocation_denied(hse,cause):
    create(hse);db,users,ids=hse;user=users['A','ADMIN']
    if cause=='grant':db.execute(text("UPDATE asignaciones_permiso SET activo=FALSE WHERE usuario_id=:id AND permiso_id=(SELECT id FROM permisos WHERE codigo='cargos.ver')"),dict(id=user.id))
    elif cause=='tenant':db.execute(text('UPDATE tenants SET activo=FALSE WHERE id=:id'),dict(id=ids['A']['tenant']))
    elif cause=='area':db.execute(text('UPDATE areas_organizacionales SET activo=FALSE WHERE id=:id'),dict(id=user.area_organizacional_id))
    else:db.execute(text('UPDATE tenant_modulos SET habilitado=FALSE WHERE tenant_id=:id'),dict(id=ids['A']['tenant']))
    assert request(hse,'consultar_cargos')[0]==403

def test_direct_service_unbound_read_and_revoked_write_denied(hse):
    from app.services.personal_matriz_epp import listar_cargos,crear_cargo
    from app.schemas.personal_matriz_epp import CargoCrear
    db,users,_=hse
    with pytest.raises(HTTPException):listar_cargos(db)
    contexto_operativo_verificado(db,users['A','ADMIN'].id,'ADMIN')
    db.execute(text("UPDATE asignaciones_permiso SET activo=FALSE WHERE usuario_id=:id AND permiso_id=(SELECT id FROM permisos WHERE codigo='cargos.crear')"),dict(id=users['A','ADMIN'].id))
    with pytest.raises(HTTPException) as err:crear_cargo(db,CargoCrear(nombre='Denied'),users['A','ADMIN'].id)
    assert err.value.status_code==403


@pytest.mark.parametrize('role',['ADMIN','HSE','ALMACEN','CONSULTA','CONTABILIDAD','PROVEEDOR'])
def test_six_canonical_roles_keep_capability_and_external_boundary(hse,role):
    db,users,ids=hse;create(hse)
    if ('A',role) not in users:
        rid=-945001;uid=-945002;provider=None
        db.execute(text('INSERT INTO roles(id,tenant_id,codigo,nombre,activo) VALUES(:id,:tenant,:role,:role,TRUE)'),dict(id=rid,tenant=ids['A']['tenant'],role=role))
        if role=='PROVEEDOR':
            provider=946700000
            db.execute(text("INSERT INTO proveedores(id,razon_social,tenant_id) VALUES(:id,'Synthetic external supplier',:tenant)"),dict(id=provider,tenant=ids['A']['tenant']))
        db.execute(text("INSERT INTO usuarios(id,username,nombre,password_hash,rol,rol_id,tenant_id,area_organizacional_id,proveedor_id,activo) VALUES(:id,:role,:role,'fixture',:role,:rid,:tenant,:area,:provider,TRUE)"),dict(id=uid,role=role,rid=rid,tenant=ids['A']['tenant'],area=users['A','ADMIN'].area_organizacional_id,provider=provider))
        users['A',role]=SimpleNamespace(id=uid,rol=role,rol_id=rid,tenant_id=ids['A']['tenant'],area_organizacional_id=users['A','ADMIN'].area_organizacional_id,activo=True)
    if role not in ('ADMIN','HSE'):
        db.execute(text("INSERT INTO asignaciones_permiso(id,usuario_id,permiso_id,scope_mode,activo) SELECT -945003,:user,id,'GLOBAL',TRUE FROM permisos WHERE codigo='cargos.ver'"),dict(user=users['A',role].id))
    status,payload=request(hse,'consultar_cargos',role=role)
    assert status==(403 if role=='PROVEEDOR' else 200),payload


def test_within_company_duplicates_and_foreign_catalog_filters_keep_contract(hse):
    a=create(hse);b=create(hse,'B')
    for name,body in [('registrar_cargo',dict(nombre='S02 shared cargo')),
        ('registrar_tipo_epp',dict(codigo='S02-TYPE',nombre='Different name')),
        ('registrar_trabajador',dict(documento='S02-111111',nombre_completo='Duplicate own worker'))]:
        assert request(hse,name,body=body)[0]==409
    for name,query in [('consultar_trabajadores',f"cargo_id={b['cargo']}"),
        ('consultar_matrices',f"cargo_id={b['cargo']}"),('consultar_productos_epp',f"tipo_epp_id={b['type']}")]:
        assert request(hse,name,query=query.encode())==(200,[])
