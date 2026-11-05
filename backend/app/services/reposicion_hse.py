from app.services.proyecto_scope import contexto_operativo_verificado, contexto_sesion_verificado
from decimal import (
    Decimal,
    ROUND_HALF_UP,
)

from fastapi import HTTPException

from sqlalchemy import (
    func,
    select,
)

from sqlalchemy.orm import Session

from app.models.activo_hse import (
    ActivoHSE,
    ActivoHSEAsignacion,
)

from app.models.almacen import Almacen

from app.models.consumo_fifo import (
    ConsumoFIFO,
)

from app.models.inspeccion_hse import (
    ChecklistHSEItem,
    InspeccionHSE,
    InspeccionHSEDetalle,
)

from app.models.lote import Lote

from app.models.movimiento import (
    Movimiento,
    MovimientoDetalle,
)

from app.models.producto import Producto

from app.models.reposicion_hse import (
    ReposicionHSE,
)

from app.models.stock import StockAlmacen

from app.schemas.reposicion_hse import (
    EstadoReposicionHSERespuesta,
    ReposicionHSECrear,
    ReposicionHSEFIFORespuesta,
    ReposicionHSERespuesta,
)

from app.services.auditoria import (
    registrar_auditoria,
)
from app.services.almacen_operativo import ROLES_HSE, almacen_por_rol, codigo_rol, filtro_roles, rol_almacen, rol_de_codigo, error_configuracion


MONEDA_4 = Decimal("0.0001")
COSTO_6 = Decimal("0.000001")


ALMACEN_POR_TIPO_ACTIVO = {
    "BOTIQUIN": "BOTIQUIN",
    "KIT_ANTIDERRAME": "KIT",
}


# =========================================================
# UTILIDADES
# =========================================================


def _texto(
    valor: str | None,
) -> str | None:

    if valor is None:
        return None

    valor = valor.strip()

    return valor or None


def _obtener_contexto(
    db: Session,
    inspeccion_detalle_id: int,
    bloquear: bool = False,
    actor=None,
):
    stmt = select(
        InspeccionHSEDetalle
    ).where(
        InspeccionHSEDetalle.id
        == inspeccion_detalle_id
    )

    if bloquear:
        stmt = stmt.with_for_update()

    detalle = db.scalar(stmt)

    if detalle is None:
        raise HTTPException(
            status_code=404,
            detail=(
                "Detalle de inspeccion HSE "
                "no encontrado."
            ),
        )

    inspeccion = db.get(
        InspeccionHSE,
        detalle.inspeccion_id,
    )

    if inspeccion is None:
        raise HTTPException(
            status_code=409,
            detail=(
                "La inspeccion asociada "
                "no existe."
            ),
        )

    activo = db.get(
        ActivoHSE,
        inspeccion.activo_hse_id,
    )

    if activo is None:
        raise HTTPException(
            status_code=409,
            detail=(
                "El activo HSE asociado "
                "no existe."
            ),
        )

    item = db.get(
        ChecklistHSEItem,
        detalle.checklist_item_id,
    )

    if item is None:
        raise HTTPException(
            status_code=409,
            detail=(
                "El item de checklist "
                "asociado no existe."
            ),
        )

    if item.checklist_id != inspeccion.checklist_id:
        raise HTTPException(status_code=409, detail="Referencias de inspeccion HSE inconsistentes.")
    if actor is not None and inspeccion.asignacion_id is not None:
        from app.services.proyecto_scope import proyectos_visibles
        from app.services.permission import resolver_rol_efectivo
        from app.models.proyecto import Proyecto
        assignment = db.get(ActivoHSEAsignacion, inspeccion.asignacion_id)
        if assignment is None or assignment.activo_hse_id != activo.id:
            raise HTTPException(status_code=404, detail="Asignacion HSE no encontrada.")
        if assignment.proyecto_id is not None:
            visible = proyectos_visibles(actor.tenant_id, actor.id, resolver_rol_efectivo(db, actor))
            if db.scalar(select(Proyecto.__table__.c.id).where(
                Proyecto.__table__.c.id == assignment.proyecto_id,
                Proyecto.__table__.c.id.in_(visible))) is None:
                raise HTTPException(status_code=403, detail="Proyecto del actor HSE fuera de alcance.")
    return (detalle, inspeccion, activo, item)


