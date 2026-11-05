from app.services.proyecto_scope import contexto_operativo_verificado, contexto_sesion_verificado
from datetime import date
from decimal import Decimal

from fastapi import HTTPException

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.entrega_epp import (
    EntregaEPP,
    EntregaEPPDetalle,
)
from app.models.movimiento import (
    Movimiento,
    MovimientoDetalle,
)
from app.models.producto import Producto
from app.models.producto_epp import ProductoEPP
from app.models.tipo_epp import TipoEPP
from app.models.trabajador import Trabajador

from app.schemas.historial_epp import (
    HistorialEPPDetalleItem,
    HistorialEPPTrabajadorRespuesta,
    ResumenTipoEPPItem,
)
from app.services.vida_util_epp import (
    sumar_vida_util,
)


def _meses_completos(
    fecha_desde: date,
    fecha_hasta: date,
) -> int:
    meses = (
        (fecha_hasta.year - fecha_desde.year)
        * 12
        + fecha_hasta.month
        - fecha_desde.month
    )

    if fecha_hasta.day < fecha_desde.day:
        meses -= 1

    return max(
        meses,
        0,
    )


def _estado_reposicion(
    hoy: date,
    proxima_reposicion: date | None,
) -> str:
    if proxima_reposicion is None:
        return "SIN_VIDA_UTIL"

    if hoy > proxima_reposicion:
        return "VENCIDO"

    if hoy == proxima_reposicion:
        return "VENCE_HOY"

    return "VIGENTE"


