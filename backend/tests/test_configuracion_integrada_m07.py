import os
from datetime import date
from io import BytesIO
from decimal import Decimal
import pytest
from sqlalchemy import select,text
from sqlalchemy.orm import Session
from openpyxl import load_workbook
from app.database.connection import engine
from app.main import app
from app.models.usuario import Usuario
from app.models.authorization import Rol
from app.models.proveedor import Proveedor
from test_onboarding_inventario_m05 import http
from test_maestros_almacenes_m06 import grant
from app.services.configuracion_excel import plantilla_profesional
from app.models.almacen import Almacen
from app.models.cargo import Cargo

pytestmark=pytest.mark.skipif(os.environ.get('KARDEX_M07_QA')!='1',reason='Verified M07 QA only')

@pytest.fixture
def qa():
    assert engine.url.database=='kardex_rhidroperu_qa_m05' and engine.url.port==55435
    with engine.connect() as c:
        tx=c.begin();db=Session(bind=c,autoflush=False,expire_on_commit=False,join_transaction_mode='create_savepoint');db.connection()
        users={s:db.scalar(select(Usuario).where(Usuario.username=='qa_m07_'+s)) for s in ('a','b','denied')}
        try:yield db,users
        finally:app.dependency_overrides.clear();db.close();tx.rollback()

def call(q,method,path,body=None,side='a',raw=None):
    return http(q[0],method,path,body,raw,user=q[1][side].id)

def warehouse(q,side='a',**extra):
    status,w=call(q,'POST','/api/almacenes',dict(nombre='Almacén prueba M07',generar_codigo=True,**extra),side=side)
    assert status==201,w
    return w

def opening_grant(q,w):
    grant(q[0],q[1]['a'].id,'stock.apertura.crear','almacen',[w['id']])
    grant(q[0],q[1]['a'].id,'stock.ver','almacen',[w['id']])

def manual(q,w,**fields):
    product={**dict(codigo=None,descripcion='Producto M07 exacto',marca='QA',unidad='UND'),**fields}
    return call(q,'POST',f"/api/configuracion/almacenes/{w['id']}/manual",dict(productos=[product],generar_codigos=True))

def confirm(q,batch,phase='productos',**extra):
    return call(q,'POST','/api/onboarding/productos/lotes/'+batch['id']+'/'+phase,dict(confirmar=True,contenido_hash=batch['contenido_hash'],**extra))

def workbook(raw,rows):
    wb=load_workbook(BytesIO(raw));ws=wb.worksheets[0]
    for i,row in enumerate(rows,5):
        for j,value in enumerate(row,1):ws.cell(i,j,value)
    buf=BytesIO();wb.save(buf);return buf.getvalue()

def test_warehouse_auto_manual_identity_and_no_opening_grant(qa):
    a=warehouse(qa);b=warehouse(qa)
    assert a['codigo']!=b['codigo'] and a['codigo'].startswith('ALM-')
    status,w=call(qa,'POST','/api/almacenes',dict(codigo='M07-MANUAL',nombre='Manual'))
    assert status==201
    assert call(qa,'POST','/api/almacenes',dict(codigo='M07-MANUAL',nombre='Duplicado'))[0]==409
    status,cats=call(qa,'GET','/api/onboarding/productos/catalogos')
    assert status==200 and not next(x for x in cats['almacenes'] if x['id']==a['id'])['apertura']
    assert call(qa,'POST','/api/almacenes',dict(codigo='EXPLICITO',generar_codigo=True,nombre='No sobrescribir'))[0]==422

