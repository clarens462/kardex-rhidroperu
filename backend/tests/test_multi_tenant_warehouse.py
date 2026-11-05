"""MT-02: synthetic A/B only, real PostgreSQL and full lazy FastAPI app.

No historical business rows are copied. Every transaction is rolled back and
synthetic ORM IDs avoid advancing business sequences during successful writes.
"""
from types import SimpleNamespace
from decimal import Decimal
import json

import pytest
from sqlalchemy import text, select, delete, event
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError

from app.database.connection import engine
from app.models.usuario import Usuario
from app.models.stock import StockAlmacen
from app.models.almacen import Almacen
from app.models.producto import Producto
from app.models.proyecto import Proyecto
from app.models.auditoria import Auditoria
from app.models.proveedor import Proveedor
from app.models.movimiento import Movimiento,MovimientoDetalle
from app.models.lote import Lote
from app.models.consumo_fifo import ConsumoFIFO
from app.models.documento_compra import ExpedienteCompra,DocumentoCompra
from app.models.inventario_fisico import OperacionPendienteInventario
from app.services.proyecto_scope import configurar_scope_proyectos
from app.services.permission import resolver_rol_efectivo
from test_authorization_architecture import http


@pytest.fixture
def companies():
    with engine.connect() as conn:
        tx=conn.begin()
        db=Session(bind=conn,autoflush=False,expire_on_commit=False)
        users={}; ids={}
        try:
            for side,tenant in (('A',-81001),('B',-81002)):
                conn.execute(text('INSERT INTO tenants(id,codigo,nombre,activo) VALUES(:id,:code,:name,TRUE)'),dict(id=tenant,code='RHIDROPERU_TEST' if side=='A' else 'EMPRESA_TEST',name='Synthetic '+side))
                area=tenant*10
                conn.execute(text("INSERT INTO areas_organizacionales(id,tenant_id,codigo,nombre,activo) VALUES(:id,:tenant,'TEST','Synthetic area',TRUE)"),dict(id=area,tenant=tenant))
                conn.execute(text("INSERT INTO tenant_modulos(tenant_id,modulo_id,habilitado) VALUES(:tenant,(SELECT id FROM modulos WHERE codigo='warehouse'),TRUE)"),dict(tenant=tenant))
                for index,role in enumerate(('ADMIN','ALMACEN','CONSULTA')):
                    rid=tenant*10-index-10; uid=tenant*10-index-20
                    conn.execute(text('INSERT INTO roles(id,tenant_id,codigo,nombre,activo) VALUES(:id,:tenant,:role,:role,TRUE)'),dict(id=rid,tenant=tenant,role=role))
                    conn.execute(text("INSERT INTO usuarios(id,username,nombre,password_hash,rol,rol_id,tenant_id,area_organizacional_id,activo) VALUES(:id,:name,:name,'not-a-password',:role,:rid,:tenant,:area,TRUE)"),dict(id=uid,name='mt_'+side+'_'+role,role=role,rid=rid,tenant=tenant,area=area))
                    users[side,role]=SimpleNamespace(id=uid,rol=role,rol_id=rid,tenant_id=tenant,area_organizacional_id=area,activo=True)
                    codes=['stock.ver','proyectos.ver']
                    if role in ('ADMIN','ALMACEN'):
                        codes+=['stock.minimo.editar','compras.catalogos.productos.ver','catalogos.productos.crear','catalogos.almacenes.ver','catalogos.unidades.ver']
                        codes+=['catalogos.proveedores.crear','cotizaciones.catalogos.proveedores.ver','compras.crear','compras.simular','historial.ver','movimientos.documentos.ver']
                        codes+=['movimientos.entregas.crear','movimientos.entregas.simular','movimientos.anular','devoluciones.crear','devoluciones.simular']
                        codes+=['movimientos.documentos.crear','documentos.archivo.ver']
                    if role=='ADMIN':codes+=['proyectos.crear','proyectos.editar','proyectos.estado.editar','proyectos.asignaciones.gestionar']
                    for j,code in enumerate(codes):
                        conn.execute(text("INSERT INTO asignaciones_permiso(id,usuario_id,permiso_id,scope_mode,activo) VALUES(:id,:user,(SELECT id FROM permisos WHERE codigo=:code),'GLOBAL',TRUE)"),dict(id=uid*100-j,user=uid,code=code))
                warehouse=tenant*10-30; product=tenant*10-40; stock=tenant*10-50
                ids[side]=dict(tenant=tenant,warehouse=warehouse,product=product,stock=stock)
                supplier=tenant*10-60;ids[side]['supplier']=supplier
                conn.execute(text("INSERT INTO proveedores(id,razon_social,ruc,tenant_id) VALUES(:id,:name,'20999999999',:tenant)"),dict(id=supplier,name='SUPPLIER_'+side,tenant=tenant))
                conn.execute(text("INSERT INTO almacenes(id,codigo,nombre,tenant_id) VALUES(:id,'ALM-001',:name,:tenant)"),dict(id=warehouse,name='WAREHOUSE_'+side,tenant=tenant))
                conn.execute(text("INSERT INTO productos(id,codigo,descripcion,unidad,tenant_id) VALUES(:id,'MT-SHARED-SKU',:name,:unit,:tenant)"),dict(id=product,name='PRODUCT_'+side,unit='UND' if side=='A' else 'FOREIGN_UNIT',tenant=tenant))
                quantity=12 if side=='A' else 9999; cost=5 if side=='A' else 99
                conn.execute(text('INSERT INTO stock_almacen(id,almacen_id,producto_id,cantidad,reservado,stock_minimo) VALUES(:id,:warehouse,:product,:qty,:reserved,4)'),dict(id=stock,warehouse=warehouse,product=product,qty=quantity,reserved=2 if side=='A' else 0))
                conn.execute(text("INSERT INTO lotes(id,almacen_id,producto_id,fecha_entrada,tipo_entrada,cantidad_inicial,cantidad_disponible,costo_unitario) VALUES(:id,:warehouse,:product,'2026-10-13','COMPRA',:qty,:qty,:cost)"),dict(id=stock,warehouse=warehouse,product=product,qty=quantity,cost=cost))
            sequence=[-899000]
            def synthetic_ids(session,ctx,instances):
                if session.info.get('project_principal',(None,))[0] not in (-81001,-81002): return
                for obj in session.new:
                    if isinstance(obj,(Producto,Proyecto,Auditoria,Proveedor,Movimiento,MovimientoDetalle,Lote,ConsumoFIFO,ExpedienteCompra,DocumentoCompra,StockAlmacen,OperacionPendienteInventario)) and obj.id is None:
                        sequence[0]-=1;obj.id=sequence[0]
            event.listen(Session,'before_flush',synthetic_ids)
            yield db,users,ids
        finally:
            if 'synthetic_ids' in locals():event.remove(Session,'before_flush',synthetic_ids)
            from app.main import app
            app.dependency_overrides.clear()
            db.close()
            if tx.is_active:tx.rollback()