def listar_historial_epp_trabajador(
    db: Session,
    trabajador_id: int,
    usuario_rol: str,
) -> HistorialEPPTrabajadorRespuesta:

    contexto_sesion_verificado(db, usuario_rol, permiso_codigo='trabajadores.historial.ver')
    rol = usuario_rol.strip().upper()

    if rol not in {
        "ADMIN",
        "HSE",
    }:
        raise HTTPException(
            status_code=403,
            detail=(
                "Solo HSE o Administracion pueden "
                "consultar el historial EPP "
                "de trabajadores."
            ),
        )

    trabajador = db.scalar(
        select(Trabajador)
        .where(
            Trabajador.id
            == trabajador_id
        )
    )

    if trabajador is None:
        raise HTTPException(
            status_code=404,
            detail="Trabajador no encontrado.",
        )

    filas = db.execute(
        select(
            EntregaEPP,
            EntregaEPPDetalle,
            Movimiento,
            MovimientoDetalle,
            ProductoEPP,
            Producto,
            TipoEPP,
        )
        .join(
            EntregaEPPDetalle,
            EntregaEPPDetalle.entrega_epp_id
            == EntregaEPP.id,
        )
        .join(
            Movimiento,
            Movimiento.id
            == EntregaEPP.movimiento_id,
        )
        .join(
            MovimientoDetalle,
            MovimientoDetalle.id
            == EntregaEPPDetalle.movimiento_detalle_id,
        )
        .join(
            ProductoEPP,
            ProductoEPP.id
            == EntregaEPPDetalle.producto_epp_id,
        )
        .join(
            Producto,
            Producto.id
            == ProductoEPP.producto_id,
        )
        .join(
            TipoEPP,
            TipoEPP.id
            == ProductoEPP.tipo_epp_id,
        )
        .where(
            EntregaEPP.trabajador_id
            == trabajador.id,
            Movimiento.estado
            == "CONFIRMADO",
        )
        .order_by(
            Movimiento.fecha.desc(),
            Movimiento.id.desc(),
            EntregaEPPDetalle.id.desc(),
        )
    ).all()

    historial = []

    por_tipo = {}

    movimientos_unicos = set()

    gasto_total = Decimal("0")

    for (
        entrega,
        detalle_epp,
        movimiento,
        movimiento_detalle,
        producto_epp,
        producto,
        tipo_epp,
    ) in filas:

        movimientos_unicos.add(
            movimiento.id
        )

        costo_total = Decimal(
            movimiento_detalle.costo_total
            or 0
        )

        costo_unitario = Decimal(
            movimiento_detalle.costo_unitario
            or 0
        )

        gasto_total += costo_total

        proxima_reposicion = (
            sumar_vida_util(
                movimiento.fecha,
                detalle_epp
                .vida_util_valor_aplicada,
                detalle_epp
                .vida_util_unidad_aplicada,
            )
        )

        historial.append(
            HistorialEPPDetalleItem(
                entrega_epp_id=entrega.id,
                entrega_epp_detalle_id=(
                    detalle_epp.id
                ),
                movimiento_id=movimiento.id,
                fecha=movimiento.fecha,
                proyecto_id=(
                    movimiento.proyecto_id
                ),
                tipo_documento=(
                    movimiento.tipo_documento
                ),
                numero_documento=(
                    movimiento.numero_documento
                ),
                producto_epp_id=(
                    producto_epp.id
                ),
                producto_id=producto.id,
                codigo=producto.codigo,
                descripcion=producto.descripcion,
                talla=producto_epp.talla,
                tipo_epp_id=tipo_epp.id,
                tipo_epp=tipo_epp.nombre,
                cantidad=(
                    movimiento_detalle.cantidad
                ),
                motivo_entrega=(
                    detalle_epp.motivo_entrega
                ),
                justificacion=(
                    detalle_epp.justificacion
                ),
                vida_util_valor_aplicada=(
                    detalle_epp
                    .vida_util_valor_aplicada
                ),
                vida_util_unidad_aplicada=(
                    detalle_epp
                    .vida_util_unidad_aplicada
                ),
                proxima_reposicion=(
                    proxima_reposicion
                ),
                costo_unitario=(
                    costo_unitario
                ),
                costo_total=(
                    costo_total
                ),
            )
        )

        if tipo_epp.id not in por_tipo:
            por_tipo[tipo_epp.id] = {
                "tipo_epp_id": tipo_epp.id,
                "tipo_epp": tipo_epp.nombre,
                "filas": [],
                "costo": Decimal("0"),
            }

        por_tipo[
            tipo_epp.id
        ]["filas"].append(
            {
                "fecha": movimiento.fecha,
                "detalle": detalle_epp,
                "producto_epp": producto_epp,
                "producto": producto,
            }
        )

        por_tipo[
            tipo_epp.id
        ]["costo"] += costo_total

    hoy = date.today()

    resumen_tipos = []

    for grupo in por_tipo.values():

        registros = sorted(
            grupo["filas"],
            key=lambda x: x["fecha"],
            reverse=True,
        )

        ultimo = (
            registros[0]
            if registros
            else None
        )

        penultimo = (
            registros[1]
            if len(registros) >= 2
            else None
        )

        ultima_fecha = (
            ultimo["fecha"]
            if ultimo
            else None
        )

        penultima_fecha = (
            penultimo["fecha"]
            if penultimo
            else None
        )

        meses_desde_ultima = None

        if ultima_fecha is not None:
            meses_desde_ultima = (
                _meses_completos(
                    ultima_fecha,
                    hoy,
                )
            )

        entregado_ultimos_6_meses = False

        if ultima_fecha is not None:
            entregado_ultimos_6_meses = (
                meses_desde_ultima <= 6
            )

        vida_util_ultima_valor = None
        vida_util_ultima_unidad = None
        proxima_reposicion = None

        if ultimo is not None:
            vida_util_ultima_valor = (
                ultimo["detalle"]
                .vida_util_valor_aplicada
            )
            vida_util_ultima_unidad = (
                ultimo["detalle"]
                .vida_util_unidad_aplicada
            )

            proxima_reposicion = (
                sumar_vida_util(
                    ultima_fecha,
                    vida_util_ultima_valor,
                    vida_util_ultima_unidad,
                )
            )

        resumen_tipos.append(
            ResumenTipoEPPItem(
                tipo_epp_id=(
                    grupo["tipo_epp_id"]
                ),
                tipo_epp=(
                    grupo["tipo_epp"]
                ),
                ultima_fecha=(
                    ultima_fecha
                ),
                penultima_fecha=(
                    penultima_fecha
                ),
                meses_desde_ultima=(
                    meses_desde_ultima
                ),
                entregado_ultimos_6_meses=(
                    entregado_ultimos_6_meses
                ),
                vida_util_valor_ultima=(
                    vida_util_ultima_valor
                ),
                vida_util_unidad_ultima=(
                    vida_util_ultima_unidad
                ),
                proxima_reposicion=(
                    proxima_reposicion
                ),
                estado_reposicion=(
                    _estado_reposicion(
                        hoy,
                        proxima_reposicion,
                    )
                ),
                ultimo_producto_epp_id=(
                    ultimo[
                        "producto_epp"
                    ].id
                    if ultimo
                    else None
                ),
                ultimo_producto=(
                    ultimo[
                        "producto"
                    ].descripcion
                    if ultimo
                    else None
                ),
                ultima_talla=(
                    ultimo[
                        "producto_epp"
                    ].talla
                    if ultimo
                    else None
                ),
                costo_acumulado=(
                    grupo["costo"]
                ),
            )
        )

    resumen_tipos.sort(
        key=lambda x: x.tipo_epp
    )

    return HistorialEPPTrabajadorRespuesta(
        trabajador_id=trabajador.id,
        trabajador=(
            trabajador.nombre_completo
        ),
        documento=trabajador.documento,
        cargo_id=trabajador.cargo_id,
        total_entregas=len(
            movimientos_unicos
        ),
        total_detalles=len(
            historial
        ),
        gasto_total=gasto_total,
        resumen_tipos=resumen_tipos,
        historial=historial,
    )