from app.services.cantidades import validar_cantidad_por_unidad
from decimal import Decimal, ROUND_HALF_UP

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.almacen import Almacen
from app.models.consumo_fifo import ConsumoFIFO
from app.models.lote import Lote
from app.models.movimiento import (
    Movimiento,
    MovimientoDetalle,
)
from app.models.producto import Producto
from app.models.proyecto import Proyecto
from app.models.stock import StockAlmacen
from app.schemas.entrega import (
    EntregaAnulacionRespuesta,
    EntregaCrear,
    EntregaDetalleRespuesta,
    EntregaFIFORespuesta,
    EntregaRespuesta,
)
from app.services.auditoria import registrar_auditoria
from app.services.proyecto_scope import contexto_operativo_verificado
from app.services.almacen_operativo import ROLES_HSE, almacen_por_rol, codigo_rol, filtro_roles, rol_almacen, rol_de_codigo, error_configuracion


MONEDA_4 = Decimal("0.0001")
COSTO_6 = Decimal("0.000001")


def registrar_entrega(
    db: Session,
    datos: EntregaCrear,
    usuario_id: int,
) -> EntregaRespuesta:
    """
    Construye una entrega completa usando FIFO.

    IMPORTANTE:
    - Bloquea las filas involucradas.
    - Consume primero los lotes más antiguos.
    - Actualiza lotes y stock.
    - Crea consumos_fifo.
    - Registra auditoría.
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
    # 3. EVITAR PRODUCTOS REPETIDOS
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
                "dentro de una entrega."
            ),
        )

    # =====================================================
    # 4. EVITAR DOCUMENTO DUPLICADO
    # =====================================================

    tipo_documento = (datos.tipo_documento or "").strip() or None
    numero_documento = (datos.numero_documento or "").strip() or None

    documento_existente = None if numero_documento is None else db.scalar(
        select(Movimiento.id)
        .where(
            Movimiento.tipo == "ENTREGA",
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
                "Ya existe una entrega confirmada "
                "con ese documento para el proyecto."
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
    # 6. CREAR CABECERA
    # =====================================================

    movimiento = Movimiento(
        tipo="ENTREGA",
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
            else "Salida valorizada mediante FIFO"
        ),
        estado="CONFIRMADO",
        origen="SISTEMA",
        usuario_legacy=None,
        fecha_registro_legacy=None,
    )

    db.add(movimiento)
    db.flush()

    # =====================================================
    # 7. PROCESAR PRODUCTOS EN ORDEN ESTABLE
    # =====================================================

    entradas_por_producto = {
        detalle.producto_id: detalle
        for detalle in datos.detalles
    }

    detalles_respuesta = []

    cantidad_total_entrega = Decimal("0")
    costo_total_entrega = Decimal("0")

    for producto_id in sorted(ids_productos):
        entrada = entradas_por_producto[
            producto_id
        ]

        producto = productos[
            producto_id
        ]

        cantidad_solicitada = (
            validar_cantidad_por_unidad(
                entrada.cantidad,
                producto.unidad,
                codigo=producto.codigo,
            )
        )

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
        # OBTENER Y BLOQUEAR LOTES FIFO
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

        if saldo_lotes < cantidad_solicitada:
            raise HTTPException(
                status_code=409,
                detail=(
                    f"Inconsistencia de inventario para "
                    f"{producto.codigo}. "
                    f"Stock disponible: {disponible_real}. "
                    f"Saldo en lotes: {saldo_lotes}. "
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
        # CONSUMIR FIFO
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

            # ---------------------------------------------
            # ACTUALIZAR LOTE
            # ---------------------------------------------

            lote.cantidad_disponible = (
                lote.cantidad_disponible
                - cantidad_consumir
            )

            # ---------------------------------------------
            # REGISTRAR CONSUMO FIFO
            # ---------------------------------------------

            consumo = ConsumoFIFO(
                legacy_id=None,
                movimiento_detalle_id=detalle.id,
                lote_id=lote.id,
                cantidad_consumida=(
                    cantidad_consumir
                ),
                costo_unitario_real=(
                    lote.costo_unitario
                ),
                costo_total_real=(
                    costo_consumo
                ),
                metodo="FIFO",
            )

            db.add(consumo)
            db.flush()

            fifo_respuesta.append(
                EntregaFIFORespuesta(
                    lote_id=lote.id,
                    lote_legacy_id=lote.legacy_id,
                    fecha_entrada=lote.fecha_entrada,
                    tipo_entrada=lote.tipo_entrada,
                    cantidad_consumida=(
                        cantidad_consumir
                    ),
                    costo_unitario_real=(
                        lote.costo_unitario
                    ),
                    costo_total_real=(
                        costo_consumo
                    ),
                )
            )

            costo_total_detalle += (
                costo_consumo
            )

            pendiente -= (
                cantidad_consumir
            )

        # -------------------------------------------------
        # SEGURIDAD ADICIONAL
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
        # COSTO PROMEDIO DE LA SALIDA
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
        # DESCONTAR STOCK
        # -------------------------------------------------

        stock.cantidad = (
            stock.cantidad
            - cantidad_solicitada
        )

        stock_nuevo = (
            stock.cantidad
        )

        db.flush()

        # -------------------------------------------------
        # RESPUESTA DEL PRODUCTO
        # -------------------------------------------------

        detalles_respuesta.append(
            EntregaDetalleRespuesta(
                detalle_id=detalle.id,
                producto_id=producto.id,
                codigo=producto.codigo,
                descripcion=producto.descripcion,
                unidad=producto.unidad,
                cantidad=(
                    cantidad_solicitada
                ),
                costo_unitario_promedio=(
                    costo_unitario_promedio
                ),
                costo_total=(
                    costo_total_detalle
                ),
                stock_anterior=(
                    stock_anterior
                ),
                stock_nuevo=(
                    stock_nuevo
                ),
                lotes_consumidos=len(
                    fifo_respuesta
                ),
                fifo=fifo_respuesta,
            )
        )

        cantidad_total_entrega += (
            cantidad_solicitada
        )

        costo_total_entrega += (
            costo_total_detalle
        )

    # =====================================================
    # 8. FLUSH FINAL
    # =====================================================

    db.flush()

    # =====================================================
    # 9. AUDITORIA
    # =====================================================

    registrar_auditoria(
        db=db,
        usuario_id=usuario_id,
        accion="REGISTRAR_ENTREGA",
        entidad="MOVIMIENTO",
        entidad_id=movimiento.id,
        detalle=(
            f"Entrega "
            f"{movimiento.numero_documento or movimiento.id}"
        ),
    )

    # =====================================================
    # 10. RESPUESTA
    # =====================================================

    return EntregaRespuesta(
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
            cantidad_total_entrega
        ),
        costo_total=(
            costo_total_entrega
        ),
        detalles=detalles_respuesta,
    )


def anular_entrega(
    db: Session,
    movimiento_id: int,
    motivo: str,
    usuario_id: int,
) -> EntregaAnulacionRespuesta:
    """
    Anula una entrega confirmada del almacen general.

    No elimina historial.

    Revierte:
    - consumos FIFO hacia los lotes originales
    - stock del almacen

    Conserva:
    - movimiento
    - detalles
    - consumos FIFO

    Finalmente cambia el movimiento a ANULADO.
    NO hace commit.
    """

    contexto_operativo_verificado(db, usuario_id)
    motivo_limpio = motivo.strip()

    if len(motivo_limpio) < 5:
        raise HTTPException(
            status_code=400,
            detail=(
                "El motivo de anulacion debe tener "
                "al menos 5 caracteres."
            ),
        )

    # =====================================================
    # 1. MOVIMIENTO
    # =====================================================

    movimiento = db.scalar(
        select(Movimiento)
        .where(
            Movimiento.id == movimiento_id
        )
        .with_for_update()
    )

    if movimiento is None:
        raise HTTPException(
            status_code=404,
            detail="Entrega no encontrada.",
        )

    if movimiento.tipo != "ENTREGA":
        raise HTTPException(
            status_code=400,
            detail=(
                "El movimiento indicado no es "
                "una entrega."
            ),
        )

    if movimiento.estado != "CONFIRMADO":
        raise HTTPException(
            status_code=409,
            detail=(
                "La entrega no puede anularse "
                "porque no esta CONFIRMADA."
            ),
        )

    from app.services.salida_entrega import exigir_anulacion_permitida
    from app.services.devolucion_epp import bloquear_anulacion_entrega
    bloquear_anulacion_entrega(db, movimiento.id)
    exigir_anulacion_permitida(db, movimiento.id, usuario_id)

    # =====================================================
    # 2. ALMACEN GENERAL
    # =====================================================

    almacen = db.scalar(
        select(Almacen)
        .where(
            Almacen.id
            == movimiento.almacen_id
        )
        .with_for_update()
    )

    if almacen is None:
        raise HTTPException(
            status_code=409,
            detail=(
                "El almacen asociado a la entrega "
                "no existe."
            ),
        )

    if rol_almacen(almacen) != "PRINCIPAL":
        raise HTTPException(
            status_code=409,
            detail=(
                "Esta operacion solo permite anular "
                "entregas del almacen principal."
            ),
        )

    # =====================================================
    # 3. PROYECTO
    # =====================================================

    if movimiento.proyecto_id is None:
        raise HTTPException(
            status_code=409,
            detail=(
                "La entrega no tiene proyecto asociado."
            ),
        )

    proyecto = db.scalar(
        select(Proyecto)
        .where(
            Proyecto.id
            == movimiento.proyecto_id
        )
        .with_for_update()
    )

    if proyecto is None:
        raise HTTPException(
            status_code=409,
            detail=(
                "El proyecto asociado a la entrega "
                "no existe."
            ),
        )

    # =====================================================
    # 4. DETALLES
    # =====================================================

    detalles = db.scalars(
        select(MovimientoDetalle)
        .where(
            MovimientoDetalle.movimiento_id
            == movimiento.id
        )
        .order_by(
            MovimientoDetalle.id.asc()
        )
        .with_for_update()
    ).all()

    if not detalles:
        raise HTTPException(
            status_code=409,
            detail=(
                "La entrega no tiene detalles "
                "para revertir."
            ),
        )

    detalle_ids = [
        detalle.id
        for detalle in detalles
    ]

    detalles_por_id = {
        detalle.id: detalle
        for detalle in detalles
    }

    # =====================================================
    # 5. CONSUMOS FIFO
    # =====================================================

    consumos = db.scalars(
        select(ConsumoFIFO)
        .where(
            ConsumoFIFO.movimiento_detalle_id
            .in_(detalle_ids)
        )
        .order_by(
            ConsumoFIFO.id.asc()
        )
        .with_for_update()
    ).all()

    if not consumos:
        raise HTTPException(
            status_code=409,
            detail=(
                "La entrega no tiene trazabilidad "
                "FIFO para revertir."
            ),
        )

    consumos_por_detalle = {}

    for consumo in consumos:
        consumos_por_detalle.setdefault(
            consumo.movimiento_detalle_id,
            [],
        ).append(consumo)

    # Cada detalle debe estar completamente explicado
    # por sus consumos FIFO originales.
    for detalle in detalles:
        total_fifo = sum(
            (
                consumo.cantidad_consumida
                for consumo
                in consumos_por_detalle.get(
                    detalle.id,
                    [],
                )
            ),
            Decimal("0"),
        )

        if total_fifo != detalle.cantidad:
            raise HTTPException(
                status_code=409,
                detail=(
                    "La entrega tiene una inconsistencia "
                    "FIFO y no puede anularse de forma "
                    "automatica."
                ),
            )

    # =====================================================
    # 6. BLOQUEAR PRODUCTOS
    # =====================================================

    producto_ids = sorted(
        {
            detalle.producto_id
            for detalle in detalles
        }
    )

    for producto_id in producto_ids:
        producto = db.scalar(
            select(Producto)
            .where(
                Producto.id == producto_id
            )
            .with_for_update()
        )

        if producto is None:
            raise HTTPException(
                status_code=409,
                detail=(
                    f"Producto {producto_id} "
                    "no encontrado."
                ),
            )

    # =====================================================
    # 7. BLOQUEAR STOCK
    # =====================================================

    stocks = {}

    for producto_id in producto_ids:
        stock = db.scalar(
            select(StockAlmacen)
            .where(
                StockAlmacen.almacen_id
                == almacen.id,
                StockAlmacen.producto_id
                == producto_id,
            )
            .with_for_update()
        )

        if stock is None:
            raise HTTPException(
                status_code=409,
                detail=(
                    f"No existe stock para el producto "
                    f"{producto_id}."
                ),
            )

        stocks[producto_id] = stock

    # =====================================================
    # 8. BLOQUEAR LOTES
    # =====================================================

    lote_ids = sorted(
        {
            consumo.lote_id
            for consumo in consumos
        }
    )

    lotes = {}

    for lote_id in lote_ids:
        lote = db.scalar(
            select(Lote)
            .where(
                Lote.id == lote_id
            )
            .with_for_update()
        )

        if lote is None:
            raise HTTPException(
                status_code=409,
                detail=(
                    f"Lote {lote_id} "
                    "no encontrado."
                ),
            )

        lotes[lote_id] = lote

    # =====================================================
    # 9. CALCULAR REINTEGROS
    # =====================================================

    reintegro_por_lote = {}

    for consumo in consumos:
        detalle = detalles_por_id[
            consumo.movimiento_detalle_id
        ]

        lote = lotes[
            consumo.lote_id
        ]

        if (
            lote.almacen_id != almacen.id
            or lote.producto_id
            != detalle.producto_id
        ):
            raise HTTPException(
                status_code=409,
                detail=(
                    "La trazabilidad FIFO de la entrega "
                    "es inconsistente."
                ),
            )

        reintegro_por_lote[
            lote.id
        ] = (
            reintegro_por_lote.get(
                lote.id,
                Decimal("0"),
            )
            + consumo.cantidad_consumida
        )

    # Validar antes de modificar.
    for lote_id, cantidad in (
        reintegro_por_lote.items()
    ):
        lote = lotes[lote_id]

        nueva_disponible = (
            lote.cantidad_disponible
            + cantidad
        )

        if (
            nueva_disponible
            > lote.cantidad_inicial
        ):
            raise HTTPException(
                status_code=409,
                detail=(
                    f"El lote {lote.id} no puede "
                    "recibir el reintegro completo. "
                    "La entrega podria haber sido "
                    "revertida anteriormente."
                ),
            )

    # =====================================================
    # 10. RESTAURAR LOTES
    # =====================================================

    for lote_id, cantidad in (
        reintegro_por_lote.items()
    ):
        lote = lotes[lote_id]

        lote.cantidad_disponible = (
            lote.cantidad_disponible
            + cantidad
        )

    # =====================================================
    # 11. RESTAURAR STOCK
    # =====================================================

    reintegro_por_producto = {}

    for detalle in detalles:
        reintegro_por_producto[
            detalle.producto_id
        ] = (
            reintegro_por_producto.get(
                detalle.producto_id,
                Decimal("0"),
            )
            + detalle.cantidad
        )

    for producto_id, cantidad in (
        reintegro_por_producto.items()
    ):
        stock = stocks[
            producto_id
        ]

        stock.cantidad = (
            stock.cantidad
            + cantidad
        )

    # =====================================================
    # 12. MARCAR MOVIMIENTO
    # =====================================================

    movimiento.estado = "ANULADO"
    movimiento.motivo = motivo_limpio

    db.flush()

    # =====================================================
    # 13. AUDITORIA
    # =====================================================

    registrar_auditoria(
        db=db,
        usuario_id=usuario_id,
        accion="ANULAR_ENTREGA",
        entidad="MOVIMIENTO",
        entidad_id=movimiento.id,
        detalle=(
            f"Entrega "
            f"{movimiento.numero_documento or movimiento.id} "
            f"anulada. Motivo: {motivo_limpio}"
        ),
    )

    # =====================================================
    # 14. RESPUESTA
    # =====================================================

    cantidad_reintegrada = sum(
        (
            detalle.cantidad
            for detalle in detalles
        ),
        Decimal("0"),
    )

    costo_total = sum(
        (
            detalle.costo_total
            or Decimal("0")
            for detalle in detalles
        ),
        Decimal("0"),
    )

    return EntregaAnulacionRespuesta(
        movimiento_id=movimiento.id,
        numero_documento=(
            movimiento.numero_documento
        ),
        estado=movimiento.estado,
        motivo=movimiento.motivo,
        total_productos=len(detalles),
        cantidad_reintegrada=(
            cantidad_reintegrada
        ),
        costo_total=costo_total,
    )
