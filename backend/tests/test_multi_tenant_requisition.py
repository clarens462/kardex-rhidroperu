"""MT-09 assigned-project and company-safe requisition entrypoints, real ASGI/SQL."""
import ast,json
from pathlib import Path
import pytest
from sqlalchemy import text,event,delete
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError
from fastapi import HTTPException
from app.models.requerimiento import Requerimiento
from app.models.usuario import Usuario
from app.services.proyecto_scope import MT02_WAREHOUSE_ENDPOINTS,contexto_operativo_verificado
from test_multi_tenant_warehouse import companies,call,transaction_projects

@pytest.fixture
def requisition(companies,monkeypatch):
    db,users,ids=companies
    tree=ast.parse((Path(__file__).resolve().parents[1]/'app/api/requerimientos.py').read_text(encoding='utf-8-sig'))
    codes=set()
    for fn in tree.body:
        if not isinstance(fn,ast.FunctionDef) or not fn.decorator_list:continue
        guards=[n for n in ast.walk(fn) if isinstance(n,ast.Call) and isinstance(n.func,ast.Name) and n.func.id=='requerir_permiso']
        assert len(guards)==1;code=guards[0].args[0].value;codes.add(code)
        monkeypatch.setitem(MT02_WAREHOUSE_ENDPOINTS,('app.api.requerimientos',fn.name),code)
    transaction_projects(companies)
    for side in ('A','B'):
        for role in ('ADMIN','ALMACEN','CONSULTA'):
            uid=users[side,role].id
            for j,code in enumerate(sorted(codes)):
                db.execute(text("INSERT INTO asignaciones_permiso(id,usuario_id,permiso_id,scope_mode,activo) SELECT :id,:user,id,'GLOBAL',TRUE FROM permisos WHERE codigo=:code"),dict(id=uid*100-30000-j,user=uid,code=code))
        area=ids[side]['tenant']*10-100;ids[side]['area_req']=area
        db.execute(text("INSERT INTO areas_requerimiento(id,tenant_id,codigo,nombre,habilitada) VALUES(:id,:tenant,'MT',:name,TRUE)"),dict(id=area,tenant=ids[side]['tenant'],name='REQ_AREA_'+side))
        db.execute(text('INSERT INTO areas_requerimiento_almacenes(id,area_requerimiento_id,almacen_id,activo) VALUES(:id,:area,:warehouse,TRUE)'),dict(id=area-1,area=area,warehouse=ids[side]['warehouse']))
        db.execute(text('INSERT INTO catalogo_requerimiento_productos(id,area_requerimiento_id,almacen_id,producto_id,activo) VALUES(:id,:area,:warehouse,:product,TRUE)'),dict(id=area-2,area=area,warehouse=ids[side]['warehouse'],product=ids[side]['product']))
    sequence=[-959000]
    def assign(session,ctx,instances):
        if session.info.get('project_principal',(None,))[0] not in (-81001,-81002):return
        for obj in session.new:
            if hasattr(obj,'id') and obj.id is None:sequence[0]-=1;obj.id=sequence[0]
    event.listen(Session,'before_flush',assign)
    try:yield companies
    finally:event.remove(Session,'before_flush',assign)

def payload(resources,side='A'):
    ids=resources[2]
    return dict(area_codigo='MT',almacen_codigo='ALM-001',fecha='2026-10-13',proyecto_id=ids[side]['project'],detalles=[dict(producto_id=ids[side]['product'],cantidad=3)],tenant_id=ids['B']['tenant'])

@pytest.mark.parametrize('side,role',[('A','ADMIN'),('B','ADMIN'),('A','ALMACEN'),('B','ALMACEN')])
def test_requisition_catalog_create_send_history_detail_namespace_and_cross_denial(requisition,side,role):
    db,_,ids=requisition;other='B' if side=='A' else 'A'
    status,catalog=call(requisition,side,role,path='/api/requerimientos/catalogos')
    assert status==200 and len(catalog['areas'])==1
    assert catalog['areas'][0]['id']==ids[side]['area_req'] and catalog['areas'][0]['almacenes'][0]['total_productos']==1
    status,products=call(requisition,side,role,path='/api/requerimientos/catalogos/productos',query=b'area_codigo=MT&almacen_codigo=ALM-001&limite=1')
    assert status==200 and {p['id'] for p in products}=={ids[side]['product']}
    status,created=call(requisition,side,role,method='POST',path='/api/requerimientos',body=payload(requisition,side))
    assert status==201,created
    ident=created['id'];assert created['codigo']=='REQ-2026-000001' and created['estado_actual']=='BORRADOR'
    assert db.scalar(text('SELECT tenant_id FROM requerimientos WHERE id=:id'),dict(id=ident))==ids[side]['tenant']
    path=f'/api/requerimientos/{ident}'
    assert call(requisition,other,role,path=path)[0]==404
    assert call(requisition,other,role,method='POST',path=path+'/enviar',body={})[0]==404
    assert call(requisition,other,role,path='/api/requerimientos')[1]['total']==0
    status,sent=call(requisition,side,role,method='POST',path=path+'/enviar',body=dict(comentario='Synthetic send'))
    assert status==200 and sent['estado_actual']=='ENVIADO'
    assert db.scalar(text("SELECT count(*) FROM requerimiento_eventos WHERE requerimiento_id=:id AND tipo_evento='REQUERIMIENTO_ENVIADO'"),dict(id=ident))==1
    status,page=call(requisition,side,role,path='/api/requerimientos',query=b'limite=1&offset=1&tenant_id=-81002')
    assert status==200 and page['total']==1 and page['items']==[]
    assert 'REQ_AREA_'+other not in json.dumps(sent)

