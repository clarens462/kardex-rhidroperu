from app.services.proyecto_scope import contexto_operativo_verificado, contexto_sesion_verificado
from datetime import date
from decimal import (
    Decimal,
    ROUND_HALF_UP,
)

from fastapi import HTTPException

from sqlalchemy import (
    or_,
    select,
)

from sqlalchemy.orm import Session

from app.models.almacen import Almacen
from app.models.consumo_fifo import ConsumoFIFO
from app.models.entrega_epp import (
    EntregaEPP,
    EntregaEPPDetalle,
)
from app.models.lote import Lote
from app.models.matriz_epp import (
    MatrizEPP,
    MatrizEPPDetalle,
)
from app.models.movimiento import (
    Movimiento,
    MovimientoDetalle,
)
from app.models.producto import Producto
from app.models.producto_epp import ProductoEPP
from app.models.proyecto import Proyecto
from app.models.stock import StockAlmacen
from app.models.tipo_epp import TipoEPP
from app.models.trabajador import Trabajador

from app.schemas.entrega_epp import (
    EntregaEPPCrear,
    EntregaEPPDetalleRespuesta,
    EntregaEPPFIFORespuesta,
    EntregaEPPRespuesta,
)

from app.services.auditoria import (
    registrar_auditoria,
)
from app.services.vida_util_epp import (
    sumar_vida_util,
)


MONEDA_4 = Decimal("0.0001")
COSTO_6 = Decimal("0.000001")


MOTIVOS_VALIDOS = {
    "DOTACION_INICIAL",
    "REPOSICION_PROGRAMADA",
    "REPOSICION_ANTICIPADA",
    "CAMBIO_TALLA",
    "PERDIDA",
    "DETERIORO",
    "OTRO",
}


MOTIVOS_CON_JUSTIFICACION = {
    "REPOSICION_ANTICIPADA",
    "CAMBIO_TALLA",
    "PERDIDA",
    "DETERIORO",
    "OTRO",
}


# =========================================================
# MATRIZ VIGENTE
# =========================================================


def _obtener_matriz_vigente(
    db: Session,
    cargo_id: int | None,
    fecha_entrega: date,
) -> MatrizEPP | None:

    if cargo_id is None:
        return None

    matrices = db.scalars(
        select(MatrizEPP)
        .where(
            MatrizEPP.cargo_id
            == cargo_id,

            MatrizEPP.activo.is_(True),

            or_(
                MatrizEPP.vigencia_desde.is_(None),
                MatrizEPP.vigencia_desde
                <= fecha_entrega,
            ),

            or_(
                MatrizEPP.vigencia_hasta.is_(None),
                MatrizEPP.vigencia_hasta
                >= fecha_entrega,
            ),
        )
        .order_by(
            MatrizEPP.vigencia_desde.desc(),
            MatrizEPP.id.desc(),
        )
    ).all()

    if len(matrices) > 1:
        raise HTTPException(
            status_code=409,
            detail=(
                "El cargo tiene mas de una matriz EPP "
                "vigente para la fecha indicada. "
                "Corrija la vigencia de las matrices."
            ),
        )

    if not matrices:
        return None

    return matrices[0]


# =========================================================
# ÚLTIMA ENTREGA DEL MISMO TIPO DE EPP
# =========================================================