def test_manual_auto_shared_product_opening_and_fifo_fields(qa):
    w=warehouse(qa);opening_grant(qa,w)
    status,b=manual(qa,w,cantidad_inicial='3',costo_unitario='2.123456',fecha_apertura=date.today().isoformat())
    assert status==201 and b['validacion']['productos'][0]['codigo_generado'],b
    code=b['validacion']['productos'][0]['codigo']
    assert confirm(qa,b)[0]==200
    assert qa[0].scalar(text('SELECT count(*) FROM stock_almacen WHERE almacen_id=:id'),{'id':w['id']})==0
    status,result=confirm(qa,b,'apertura',motivo='Apertura manual M07');assert status==200,result
    assert result['apertura'][0]['cantidad']=='3.0000' or Decimal(result['apertura'][0]['cantidad'])==3
    status,replay=confirm(qa,b,'apertura',motivo='Replay M07');assert status==200 and replay['apertura']==result['apertura']
    lot=qa[0].execute(text('SELECT cantidad_inicial,cantidad_disponible,costo_unitario FROM lotes WHERE almacen_id=:id'),{'id':w['id']}).one()
    assert lot.cantidad_inicial==lot.cantidad_disponible==3 and lot.costo_unitario==Decimal('2.123456')
    other=warehouse(qa)
    status,reuse=manual(qa,other);assert status==201 and reuse['validacion']['productos'][0]['codigo']==code
    assert reuse['validacion']['productos'][0]['accion']=='EXISTENTE'
    assert confirm(qa,reuse)[0]==200
    assert qa[0].scalar(text('SELECT count(*) FROM productos WHERE tenant_id=:t AND codigo=:c'),{'t':qa[1]['a'].tenant_id,'c':code})==1
    status,again=manual(qa,w,cantidad_inicial='1',costo_unitario='1',fecha_apertura=date.today().isoformat())
    assert status==201 and again['validacion']['errores_existencias']

def test_context_excel_professional_and_auto_review(qa):
    w=warehouse(qa);opening_grant(qa,w)
    from app.services.configuracion_integrada import plantilla_productos,importar_productos_contextual
    # Establish scope first through HTTP; use a fresh request session for export.
    qa[0].expunge_all()
    raw=plantilla_productos(qa[0],qa[1]['a'].id,w['id'])
    wb=load_workbook(BytesIO(raw));assert wb.sheetnames==['PRODUCTOS_INICIALES','CATALOGOS','INSTRUCCIONES']
    ws=wb.worksheets[0];assert ws.freeze_panes=='A5' and ws.tables
    assert ws.auto_filter.ref is None and ws.tables['DatosIniciales'].autoFilter.ref=='A4:G24'
    assert ws['A1'].value and ws['A4'].font.bold and ws['A5'].number_format=='@'
    data=workbook(raw,[[None,'Producto Excel M07','QA','UND','2','1.25',date.today().isoformat()]])
    status,b=call(qa,'POST',f"/api/configuracion/almacenes/{w['id']}/excel",raw=data)
    assert status==201 and b['validacion']['errores_productos']
    # Query parameter is not supported by the tiny historical HTTP helper; call
    # the same service for this branch using its bound verified actor.
    b=importar_productos_contextual(qa[0],qa[1]['a'].id,w['id'],data,True)
    assert b['validacion']['productos'][0]['codigo_generado']
    assert b['validacion']['existencias'][0]['almacen_id']==w['id']
    assert confirm(qa,b)[0]==200
    assert confirm(qa,b,'apertura',motivo='Excel M07')[0]==200

def test_automatic_identity_ambiguity_similar_names_and_stale_preview(qa):
    w=warehouse(qa)
    s,b=manual(qa,w);assert s==201
    # Another confirmed receipt resolves the same signature first.
    s,second=manual(qa,w);assert s==201
    assert confirm(qa,b)[0]==200
    assert confirm(qa,second)[0]==409
    s,different=manual(qa,w,descripcion='Producto M07 exacto similar');assert s==201
    assert different['validacion']['productos'][0]['accion']=='CREAR'
    code=b['validacion']['productos'][0]['codigo']
    s,explicit=manual(qa,w,codigo='M07-OTRO');assert s==201 and confirm(qa,explicit)[0]==200
    s,ambiguous=manual(qa,w);assert s==201 and ambiguous['validacion']['errores_productos']
    assert confirm(qa,ambiguous)[0]==422

