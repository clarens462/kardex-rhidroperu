from app.services.cantidades import validar_cantidad_por_unidad
from decimal import Decimal, ROUND_HALF_UP

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.almacen import Almacen
from app.models.lote import Lote
from app.models.movimiento import (
    Movimiento,
    MovimientoDetalle,
)
from app.models.producto import Producto
from app.models.proyecto import Proyecto
from app.models.stock import StockAlmacen
from app.schemas.devolucion import (
    DevolucionCrear,
    DevolucionDetalleRespuesta,
    DevolucionRespuesta,
)
from app.services.auditoria import registrar_auditoria
from app.services.proyecto_scope import contexto_operativo_verificado
from app.services.almacen_operativo import ROLES_HSE, almacen_por_rol, codigo_rol, filtro_roles, rol_almacen, rol_de_codigo, error_configuracion

MONEDA_4 = Decimal("0.0001")
COSTO_6 = Decimal("0.000001")


def registrar_devolucion(
    db: Session,
    datos: DevolucionCrear,
    usuario_id: int,
) -> DevolucionRespuesta:
    """
    Construye una devolucion completa.

    Reglas:
    - La devolucion pertenece a un proyecto.
    - Cada producto se valoriza al mayor costo
      historico registrado en sus lotes.
    - Cada detalle crea un nuevo lote DEVOLUCION.
    - El stock aumenta.
    - NO hace commit.
    - El caller decide commit o rollback.
    """

    # =====================================================
    # 1. ALMACEN
    # =====================================================

    contexto_operativo_verificado(db, usuario_id)
    almacen = db.scalar(
        select(Almacen)
        .where(
            filtro_roles("PRINCIPAL")
        )
        .with_for_update()
    )

    if almacen is None:
        raise HTTPException(
            status_code=409,
            detail=error_configuracion("PRINCIPAL").detail,
        )

    if not almacen.activo:
        raise HTTPException(
            status_code=400,
            detail=f"El almacen {almacen.codigo} esta inactivo.",
        )

    # =====================================================
    # 2. PROYECTO
    # =====================================================

    proyecto = db.scalar(
        select(Proyecto)
        .where(
            Proyecto.id == datos.proyecto_id
        )
        .with_for_update()
    )

    if proyecto is None:
        raise HTTPException(
            status_code=404,
            detail="Proyecto no encontrado.",
        )

    if proyecto.estado.upper() != "ACTIVO":
        raise HTTPException(
            status_code=400,
            detail="El proyecto esta inactivo.",
        )

    # =====================================================
    # 3. PRODUCTOS REPETIDOS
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
                "dentro de una devolucion."
            ),
        )

    # =====================================================
    # 4. NORMALIZAR DOCUMENTO
    # =====================================================

    tipo_documento = datos.tipo_documento.strip()
    numero_documento = datos.numero_documento.strip()

    # =====================================================
    # 5. EVITAR DOCUMENTO DUPLICADO
    # =====================================================

    documento_existente = db.scalar(
        select(Movimiento.id)
        .where(
            Movimiento.tipo == "DEVOLUCION",
            Movimiento.proyecto_id == proyecto.id,
            Movimiento.tipo_documento == tipo_documento,
            Movimiento.numero_documento == numero_documento,
            Movimiento.estado == "CONFIRMADO",
        )
        .limit(1)
    )

    if documento_existente is not None:
        raise HTTPException(
            status_code=409,
            detail=(
                "Ya existe una devolucion confirmada "
                "con ese documento para el proyecto."
            ),
        )

    # =====================================================
    # 6. VALIDAR Y BLOQUEAR PRODUCTOS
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
    # 7. OBTENER MAYOR COSTO HISTORICO
    # =====================================================

    costos_historicos = {}

    for producto_id in sorted(ids_productos):

        costo_maximo = db.scalar(
            select(
                func.max(Lote.costo_unitario)
            )
            .where(
                Lote.almacen_id == almacen.id,
                Lote.producto_id == producto_id,
            )
        )

        producto = productos[producto_id]

        if costo_maximo is None:
            raise HTTPException(
                status_code=409,
                detail=(
                    "No existe costo historico para "
                    f"el producto {producto.codigo}. "
                    "No es posible valorizar "
                    "la devolucion."
                ),
            )

        costos_historicos[producto_id] = (
            Decimal(costo_maximo).quantize(
                COSTO_6,
                rounding=ROUND_HALF_UP,
            )
        )

    # =====================================================
    # 8. CREAR CABECERA DEL MOVIMIENTO
    # =====================================================

    movimiento = Movimiento(
        tipo="DEVOLUCION",
        fecha=datos.fecha,
        almacen_id=almacen.id,
        proyecto_id=proyecto.id,
        proveedor_id=None,
        usuario_id=usuario_id,
        tipo_documento=tipo_documento,
        numero_documento=numero_documento,
        observacion=(
            datos.observacion.strip()
            if datos.observacion
            and datos.observacion.strip()
            else (
                "Devolucion valorizada al "
                "mayor costo historico."
            )
        ),
        estado="CONFIRMADO",
        origen="SISTEMA",
        usuario_legacy=None,
        fecha_registro_legacy=None,
    )

    db.add(movimiento)
    db.flush()

    # =====================================================
    # 9. PROCESAR DETALLES
    # =====================================================

    entradas_por_producto = {
        detalle.producto_id: detalle
        for detalle in datos.detalles
    }

    detalles_respuesta = []

    cantidad_total_devolucion = Decimal("0")
    costo_total_devolucion = Decimal("0")

    for producto_id in sorted(ids_productos):

        entrada = entradas_por_producto[
            producto_id
        ]

        producto = productos[
            producto_id
        ]

        cantidad = validar_cantidad_por_unidad(
            entrada.cantidad,
            producto.unidad,
            codigo=producto.codigo,
        )

        costo_unitario = costos_historicos[
            producto_id
        ]

        costo_total = (
            cantidad
            * costo_unitario
        ).quantize(
            MONEDA_4,
            rounding=ROUND_HALF_UP,
        )

        # -------------------------------------------------
        # DETALLE
        # -------------------------------------------------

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
            metodo_valorizacion=(
                "MAYOR_COSTO_HISTORICO"
            ),
            id_lote_legacy=None,
            cantidad_neta_legacy=None,
            usuario_legacy=None,
            fecha_registro_legacy=None,
            observacion_legacy=None,
        )

        db.add(detalle)
        db.flush()

        # -------------------------------------------------
        # NUEVO LOTE DE DEVOLUCION
        # -------------------------------------------------

        lote = Lote(
            legacy_id=None,
            almacen_id=almacen.id,
            producto_id=producto.id,
            movimiento_detalle_origen_id=detalle.id,
            fecha_entrada=datos.fecha,
            tipo_entrada="DEVOLUCION",
            documento_legacy=None,
            referencia_legacy=None,
            cantidad_inicial=cantidad,
            cantidad_disponible=cantidad,
            costo_unitario=costo_unitario,
        )

        db.add(lote)
        db.flush()

        # -------------------------------------------------
        # BLOQUEAR Y AUMENTAR STOCK
        # -------------------------------------------------

        stock = db.scalar(
            select(StockAlmacen)
            .where(
                StockAlmacen.almacen_id == almacen.id,
                StockAlmacen.producto_id == producto.id,
            )
            .with_for_update()
        )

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
            stock.cantidad
            + cantidad
        )

        db.flush()

        stock_nuevo = stock.cantidad

        # -------------------------------------------------
        # RESPUESTA
        # -------------------------------------------------

        detalles_respuesta.append(
            DevolucionDetalleRespuesta(
                detalle_id=detalle.id,
                lote_id=lote.id,
                producto_id=producto.id,
                codigo=producto.codigo,
                descripcion=producto.descripcion,
                unidad=producto.unidad,
                cantidad=cantidad,
                costo_unitario=costo_unitario,
                costo_total=costo_total,
                metodo_valorizacion=(
                    "MAYOR_COSTO_HISTORICO"
                ),
                stock_anterior=stock_anterior,
                stock_nuevo=stock_nuevo,
            )
        )

        cantidad_total_devolucion += cantidad

        costo_total_devolucion += costo_total

    # =====================================================
    # 10. FLUSH FINAL
    # =====================================================

    db.flush()

    # =====================================================
    # 11. RESPUESTA
    # =====================================================
    registrar_auditoria(
    db=db,
    usuario_id=usuario_id,
    accion="REGISTRAR_DEVOLUCION",
    entidad="MOVIMIENTO",
    entidad_id=movimiento.id,
    detalle=(
        f"Devolucion {movimiento.numero_documento or movimiento.id}"
    ),
    )
    return DevolucionRespuesta(
        movimiento_id=movimiento.id,
        fecha=movimiento.fecha,
        tipo=movimiento.tipo,
        proyecto_id=proyecto.id,
        tipo_documento=(
            movimiento.tipo_documento
        ),
        numero_documento=(
            movimiento.numero_documento
        ),
        total_productos=len(
            detalles_respuesta
        ),
        cantidad_total=(
            cantidad_total_devolucion
        ),
        costo_total=(
            costo_total_devolucion
        ),
        detalles=detalles_respuesta,
    )