def call(companies,side='A',role='ADMIN',**kwargs):
    db,users,_=companies
    resources=(db,users[side,role],users['B','ADMIN'])
    return http(resources,user_id=users[side,role].id,full_app=True,**kwargs)


@pytest.mark.parametrize('side,role',[('A','ADMIN'),('B','ADMIN'),('A','ALMACEN'),('B','ALMACEN'),('A','CONSULTA')])
def test_stock_company_lists_counts_values_and_detail(companies,side,role):
    _,_,ids=companies
    status,data=call(companies,side,role,path='/api/stock',query=b'pagina=1&limite=1&tenant_id=-81002')
    assert status==200 and data['total']==1 and len(data['items'])==1
    status,page=call(companies,side,role,path='/api/stock',query=b'pagina=2&limite=1')
    assert status==200 and page['total']==1 and page['items']==[]
    assert data['items'][0]['producto_id']==ids[side]['product']
    assert Decimal(str(data['cantidad_total']))==(12 if side=='A' else 9999)
    assert Decimal(str(data['valor_inventario']))==(60 if side=='A' else 989901)
    assert 'PRODUCT_'+('B' if side=='A' else 'A') not in json.dumps(data)
    status,item=call(companies,side,role,path='/api/stock/'+str(ids[side]['product']))
    assert status==200 and item['producto_id']==ids[side]['product']
    foreign='B' if side=='A' else 'A'
    status,body=call(companies,side,role,path='/api/stock/'+str(ids[foreign]['product']))
    assert status==404 and 'PRODUCT_'+foreign not in json.dumps(body)
    status,warehouses=call(companies,side,role,path='/api/stock/almacenes')
    assert status==200 and {w['id'] for w in warehouses}=={ids[side]['warehouse']}


@pytest.mark.parametrize('side',['A','B'])
def test_catalogues_company_search_units_and_creation(companies,side):
    db,_,ids=companies
    assert call(companies,side,path='/api/compras/catalogos/productos',query=b'buscar=MT&limite=1')[1][0]['id']==ids[side]['product']
    foreign='B' if side=='A' else 'A'
    assert call(companies,side,path='/api/compras/catalogos/productos',query=('buscar=PRODUCT_'+foreign).encode())==(200,[])
    assert call(companies,side,path='/api/compras/catalogos/unidades')[1]==(['UND'] if side=='A' else ['FOREIGN_UNIT'])
    assert {w['id'] for w in call(companies,side,path='/api/compras/catalogos/almacenes')[1]}=={ids[side]['warehouse']}
    data=dict(codigo='MT-CREATED',descripcion='Own new product',unidad='UND',tenant_id=ids[foreign]['tenant'])
    status,created=call(companies,side,method='POST',path='/api/compras/catalogos/productos',body=data)
    assert status==201
    assert db.scalar(text('SELECT tenant_id FROM productos WHERE id=:id'),dict(id=created['id']))==ids[side]['tenant']
    assert call(companies,side,method='POST',path='/api/compras/catalogos/productos',body=data)[0]==409
    assert call(companies,foreign,method='POST',path='/api/compras/catalogos/productos',body=data)[0]==201


def test_minimum_configuration_own_cross_and_no_quantity_change(companies):
    db,_,ids=companies
    before=db.execute(text('SELECT cantidad,reservado FROM stock_almacen WHERE id=:id'),dict(id=ids['A']['stock'])).one()
    own='/api/stock/'+str(ids['A']['stock'])+'/minimo'
    foreign='/api/stock/'+str(ids['B']['stock'])+'/minimo'
    assert call(companies,method='PATCH',path=own,body=dict(stock_minimo=8))[0]==200
    assert call(companies,method='PATCH',path=foreign,body=dict(stock_minimo=444))[0]==404
    assert db.execute(text('SELECT cantidad,reservado FROM stock_almacen WHERE id=:id'),dict(id=ids['A']['stock'])).one()==before
    assert db.scalar(text('SELECT stock_minimo FROM stock_almacen WHERE id=:id'),dict(id=ids['B']['stock']))==4
    assert call(companies,role='CONSULTA',method='PATCH',path=own,body=dict(stock_minimo=5))[0]==403


@pytest.mark.parametrize('cause',['permission','grant','tenant','area','module'])
def test_security_revocations(companies,cause):
    db,users,_=companies;user=users['A','ADMIN']
    if cause=='permission':db.execute(text("UPDATE permisos SET activo=FALSE WHERE codigo='stock.ver'"))
    elif cause=='grant':db.execute(text("UPDATE asignaciones_permiso SET activo=FALSE WHERE usuario_id=:id AND permiso_id=(SELECT id FROM permisos WHERE codigo='stock.ver')"),dict(id=user.id))
    elif cause=='tenant':db.execute(text('UPDATE tenants SET activo=FALSE WHERE id=:id'),dict(id=user.tenant_id))
    elif cause=='area':db.execute(text('UPDATE areas_organizacionales SET activo=FALSE WHERE id=:id'),dict(id=user.area_organizacional_id))
    else:db.execute(text('UPDATE tenant_modulos SET habilitado=FALSE WHERE tenant_id=:id'),dict(id=user.tenant_id))
    status,data=call(companies,path='/api/stock')
    assert status==403 and 'items' not in data and 'PRODUCT_B' not in json.dumps(data)


