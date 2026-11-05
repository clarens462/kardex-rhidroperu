"""Read-only integration contracts on the explicitly selected persistent QA."""
import os
from decimal import Decimal
from urllib.parse import urlencode
import pytest
from sqlalchemy import select,text
from sqlalchemy.orm import Session
from app.database.connection import engine
from app.main import app
from app.models.usuario import Usuario
from app.models.authorization import Rol
from app.models.proveedor import Proveedor
from test_authorization_architecture import http

pytestmark=pytest.mark.skipif(os.environ.get('KARDEX_M05_FINAL_QA')!='1',reason='Explicit M05 isolated QA only')

@pytest.fixture
def qa():
    assert engine.url.database=='kardex_rhidroperu_qa_m05' and engine.url.port==55435
    with engine.connect() as c:
        tx=c.begin();db=Session(bind=c,autoflush=False,expire_on_commit=False,join_transaction_mode='create_savepoint');db.connection()
        users={s:db.scalar(select(Usuario).where(Usuario.username==name)) for s,name in [('a','qa_m05_a'),('b','qa_m05_b'),('denied','qa_m05_sin_permiso')]}
        try:yield db,users
        finally:app.dependency_overrides.clear();db.close();tx.rollback()

def call(qa,path,side='a',query=None,method='GET',body=None):
    db,u=qa
    return http((db,u[side],u['b']),user_id=u[side].id,method=method,path=path,query=urlencode(query or {}).encode(),body=body,full_app=True)

def snapshot(db):
    return {t:db.execute(text('SELECT to_jsonb(t)::text FROM '+t+' t ORDER BY 1')).scalars().all() for t in ('stock_almacen','movimientos','lotes','consumos_fifo','ordenes_compra')}

@pytest.mark.parametrize('term',['00042','Perno QA'])
def test_purchase_search_and_tenant_visibility(qa,term):
    status,rows=call(qa,'/api/compras/catalogos/productos',query=dict(buscar=term))
    assert status==200 and any(r['codigo']=='00042' for r in rows),rows
    assert all('QA' in r['descripcion'] for r in rows)

def test_manual_product_read_both_screens_without_inventory(qa):
    db,u=qa;before=snapshot(db)
    status,p=call(qa,'/api/compras/catalogos/productos',method='POST',body=dict(codigo='FINAL-ROLLBACK',descripcion='Producto final sin stock',unidad='UND'))
    assert status==201,p
    status,rows=call(qa,'/api/compras/catalogos/productos',query=dict(buscar='FINAL-ROLLBACK'))
    assert status==200 and rows[0]['id']==p['id']
    status,data=call(qa,'/api/stock',query=dict(buscar='FINAL-ROLLBACK',incluir_sin_stock=True))
    assert status==200 and data['total']==2,data
    assert all(r['stock_id'] is None and Decimal(r['cantidad'])==0 for r in data['items'])
    assert snapshot(db)==before

def test_opening_stock_totals_and_pagination(qa):
    status,data=call(qa,'/api/stock')
    assert status==200 and data['total']==4,data
    assert Decimal(data['valor_inventario'])==Decimal('68.1250') and Decimal(data['cantidad_total'])==22
    status,first=call(qa,'/api/stock',query=dict(incluir_sin_stock=True,pagina=1,limite=1))
    status2,last=call(qa,'/api/stock',query=dict(incluir_sin_stock=True,pagina=999,limite=1))
    assert status==status2==200 and len(first['items'])==1 and last['items']==[] and first['total']==last['total']
    assert Decimal(first['valor_inventario'])==Decimal('68.1250')

@pytest.mark.parametrize('path',['/api/compras/catalogos/productos','/api/compras/catalogos/unidades','/api/compras/catalogos/almacenes','/api/compras/catalogos/proveedores','/api/stock','/api/stock/almacenes'])
def test_missing_capability_denied(qa,path):
    assert call(qa,path,side='denied')[0]==403

def test_other_tenant_product_and_warehouse_not_visible(qa):
    db,u=qa
    p=db.execute(text("SELECT id FROM productos WHERE tenant_id=:t AND codigo='00042'"),{'t':u['a'].tenant_id}).scalar_one()
    assert call(qa,'/api/stock/'+str(p),side='b')[0]==404
    status,rows=call(qa,'/api/compras/catalogos/productos',side='b',query=dict(buscar='00042'))
    assert status==200 and rows==[]
    assert call(qa,'/api/stock',side='b',query=dict(almacen='ALM-001',incluir_sin_stock=True))[0]==403
    assert call(qa,'/api/stock',query=dict(almacen='QA-RESTRINGIDO'))[0]==403
    assert call(qa,'/api/stock',query=dict(almacen='NO-EXISTE'))[0]==403

def test_warehouse_restriction_applies_before_totals_and_zero_rows(qa):
    db,u=qa
    db.execute(text("DELETE FROM alcances_permiso s USING asignaciones_permiso a,permisos p WHERE s.asignacion_permiso_id=a.id AND a.permiso_id=p.id AND a.usuario_id=:u AND p.codigo='stock.ver' AND s.recurso_clave IN (SELECT id::text FROM almacenes WHERE tenant_id=:t AND codigo='OBRA-01')"),{'u':u['a'].id,'t':u['a'].tenant_id})
    status,data=call(qa,'/api/stock',query=dict(incluir_sin_stock=True))
    assert status==200 and all(r['almacen_codigo']=='ALM-001' for r in data['items']),data
    assert Decimal(data['valor_inventario'])==Decimal('51.25')
    assert call(qa,'/api/stock',query=dict(almacen='OBRA-01'))[0]==403
    status,rows=call(qa,'/api/stock/almacenes')
    assert status==200 and [r['codigo'] for r in rows]==['ALM-001']

def test_invalid_query_contract_and_write_capability_absent(qa):
    assert call(qa,'/api/stock',query=dict(pagina=0))[0]==422
    assert call(qa,'/api/compras/catalogos/productos',query=dict(limite=101))[0]==422
    assert call(qa,'/api/stock/1/minimo',method='PATCH',body=dict(stock_minimo=99))[0]==403

@pytest.mark.parametrize('role',['ADMIN','ALMACEN','CONSULTA','HSE','CONTABILIDAD','PROVEEDOR'])
def test_stock_six_role_boundary(qa,role):
    db,u=qa;actor=u['a']
    r=db.scalar(select(Rol).where(Rol.tenant_id==actor.tenant_id,Rol.codigo==role))
    if r is None:r=Rol(tenant_id=actor.tenant_id,codigo=role,nombre=role,es_sistema=True,activo=True);db.add(r);db.flush()
    if role=='PROVEEDOR':
        p=Proveedor(tenant_id=actor.tenant_id,razon_social='Proveedor final rollback',estado='ACTIVO');db.add(p);db.flush();actor.proveedor_id=p.id
    actor.rol=role;actor.rol_id=r.id;db.flush()
    status,data=call(qa,'/api/stock',query=dict(incluir_sin_stock=True))
    assert status==(200 if role in {'ADMIN','ALMACEN','CONSULTA'} else 403),data