def _filas_historial_vida_util(db: Session, trabajador_id: int, tipos, fecha: date):
    """Company-owned worker lifecycle facts, independent of event projects.

    Public callers have already verified their own operation capability and
    worker. This minimal projection cannot expose movement/project IDs, names,
    amounts or audit data; event history keeps its normal project boundary.
    Historical applied lifetime snapshots, ordering and quantity remain intact.
    """
    from types import SimpleNamespace
    actor = contexto_sesion_verificado(db)
    e, d = EntregaEPP.__table__, EntregaEPPDetalle.__table__
    m, md = Movimiento.__table__, MovimientoDetalle.__table__
    pe, p = ProductoEPP.__table__, Producto.__table__
    w, a, t = Trabajador.__table__, Almacen.__table__, TipoEPP.__table__
    stmt = select(
        d.c.vida_util_valor_aplicada, d.c.vida_util_unidad_aplicada,
        d.c.motivo_entrega, m.c.fecha, md.c.cantidad,
        pe.c.id.label('producto_epp_id'), pe.c.tipo_epp_id, pe.c.talla, p.c.descripcion,
    ).select_from(e.join(d, e.c.id == d.c.entrega_epp_id)
        .join(m, m.c.id == e.c.movimiento_id)
        .join(md, md.c.id == d.c.movimiento_detalle_id)
        .join(pe, pe.c.id == d.c.producto_epp_id)
        .join(p, p.c.id == pe.c.producto_id)
        .join(w, w.c.id == e.c.trabajador_id)
        .join(a, a.c.id == m.c.almacen_id)
        .join(t, t.c.id == pe.c.tipo_epp_id)
    ).where(w.c.id == trabajador_id, w.c.tenant_id == actor.tenant_id,
        a.c.tenant_id == actor.tenant_id, p.c.tenant_id == actor.tenant_id,
        t.c.tenant_id == actor.tenant_id, pe.c.tipo_epp_id.in_(tipos),
        m.c.estado == 'CONFIRMADO', m.c.fecha <= fecha,
    ).order_by(m.c.fecha.desc(), m.c.id.desc(), d.c.id.desc())
    return [(SimpleNamespace(vida_util_valor_aplicada=r.vida_util_valor_aplicada,
            vida_util_unidad_aplicada=r.vida_util_unidad_aplicada, motivo_entrega=r.motivo_entrega),
        SimpleNamespace(fecha=r.fecha), SimpleNamespace(cantidad=r.cantidad),
        SimpleNamespace(id=r.producto_epp_id,tipo_epp_id=r.tipo_epp_id,talla=r.talla),
        SimpleNamespace(descripcion=r.descripcion)) for r in db.execute(stmt)]


def _obtener_ultima_entrega_tipo(db: Session, trabajador_id: int, tipo_epp_id: int, fecha_entrega: date):
    filas = _filas_historial_vida_util(db, trabajador_id, [tipo_epp_id], fecha_entrega)
    return filas[0][:2] if filas else None


# =========================================================
# RESOLVER MOTIVO
# =========================================================