def test_without_project_assignment_stock_remains_own_company_capability(companies):
    assert call(companies,role='ALMACEN',path='/api/proyectos')==(200,[])
    assert call(companies,role='ALMACEN',path='/api/stock')[0]==200


@pytest.mark.parametrize('table',['stock_almacen','lotes','movimientos','movimiento_detalles'])
def test_postgresql_cross_company_references(companies,table):
    db,users,ids=companies
    conn=db.connection(); sp=conn.begin_nested()
    if table=='stock_almacen':
        sql='INSERT INTO stock_almacen(id,almacen_id,producto_id) VALUES(-899901,:warehouse,:foreign_product)'
    elif table=='lotes':
        sql="INSERT INTO lotes(id,almacen_id,producto_id,fecha_entrada,tipo_entrada,cantidad_inicial,cantidad_disponible,costo_unitario) VALUES(-899901,:warehouse,:foreign_product,'2026-10-13','COMPRA',1,1,1)"
    elif table=='movimientos':
        sql="INSERT INTO movimientos(id,tipo,fecha,almacen_id,usuario_id) VALUES(-899901,'COMPRA','2026-10-13',:warehouse,:foreign_user)"
    else:
        conn.execute(text("INSERT INTO movimientos(id,tipo,fecha,almacen_id) VALUES(-899901,'COMPRA','2026-10-13',:warehouse)"),dict(warehouse=ids['A']['warehouse']))
        sql="INSERT INTO movimiento_detalles(id,movimiento_id,producto_id,cantidad,descripcion_snapshot,unidad_snapshot) VALUES(-899902,-899901,:foreign_product,1,'Synthetic','UND')"
    try:
        with pytest.raises(IntegrityError) as err:
            conn.execute(text(sql),dict(warehouse=ids['A']['warehouse'],foreign_product=ids['B']['product'],foreign_user=users['B','ADMIN'].id))
        assert err.value.orig.sqlstate=='23514'
    finally:sp.rollback()


def test_cross_project_reference_and_owner_transfer_rejected(companies):
    db,_,ids=companies;conn=db.connection()
    conn.execute(text("INSERT INTO proyectos(id,nombre,estado,tenant_id) VALUES(-899950,'MT_ONLY_B_PROJECT','ACTIVO',:tenant)"),dict(tenant=ids['B']['tenant']))
    for sql in (
        "INSERT INTO movimientos(id,tipo,fecha,almacen_id,proyecto_id) VALUES(-899951,'ENTREGA','2026-10-13',:warehouse,-899950)",
        'UPDATE productos SET tenant_id=:foreign WHERE id=:product'):
        sp=conn.begin_nested()
        try:
            with pytest.raises(IntegrityError):conn.execute(text(sql),dict(warehouse=ids['A']['warehouse'],foreign=ids['B']['tenant'],product=ids['A']['product']))
        finally:sp.rollback()


def test_foreign_delete_and_unbound_internal_stock_denied(companies):
    from app.api.stock import subconsulta_valorizacion_lotes
    from fastapi import HTTPException
    db,users,ids=companies
    with pytest.raises(HTTPException):subconsulta_valorizacion_lotes(db)
    actor=db.get(Usuario,users['A','ADMIN'].id)
    configurar_scope_proyectos(db,actor,resolver_rol_efectivo(db,actor))
    assert db.get(Almacen,ids['B']['warehouse']) is None
    assert db.get(Producto,ids['B']['product']) is None
    assert db.execute(delete(StockAlmacen).where(StockAlmacen.id==ids['B']['stock'])).rowcount==0
    assert db.scalar(text('SELECT count(*) FROM stock_almacen WHERE id=:id'),dict(id=ids['B']['stock']))==1


@pytest.mark.parametrize('side,role',[('A','ADMIN'),('B','ADMIN'),('A','ALMACEN'),('B','ALMACEN')])
def test_purchase_creation_simulation_history_document_read_isolation(companies,side,role):
    db,_,ids=companies
    data=dict(fecha='2026-10-13',proveedor_id=ids[side]['supplier'],almacen_codigo='ALM-001',tipo_documento='FACTURA',numero_documento='MT-ONLY-'+side,
              detalles=[dict(producto_id=ids[side]['product'],cantidad=3,costo_unitario=4)])
    before=db.scalar(text('SELECT cantidad FROM stock_almacen WHERE id=:id'),dict(id=ids[side]['stock']))
    status,response=call(companies,side,role,method='POST',path='/api/compras/simular',body=data)
    assert status==200 and Decimal(str(response['costo_total']))==12
    assert db.scalar(text('SELECT cantidad FROM stock_almacen WHERE id=:id'),dict(id=ids[side]['stock']))==before
    status,response=call(companies,side,role,method='POST',path='/api/compras',body=data)
    assert status==201 and response['almacen_id']==ids[side]['warehouse'] and response['proveedor_id']==ids[side]['supplier']
    assert Decimal(str(response['cantidad_total']))==3 and Decimal(str(response['costo_total']))==12
    assert db.scalar(text('SELECT cantidad FROM stock_almacen WHERE id=:id'),dict(id=ids[side]['stock']))==before+3
    foreign='B' if side=='A' else 'A'
    history=call(companies,side,role,path='/api/compras/historial')[1]
    assert history['total']==1 and history['items'][0]['proveedor_id']==ids[side]['supplier']
    assert call(companies,foreign,role,path='/api/compras/historial')[1]['total']==0
    movement=response['movimiento_id']
    assert call(companies,side,role,path='/api/compras/'+str(movement)+'/documentos')[0]==200
    assert call(companies,foreign,role,path='/api/compras/'+str(movement)+'/documentos')[0]==404