def _cantidad_repuesta(
    db: Session,
    inspeccion_detalle_id: int,
) -> Decimal:

    total = db.scalar(
        select(
            func.coalesce(
                func.sum(
                    ReposicionHSE
                    .cantidad_repuesta
                ),
                0,
            )
        )
        .where(
            ReposicionHSE.inspeccion_detalle_id
            == inspeccion_detalle_id
        )
    )

    return Decimal(total or 0)


# =========================================================
# ESTADO DE UNA NECESIDAD
# =========================================================


def obtener_estado_reposicion_hse(db: Session, inspeccion_detalle_id: int) -> EstadoReposicionHSERespuesta:
    actor = contexto_sesion_verificado(db, permiso_codigo='detalles.ver')
    return _estado_reposicion_hse(db, inspeccion_detalle_id, actor=actor)


def _estado_reposicion_hse(
    db: Session,
    inspeccion_detalle_id: int,
    actor=None,
) -> EstadoReposicionHSERespuesta:
    (
        detalle,
        inspeccion,
        activo,
        item,
    ) = _obtener_contexto(
        db=db,
        inspeccion_detalle_id=(
            inspeccion_detalle_id
        ),
        actor=actor,
    )

    if not detalle.requiere_reposicion:
        raise HTTPException(
            status_code=409,
            detail=(
                "Este detalle de inspeccion "
                "no requiere reposicion."
            ),
        )

    if not item.permite_reposicion:
        raise HTTPException(
            status_code=409,
            detail=(
                "El item del checklist no "
                "permite reposicion."
            ),
        )

    if item.producto_id is None:
        raise HTTPException(
            status_code=409,
            detail=(
                "El item no tiene producto "
                "asociado."
            ),
        )

    producto = db.get(
        Producto,
        item.producto_id,
    )

    if producto is None:
        raise HTTPException(
            status_code=409,
            detail=(
                "Producto de reposicion "
                "no encontrado."
            ),
        )

    requerida = Decimal(
        detalle.cantidad_reponer
        or 0
    )

    repuesta = _cantidad_repuesta(
        db,
        detalle.id,
    )

    pendiente = max(
        requerida - repuesta,
        Decimal("0"),
    )

    return EstadoReposicionHSERespuesta(
        inspeccion_detalle_id=detalle.id,

        inspeccion_id=inspeccion.id,

        activo_hse_id=activo.id,
        activo_codigo=activo.codigo,
        activo_tipo=activo.tipo,

        producto_id=producto.id,
        producto_codigo=producto.codigo,
        producto_descripcion=(
            producto.descripcion
        ),
        unidad=item.unidad,

        cantidad_requerida_reponer=(
            requerida
        ),

        cantidad_repuesta_acumulada=(
            repuesta
        ),

        cantidad_pendiente=pendiente,

        completa=(
            pendiente == Decimal("0")
        ),
    )


# =========================================================
# REGISTRAR REPOSICION FIFO
# =========================================================


