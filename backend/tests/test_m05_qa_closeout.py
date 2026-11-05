"""Focused manual/Excel contract against the explicitly selected M05 QA only."""
import os
from datetime import date
from decimal import Decimal
import pytest
from sqlalchemy import select,text
from sqlalchemy.orm import Session
from fastapi import HTTPException
from app.database.connection import engine
from app.main import app
from app.models.producto import Producto
from app.models.usuario import Usuario
from app.models.authorization import Rol
from app.models.proveedor import Proveedor
from app.services.permission import contexto_permiso_catalogo,evaluar_permiso
from app.services.onboarding_autorizacion import autorizar,contexto_producto
from app.services.catalogos_compra import crear_producto_compra
from app.schemas.compra import CompraProductoCrear
from test_onboarding_inventario_m05 import http,workbook

pytestmark=pytest.mark.skipif(os.environ.get('KARDEX_M05_QA_CLOSEOUT')!='1',reason='Explicit M05 QA required')

@pytest.fixture
def qa():
    assert engine.url.database=='kardex_rhidroperu_qa_m05' and engine.url.port==55435
    with engine.connect() as c:
        tx=c.begin()
        db=Session(bind=c,autoflush=False,expire_on_commit=False,join_transaction_mode='create_savepoint')
        db.connection()
        users={k:db.scalar(select(Usuario).where(Usuario.username==v)) for k,v in [('a','qa_m05_a'),('b','qa_m05_b'),('denied','qa_m05_sin_permiso')]}
        try:yield db,users
        finally:
            app.dependency_overrides.clear();db.close();tx.rollback()

def call(qa,method,path,body=None,side='a',raw=None):
    db,users=qa
    return http(db,method,path,body,raw,user=users[side].id)

PAYLOAD=dict(codigo='CLOSEOUT-TX',descripcion='Producto QA transaccional',unidad='UND')

def inventory(db):
    return {t:db.scalar(text('SELECT count(*) FROM '+t)) for t in ('stock_almacen','lotes','movimientos','movimiento_detalles','consumos_fifo')}

def test_manual_restricted_persistence_duplicate_and_no_stock(qa):
    db,u=qa;before=inventory(db)
    status,p=call(qa,'POST','/api/compras/catalogos/productos',PAYLOAD)
    assert status==201,p
    assert db.scalar(text('SELECT tenant_id FROM productos WHERE id=:id'),{'id':p['id']})==u['a'].tenant_id
    assert inventory(db)==before
    assert call(qa,'POST','/api/compras/catalogos/productos',PAYLOAD)[0]==409
    # Same code is allowed independently in B, without changing A.
    status,other=call(qa,'POST','/api/compras/catalogos/productos',PAYLOAD,side='b')
    assert status==201 and other['id']!=p['id']
    assert db.scalar(text('SELECT tenant_id FROM productos WHERE id=:id'),{'id':other['id']})==u['b'].tenant_id

@pytest.mark.parametrize('extra',[{'tenant_id':2},{'tenant_id':999999},{'almacen_id':3},{'producto_id':1}])
def test_client_cannot_choose_ownership_or_warehouse(qa,extra):
    assert call(qa,'POST','/api/compras/catalogos/productos',{**PAYLOAD,**extra})[0]==422

def test_missing_revoked_wrong_scope_and_disabled_module(qa):
    db,u=qa
    assert call(qa,'POST','/api/compras/catalogos/productos',PAYLOAD,side='denied')[0]==403
    assignment=db.scalar(text("SELECT a.id FROM asignaciones_permiso a JOIN permisos p ON p.id=a.permiso_id WHERE a.usuario_id=:id AND p.codigo='catalogos.productos.crear'"),{'id':u['a'].id})
    with db.begin_nested() as nested:
        db.execute(text('UPDATE alcances_permiso SET recurso_clave=:key WHERE asignacion_permiso_id=:id'),{'key':str(u['b'].tenant_id),'id':assignment})
        assert call(qa,'POST','/api/compras/catalogos/productos',PAYLOAD)[0]==403
        nested.rollback()
    with db.begin_nested() as nested:
        db.execute(text('UPDATE asignaciones_permiso SET activo=false WHERE id=:id'),{'id':assignment})
        assert call(qa,'POST','/api/compras/catalogos/productos',PAYLOAD)[0]==403
        nested.rollback()
    with db.begin_nested() as nested:
        db.execute(text('UPDATE tenant_modulos SET habilitado=false WHERE tenant_id=:id'),{'id':u['a'].tenant_id})
        assert call(qa,'POST','/api/compras/catalogos/productos',PAYLOAD)[0]==403
        nested.rollback()

def test_explicit_foreign_or_missing_service_resource_never_replaced(qa):
    db,u=qa
    db.expunge_all()
    from app.services.onboarding_autorizacion import resolver_tenant
    for key in (u['b'].tenant_id,999999):
        with pytest.raises(HTTPException) as error:
            crear_producto_compra(db,CompraProductoCrear(**PAYLOAD),u['a'].id,contexto_recurso=dict(recurso_tipo='tenant',recurso_clave=key,resolver_tenant_recurso=resolver_tenant))
        assert error.value.status_code==403