@pytest.mark.parametrize('reference',['supplier','product'])
def test_cross_purchase_reference_has_no_stock_or_lot_effect(companies,reference):
    db,_,ids=companies
    data=dict(fecha='2026-10-13',proveedor_id=ids['B' if reference=='supplier' else 'A']['supplier'],almacen_codigo='ALM-001',tipo_documento='FACTURA',numero_documento='MT-CROSS',
              detalles=[dict(producto_id=ids['B' if reference=='product' else 'A']['product'],cantidad=3,costo_unitario=4)])
    before=db.execute(text('SELECT id,cantidad FROM stock_almacen ORDER BY id')).all()
    status,body=call(companies,method='POST',path='/api/compras',body=data)
    assert status==404 and 'PRODUCT_B' not in json.dumps(body) and 'SUPPLIER_B' not in json.dumps(body)
    assert db.execute(text('SELECT id,cantidad FROM stock_almacen ORDER BY id')).all()==before


def test_supplier_catalogue_creation_is_company_local_and_server_owned(companies):
    db,_,ids=companies
    assert call(companies,path='/api/compras/catalogos/proveedores',query=b'buscar=SUPPLIER_B')==(200,[])
    data=dict(razon_social='MT_NEW_SUPPLIER',ruc='20888888888',tenant_id=ids['B']['tenant'])
    a=call(companies,method='POST',path='/api/compras/catalogos/proveedores',body=data)
    assert a[0]==201 and db.scalar(text('SELECT tenant_id FROM proveedores WHERE id=:id'),dict(id=a[1]['id']))==ids['A']['tenant']
    assert call(companies,method='POST',path='/api/compras/catalogos/proveedores',body=data)[0]==409
    assert call(companies,'B',method='POST',path='/api/compras/catalogos/proveedores',body=data)[0]==201


def test_direct_purchase_service_binds_canonical_company_and_preserves_processor_attribution(companies):
    from app.services.compra import registrar_compra
    from app.schemas.compra import CompraCrear
    from fastapi import HTTPException
    db,users,ids=companies
    data=CompraCrear(fecha='2026-10-13',proveedor_id=ids['A']['supplier'],tipo_documento='FACTURA',numero_documento='MT-SERVICE',
                    detalles=[dict(producto_id=ids['A']['product'],cantidad=1,costo_unitario=2)])
    with pytest.raises(HTTPException):registrar_compra(db,data,users['A','ALMACEN'].id,'ADMIN')
    processor=db.get(Usuario,users['A','ADMIN'].id)
    configurar_scope_proyectos(db,processor,'ADMIN')
    response=registrar_compra(db,data,users['A','ALMACEN'].id,'ALMACEN')
    assert db.scalar(text('SELECT usuario_id FROM movimientos WHERE id=:id'),dict(id=response.movimiento_id))==users['A','ALMACEN'].id


def test_purchase_queue_retains_verified_company_payload_and_attribution(companies):
    from app.models.inventario_fisico import OperacionPendienteInventario
    from app.services.cierre_inventario import _aplicar_operacion_pendiente
    db,users,ids=companies
    db.execute(text("INSERT INTO inventarios_fisicos(id,codigo,almacen_id,estado,creado_por_id,fecha_ajuste,responsable_nombre) VALUES(-899970,'MT_QUEUE_A',:warehouse,'EN_CONTEO',:user,'2026-10-13','Synthetic')"),dict(warehouse=ids['A']['warehouse'],user=users['A','ADMIN'].id))
    data=dict(fecha='2026-10-13',proveedor_id=ids['A']['supplier'],almacen_codigo='ALM-001',tipo_documento='FACTURA',numero_documento='MT-QUEUE',
              detalles=[dict(producto_id=ids['A']['product'],cantidad=2,costo_unitario=3)])
    before=db.scalar(text('SELECT cantidad FROM stock_almacen WHERE id=:id'),dict(id=ids['A']['stock']))
    status,response=call(companies,role='ALMACEN',method='POST',path='/api/compras',body=data)
    assert status==201 and response['almacen_id']==ids['A']['warehouse']
    assert db.scalar(text('SELECT cantidad FROM stock_almacen WHERE id=:id'),dict(id=ids['A']['stock']))==before
    processor=db.get(Usuario,users['A','ADMIN'].id)
    configurar_scope_proyectos(db,processor,'ADMIN')
    pending=db.scalar(select(OperacionPendienteInventario).where(OperacionPendienteInventario.inventario_id==-899970))
    assert pending.usuario_id==users['A','ALMACEN'].id and pending.proveedor_id==ids['A']['supplier']
    movement_id=_aplicar_operacion_pendiente(db,pending,usuario_aplicacion_id=processor.id)
    assert db.scalar(text('SELECT usuario_id FROM movimientos WHERE id=:id'),dict(id=movement_id))==users['A','ALMACEN'].id
    assert db.scalar(text('SELECT cantidad FROM stock_almacen WHERE id=:id'),dict(id=ids['A']['stock']))==before+2
    assert db.scalar(text('SELECT cantidad FROM stock_almacen WHERE id=:id'),dict(id=ids['B']['stock']))==9999


def transaction_projects(companies):
    db,users,ids=companies
    for side in ('A','B'):
        project=ids[side]['tenant']*10-70; origin=project-1
        ids[side]['project']=project
        for pid,name in ((project,'MT_DEST_'+side),(origin,'MT_UNASSIGNED_ORIGIN_'+side)):
            db.execute(text("INSERT INTO proyectos(id,nombre,estado,tenant_id) VALUES(:id,:name,'ACTIVO',:tenant)"),dict(id=pid,name=name,tenant=ids[side]['tenant']))
        db.execute(text('INSERT INTO usuarios_proyectos(usuario_id,proyecto_id,tenant_id,activo) VALUES(:user,:project,:tenant,TRUE)'),dict(user=users[side,'ALMACEN'].id,project=project,tenant=ids[side]['tenant']))
        movement=project-2; detail=project-3
        db.execute(text("INSERT INTO movimientos(id,tipo,fecha,almacen_id,proyecto_id,usuario_id) VALUES(:id,'DEVOLUCION','2026-10-12',:warehouse,:project,:user)"),dict(id=movement,warehouse=ids[side]['warehouse'],project=origin,user=users[side,'ADMIN'].id))
        db.execute(text("INSERT INTO movimiento_detalles(id,movimiento_id,producto_id,cantidad,descripcion_snapshot,unidad_snapshot) VALUES(:id,:movement,:product,1,'Own provenance','UND')"),dict(id=detail,movement=movement,product=ids[side]['product']))
        db.execute(text('UPDATE lotes SET movimiento_detalle_origen_id=:detail,fecha_entrada=\'2026-10-12\' WHERE id=:id'),dict(detail=detail,id=ids[side]['stock']))