def cargo(qa,name='Cargo ensayo M07'):
    s,c=call(qa,'POST','/api/epp/cargos',dict(nombre=name));assert s==201,c
    return c

def test_worker_manual_cargo_hse_same_id_and_no_accounts(qa):
    db,users=qa;before={t:db.scalar(text('SELECT count(*) FROM '+t)) for t in ('usuarios','asignaciones_permiso','roles','usuario_proyectos') if t!='usuario_proyectos'}
    c=cargo(qa)
    assert call(qa,'POST','/api/epp/cargos',dict(nombre='CARGO ENSAYO M07'))[0]==409
    data=dict(documento='M07-0001',nombre_completo='Persona Ensayo M07',cargo_id=c['id'])
    s,w=call(qa,'POST','/api/configuracion/trabajadores/manual',data);assert s==201,w
    assert call(qa,'POST','/api/configuracion/trabajadores/manual',data)[0]==409
    assert call(qa,'POST','/api/configuracion/trabajadores/manual',dict(nombre_completo='Sin cargo'))[0]==422
    s,rows=call(qa,'GET','/api/epp/trabajadores');assert s==200 and any(x['id']==w['id'] for x in rows)
    assert call(qa,'PATCH',f"/api/epp/cargos/{c['id']}",dict(activo=False))[0]==409
    assert call(qa,'PATCH',f"/api/epp/trabajadores/{w['id']}",dict(nombre_completo='Persona corregida'))[0]==200
    assert call(qa,'PATCH',f"/api/epp/trabajadores/{w['id']}",dict(activo=False))[0]==200
    assert call(qa,'PATCH',f"/api/epp/trabajadores/{w['id']}",dict(activo=True))[0]==200
    assert before=={t:db.scalar(text('SELECT count(*) FROM '+t)) for t in before}

def test_worker_import_unknown_cargo_identity_and_idempotency(qa):
    db,u=qa;c=cargo(qa)
    raw,_=plantilla_profesional('Tenant QA',cargos=[Cargo(id=c['id'],nombre=c['nombre'],descripcion=None)])
    invalid=workbook(raw,[['M07-X','Persona Excel','No existe',None,None,None,None]])
    s,b=call(qa,'POST','/api/configuracion/trabajadores/importaciones',raw=invalid)
    assert s==201 and b['validacion']['errores'][0]['campo']=='CARGO'
    assert call(qa,'POST',f"/api/configuracion/trabajadores/importaciones/{b['id']}/confirmar",dict(confirmar=True,contenido_hash=b['contenido_hash']))[0]==422
    valid=workbook(raw,[['M07-X','Persona Excel',c['nombre'],None,None,None,None],[None,'Persona Sin Documento',c['nombre'],None,None,None,None]])
    s,b=call(qa,'POST','/api/configuracion/trabajadores/importaciones',raw=valid);assert s==201 and not b['validacion']['errores'],b
    payload=dict(confirmar=True,contenido_hash=b['contenido_hash']);path=f"/api/configuracion/trabajadores/importaciones/{b['id']}/confirmar"
    s,r=call(qa,'POST',path,payload);assert s==200 and len(r['resultado'])==2,r
    assert call(qa,'POST',path,payload)==(200,r)
    s,reimport=call(qa,'POST','/api/configuracion/trabajadores/importaciones',raw=valid);assert s==201 and reimport['id']==b['id'] and reimport['estado']=='CONFIRMADO'
    assert call(qa,'GET',f"/api/configuracion/trabajadores/importaciones/{b['id']}",side='b')[0]==404