def registrar_reposicion_hse(
    db: Session,
    datos: ReposicionHSECrear,
    usuario_id: int,
    usuario_rol: str,
) -> ReposicionHSERespuesta:

    actor = contexto_operativo_verificado(db, usuario_id, usuario_rol, permiso_codigo='reposiciones.crear')
    rol = usuario_rol.strip().upper()

    if rol not in {
        "ADMIN",
        "HSE",
    }:
        raise HTTPException(
            status_code=403,
            detail=(
                "Solo HSE o Administracion "
                "pueden registrar reposiciones."
            ),
        )

    # =====================================================
    # 1. BLOQUEAR NECESIDAD
    #
    # Esto serializa dos intentos simultaneos
    # sobre el mismo faltante.
    # =====================================================

    (
        detalle_inspeccion,
        inspeccion,
        activo,
        item,
    ) = _obtener_contexto(
        db=db,
        inspeccion_detalle_id=(
            datos.inspeccion_detalle_id
        ),
        bloquear=True,
        actor=actor,
    )

    if not detalle_inspeccion.requiere_reposicion:
        raise HTTPException(
            status_code=409,
            detail=(
                "El detalle de inspeccion "
                "no requiere reposicion."
            ),
        )

    if not item.permite_reposicion:
        raise HTTPException(
            status_code=409,
            detail=(
                "El item de checklist no "
                "permite reposicion."
            ),
        )

    if item.producto_id is None:
        raise HTTPException(
            status_code=409,
            detail=(
                "El item no tiene producto "
                "asociado para reposicion."
            ),
        )

    # =====================================================
    # 2. ALMACEN SEGUN TIPO DE ACTIVO
    # =====================================================

    almacen_codigo = (
        ALMACEN_POR_TIPO_ACTIVO.get(
            activo.tipo
        )
    )

    if almacen_codigo is None:

        if activo.tipo == "EXTINTOR":
            raise HTTPException(
                status_code=409,
                detail=(
                    "Los extintores no utilizan "
                    "reposicion automatica desde "
                    "inventario HSE."
                ),
            )

        raise HTTPException(
            status_code=409,
            detail=(
                "El tipo de activo no tiene "
                "almacen de reposicion definido."
            ),
        )

    almacen = db.scalar(
        select(Almacen)
        .where(
            filtro_roles(almacen_codigo)
        )
        .with_for_update()
    )

    if almacen is None:
        raise HTTPException(
            status_code=409,
            detail=error_configuracion(almacen_codigo).detail,
        )

    if not almacen.activo:
        raise HTTPException(
            status_code=409,
            detail=(
                f"El almacen "
                f"{almacen_codigo} "
                f"esta inactivo."
            ),
        )

    # =====================================================
    # 3. PRODUCTO
    # =====================================================

    producto = db.scalar(
        select(Producto)
        .where(
            Producto.id
            == item.producto_id
        )
        .with_for_update()
    )

    if producto is None:
        raise HTTPException(
            status_code=404,
            detail=(
                "Producto de reposicion "
                "no encontrado."
            ),
        )

    if not producto.activo:
        raise HTTPException(
            status_code=409,
            detail=(
                "El producto de reposicion "
                "esta inactivo."
            ),
        )

    # =====================================================
    # 4. CALCULAR SALDO PENDIENTE
    # =====================================================

    requerida = Decimal(
        detalle_inspeccion
        .cantidad_reponer
        or 0
    )

    if requerida <= 0:
        raise HTTPException(
            status_code=409,
            detail=(
                "El detalle no tiene una "
                "cantidad valida por reponer."
            ),
        )

    repuesta_anterior = (
        _cantidad_repuesta(
            db,
            detalle_inspeccion.id,
        )
    )

    pendiente = max(
        requerida
        - repuesta_anterior,
        Decimal("0"),
    )

    if pendiente <= 0:
        raise HTTPException(
            status_code=409,
            detail=(
                "La necesidad de reposicion "
                "ya fue atendida completamente."
            ),
        )

    cantidad = (
        Decimal(datos.cantidad)
        if datos.cantidad is not None
        else pendiente
    )

    if cantidad <= 0:
        raise HTTPException(
            status_code=400,
            detail=(
                "La cantidad a reponer "
                "debe ser mayor que cero."
            ),
        )

    if cantidad > pendiente:
        raise HTTPException(
            status_code=409,
            detail=(
                "La cantidad solicitada supera "
                "el saldo pendiente. "
                f"Pendiente: {pendiente}. "
                f"Solicitado: {cantidad}."
            ),
        )

    # =====================================================
    # 5. STOCK
    # =====================================================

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

    if stock is None:
        raise HTTPException(
            status_code=409,
            detail=(
                f"No existe stock de "
                f"{producto.codigo} "
                f"en {almacen.codigo}."
            ),
        )

    stock_anterior = Decimal(
        stock.cantidad
    )

    disponible_real = (
        Decimal(stock.cantidad)
        - Decimal(stock.reservado)
    )

    if disponible_real < cantidad:
        raise HTTPException(
            status_code=409,
            detail=(
                f"Stock insuficiente en "
                f"{almacen.codigo}. "
                f"Disponible: "
                f"{disponible_real}. "
                f"Solicitado: {cantidad}."
            ),
        )

    # =====================================================
    # 6. LOTES FIFO
    # =====================================================

    lotes = db.scalars(
        select(Lote)
        .where(
            Lote.almacen_id
            == almacen.id,

            Lote.producto_id
            == producto.id,

            Lote.cantidad_disponible
            > 0,
        )
        .order_by(
            Lote.fecha_entrada.asc(),
            Lote.id.asc(),
        )
        .with_for_update()
    ).all()

    saldo_lotes = sum(
        (
            Decimal(
                lote.cantidad_disponible
            )
            for lote in lotes
        ),
        Decimal("0"),
    )

    if saldo_lotes < cantidad:
        raise HTTPException(
            status_code=409,
            detail=(
                "Inconsistencia entre stock "
                "y lotes FIFO. "
                f"Stock disponible: "
                f"{disponible_real}. "
                f"Saldo lotes: {saldo_lotes}. "
                f"Solicitado: {cantidad}."
            ),
        )

    # =====================================================
    # 7. PROYECTO HISTORICO DE LA INSPECCION
    # =====================================================

    proyecto_id = None

    if inspeccion.asignacion_id is not None:

        asignacion = db.get(
            ActivoHSEAsignacion,
            inspeccion.asignacion_id,
        )

        if asignacion is not None:
            proyecto_id = (
                asignacion.proyecto_id
            )

    # =====================================================
    # 8. CABECERA MOVIMIENTO
    # =====================================================

    movimiento = Movimiento(
        tipo="ENTREGA",
        fecha=datos.fecha,

        almacen_id=almacen.id,

        proyecto_id=proyecto_id,
        proveedor_id=None,
        usuario_id=usuario_id,

        tipo_documento=(
            "REPOSICION_HSE"
        ),

        numero_documento=None,

        observacion=(
            _texto(datos.observacion)
            or (
                "Reposicion originada por "
                f"inspeccion HSE "
                f"{inspeccion.id}"
            )
        ),

        motivo="REPOSICION_HSE",

        estado="CONFIRMADO",
        origen="SISTEMA",

        usuario_legacy=None,
        fecha_registro_legacy=None,
    )

    db.add(movimiento)
    db.flush()

    movimiento.numero_documento = (
        f"RHSE-{movimiento.id:08d}"
    )

    # =====================================================
    # 9. DETALLE DE MOVIMIENTO
    # =====================================================

    movimiento_detalle = MovimientoDetalle(
        movimiento_id=movimiento.id,

        legacy_id=None,

        producto_id=producto.id,
        cantidad=cantidad,

        descripcion_snapshot=(
            producto.descripcion
        ),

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

    db.add(movimiento_detalle)
    db.flush()

    # =====================================================
    # 10. CONSUMIR FIFO
    # =====================================================

    pendiente_fifo = cantidad

    costo_total = Decimal("0")

    fifo_respuesta = []

    for lote in lotes:

        if pendiente_fifo <= 0:
            break

        disponible_lote = Decimal(
            lote.cantidad_disponible
        )

        if disponible_lote <= 0:
            continue

        consumir = min(
            pendiente_fifo,
            disponible_lote,
        )

        costo_consumo = (
            consumir
            * Decimal(
                lote.costo_unitario
            )
        ).quantize(
            MONEDA_4,
            rounding=ROUND_HALF_UP,
        )

        lote.cantidad_disponible = (
            disponible_lote
            - consumir
        )

        consumo = ConsumoFIFO(
            legacy_id=None,

            movimiento_detalle_id=(
                movimiento_detalle.id
            ),

            lote_id=lote.id,

            cantidad_consumida=(
                consumir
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
            ReposicionHSEFIFORespuesta(
                lote_id=lote.id,

                fecha_entrada=(
                    lote.fecha_entrada
                ),

                tipo_entrada=(
                    lote.tipo_entrada
                ),

                cantidad_consumida=(
                    consumir
                ),

                costo_unitario=(
                    lote.costo_unitario
                ),

                costo_total=(
                    costo_consumo
                ),
            )
        )

        costo_total += costo_consumo

        pendiente_fifo -= consumir

    if pendiente_fifo != 0:
        raise HTTPException(
            status_code=409,
            detail=(
                "No fue posible completar "
                "el consumo FIFO. "
                f"Pendiente: "
                f"{pendiente_fifo}."
            ),
        )

    # =====================================================
    # 11. VALORIZACION
    # =====================================================

    costo_unitario_promedio = (
        costo_total
        / cantidad
    ).quantize(
        COSTO_6,
        rounding=ROUND_HALF_UP,
    )

    movimiento_detalle.costo_unitario = (
        costo_unitario_promedio
    )

    movimiento_detalle.costo_total = (
        costo_total
    )

    # =====================================================
    # 12. ACTUALIZAR STOCK
    # =====================================================

    stock.cantidad = (
        Decimal(stock.cantidad)
        - cantidad
    )

    stock_nuevo = Decimal(
        stock.cantidad
    )

    # =====================================================
    # 13. TRAZABILIDAD REPOSICION
    # =====================================================

    reposicion = ReposicionHSE(
        inspeccion_detalle_id=(
            detalle_inspeccion.id
        ),

        movimiento_detalle_id=(
            movimiento_detalle.id
        ),

        cantidad_repuesta=cantidad,

        usuario_id=usuario_id,
    )

    db.add(reposicion)
    db.flush()

    # =====================================================
    # 14. SALDO NUEVO
    # =====================================================

    repuesta_acumulada = (
        repuesta_anterior
        + cantidad
    )

    pendiente_nuevo = max(
        requerida
        - repuesta_acumulada,
        Decimal("0"),
    )

    # =====================================================
    # 15. AUDITORIA
    # =====================================================

    registrar_auditoria(
        db=db,
        usuario_id=usuario_id,

        accion="REGISTRAR_REPOSICION_HSE",

        entidad="REPOSICION_HSE",

        entidad_id=reposicion.id,

        detalle=(
            f"Reposicion HSE "
            f"{movimiento.numero_documento}: "
            f"{producto.codigo} "
            f"x {cantidad} desde "
            f"{almacen.codigo}"
        ),
    )

    db.flush()

    # =====================================================
    # 16. RESPUESTA
    # =====================================================

    return ReposicionHSERespuesta(
        reposicion_id=reposicion.id,

        inspeccion_detalle_id=(
            detalle_inspeccion.id
        ),

        inspeccion_id=inspeccion.id,

        activo_hse_id=activo.id,
        activo_codigo=activo.codigo,
        activo_tipo=activo.tipo,

        almacen_id=almacen.id,
        almacen_codigo=almacen.codigo,

        producto_id=producto.id,
        producto_codigo=producto.codigo,
        producto_descripcion=(
            producto.descripcion
        ),
        unidad=producto.unidad,

        cantidad_requerida_reponer=(
            requerida
        ),

        cantidad_repuesta_anterior=(
            repuesta_anterior
        ),

        cantidad_repuesta=cantidad,

        cantidad_repuesta_acumulada=(
            repuesta_acumulada
        ),

        cantidad_pendiente=(
            pendiente_nuevo
        ),

        completa=(
            pendiente_nuevo
            == Decimal("0")
        ),

        movimiento_id=movimiento.id,

        movimiento_detalle_id=(
            movimiento_detalle.id
        ),

        numero_documento=(
            movimiento.numero_documento
        ),

        stock_anterior=(
            stock_anterior
        ),

        stock_nuevo=stock_nuevo,

        costo_unitario_promedio=(
            costo_unitario_promedio
        ),

        costo_total=costo_total,

        fifo=fifo_respuesta,
    )