def transaction_payload(companies,side='A',number='MT-TRANSACTION'):
    ids=companies[2]
    return dict(fecha='2026-10-13',proyecto_id=ids[side]['project'],tipo_documento='GUIA',numero_documento=number,
                detalles=[dict(producto_id=ids[side]['product'],cantidad=3)])


@pytest.mark.parametrize('side,role',[('A','ADMIN'),('B','ADMIN'),('A','ALMACEN'),('B','ALMACEN')])
def test_delivery_fifo_simulation_annulment_and_return_company_semantics(companies,side,role):
    transaction_projects(companies)
    db,_,ids=companies; foreign='B' if side=='A' else 'A'
    qty=12 if side=='A' else 9999; cost=5 if side=='A' else 99
    data=transaction_payload(companies,side)
    status,response=call(companies,side,role,method='POST',path='/api/entregas/simular',body=data)
    assert status==200 and Decimal(str(response['costo_total']))==3*cost
    assert db.scalar(text('SELECT cantidad FROM stock_almacen WHERE id=:id'),dict(id=ids[side]['stock']))==qty
    status,response=call(companies,side,role,method='POST',path='/api/entregas',body=data)
    assert status==201 and response['proyecto_id']==ids[side]['project']
    assert response['detalles'][0]['fifo'][0]['lote_id']==ids[side]['stock']
    assert Decimal(str(response['costo_total']))==3*cost
    assert 'MT_UNASSIGNED_ORIGIN' not in json.dumps(response) and 'PRODUCT_'+foreign not in json.dumps(response)
    movement=response['movimiento_id']
    assert call(companies,foreign,role,method='POST',path=f'/api/entregas/{movement}/anular',body=dict(motivo='MT verified annulment'))[0]==404
    assert db.scalar(text('SELECT cantidad FROM stock_almacen WHERE id=:id'),dict(id=ids[side]['stock']))==qty-3
    assert call(companies,side,role,method='POST',path=f'/api/entregas/{movement}/anular',body=dict(motivo='MT verified annulment'))[0]==200
    assert db.scalar(text('SELECT cantidad FROM stock_almacen WHERE id=:id'),dict(id=ids[side]['stock']))==qty
    assert db.scalar(text('SELECT cantidad_disponible FROM lotes WHERE id=:id'),dict(id=ids[side]['stock']))==qty
    status,response=call(companies,side,role,method='POST',path='/api/devoluciones/simular',body=data)
    assert status==200 and Decimal(str(response['costo_total']))==3*cost
    assert db.scalar(text('SELECT cantidad FROM stock_almacen WHERE id=:id'),dict(id=ids[side]['stock']))==qty
    status,response=call(companies,side,role,method='POST',path='/api/devoluciones',body=data)
    assert status==201 and Decimal(str(response['costo_total']))==3*cost
    assert db.scalar(text('SELECT cantidad FROM stock_almacen WHERE id=:id'),dict(id=ids[side]['stock']))==qty+3
    assert db.scalar(text('SELECT cantidad FROM stock_almacen WHERE id=:id'),dict(id=ids[foreign]['stock']))==(9999 if side=='A' else 12)


@pytest.mark.parametrize('operation',['entregas','devoluciones'])
@pytest.mark.parametrize('cause',['foreign_project','foreign_product','unassigned','revoked_assignment','no_permission'])
def test_transaction_reference_and_assignment_denials_leave_business_rows_unchanged(companies,operation,cause):
    transaction_projects(companies)
    db,users,ids=companies;data=transaction_payload(companies)
    if cause=='foreign_project':data['proyecto_id']=ids['B']['project']
    elif cause=='foreign_product':data['detalles'][0]['producto_id']=ids['B']['product']
    elif cause=='unassigned':data['proyecto_id']=ids['A']['project']-1
    elif cause=='revoked_assignment':db.execute(text('UPDATE usuarios_proyectos SET activo=FALSE WHERE usuario_id=:id'),dict(id=users['A','ALMACEN'].id))
    else:
        code='movimientos.entregas.crear' if operation=='entregas' else 'devoluciones.crear'
        db.execute(text('UPDATE asignaciones_permiso SET activo=FALSE WHERE usuario_id=:id AND permiso_id=(SELECT id FROM permisos WHERE codigo=:code)'),dict(id=users['A','ALMACEN'].id,code=code))
    before=db.execute(text('SELECT id,cantidad FROM stock_almacen ORDER BY id')).all()
    lots=db.execute(text('SELECT id,cantidad_disponible FROM lotes ORDER BY id')).all()
    status,response=call(companies,role='ALMACEN',method='POST',path='/api/'+operation,body=data)
    assert status==(403 if cause=='no_permission' else 404)
    assert 'PRODUCT_B' not in json.dumps(response) and 'MT_DEST_B' not in json.dumps(response)
    assert db.execute(text('SELECT id,cantidad FROM stock_almacen ORDER BY id')).all()==before
    assert db.execute(text('SELECT id,cantidad_disponible FROM lotes ORDER BY id')).all()==lots