def test_excel_uses_same_creation_permission_and_stock_is_separate(qa):
    db,u=qa;before=inventory(db)
    raw=workbook([['CLOSEOUT-EXCEL','Producto QA Excel','UND',None]],[])
    status,batch=call(qa,'POST','/api/onboarding/productos/lotes',raw=raw)
    assert status==201,batch
    confirm=dict(contenido_hash=batch['contenido_hash'],confirmar=True)
    assert call(qa,'POST','/api/onboarding/productos/lotes/'+batch['id']+'/productos',confirm)[0]==200
    assert inventory(db)==before
    assert call(qa,'GET','/api/onboarding/productos/lotes/'+batch['id'],side='b')[0]==404
    db.execute(text("UPDATE asignaciones_permiso SET activo=false WHERE usuario_id=:id AND permiso_id=(SELECT id FROM permisos WHERE codigo='catalogos.productos.crear')"),{'id':u['a'].id})
    assert call(qa,'POST','/api/compras/catalogos/productos',PAYLOAD)[0]==403
    raw=workbook([['CLOSEOUT-EXCEL-2','Producto QA denegado','UND',None]],[])
    status,batch=call(qa,'POST','/api/onboarding/productos/lotes',raw=raw)
    assert status==201
    assert call(qa,'POST','/api/onboarding/productos/lotes/'+batch['id']+'/productos',dict(contenido_hash=batch['contenido_hash'],confirmar=True))[0]==403

@pytest.mark.parametrize('role',['ADMIN','ALMACEN','HSE','CONTABILIDAD','CONSULTA','PROVEEDOR'])
def test_manual_six_role_permission_boundary_preserved(qa,role):
    db,u=qa
    actor=u['a']
    r=db.scalar(select(Rol).where(Rol.tenant_id==actor.tenant_id,Rol.codigo==role))
    if r is None:
        r=Rol(tenant_id=actor.tenant_id,codigo=role,nombre=role,es_sistema=True,activo=True);db.add(r);db.flush()
    if role=='PROVEEDOR':
        p=Proveedor(tenant_id=actor.tenant_id,razon_social='Proveedor QA rollback',estado='ACTIVO');db.add(p);db.flush();actor.proveedor_id=p.id
    actor.rol=role;actor.rol_id=r.id;db.flush()
    # Historical internal endpoint is capability-gated for internal roles;
    # supplier must remain denied even with an assignment.
    status,p=call(qa,'POST','/api/compras/catalogos/productos',PAYLOAD)
    assert status==(403 if role=='PROVEEDOR' else 201),p

def test_opening_and_existing_fifo_preserved(qa):
    db,u=qa
    db.expunge_all()  # Bind the service scope before loading business resources.
    from app.services.ajuste import _registrar_ajuste_negativo_verificado
    from app.schemas.ajuste import AjusteNegativoCrear
    from app.models.stock import StockAlmacen
    from app.services.integridad import validar_integridad_kardex
    autorizar(db,u['a'].id)
    p=db.scalar(select(Producto).where(Producto.codigo=='00042'))
    result=_registrar_ajuste_negativo_verificado(db,AjusteNegativoCrear(fecha=date.today(),motivo='FIFO QA closeout',numero_documento='CLOSEOUT-FIFO',detalles=[dict(producto_id=p.id,cantidad=3)]),u['a'].id)
    db.flush()
    assert Decimal(str(result['costo_total']))==Decimal('6.3750')
    assert db.scalar(select(StockAlmacen.cantidad).where(StockAlmacen.producto_id==p.id,StockAlmacen.almacen_id==1))==7
    assert validar_integridad_kardex(db).model_dump().get('total_problemas',0)==0


def test_opening_unauthorized_warehouse_remains_denied(qa):
    db,u=qa;before=inventory(db)
    batch=db.execute(text("SELECT id,contenido_hash FROM onboarding_inventario WHERE tenant_id=:t AND estado='COMPLETADO' LIMIT 1"),{'t':u['a'].tenant_id}).one()
    db.execute(text("DELETE FROM alcances_permiso s USING asignaciones_permiso a,permisos p WHERE s.asignacion_permiso_id=a.id AND a.permiso_id=p.id AND a.usuario_id=:u AND p.codigo='stock.apertura.crear' AND s.recurso_clave='2'"),{'u':u['a'].id})
    assert call(qa,'POST','/api/onboarding/productos/lotes/'+batch.id+'/apertura',dict(confirmar=True,contenido_hash=batch.contenido_hash,motivo='Intento sin almacén autorizado'))[0]==403
    assert inventory(db)==before


def test_other_permissions_do_not_acquire_implicit_context(qa):
    db,u=qa
    for code in ('stock.ver','compras.crear','onboarding.ver'):
        assert contexto_permiso_catalogo(db,u['a'],code)=={}
