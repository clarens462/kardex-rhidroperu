from decimal import Decimal, ROUND_HALF_UP

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.almacen import Almacen
from app.models.lote import Lote
from app.models.movimiento import Movimiento, MovimientoDetalle
from app.models.producto import Producto
from app.models.stock import StockAlmacen
from app.schemas.ajuste import (
    AjusteFIFORespuesta,
    AjusteNegativoCrear,
    AjusteNegativoDetalleRespuesta,
    AjusteNegativoRespuesta,
    AjustePositivoCrear,
    AjustePositivoDetalleRespuesta,
    AjustePositivoRespuesta,
)
from app.models.consumo_fifo import ConsumoFIFO


MONEDA_4 = Decimal("0.0001")
COSTO_6 = Decimal("0.000001")


def registrar_ajuste_positivo(
    db: Session,
    datos: AjustePositivoCrear,
) -> AjustePositivoRespuesta:
    """
    Construye un ajuste positivo completo.

    Reglas:
    - Pertenece al almacen, no a un proyecto.
    - Motivo obligatorio.
    - Valoriza al mayor costo historico.
    - Crea un lote AJUSTE_POSITIVO.
    - Aumenta stock.
    - NO hace commit.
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
    # 2. PRODUCTOS REPETIDOS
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
                "dentro de un ajuste positivo."
            ),
        )

    # =====================================================
    # 3. NORMALIZAR DATOS
    # =====================================================

    numero_documento = datos.numero_documento.strip()
    motivo = datos.motivo.strip()

    if not motivo:
        raise HTTPException(
            status_code=400,
            detail="El motivo del ajuste es obligatorio.",
        )

    # =====================================================
    # 4. EVITAR DOCUMENTO DUPLICADO
    # =====================================================

    documento_existente = db.scalar(
        select(Movimiento.id)
        .where(
            Movimiento.tipo == "AJUSTE_POSITIVO",
            Movimiento.tipo_documento == "AJUSTE",
            Movimiento.numero_documento == numero_documento,
            Movimiento.estado == "CONFIRMADO",
        )
        .limit(1)
    )

    if documento_existente is not None:
        raise HTTPException(
            status_code=409,
            detail=(
                "Ya existe un ajuste positivo confirmado "
                "con ese numero de documento."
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
                detail=f"Producto {producto_id} no encontrado.",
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
    # 6. MAYOR COSTO HISTORICO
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
                    "el ajuste positivo."
                ),
            )

        costos_historicos[producto_id] = (
            Decimal(costo_maximo).quantize(
                COSTO_6,
                rounding=ROUND_HALF_UP,
            )
        )

    # =====================================================
    # 7. CREAR MOVIMIENTO
    # =====================================================

    movimiento = Movimiento(
        tipo="AJUSTE_POSITIVO",
        fecha=datos.fecha,
        almacen_id=almacen.id,
        proyecto_id=None,
        proveedor_id=None,
        tipo_documento="AJUSTE",
        numero_documento=numero_documento,
        motivo=motivo,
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
    # 8. PROCESAR DETALLES
    # =====================================================

    entradas_por_producto = {
        detalle.producto_id: detalle
        for detalle in datos.detalles
    }

    detalles_respuesta = []

    cantidad_total_ajuste = Decimal("0")
    costo_total_ajuste = Decimal("0")

    for producto_id in sorted(ids_productos):

        entrada = entradas_por_producto[
            producto_id
        ]

        producto = productos[
            producto_id
        ]

        cantidad = entrada.cantidad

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
            metodo_valorizacion="MAYOR_COSTO_HISTORICO",
            id_lote_legacy=None,
            cantidad_neta_legacy=None,
            usuario_legacy=None,
            fecha_registro_legacy=None,
            observacion_legacy=None,
        )

        db.add(detalle)
        db.flush()

        # -------------------------------------------------
        # NUEVO LOTE
        # -------------------------------------------------

        lote = Lote(
            legacy_id=None,
            almacen_id=almacen.id,
            producto_id=producto.id,
            movimiento_detalle_origen_id=detalle.id,
            fecha_entrada=datos.fecha,
            tipo_entrada="AJUSTE_POSITIVO",
            documento_legacy=None,
            referencia_legacy=None,
            cantidad_inicial=cantidad,
            cantidad_disponible=cantidad,
            costo_unitario=costo_unitario,
        )

        db.add(lote)
        db.flush()

        # -------------------------------------------------
        # STOCK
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
            AjustePositivoDetalleRespuesta(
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

        cantidad_total_ajuste += cantidad
        costo_total_ajuste += costo_total

    # =====================================================
    # 9. FLUSH FINAL
    # =====================================================

    db.flush()

    # =====================================================
    # 10. RESPUESTA
    # =====================================================

    return AjustePositivoRespuesta(
        movimiento_id=movimiento.id,
        fecha=movimiento.fecha,
        tipo=movimiento.tipo,
        tipo_documento=movimiento.tipo_documento,
        numero_documento=movimiento.numero_documento,
        motivo=movimiento.motivo,
        total_productos=len(detalles_respuesta),
        cantidad_total=cantidad_total_ajuste,
        costo_total=costo_total_ajuste,
        detalles=detalles_respuesta,
    )

def registrar_ajuste_negativo(
    db: Session,
    datos: AjusteNegativoCrear,
) -> AjusteNegativoRespuesta:
    """
    Construye un ajuste negativo usando FIFO.

    Reglas:
    - Pertenece al almacen, no a un proyecto.
    - Motivo obligatorio.
    - Consume los lotes mas antiguos.
    - Disminuye stock.
    - Registra consumos FIFO.
    - NO hace commit.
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
    # 2. PRODUCTOS REPETIDOS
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
                "dentro de un ajuste negativo."
            ),
        )

    # =====================================================
    # 3. NORMALIZAR DATOS
    # =====================================================

    numero_documento = datos.numero_documento.strip()
    motivo = datos.motivo.strip()

    if not motivo:
        raise HTTPException(
            status_code=400,
            detail="El motivo del ajuste es obligatorio.",
        )

    # =====================================================
    # 4. EVITAR DOCUMENTO DUPLICADO
    # =====================================================

    documento_existente = db.scalar(
        select(Movimiento.id)
        .where(
            Movimiento.tipo == "AJUSTE_NEGATIVO",
            Movimiento.tipo_documento == "AJUSTE",
            Movimiento.numero_documento == numero_documento,
            Movimiento.estado == "CONFIRMADO",
        )
        .limit(1)
    )

    if documento_existente is not None:
        raise HTTPException(
            status_code=409,
            detail=(
                "Ya existe un ajuste negativo confirmado "
                "con ese numero de documento."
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
                detail=f"Producto {producto_id} no encontrado.",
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
    # 6. CREAR MOVIMIENTO
    # =====================================================

    movimiento = Movimiento(
        tipo="AJUSTE_NEGATIVO",
        fecha=datos.fecha,
        almacen_id=almacen.id,
        proyecto_id=None,
        proveedor_id=None,
        tipo_documento="AJUSTE",
        numero_documento=numero_documento,
        motivo=motivo,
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
    # 7. PROCESAR PRODUCTOS
    # =====================================================

    entradas_por_producto = {
        detalle.producto_id: detalle
        for detalle in datos.detalles
    }

    detalles_respuesta = []

    cantidad_total_ajuste = Decimal("0")
    costo_total_ajuste = Decimal("0")

    for producto_id in sorted(ids_productos):

        entrada = entradas_por_producto[
            producto_id
        ]

        producto = productos[
            producto_id
        ]

        cantidad_solicitada = entrada.cantidad

        # -------------------------------------------------
        # BLOQUEAR STOCK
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
            raise HTTPException(
                status_code=409,
                detail=(
                    f"No existe registro de stock "
                    f"para {producto.codigo}."
                ),
            )

        stock_anterior = stock.cantidad

        disponible_real = (
            stock.cantidad
            - stock.reservado
        )

        if disponible_real < cantidad_solicitada:
            raise HTTPException(
                status_code=409,
                detail=(
                    f"Stock insuficiente para "
                    f"{producto.codigo}. "
                    f"Disponible: {disponible_real}. "
                    f"Solicitado: {cantidad_solicitada}."
                ),
            )

        # -------------------------------------------------
        # OBTENER Y BLOQUEAR LOTES
        # -------------------------------------------------

        lotes = db.scalars(
            select(Lote)
            .where(
                Lote.almacen_id == almacen.id,
                Lote.producto_id == producto.id,
                Lote.cantidad_disponible > 0,
            )
            .order_by(
                Lote.fecha_entrada.asc(),
                Lote.id.asc(),
            )
            .with_for_update()
        ).all()

        saldo_lotes = sum(
            (
                lote.cantidad_disponible
                for lote in lotes
            ),
            Decimal("0"),
        )

        # -------------------------------------------------
        # VERIFICAR INTEGRIDAD ANTES DE AJUSTAR
        # -------------------------------------------------

        if saldo_lotes != stock.cantidad:
            raise HTTPException(
                status_code=409,
                detail=(
                    f"Inconsistencia de inventario para "
                    f"{producto.codigo}. "
                    f"Stock: {stock.cantidad}. "
                    f"Saldo en lotes: {saldo_lotes}."
                ),
            )

        if saldo_lotes < cantidad_solicitada:
            raise HTTPException(
                status_code=409,
                detail=(
                    f"Saldo insuficiente en lotes para "
                    f"{producto.codigo}. "
                    f"Disponible: {saldo_lotes}. "
                    f"Solicitado: {cantidad_solicitada}."
                ),
            )

        # -------------------------------------------------
        # CREAR DETALLE
        # -------------------------------------------------

        detalle = MovimientoDetalle(
            movimiento_id=movimiento.id,
            legacy_id=None,
            producto_id=producto.id,
            cantidad=cantidad_solicitada,
            descripcion_snapshot=producto.descripcion,
            marca_snapshot=producto.marca,
            unidad_snapshot=producto.unidad,
            costo_unitario=None,
            costo_total=Decimal("0"),
            metodo_valorizacion="FIFO",
            id_lote_legacy=None,
            cantidad_neta_legacy=None,
            usuario_legacy=None,
            fecha_registro_legacy=None,
            observacion_legacy=None,
        )

        db.add(detalle)
        db.flush()

        # -------------------------------------------------
        # CONSUMO FIFO
        # -------------------------------------------------

        pendiente = cantidad_solicitada
        costo_total_detalle = Decimal("0")

        fifo_respuesta = []

        for lote in lotes:

            if pendiente <= 0:
                break

            disponible_lote = (
                lote.cantidad_disponible
            )

            if disponible_lote <= 0:
                continue

            cantidad_consumir = min(
                pendiente,
                disponible_lote,
            )

            costo_consumo = (
                cantidad_consumir
                * lote.costo_unitario
            ).quantize(
                MONEDA_4,
                rounding=ROUND_HALF_UP,
            )

            lote.cantidad_disponible = (
                lote.cantidad_disponible
                - cantidad_consumir
            )

            consumo = ConsumoFIFO(
                legacy_id=None,
                movimiento_detalle_id=detalle.id,
                lote_id=lote.id,
                cantidad_consumida=cantidad_consumir,
                costo_unitario_real=lote.costo_unitario,
                costo_total_real=costo_consumo,
                metodo="FIFO",
            )

            db.add(consumo)
            db.flush()

            fifo_respuesta.append(
                AjusteFIFORespuesta(
                    lote_id=lote.id,
                    lote_legacy_id=lote.legacy_id,
                    fecha_entrada=lote.fecha_entrada,
                    tipo_entrada=lote.tipo_entrada,
                    cantidad_consumida=cantidad_consumir,
                    costo_unitario_real=lote.costo_unitario,
                    costo_total_real=costo_consumo,
                )
            )

            costo_total_detalle += costo_consumo

            pendiente -= cantidad_consumir

        # -------------------------------------------------
        # SEGURIDAD
        # -------------------------------------------------

        if pendiente != 0:
            raise HTTPException(
                status_code=409,
                detail=(
                    f"No fue posible completar FIFO "
                    f"para {producto.codigo}. "
                    f"Pendiente: {pendiente}."
                ),
            )

        # -------------------------------------------------
        # COSTO PROMEDIO
        # -------------------------------------------------

        costo_unitario_promedio = (
            costo_total_detalle
            / cantidad_solicitada
        ).quantize(
            COSTO_6,
            rounding=ROUND_HALF_UP,
        )

        detalle.costo_unitario = (
            costo_unitario_promedio
        )

        detalle.costo_total = (
            costo_total_detalle
        )

        # -------------------------------------------------
        # DISMINUIR STOCK
        # -------------------------------------------------

        stock.cantidad = (
            stock.cantidad
            - cantidad_solicitada
        )

        stock_nuevo = stock.cantidad

        db.flush()

        # -------------------------------------------------
        # RESPUESTA
        # -------------------------------------------------

        detalles_respuesta.append(
            AjusteNegativoDetalleRespuesta(
                detalle_id=detalle.id,
                producto_id=producto.id,
                codigo=producto.codigo,
                descripcion=producto.descripcion,
                unidad=producto.unidad,
                cantidad=cantidad_solicitada,
                costo_unitario_promedio=(
                    costo_unitario_promedio
                ),
                costo_total=costo_total_detalle,
                stock_anterior=stock_anterior,
                stock_nuevo=stock_nuevo,
                lotes_consumidos=len(
                    fifo_respuesta
                ),
                fifo=fifo_respuesta,
            )
        )

        cantidad_total_ajuste += (
            cantidad_solicitada
        )

        costo_total_ajuste += (
            costo_total_detalle
        )

    # =====================================================
    # 8. FLUSH FINAL
    # =====================================================

    db.flush()

    # =====================================================
    # 9. RESPUESTA
    # =====================================================

    return AjusteNegativoRespuesta(
        movimiento_id=movimiento.id,
        fecha=movimiento.fecha,
        tipo=movimiento.tipo,
        tipo_documento=movimiento.tipo_documento,
        numero_documento=movimiento.numero_documento,
        motivo=movimiento.motivo,
        total_productos=len(
            detalles_respuesta
        ),
        cantidad_total=(
            cantidad_total_ajuste
        ),
        costo_total=(
            costo_total_ajuste
        ),
        detalles=detalles_respuesta,
    )