@pytest.mark.parametrize('operation',['entregas','devoluciones'])
def test_transaction_queue_replay_preserves_original_actor_and_company(companies,operation):
    from app.services.cierre_inventario import _aplicar_operacion_pendiente
    transaction_projects(companies)
    db,users,ids=companies
    db.execute(text("INSERT INTO inventarios_fisicos(id,codigo,almacen_id,estado,creado_por_id,fecha_ajuste,responsable_nombre) VALUES(-899970,'MT_QUEUE_TX',:warehouse,'EN_CONTEO',:user,'2026-10-13','Synthetic')"),dict(warehouse=ids['A']['warehouse'],user=users['A','ADMIN'].id))
    status,response=call(companies,role='ALMACEN',method='POST',path='/api/'+operation,body=transaction_payload(companies))
    assert status==201 and response['almacen_id']==ids['A']['warehouse']
    assert db.scalar(text('SELECT cantidad FROM stock_almacen WHERE id=:id'),dict(id=ids['A']['stock']))==12
    processor=db.get(Usuario,users['A','ADMIN'].id);configurar_scope_proyectos(db,processor,'ADMIN')
    pending=db.scalar(select(OperacionPendienteInventario).where(OperacionPendienteInventario.inventario_id==-899970))
    assert pending.usuario_id==users['A','ALMACEN'].id and pending.proyecto_id==ids['A']['project']
    mid=_aplicar_operacion_pendiente(db,pending,usuario_aplicacion_id=processor.id)
    assert db.scalar(text('SELECT usuario_id FROM movimientos WHERE id=:id'),dict(id=mid))==users['A','ALMACEN'].id
    assert db.scalar(text('SELECT cantidad FROM stock_almacen WHERE id=:id'),dict(id=ids['A']['stock']))==(9 if operation=='entregas' else 15)
    assert db.scalar(text('SELECT cantidad FROM stock_almacen WHERE id=:id'),dict(id=ids['B']['stock']))==9999


def test_fifo_order_multiple_lots_and_return_maximum_ignore_foreign_cost(companies):
    transaction_projects(companies)
    db,_,ids=companies
    db.execute(text("INSERT INTO lotes(id,almacen_id,producto_id,fecha_entrada,tipo_entrada,cantidad_inicial,cantidad_disponible,costo_unitario) VALUES(-899980,:warehouse,:product,'2026-10-13','COMPRA',4,4,9)"),dict(warehouse=ids['A']['warehouse'],product=ids['A']['product']))
    db.execute(text('UPDATE stock_almacen SET cantidad=16 WHERE id=:id'),dict(id=ids['A']['stock']))
    data=transaction_payload(companies);data['detalles'][0]['cantidad']=13
    status,response=call(companies,role='ALMACEN',method='POST',path='/api/entregas',body=data)
    assert status==201 and Decimal(str(response['costo_total']))==69
    fifo=response['detalles'][0]['fifo']
    assert [row['lote_id'] for row in fifo]==[ids['A']['stock'],-899980]
    assert [Decimal(str(row['cantidad_consumida'])) for row in fifo]==[12,1]
    data['detalles'][0]['cantidad']=3
    status,response=call(companies,role='ALMACEN',method='POST',path='/api/devoluciones',body=data)
    assert status==201 and Decimal(str(response['costo_total']))==27
    assert db.scalar(text('SELECT cantidad FROM stock_almacen WHERE id=:id'),dict(id=ids['A']['stock']))==6


def test_fifo_cross_company_write_and_unassigned_consumption_read_denied(companies):
    from fastapi import HTTPException
    transaction_projects(companies)
    db,users,ids=companies
    actor=db.get(Usuario,users['A','ALMACEN'].id);configurar_scope_proyectos(db,actor,'ALMACEN')
    assert db.get(Lote,ids['B']['stock']) is None
    # Origin detail is intentionally not assigned, but its physical own lot is
    # usable. Consumption records themselves still require destination scope.
    assert db.get(Lote,ids['A']['stock']) is not None
    origin_detail=ids['A']['project']-3
    db.execute(text("INSERT INTO consumos_fifo(id,movimiento_detalle_id,lote_id,cantidad_consumida,costo_unitario_real,costo_total_real) VALUES(-899985,:detail,:lot,1,5,5)"),dict(detail=origin_detail,lot=ids['A']['stock']))
    assert db.get(ConsumoFIFO,-899985) is None
    db.add(ConsumoFIFO(movimiento_detalle_id=origin_detail,lote_id=ids['B']['stock'],cantidad_consumida=1,costo_unitario_real=99,costo_total_real=99))
    with pytest.raises(HTTPException) as err:db.flush()
    assert err.value.status_code==403


def raw_call(companies,side='A',role='ADMIN',method='GET',path='/',body=b'',content_type=b'application/octet-stream',query=b''):
    """Adapt existing ASGI harness for multipart uploads/binary FileResponse."""
    import asyncio
    from app.main import app
    from app.database.connection import get_db
    from app.core.security import crear_access_token
    db,users,_=companies
    def session():
        with Session(bind=db.bind,autoflush=False,expire_on_commit=False,join_transaction_mode='create_savepoint') as request_db:
            yield request_db
    app.dependency_overrides[get_db]=session
    token,_=crear_access_token(users[side,role].id,'mt-file-test','JWT_ROLE_IS_NOT_AUTHORITY')
    async def request():
        messages=[];sent=False
        async def receive():
            nonlocal sent
            if not sent:
                sent=True;return dict(type='http.request',body=body,more_body=False)
            return dict(type='http.disconnect')
        async def send(msg):messages.append(msg)
        await app(dict(type='http',asgi=dict(version='3.0',spec_version='2.4'),http_version='1.1',method=method,scheme='http',
            path=path,raw_path=path.encode(),query_string=query,headers=[(b'content-type',content_type),(b'authorization',('Bearer '+token).encode())],
            client=('127.0.0.1',12345),server=('testserver',80),root_path=''),receive,send)
        start=[x for x in messages if x['type']=='http.response.start'];assert len(start)==1
        return start[0]['status'],b''.join(x.get('body',b'') for x in messages if x['type']=='http.response.body'),dict(start[0]['headers'])
    return asyncio.run(request())


def upload_body(content=b'%PDF-1.4\nMT-SYNTHETIC',filename='synthetic.pdf'):
    boundary='MTMultipartBoundary'
    body=(f'--{boundary}\r\nContent-Disposition: form-data; name="tipo_documento"\r\n\r\nFACTURA\r\n'
          f'--{boundary}\r\nContent-Disposition: form-data; name="archivo"; filename="{filename}"\r\nContent-Type: application/pdf\r\n\r\n').encode()+content+f'\r\n--{boundary}--\r\n'.encode()
    return body,('multipart/form-data; boundary='+boundary).encode()