def _resolver_motivo_entrega(
    motivo_solicitado: str | None,
    justificacion: str | None,
    fecha_entrega: date,
    entrega_anterior,
) -> tuple[
    str,
    str | None,
    date | None,
]:
    motivo = (
        motivo_solicitado.strip().upper()
        if motivo_solicitado
        else None
    )

    justificacion_limpia = (
        justificacion.strip()
        if justificacion
        and justificacion.strip()
        else None
    )

    detalle_anterior = None
    movimiento_anterior = None

    if entrega_anterior is not None:
        (
            detalle_anterior,
            movimiento_anterior,
        ) = entrega_anterior

    fecha_reposicion_anterior = None

    if detalle_anterior is not None:
        fecha_reposicion_anterior = (
            sumar_vida_util(
                movimiento_anterior.fecha,
                detalle_anterior
                .vida_util_valor_aplicada,
                detalle_anterior
                .vida_util_unidad_aplicada,
            )
        )

    # =====================================================
    # MOTIVO EXPLÍCITO
    # =====================================================

    if motivo is not None:

        if motivo not in MOTIVOS_VALIDOS:
            raise HTTPException(
                status_code=400,
                detail=(
                    "Motivo de entrega EPP no valido."
                ),
            )

        if (
            motivo
            in MOTIVOS_CON_JUSTIFICACION
            and justificacion_limpia is None
        ):
            raise HTTPException(
                status_code=400,
                detail=(
                    f"El motivo {motivo} requiere "
                    "una justificacion."
                ),
            )

        if (
            motivo == "DOTACION_INICIAL"
            and entrega_anterior is not None
        ):
            raise HTTPException(
                status_code=409,
                detail=(
                    "Ya existe una entrega previa "
                    "del mismo tipo de EPP para "
                    "este trabajador. No corresponde "
                    "DOTACION_INICIAL."
                ),
            )

        if (
            motivo
            == "REPOSICION_PROGRAMADA"
            and entrega_anterior is None
        ):
            raise HTTPException(
                status_code=409,
                detail=(
                    "No existe una entrega previa "
                    "que pueda ser repuesta."
                ),
            )

        if (
            motivo
            == "REPOSICION_PROGRAMADA"
            and fecha_reposicion_anterior
            is not None
            and fecha_entrega
            < fecha_reposicion_anterior
        ):
            raise HTTPException(
                status_code=409,
                detail=(
                    "La vida util del EPP anterior "
                    "todavia no ha vencido. "
                    f"Reposicion prevista: "
                    f"{fecha_reposicion_anterior}. "
                    "Use REPOSICION_ANTICIPADA u "
                    "otro motivo justificado."
                ),
            )

        if (
            motivo
            == "REPOSICION_ANTICIPADA"
            and entrega_anterior is None
        ):
            raise HTTPException(
                status_code=409,
                detail=(
                    "No existe una entrega previa "
                    "para registrar una reposicion "
                    "anticipada."
                ),
            )

        return (
            motivo,
            justificacion_limpia,
            fecha_reposicion_anterior,
        )

    # =====================================================
    # DETECCIÓN AUTOMÁTICA
    # =====================================================

    if entrega_anterior is None:
        return (
            "DOTACION_INICIAL",
            None,
            None,
        )

    if fecha_reposicion_anterior is None:
        raise HTTPException(
            status_code=409,
            detail=(
                "Existe una entrega previa pero no "
                "tiene vida util registrada. "
                "Indique explicitamente el motivo "
                "de esta nueva entrega."
            ),
        )

    if fecha_entrega >= fecha_reposicion_anterior:
        return (
            "REPOSICION_PROGRAMADA",
            None,
            fecha_reposicion_anterior,
        )

    # No permitimos que una entrega anticipada pase
    # silenciosamente.
    raise HTTPException(
        status_code=409,
        detail=(
            "La vida util del EPP anterior aun "
            "no ha vencido. "
            f"Reposicion prevista: "
            f"{fecha_reposicion_anterior}. "
            "Indique REPOSICION_ANTICIPADA, "
            "CAMBIO_TALLA, PERDIDA, DETERIORO "
            "u OTRO, con su justificacion."
        ),
    )


# =========================================================
# REGISTRAR ENTREGA EPP
# =========================================================