def test_foreign_resources_and_denied_capabilities(qa):
    a=warehouse(qa);b=warehouse(qa,side='b');c=cargo(qa)
    assert call(qa,'GET',f"/api/configuracion/almacenes/{a['id']}/plantilla",side='b')[0]==404
    assert call(qa,'POST',f"/api/configuracion/almacenes/{b['id']}/manual",dict(productos=[dict(descripcion='Producto',unidad='UND')],generar_codigos=True))[0]==404
    assert call(qa,'POST','/api/configuracion/trabajadores/manual',dict(nombre_completo='Ajeno',cargo_id=c['id']),side='b')[0]==404
    assert call(qa,'GET','/api/epp/trabajadores',side='denied')[0]==403
    assert call(qa,'POST','/api/almacenes',dict(nombre='No autorizado',generar_codigo=True),side='denied')[0]==403
    assert call(qa,'GET','/api/configuracion/trabajadores/plantilla',side='denied')[0]==403


@pytest.mark.parametrize('role',['ADMIN','ALMACEN','HSE','CONTABILIDAD','CONSULTA','PROVEEDOR'])
def test_product_template_six_roles_keep_existing_boundary(qa,role):
    w=warehouse(qa);db,u=qa;actor=u['a']
    r=db.scalar(select(Rol).where(Rol.tenant_id==actor.tenant_id,Rol.codigo==role))
    if not r:
        r=Rol(tenant_id=actor.tenant_id,codigo=role,nombre=role,activo=True,es_sistema=True);db.add(r);db.flush()
    if role=='PROVEEDOR':
        p=Proveedor(tenant_id=actor.tenant_id,razon_social='Proveedor plantilla QA',estado='ACTIVO');db.add(p);db.flush();actor.proveedor_id=p.id
    actor.rol=role;actor.rol_id=r.id;db.flush()
    assert call(qa,'GET',f"/api/configuracion/almacenes/{w['id']}/plantilla")[0]==(200 if role in ('ADMIN','ALMACEN') else 403)

@pytest.mark.parametrize('role',['ADMIN','ALMACEN','HSE','CONTABILIDAD','CONSULTA','PROVEEDOR'])
def test_personnel_six_roles_keep_existing_boundary(qa,role):
    db,u=qa;actor=u['a'];r=db.scalar(select(Rol).where(Rol.tenant_id==actor.tenant_id,Rol.codigo==role))
    if not r:r=Rol(tenant_id=actor.tenant_id,codigo=role,nombre=role,activo=True,es_sistema=True);db.add(r);db.flush()
    if role=='PROVEEDOR':
        p=Proveedor(tenant_id=actor.tenant_id,razon_social='Proveedor M07',estado='ACTIVO');db.add(p);db.flush();actor.proveedor_id=p.id
    actor.rol=role;actor.rol_id=r.id;db.flush()
    assert call(qa,'GET','/api/epp/trabajadores')[0]==(403 if role=='PROVEEDOR' else 200)


def epp_fixture(q):
    from app.models.tipo_epp import TipoEPP
    from app.models.producto import Producto
    from app.models.producto_epp import ProductoEPP
    from app.models.stock import StockAlmacen
    from app.models.lote import Lote
    from app.models.matriz_epp import MatrizEPP,MatrizEPPDetalle
    db,users=q;tenant=users['a'].tenant_id;c=cargo(q)
    s,w=call(q,'POST','/api/configuracion/trabajadores/manual',dict(documento='M07-EPP',nombre_completo='Persona M07 EPP',cargo_id=c['id']));assert s==201
    s,wh=call(q,'POST','/api/almacenes',dict(codigo='HSE-EPP',nombre='HSE QA aislado'));assert s==201
    tipo=TipoEPP(tenant_id=tenant,codigo='M07-TIPO',nombre='Protección QA M07',vida_util_valor=6,vida_util_unidad='MESES',activo=True)
    p=Producto(tenant_id=tenant,codigo='M07-EPP-P',descripcion='Equipo QA M07',unidad='UND',activo=True)
    db.add_all([tipo,p]);db.flush()
    pe=ProductoEPP(producto_id=p.id,tipo_epp_id=tipo.id,activo=True,stock_minimo=0);db.add(pe)
    matrix=MatrizEPP(cargo_id=c['id'],nombre='Matriz QA M07',activo=True,vigencia_desde=date.today());db.add(matrix);db.flush()
    db.add(MatrizEPPDetalle(matriz_epp_id=matrix.id,tipo_epp_id=tipo.id,cantidad_requerida=2,obligatorio=True))
    db.add(StockAlmacen(almacen_id=wh['id'],producto_id=p.id,cantidad=5,reservado=0,stock_minimo=0))
    db.add(Lote(almacen_id=wh['id'],producto_id=p.id,fecha_entrada=date.today(),tipo_entrada='COMPRA',cantidad_inicial=5,cantidad_disponible=5,costo_unitario=3))
    db.flush()
    return w,c,wh,p,pe