def create_file_purchase(companies,side='A',role='ADMIN'):
    ids=companies[2]
    data=dict(fecha='2026-10-13',proveedor_id=ids[side]['supplier'],almacen_codigo='ALM-001',tipo_documento='FACTURA',numero_documento='MT-FILE-'+side,
              detalles=[dict(producto_id=ids[side]['product'],cantidad=1,costo_unitario=4)])
    status,response=call(companies,side,role,method='POST',path='/api/compras',body=data)
    assert status==201
    return response['movimiento_id']


@pytest.mark.parametrize('side,role',[('A','ADMIN'),('B','ADMIN'),('A','ALMACEN'),('B','ALMACEN')])
def test_document_upload_version_download_and_cross_company_metadata_isolation(companies,monkeypatch,tmp_path,side,role):
    from app.services import documento_compra as service
    monkeypatch.setattr(service,'STORAGE_COMPRAS',tmp_path/'compras')
    db,_,ids=companies;foreign='B' if side=='A' else 'A'
    movement=create_file_purchase(companies,side,role)
    body,ctype=upload_body()
    path=f'/api/compras/{movement}/documentos'
    assert raw_call(companies,foreign,role,method='POST',path=path,body=body,content_type=ctype)[0]==404
    assert not list(tmp_path.rglob('*.pdf'))
    status,content,_=raw_call(companies,side,role,method='POST',path=path,body=body,content_type=ctype)
    assert status==201,content
    created=json.loads(content);doc=created['id']
    relative=db.scalar(text('SELECT ruta_relativa FROM documentos_compra WHERE id=:id'),dict(id=doc))
    assert relative.startswith(f"compras/tenant_{ids[side]['tenant']}/")
    assert created['version']==1 and created['estado_documental']=='ADJUNTA'
    assert raw_call(companies,side,role,method='POST',path=path,body=body,content_type=ctype)[0]==409
    download=f'/api/compras/documentos/{doc}/archivo'
    status,file,headers=raw_call(companies,side,role,path=download,query=b'descargar=true&tenant_id=-81002')
    assert status==200 and file==b'%PDF-1.4\nMT-SYNTHETIC'
    assert headers[b'cache-control']==b'private, no-store' and headers[b'x-content-type-options']==b'nosniff'
    assert b'attachment' in headers[b'content-disposition']
    status,file,_=raw_call(companies,foreign,role,path=download)
    assert status==404 and b'MT-SYNTHETIC' not in file and b'synthetic.pdf' not in file
    assert call(companies,foreign,role,path=path)[0]==404
    body2,ctype=upload_body(b'%PDF-1.4\nMT-VERSION2')
    status,content,_=raw_call(companies,side,role,method='POST',path=path,body=body2,content_type=ctype)
    assert status==201 and json.loads(content)['version']==2
    listing=call(companies,side,role,path=path)[1]
    assert listing['total_documentos']==2 and sum(doc['activo'] for doc in listing['documentos'])==1
    assert db.scalar(text('SELECT activo FROM documentos_compra WHERE id=:id'),dict(id=doc)) is False


@pytest.mark.parametrize('attack',['foreign_namespace','traversal','saved_basename','unbound'])
def test_document_physical_path_and_internal_context_fail_closed(companies,monkeypatch,tmp_path,attack):
    from app.services import documento_compra as service
    from fastapi import HTTPException
    monkeypatch.setattr(service,'STORAGE_COMPRAS',tmp_path/'compras')
    db,users,ids=companies
    movement=create_file_purchase(companies)
    body,ctype=upload_body()
    status,content,_=raw_call(companies,method='POST',path=f'/api/compras/{movement}/documentos',body=body,content_type=ctype)
    assert status==201;doc=json.loads(content)['id']
    if attack=='unbound':
        with pytest.raises(HTTPException) as err:service.obtener_archivo_documento_compra(db,doc,'ADMIN')
        assert err.value.status_code==403;return
    if attack=='saved_basename':db.execute(text("UPDATE documentos_compra SET nombre_guardado='../foreign.pdf' WHERE id=:id"),dict(id=doc))
    else:
        path='compras/tenant_-81002/2026/10/CMP_FOREIGN/foreign.pdf' if attack=='foreign_namespace' else '../foreign.pdf'
        foreign=tmp_path/'compras/tenant_-81002/2026/10/CMP_FOREIGN/foreign.pdf'
        foreign.parent.mkdir(parents=True,exist_ok=True);foreign.write_bytes(b'%PDF-FOREIGN-SECRET')
        db.execute(text('UPDATE documentos_compra SET ruta_relativa=:path WHERE id=:id'),dict(path=path,id=doc))
    status,content,_=raw_call(companies,path=f'/api/compras/documentos/{doc}/archivo')
    assert status==500 and b'FOREIGN-SECRET' not in content and b'foreign.pdf' not in content


def test_document_legacy_directory_remains_readable_and_invalid_upload_leaves_no_file(companies,monkeypatch,tmp_path):
    from pathlib import Path
    from app.services import documento_compra as service
    monkeypatch.setattr(service,'STORAGE_COMPRAS',tmp_path/'compras')
    db,_,_=companies;movement=create_file_purchase(companies)
    path=f'/api/compras/{movement}/documentos'
    body,ctype=upload_body(b'not-a-pdf')
    assert raw_call(companies,method='POST',path=path,body=body,content_type=ctype)[0]==415
    assert not list(tmp_path.rglob('*.pdf'))
    body,ctype=upload_body()
    status,content,_=raw_call(companies,method='POST',path=path,body=body,content_type=ctype)
    assert status==201;doc=json.loads(content)['id']
    relative=db.scalar(text('SELECT ruta_relativa FROM documentos_compra WHERE id=:id'),dict(id=doc))
    old=Path(relative);legacy=Path(old.parts[0],*old.parts[2:])
    destination=tmp_path/legacy;destination.parent.mkdir(parents=True,exist_ok=True)
    (tmp_path/old).replace(destination)
    db.execute(text('UPDATE documentos_compra SET ruta_relativa=:path WHERE id=:id'),dict(path=legacy.as_posix(),id=doc))
    status,content,_=raw_call(companies,path=f'/api/compras/documentos/{doc}/archivo')
    assert status==200 and content==b'%PDF-1.4\nMT-SYNTHETIC'