def registrar_entrega_epp(
    db: Session,
    datos: EntregaEPPCrear,
    usuario_id: int,
    usuario_rol: str,
) -> EntregaEPPRespuesta:
    """
    Registra una entrega de EPP usando FIFO de HSE-EPP.

    IMPORTANTE:
    - NO hace commit.
    - El caller decide commit o rollback.
    - Solo ADMIN/HSE.
    """
    contexto_operativo_verificado(db, usuario_id, usuario_rol, permiso_codigo='entregas.crear')

    # =====================================================
    # 0. VALIDAR FECHA DE ENTREGA
    # =====================================================

    hoy = date.today()

    if datos.fecha > hoy:
        raise HTTPException(
            status_code=400,
            detail=(
                "La fecha de entrega no puede ser futura. "
                f"Fecha recibida: {datos.fecha}. "
                f"Fecha actual: {hoy}."
            ),
        )

    # =====================================================
    # 1. PERMISOS
    # =====================================================

    rol = usuario_rol.strip().upper()

    if rol not in {
        "ADMIN",
        "HSE",
    }:
        raise HTTPException(
            status_code=403,
            detail=(
                "Solo HSE o Administracion pueden "
                "registrar entregas de EPP."
            ),
        )

    # =====================================================
    # 2. ALMACEN HSE-EPP
    # =====================================================

    almacen = db.scalar(
        select(Almacen)
        .where(
            Almacen.codigo == "HSE-EPP"
        )
    )

    if almacen is None:
        raise HTTPException(
            status_code=500,
            detail=(
                "No existe el inventario HSE-EPP."
            ),
        )

    if not almacen.activo:
        raise HTTPException(
            status_code=400,
            detail=(
                "El inventario HSE-EPP esta inactivo."
            ),
        )

    # =====================================================
    # 3. TRABAJADOR
    # =====================================================

    trabajador = db.scalar(
        select(Trabajador)
        .where(
            Trabajador.id
            == datos.trabajador_id
        )
        .with_for_update()
    )

    if trabajador is None:
        raise HTTPException(
            status_code=404,
            detail="Trabajador no encontrado.",
        )

    if not trabajador.activo:
        raise HTTPException(
            status_code=400,
            detail=(
                "El trabajador esta inactivo."
            ),
        )

    # Snapshot del cargo actual.
    cargo_id = trabajador.cargo_id

    # =====================================================
    # 4. PROYECTO DEL EVENTO
    # =====================================================

    proyecto = None

    if datos.proyecto_id is not None:
        proyecto = db.scalar(
            select(Proyecto)
            .where(
                Proyecto.id
                == datos.proyecto_id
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
                detail=(
                    "El proyecto esta inactivo."
                ),
            )

    # =====================================================
    # 5. MATRIZ VIGENTE DEL CARGO
    # =====================================================

    matriz = _obtener_matriz_vigente(
        db=db,
        cargo_id=cargo_id,
        fecha_entrega=datos.fecha,
    )

    # =====================================================
    # 6. VALIDAR DETALLES REPETIDOS
    # =====================================================

    ids_producto_epp = [
        detalle.producto_epp_id
        for detalle in datos.detalles
    ]

    if (
        len(ids_producto_epp)
        != len(set(ids_producto_epp))
    ):
        raise HTTPException(
            status_code=400,
            detail=(
                "No puede repetirse el mismo "
                "producto EPP dentro de una entrega."
            ),
        )

    # =====================================================
    # 7. CARGAR PRODUCTOS EPP
    # =====================================================

    productos_cargados = {}

    tipos_en_entrega = set()

    for producto_epp_id in sorted(
        ids_producto_epp
    ):
        producto_epp = db.scalar(
            select(ProductoEPP)
            .where(
                ProductoEPP.id
                == producto_epp_id
            )
            .with_for_update()
        )

        if producto_epp is None:
            raise HTTPException(
                status_code=404,
                detail=(
                    f"Producto EPP {producto_epp_id} "
                    "no encontrado."
                ),
            )

        if not producto_epp.activo:
            raise HTTPException(
                status_code=400,
                detail=(
                    f"Producto EPP "
                    f"{producto_epp_id} esta inactivo."
                ),
            )

        producto = db.scalar(
            select(Producto)
            .where(
                Producto.id
                == producto_epp.producto_id
            )
            .with_for_update()
        )

        if (
            producto is None
            or not producto.activo
        ):
            raise HTTPException(
                status_code=400,
                detail=(
                    "El producto base del EPP "
                    "no existe o esta inactivo."
                ),
            )

        tipo_epp = db.scalar(
            select(TipoEPP)
            .where(
                TipoEPP.id
                == producto_epp.tipo_epp_id
            )
            .with_for_update()
        )

        if (
            tipo_epp is None
            or not tipo_epp.activo
        ):
            raise HTTPException(
                status_code=400,
                detail=(
                    "El tipo de EPP no existe "
                    "o esta inactivo."
                ),
            )

        # Un trabajador no debería recibir dos
        # variantes del mismo tipo de EPP en
        # la misma operación.
        if tipo_epp.id in tipos_en_entrega:
            raise HTTPException(
                status_code=400,
                detail=(
                    f"El tipo de EPP "
                    f"{tipo_epp.nombre} aparece "
                    "mas de una vez en la entrega."
                ),
            )

        tipos_en_entrega.add(
            tipo_epp.id
        )

        productos_cargados[
            producto_epp_id
        ] = (
            producto_epp,
            producto,
            tipo_epp,
        )

    # =====================================================
    # 8. DOCUMENTO
    # =====================================================

    tipo_documento = (
        datos.tipo_documento.strip().upper()
    )

    numero_documento = (
        datos.numero_documento.strip()
        if datos.numero_documento
        and datos.numero_documento.strip()
        else None
    )

    if numero_documento is not None:
        existente = db.scalar(
            select(Movimiento.id)
            .where(
                Movimiento.tipo
                == "ENTREGA",

                Movimiento.almacen_id
                == almacen.id,

                Movimiento.tipo_documento
                == tipo_documento,

                Movimiento.numero_documento
                == numero_documento,

                Movimiento.estado
                == "CONFIRMADO",
            )
            .limit(1)
        )

        if existente is not None:
            raise HTTPException(
                status_code=409,
                detail=(
                    "Ya existe una entrega EPP "
                    "confirmada con ese documento."
                ),
            )

    # =====================================================
    # 9. MOVIMIENTO GENERAL
    # =====================================================

    movimiento = Movimiento(
        tipo="ENTREGA",
        fecha=datos.fecha,
        almacen_id=almacen.id,
        proyecto_id=(
            proyecto.id
            if proyecto is not None
            else None
        ),
        proveedor_id=None,
        usuario_id=usuario_id,
        tipo_documento=tipo_documento,
        numero_documento=numero_documento,
        observacion=(
            datos.observacion.strip()
            if datos.observacion
            and datos.observacion.strip()
            else "Entrega de EPP a trabajador"
        ),
        motivo="ENTREGA_EPP",
        estado="CONFIRMADO",
        origen="SISTEMA",
        usuario_legacy=None,
        fecha_registro_legacy=None,
    )

    db.add(movimiento)
    db.flush()

    # Si HSE no ingresó un número,
    # generamos uno interno.
    if numero_documento is None:
        numero_documento = (
            f"EPP-{movimiento.id:08d}"
        )

        movimiento.numero_documento = (
            numero_documento
        )

        db.flush()

    # =====================================================
    # 10. CABECERA EPP
    # =====================================================

    entrega_epp = EntregaEPP(
        movimiento_id=movimiento.id,
        trabajador_id=trabajador.id,
        cargo_id=cargo_id,
        matriz_epp_id=(
            matriz.id
            if matriz is not None
            else None
        ),
        observacion=(
            datos.observacion.strip()
            if datos.observacion
            and datos.observacion.strip()
            else None
        ),
    )

    db.add(entrega_epp)
    db.flush()

    # =====================================================
    # 11. PROCESAR DETALLES
    # =====================================================

    entrada_por_epp = {
        d.producto_epp_id: d
        for d in datos.detalles
    }

    detalles_respuesta = []

    cantidad_total = Decimal("0")
    costo_total_entrega = Decimal("0")

    # Orden estable por producto real para
    # reducir riesgo de deadlocks.
    orden = sorted(
        productos_cargados.items(),
        key=lambda item: item[1][1].id,
    )

    for (
        producto_epp_id,
        (
            producto_epp,
            producto,
            tipo_epp,
        ),
    ) in orden:

        entrada = entrada_por_epp[
            producto_epp_id
        ]

        cantidad = entrada.cantidad

        # =================================================
        # 11.1 DETALLE DE MATRIZ
        # =================================================

        matriz_detalle = None

        if matriz is not None:
            matriz_detalle = db.scalar(
                select(MatrizEPPDetalle)
                .where(
                    MatrizEPPDetalle.matriz_epp_id
                    == matriz.id,

                    MatrizEPPDetalle.tipo_epp_id
                    == tipo_epp.id,
                )
            )

        en_matriz = (
            matriz_detalle is not None
        )

        cantidad_requerida_matriz = (
            matriz_detalle.cantidad_requerida
            if matriz_detalle is not None
            else None
        )

        # =================================================
        # 11.2 VIDA ÚTIL APLICADA
        # =================================================

        if (
            matriz_detalle is not None
            and matriz_detalle.vida_util_valor
            is not None
        ):
            vida_util_valor = (
                matriz_detalle.vida_util_valor
            )
            vida_util_unidad = (
                matriz_detalle.vida_util_unidad
            )

        else:
            vida_util_valor = (
                tipo_epp.vida_util_valor
            )
            vida_util_unidad = (
                tipo_epp.vida_util_unidad
            )

        # =================================================
        # 11.3 HISTORIAL DEL MISMO TIPO
        # =================================================

        anterior = _obtener_ultima_entrega_tipo(
            db=db,
            trabajador_id=trabajador.id,
            tipo_epp_id=tipo_epp.id,
            fecha_entrega=datos.fecha,
        )

        fecha_ultima_entrega = None

        if anterior is not None:
            fecha_ultima_entrega = (
                anterior[1].fecha
            )

        # =================================================
        # 11.4 MOTIVO
        # =================================================

        (
            motivo,
            justificacion,
            fecha_reposicion_anterior,
        ) = _resolver_motivo_entrega(
            motivo_solicitado=(
                entrada.motivo_entrega
            ),
            justificacion=(
                entrada.justificacion
            ),
            fecha_entrega=datos.fecha,
            entrega_anterior=anterior,
        )

        # =================================================
        # 11.5 STOCK HSE-EPP
        # =================================================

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
                    f"No existe stock HSE-EPP "
                    f"para {producto.codigo}."
                ),
            )

        stock_anterior = stock.cantidad

        disponible_real = (
            stock.cantidad
            - stock.reservado
        )

        if disponible_real < cantidad:
            raise HTTPException(
                status_code=409,
                detail=(
                    f"Stock insuficiente en HSE-EPP "
                    f"para {producto.codigo}. "
                    f"Disponible: {disponible_real}. "
                    f"Solicitado: {cantidad}."
                ),
            )

        # =================================================
        # 11.6 LOTES FIFO
        # =================================================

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
                lote.cantidad_disponible
                for lote in lotes
            ),
            Decimal("0"),
        )

        if saldo_lotes < cantidad:
            raise HTTPException(
                status_code=409,
                detail=(
                    f"Inconsistencia FIFO en HSE-EPP "
                    f"para {producto.codigo}. "
                    f"Stock disponible: "
                    f"{disponible_real}. "
                    f"Saldo lotes: {saldo_lotes}. "
                    f"Solicitado: {cantidad}."
                ),
            )

        # =================================================
        # 11.7 MOVIMIENTO DETALLE
        # =================================================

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

        # =================================================
        # 11.8 CONSUMIR FIFO
        # =================================================

        pendiente = cantidad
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
                movimiento_detalle_id=(
                    movimiento_detalle.id
                ),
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
                EntregaEPPFIFORespuesta(
                    lote_id=lote.id,
                    fecha_entrada=(
                        lote.fecha_entrada
                    ),
                    tipo_entrada=(
                        lote.tipo_entrada
                    ),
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

        if pendiente != 0:
            raise HTTPException(
                status_code=409,
                detail=(
                    f"No fue posible completar FIFO "
                    f"para {producto.codigo}. "
                    f"Pendiente: {pendiente}."
                ),
            )

        # =================================================
        # 11.9 VALORIZACIÓN
        # =================================================

        costo_unitario_promedio = (
            costo_total_detalle
            / cantidad
        ).quantize(
            COSTO_6,
            rounding=ROUND_HALF_UP,
        )

        movimiento_detalle.costo_unitario = (
            costo_unitario_promedio
        )

        movimiento_detalle.costo_total = (
            costo_total_detalle
        )

        # =================================================
        # 11.10 DESCONTAR STOCK
        # =================================================

        stock.cantidad = (
            stock.cantidad
            - cantidad
        )

        stock_nuevo = stock.cantidad

        # =================================================
        # 11.11 DETALLE ESPECIALIZADO EPP
        # =================================================

        detalle_epp = EntregaEPPDetalle(
            entrega_epp_id=entrega_epp.id,
            movimiento_detalle_id=(
                movimiento_detalle.id
            ),
            producto_epp_id=producto_epp.id,
            matriz_epp_detalle_id=(
                matriz_detalle.id
                if matriz_detalle is not None
                else None
            ),
            motivo_entrega=motivo,
            justificacion=justificacion,
            vida_util_valor_aplicada=(
                vida_util_valor
            ),
            vida_util_unidad_aplicada=(
                vida_util_unidad
            ),
        )

        db.add(detalle_epp)
        db.flush()

        # =================================================
        # 11.12 PRÓXIMA REPOSICIÓN
        # =================================================

        proxima_reposicion = None

        proxima_reposicion = (
            sumar_vida_util(
                datos.fecha,
                vida_util_valor,
                vida_util_unidad,
            )
        )

        # =================================================
        # 11.13 RESPUESTA
        # =================================================

        detalles_respuesta.append(
            EntregaEPPDetalleRespuesta(
                entrega_epp_detalle_id=(
                    detalle_epp.id
                ),
                movimiento_detalle_id=(
                    movimiento_detalle.id
                ),
                producto_epp_id=(
                    producto_epp.id
                ),
                producto_id=producto.id,
                tipo_epp_id=tipo_epp.id,
                tipo_epp=tipo_epp.nombre,
                codigo=producto.codigo,
                descripcion=(
                    producto.descripcion
                ),
                talla=producto_epp.talla,
                cantidad=cantidad,
                en_matriz=en_matriz,
                cantidad_requerida_matriz=(
                    cantidad_requerida_matriz
                ),
                motivo_entrega=motivo,
                justificacion=justificacion,
                vida_util_valor_aplicada=(
                    vida_util_valor
                ),
                vida_util_unidad_aplicada=(
                    vida_util_unidad
                ),
                fecha_ultima_entrega_tipo=(
                    fecha_ultima_entrega
                ),
                fecha_reposicion_anterior=(
                    fecha_reposicion_anterior
                ),
                proxima_reposicion=(
                    proxima_reposicion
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
                stock_nuevo=stock_nuevo,
                lotes_consumidos=len(
                    fifo_respuesta
                ),
                fifo=fifo_respuesta,
            )
        )

        cantidad_total += cantidad

        costo_total_entrega += (
            costo_total_detalle
        )

    # =====================================================
    # 12. AUDITORÍA
    # =====================================================

    registrar_auditoria(
        db=db,
        usuario_id=usuario_id,
        accion="REGISTRAR_ENTREGA_EPP",
        entidad="ENTREGA_EPP",
        entidad_id=entrega_epp.id,
        detalle=(
            f"Entrega EPP "
            f"{numero_documento} a "
            f"{trabajador.nombre_completo}"
        ),
    )

    db.flush()

    # =====================================================
    # 13. RESPUESTA
    # =====================================================

    return EntregaEPPRespuesta(
        movimiento_id=movimiento.id,
        entrega_epp_id=entrega_epp.id,
        fecha=movimiento.fecha,
        trabajador_id=trabajador.id,
        trabajador=(
            trabajador.nombre_completo
        ),
        cargo_id=cargo_id,
        matriz_epp_id=(
            matriz.id
            if matriz is not None
            else None
        ),
        proyecto_id=(
            proyecto.id
            if proyecto is not None
            else None
        ),
        almacen_codigo=almacen.codigo,
        tipo_documento=tipo_documento,
        numero_documento=numero_documento,
        total_productos=len(
            detalles_respuesta
        ),
        cantidad_total=cantidad_total,
        costo_total=costo_total_entrega,
        detalles=detalles_respuesta,
    )