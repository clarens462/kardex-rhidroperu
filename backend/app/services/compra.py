from decimal import Decimal

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.almacen import Almacen
from app.models.lote import Lote
from app.models.movimiento import (
    Movimiento,
    MovimientoDetalle,
)
from app.models.producto import Producto
from app.models.proveedor import Proveedor
from app.models.stock import StockAlmacen
from app.schemas.compra import (
    CompraCrear,
    CompraDetalleRespuesta,
    CompraRespuesta,
)
from app.services.auditoria import registrar_auditoria

def registrar_compra(
    db: Session,
    datos: CompraCrear,
    usuario_id: int,
) -> CompraRespuesta:
    """
    Construye una compra completa dentro de la transaccion
    actual.

    IMPORTANTE:
    - Hace flush para obtener IDs.
    - NO hace commit.
    - El caller decide commit o rollback.
    """

    # =====================================================
    # 1. ALMACEN
    # =====================================================

    almacen = db.scalar(
        select(Almacen)
        .where(
            Almacen.codigo == "ALM-001"
        )
    )

    if almacen is None:
        raise HTTPException(
            status_code=500,
            detail="No existe el almacen ALM-001.",
        )

    if not almacen.activo:
        raise HTTPException(
            status_code=400,
            detail="El almacen ALM-001 esta inactivo.",
        )

    # =====================================================
    # 2. PROVEEDOR
    # =====================================================

    proveedor = db.scalar(
    select(Proveedor)
    .where(
        Proveedor.id == datos.proveedor_id
    )
    .with_for_update()
    )

    if proveedor is None:
        raise HTTPException(
            status_code=404,
            detail="Proveedor no encontrado.",
        )

    if proveedor.estado.upper() != "ACTIVO":
        raise HTTPException(
            status_code=400,
            detail="El proveedor esta inactivo.",
        )

    # =====================================================
    # 3. EVITAR PRODUCTOS REPETIDOS EN LA MISMA COMPRA
    # =====================================================

    ids_productos = [
        detalle.producto_id
        for detalle in datos.detalles
    ]

    if len(ids_productos) != len(set(ids_productos)):
        raise HTTPException(
            status_code=400,
            detail=(
                "No se puede repetir el mismo producto "
                "dentro de una compra."
            ),
        )

    # =====================================================
    # 4. EVITAR DOCUMENTO DUPLICADO
    # =====================================================

    documento_existente = db.scalar(
        select(Movimiento.id)
        .where(
            Movimiento.tipo == "COMPRA",
            Movimiento.proveedor_id
            == datos.proveedor_id,
            Movimiento.tipo_documento
            == datos.tipo_documento.strip(),
            Movimiento.numero_documento
            == datos.numero_documento.strip(),
            Movimiento.estado == "CONFIRMADO",
        )
        .limit(1)
    )

    if documento_existente is not None:
        raise HTTPException(
            status_code=409,
            detail=(
                "Ya existe una compra confirmada "
                "con ese documento para el proveedor."
            ),
        )

    # =====================================================
    # 5. VALIDAR Y BLOQUEAR PRODUCTOS
    # =====================================================

    productos = {}

    for producto_id in sorted(ids_productos):
        producto = db.scalar(
            select(Producto)
            .where(
                Producto.id == producto_id
            )
            .with_for_update()
        )

        if producto is None:
            raise HTTPException(
                status_code=404,
                detail=(
                    f"Producto {producto_id} "
                    "no encontrado."
                ),
            )

        if not producto.activo:
            raise HTTPException(
                status_code=400,
                detail=(
                    f"El producto {producto.codigo} "
                    "esta inactivo."
                ),
            )

        productos[producto_id] = producto

    # =====================================================
    # 6. CREAR CABECERA DEL MOVIMIENTO
    # =====================================================

    movimiento = Movimiento(
        tipo="COMPRA",
        fecha=datos.fecha,
        almacen_id=almacen.id,
        proyecto_id=None,
        proveedor_id=proveedor.id,
        usuario_id=usuario_id,
        tipo_documento=datos.tipo_documento.strip(),
        numero_documento=(
            datos.numero_documento.strip()
        ),
        observacion=(
            datos.observacion.strip()
            if datos.observacion
            and datos.observacion.strip()
            else None
        ),
        estado="CONFIRMADO",
        origen="SISTEMA",
        usuario_legacy=None,
        fecha_registro_legacy=None,
    )

    db.add(movimiento)
    db.flush()

    # =====================================================
    # 7. DETALLES + LOTES + STOCK
    # =====================================================

    detalles_respuesta = []

    cantidad_total = Decimal("0")
    costo_total_compra = Decimal("0")

    for entrada in datos.detalles:
        producto = productos[
            entrada.producto_id
        ]

        cantidad = entrada.cantidad
        costo_unitario = entrada.costo_unitario

        costo_total = (
            cantidad * costo_unitario
        )

        # ---------------------------------------------
        # DETALLE DEL MOVIMIENTO
        # ---------------------------------------------

        detalle = MovimientoDetalle(
            movimiento_id=movimiento.id,
            legacy_id=None,
            producto_id=producto.id,
            cantidad=cantidad,
            descripcion_snapshot=producto.descripcion,
            marca_snapshot=producto.marca,
            unidad_snapshot=producto.unidad,
            costo_unitario=costo_unitario,
            costo_total=costo_total,
            metodo_valorizacion="COSTO_COMPRA",
            id_lote_legacy=None,
            cantidad_neta_legacy=None,
            usuario_legacy=None,
            fecha_registro_legacy=None,
            observacion_legacy=None,
        )

        db.add(detalle)
        db.flush()

        # ---------------------------------------------
        # CREAR NUEVO LOTE
        # ---------------------------------------------

        lote = Lote(
            legacy_id=None,
            almacen_id=almacen.id,
            producto_id=producto.id,
            movimiento_detalle_origen_id=detalle.id,
            fecha_entrada=datos.fecha,
            tipo_entrada="COMPRA",
            documento_legacy=None,
            referencia_legacy=None,
            cantidad_inicial=cantidad,
            cantidad_disponible=cantidad,
            costo_unitario=costo_unitario,
        )

        db.add(lote)
        db.flush()

        # ---------------------------------------------
        # BLOQUEAR STOCK DEL PRODUCTO
        # ---------------------------------------------

        stock = db.scalar(
            select(StockAlmacen)
            .where(
                StockAlmacen.almacen_id
                == almacen.id,
                StockAlmacen.producto_id
                == producto.id,
            )
            .with_for_update()
        )

        # En productos nuevos podría no existir aún.
        if stock is None:
            stock = StockAlmacen(
                almacen_id=almacen.id,
                producto_id=producto.id,
                cantidad=Decimal("0"),
                reservado=Decimal("0"),
            )

            db.add(stock)
            db.flush()

        stock_anterior = stock.cantidad

        stock.cantidad = (
            stock.cantidad + cantidad
        )

        db.flush()

        stock_nuevo = stock.cantidad

        # ---------------------------------------------
        # RESPUESTA
        # ---------------------------------------------

        detalles_respuesta.append(
            CompraDetalleRespuesta(
                detalle_id=detalle.id,
                lote_id=lote.id,
                producto_id=producto.id,
                codigo=producto.codigo,
                descripcion=producto.descripcion,
                unidad=producto.unidad,
                cantidad=cantidad,
                costo_unitario=costo_unitario,
                costo_total=costo_total,
                stock_anterior=stock_anterior,
                stock_nuevo=stock_nuevo,
            )
        )

        cantidad_total += cantidad
        costo_total_compra += costo_total

    # =====================================================
    # 8. FLUSH FINAL
    # =====================================================

    db.flush()

    # =====================================================
    # 9. RESPUESTA
    # =====================================================
    registrar_auditoria(
    db=db,
    usuario_id=usuario_id,
    accion="REGISTRAR_COMPRA",
    entidad="MOVIMIENTO",
    entidad_id=movimiento.id,
    detalle=(
        f"Compra {movimiento.numero_documento or movimiento.id}"
    ),
    )
    
    return CompraRespuesta(
        movimiento_id=movimiento.id,
        fecha=movimiento.fecha,
        tipo=movimiento.tipo,
        proveedor_id=proveedor.id,
        tipo_documento=movimiento.tipo_documento,
        numero_documento=movimiento.numero_documento,
        total_productos=len(detalles_respuesta),
        cantidad_total=cantidad_total,
        costo_total=costo_total_compra,
        detalles=detalles_respuesta,
    )