def test_document_failure_after_physical_save_recovers_file_and_database(companies,monkeypatch,tmp_path):
    from app.services import documento_compra as service
    from fastapi import HTTPException
    monkeypatch.setattr(service,'STORAGE_COMPRAS',tmp_path/'compras')
    db,_,_=companies;movement=create_file_purchase(companies)
    def fail_document(session,ctx,instances):
        if any(isinstance(obj,DocumentoCompra) for obj in session.new):
            raise HTTPException(status_code=503,detail='Synthetic database failure')
    event.listen(Session,'before_flush',fail_document)
    try:
        body,ctype=upload_body()
        assert raw_call(companies,method='POST',path=f'/api/compras/{movement}/documentos',body=body,content_type=ctype)[0]==503
    finally:event.remove(Session,'before_flush',fail_document)
    assert not list(tmp_path.rglob('*.pdf')) and not list(tmp_path.rglob('*.tmp'))
    assert db.scalar(text('SELECT count(*) FROM documentos_compra WHERE expediente_compra_id=(SELECT id FROM expedientes_compra WHERE movimiento_id=:id)'),dict(id=movement))==0
    assert db.scalar(text('SELECT estado_documental FROM expedientes_compra WHERE movimiento_id=:id'),dict(id=movement))=='PENDIENTE'


def test_document_permission_revocation_and_validation_contract(companies,monkeypatch,tmp_path):
    from app.services import documento_compra as service
    monkeypatch.setattr(service,'STORAGE_COMPRAS',tmp_path/'compras')
    db,users,_=companies;movement=create_file_purchase(companies);path=f'/api/compras/{movement}/documentos'
    body,ctype=upload_body()
    assert raw_call(companies,role='CONSULTA',method='POST',path=path,body=body,content_type=ctype)[0]==403
    assert raw_call(companies,method='POST',path=path,body=b'',content_type=ctype)[0]==422
    db.execute(text("UPDATE asignaciones_permiso SET activo=FALSE WHERE usuario_id=:id AND permiso_id=(SELECT id FROM permisos WHERE codigo='movimientos.documentos.crear')"),dict(id=users['A','ADMIN'].id))
    assert raw_call(companies,method='POST',path=path,body=body,content_type=ctype)[0]==403
    assert not list(tmp_path.rglob('*.pdf'))


def test_project_name_namespace_create_rename_state_and_foreign_metadata_denial(companies):
    db,_,_=companies
    data=dict(nombre='MT Same Project',tenant_id=-81002)
    a=call(companies,method='POST',path='/api/proyectos',body=data)
    b=call(companies,'B',method='POST',path='/api/proyectos',body=data)
    assert a[0]==b[0]==201 and a[1]['id']!=b[1]['id']
    assert db.scalar(text('SELECT tenant_id FROM proyectos WHERE id=:id'),dict(id=a[1]['id']))==-81001
    assert call(companies,method='POST',path='/api/proyectos',body=dict(nombre='mt same project'))[0]==409
    # A can rename to a name already used by B; same-company conflicts remain409.
    foreign_name=call(companies,'B',method='PATCH',path='/api/proyectos/'+str(b[1]['id']),body=dict(nombre='MT Foreign New Name'))
    assert foreign_name[0]==200
    own=call(companies,method='PATCH',path='/api/proyectos/'+str(a[1]['id']),body=dict(nombre='MT Foreign New Name'))
    assert own[0]==200
    extra=call(companies,method='POST',path='/api/proyectos',body=dict(nombre='MT Extra'))
    assert extra[0]==201
    assert call(companies,method='PATCH',path='/api/proyectos/'+str(extra[1]['id']),body=dict(nombre='mt foreign new name'))[0]==409
    foreign_path='/api/proyectos/'+str(b[1]['id'])
    assert call(companies,method='PATCH',path=foreign_path,body=dict(nombre='MT Attack'))[0]==404
    assert call(companies,method='PATCH',path=foreign_path+'/estado',body=dict(activo=False))[0]==404
    assert db.execute(text('SELECT nombre,estado FROM proyectos WHERE id=:id'),dict(id=b[1]['id'])).one()==('MT Foreign New Name','ACTIVO')
    assert call(companies,method='PATCH',path='/api/proyectos/'+str(a[1]['id'])+'/estado',body=dict(activo=False))[0]==200
    assert call(companies,path='/api/proyectos',query=b'solo_activos=true')[1]==[extra[1]]
    assert call(companies,role='CONSULTA',method='POST',path='/api/proyectos',body=dict(nombre='MT Forbidden'))[0]==403


def test_project_direct_service_binds_company_and_assignments_cannot_cross(companies):
    from app.services.proyecto import crear_proyecto
    from app.schemas.proyecto import ProyectoCrear
    db,users,_=companies
    project=crear_proyecto(db,datos=ProyectoCrear(nombre='MT Bound Project'),usuario_id=users['A','ADMIN'].id)
    assert project.tenant_id==users['A','ADMIN'].tenant_id
    # Clear the test service session, then exercise real administrative API.
    # Its independent request session starts with canonical authenticated scope.
    status,body=call(companies,method='PUT',path=f'/api/proyectos/{project.id}/usuarios/{users["B","ALMACEN"].id}',body=dict(activo=True))
    assert status==404 and 'mt_B' not in json.dumps(body)
    assert db.scalar(text('SELECT count(*) FROM usuarios_proyectos WHERE proyecto_id=:id'),dict(id=project.id))==0
    assert call(companies,method='PUT',path=f'/api/proyectos/{project.id}/usuarios/{users["A","ALMACEN"].id}',body=dict(activo=True))[0]==200
    assert {row['id'] for row in call(companies,role='ALMACEN',path='/api/proyectos')[1]}=={project.id}