@pytest.mark.parametrize('cause',['foreign_project','unassigned_project','foreign_product','revoked_assignment','inactive_project'])
def test_requisition_create_references_and_project_scope_fail_without_writes(requisition,cause):
    db,users,ids=requisition;data=payload(requisition)
    if cause=='foreign_project':data['proyecto_id']=ids['B']['project']
    elif cause=='unassigned_project':data['proyecto_id']=ids['A']['project']-1
    elif cause=='foreign_product':data['detalles'][0]['producto_id']=ids['B']['product']
    elif cause=='revoked_assignment':db.execute(text('UPDATE usuarios_proyectos SET activo=FALSE WHERE usuario_id=:id'),dict(id=users['A','ALMACEN'].id))
    else:db.execute(text("UPDATE proyectos SET estado='INACTIVO' WHERE id=:id"),dict(id=ids['A']['project']))
    status,response=call(requisition,role='ALMACEN',method='POST',path='/api/requerimientos',body=data)
    assert status==422 and 'PRODUCT_B' not in json.dumps(response)
    assert db.scalar(text('SELECT count(*) FROM requerimientos WHERE tenant_id=-81001'))==0

def test_requisition_create_permission_does_not_require_unrelated_get_grant(requisition):
    db,users,_=requisition
    db.execute(text("UPDATE asignaciones_permiso SET activo=FALSE WHERE usuario_id=:id AND permiso_id=(SELECT id FROM permisos WHERE codigo='requerimientos.ver')"),dict(id=users['A','ALMACEN'].id))
    status,created=call(requisition,role='ALMACEN',method='POST',path='/api/requerimientos',body=payload(requisition))
    assert status==201,created
    assert call(requisition,role='ALMACEN',path='/api/requerimientos/'+str(created['id']))[0]==403
    assert call(requisition,role='ALMACEN',method='POST',path=f'/api/requerimientos/{created["id"]}/enviar',body={})[0]==200

def test_requisition_project_assignment_revocation_filters_all_counts_and_details(requisition):
    db,users,_=requisition
    status,req=call(requisition,method='POST',path='/api/requerimientos',body=payload(requisition));assert status==201
    assert call(requisition,role='ALMACEN',path='/api/requerimientos')[1]['total']==1
    db.execute(text('UPDATE usuarios_proyectos SET activo=FALSE WHERE usuario_id=:id'),dict(id=users['A','ALMACEN'].id))
    assert call(requisition,role='ALMACEN',path='/api/requerimientos')[1]['total']==0
    assert call(requisition,role='ALMACEN',path='/api/requerimientos/'+str(req['id']))[0]==404
    assert call(requisition,role='ALMACEN',method='POST',path=f'/api/requerimientos/{req["id"]}/enviar',body={})[0]==404

def test_direct_requisition_service_context_and_cross_catalog_fk_denied(requisition):
    from app.services.requerimiento import listar_catalogos_requerimiento
    db,users,ids=requisition
    with pytest.raises(HTTPException):listar_catalogos_requerimiento(db)
    conn=db.connection();sp=conn.begin_nested()
    try:
        with pytest.raises(IntegrityError):conn.execute(text('INSERT INTO catalogo_requerimiento_productos(id,area_requerimiento_id,almacen_id,producto_id,activo) VALUES(-958001,:area,:warehouse,:product,TRUE)'),dict(area=ids['A']['area_req'],warehouse=ids['A']['warehouse'],product=ids['B']['product']))
    finally:sp.rollback()
    status,req=call(requisition,'B',method='POST',path='/api/requerimientos',body=payload(requisition,'B'));assert status==201
    contexto_operativo_verificado(db,users['A','ADMIN'].id,'ADMIN')
    assert db.execute(delete(Requerimiento).where(Requerimiento.id==req['id'])).rowcount==0