def test_real_hse_delivery_fifo_project_boundary_and_historical_worker(qa):
    db,u=qa;worker,c,wh,p,pe=epp_fixture(qa)
    body=dict(fecha=date.today().isoformat(),trabajador_id=worker['id'],numero_documento='M07-EPP-ENTREGA',detalles=[dict(producto_epp_id=pe.id,cantidad=2)])
    assert call(qa,'POST','/api/epp/entregas',{**body,'proyecto_id':99999999})[0]==404
    status,result=call(qa,'POST','/api/epp/entregas',body);assert status==201,result
    assert Decimal(str(result['detalles'][0]['costo_total']))==6
    assert db.scalar(text('SELECT cantidad FROM stock_almacen WHERE almacen_id=:w AND producto_id=:p'),dict(w=wh['id'],p=p.id))==3
    assert call(qa,'POST','/api/epp/entregas',body)[0]==409
    assert call(qa,'GET',f"/api/epp/trabajadores/{worker['id']}/historial")[0]==200
    assert call(qa,'GET',f"/api/epp/trabajadores/{worker['id']}/dotacion")[0]==200
    assert call(qa,'GET',f"/api/epp/trabajadores/{worker['id']}/historial",side='b')[0]==404
    assert call(qa,'GET',f"/api/epp/trabajadores/{worker['id']}/dotacion",side='denied')[0]==403
    snapshot=db.execute(text('SELECT id,trabajador_id,cargo_id,movimiento_id FROM entregas_epp WHERE trabajador_id=:w'),{'w':worker['id']}).all()
    assert call(qa,'PATCH',f"/api/epp/trabajadores/{worker['id']}",dict(nombre_completo='Nombre corregido M07'))[0]==200
    assert snapshot==db.execute(text('SELECT id,trabajador_id,cargo_id,movimiento_id FROM entregas_epp WHERE trabajador_id=:w'),{'w':worker['id']}).all()


@pytest.mark.parametrize('role',['ADMIN','ALMACEN','HSE','CONTABILIDAD','CONSULTA','PROVEEDOR'])
def test_hse_epp_six_role_boundary_restricted(qa,role):
    db,u=qa;worker,c,wh,p,pe=epp_fixture(qa);actor=u['a']
    r=db.scalar(select(Rol).where(Rol.tenant_id==actor.tenant_id,Rol.codigo==role))
    if not r:r=Rol(tenant_id=actor.tenant_id,codigo=role,nombre=role,activo=True,es_sistema=True);db.add(r);db.flush()
    if role=='PROVEEDOR':
        provider=Proveedor(tenant_id=actor.tenant_id,razon_social='Proveedor EPP M07',estado='ACTIVO');db.add(provider);db.flush();actor.proveedor_id=provider.id
    actor.rol=role;actor.rol_id=r.id;db.flush()
    status,data=call(qa,'GET',f"/api/epp/trabajadores/{worker['id']}/dotacion")
    assert status==(200 if role in ('ADMIN','HSE') else 403),data
