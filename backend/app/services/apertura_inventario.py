"""Official APERTURA transaction worker. Caller owns commit/rollback."""
from datetime import date
from decimal import Decimal, ROUND_HALF_UP
from fastapi import HTTPException
from sqlalchemy import select
from app.models.almacen import Almacen
from app.models.producto import Producto
from app.models.stock import StockAlmacen
from app.models.lote import Lote
from app.models.movimiento import Movimiento, MovimientoDetalle
from app.services.auditoria import registrar_auditoria
from app.services.onboarding_autorizacion import autorizar
from app.services.onboarding_productos import bloquear_tenant, obtener_lote, resumen, validar, impedimento_almacen


def registrar_apertura_inventario(db,usuario_id,identificador,contenido_hash,motivo,aceptar_costo_cero=False):
    actor = autorizar(db,usuario_id)
    bloquear_tenant(db,actor.tenant_id)
    batch = obtener_lote(db,actor,identificador,True)
    if batch.contenido_hash!=contenido_hash:
        raise HTTPException(409,'El contenido no coincide con la confirmación.')
    warehouses=sorted({row['datos']['ALMACEN_CODIGO'].strip().upper() for row in batch.contenido['EXISTENCIAS_INICIALES']
        if isinstance(row['datos'].get('ALMACEN_CODIGO'),str)})
    locked=[]
    for code in warehouses:
        wh=db.scalar(select(Almacen).where(Almacen.codigo==code,Almacen.activo.is_(True)).with_for_update())
        if wh is None:
            raise HTTPException(404,'Almacén no disponible.')
        autorizar(db,usuario_id,'stock.apertura.crear',wh.id)
        locked.append(wh)
    if batch.estado=='COMPLETADO':
        return resumen(batch)
    if batch.estado!='PRODUCTOS':
        raise HTTPException(409,'Confirma primero el catálogo de productos.')
    # Product locks also serialize against direct inventory service callers.
    codes=sorted({r['datos']['CODIGO_PRODUCTO'].strip().upper() for r in batch.contenido['EXISTENCIAS_INICIALES']
        if isinstance(r['datos'].get('CODIGO_PRODUCTO'),str)})
    products={p.codigo:p for p in db.scalars(select(Producto).where(Producto.codigo.in_(codes)).order_by(Producto.id).with_for_update())}
    validation=validar(db,actor,batch.contenido)
    if validation['errores_productos'] or validation['errores_existencias']:
        raise HTTPException(422,validation['errores_productos']+validation['errores_existencias'])
    rows=validation['existencias']
    if not rows:
        raise HTTPException(422,'No hay existencias para abrir. Los productos ya están registrados sin stock.')
    if any(Decimal(r['costo_unitario'])==0 for r in rows) and not aceptar_costo_cero:
        raise HTTPException(422,'Confirma expresamente los productos con costo cero.')
    if len(motivo.strip())<3:
        raise HTTPException(422,'Ingresa el motivo de la apertura.')
    results=[]
    for wh in locked:
        reason=impedimento_almacen(db,wh.id)
        if reason:
            raise HTTPException(409,reason)
        entries=[r for r in rows if r['almacen_id']==wh.id]
        movement=Movimiento(tipo='APERTURA',fecha=date.fromisoformat(entries[0]['fecha']),almacen_id=wh.id,
            usuario_id=actor.id,proyecto_id=None,proveedor_id=None,tipo_documento='APERTURA',
            numero_documento='AP-'+batch.id+'-'+str(wh.id),motivo=motivo.strip(),estado='CONFIRMADO',origen='SISTEMA')
        db.add(movement)
        db.flush()
        for row in entries:
            product=products[row['codigo']]
            q,cost=Decimal(row['cantidad']),Decimal(row['costo_unitario'])
            total=(q*cost).quantize(Decimal('0.0001'),rounding=ROUND_HALF_UP)
            detail=MovimientoDetalle(movimiento_id=movement.id,producto_id=product.id,cantidad=q,
                descripcion_snapshot=product.descripcion,marca_snapshot=product.marca,unidad_snapshot=product.unidad,
                costo_unitario=cost,costo_total=total,metodo_valorizacion='COSTO_APERTURA')
            db.add(detail)
            db.flush()
            lot=Lote(almacen_id=wh.id,producto_id=product.id,movimiento_detalle_origen_id=detail.id,
                fecha_entrada=movement.fecha,tipo_entrada='APERTURA',cantidad_inicial=q,cantidad_disponible=q,costo_unitario=cost)
            db.add(lot)
            stock=db.scalar(select(StockAlmacen).where(StockAlmacen.almacen_id==wh.id,StockAlmacen.producto_id==product.id).with_for_update())
            if stock is None:
                stock=StockAlmacen(almacen_id=wh.id,producto_id=product.id,cantidad=Decimal(0),reservado=Decimal(0),stock_minimo=Decimal(0))
                db.add(stock)
            stock.cantidad=q
            db.flush()
            # Assert persisted values rather than returning optimistic row counts.
            db.refresh(stock)
            db.refresh(lot)
            if stock.cantidad!=q or stock.reservado!=0 or lot.cantidad_disponible!=q or lot.costo_unitario!=cost:
                raise HTTPException(409,'No se pudo comprobar la integridad de la apertura.')
            results.append(dict(fila=row['fila'],producto_id=product.id,almacen_id=wh.id,codigo=product.codigo,
                almacen_codigo=wh.codigo,movimiento_id=movement.id,detalle_id=detail.id,lote_id=lot.id,
                cantidad=str(stock.cantidad),costo_unitario=str(lot.costo_unitario),valor=str(total)))
        registrar_auditoria(db,usuario_id=actor.id,accion='REGISTRAR_APERTURA',entidad='MOVIMIENTO',entidad_id=movement.id,
            detalle=f'Tenant {actor.tenant_id}; almacén {wh.codigo}; lote {batch.id}; hash {batch.contenido_hash}; {movement.numero_documento}; {movement.fecha}; {motivo.strip()}')
    batch.resultado_apertura=results
    batch.estado='COMPLETADO'
    db.flush()
    return resumen(batch)
