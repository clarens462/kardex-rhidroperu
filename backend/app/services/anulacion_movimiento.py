from decimal import Decimal

from sqlalchemy.orm import Session

from app.models.movimiento import Movimiento, MovimientoDetalle
from app.models.lote import Lote
from app.models.stock import StockAlmacen
from app.models.consumo_fifo import ConsumoFIFO
from app.services.auditoria import registrar_auditoria
from app.services.proyecto_scope import contexto_operativo_verificado


class AnulacionMovimientoError(Exception):
    pass



def anular_movimiento(
    db: Session,
    movimiento_id: int,
    usuario_id: int | None,
    motivo: str,
):
    contexto_operativo_verificado(db, usuario_id, permiso_codigo='movimientos.anular')
    movimiento = (
        db.query(Movimiento)
        .filter(
            Movimiento.id == movimiento_id
        )
        .with_for_update()
        .first()
    )

    if not movimiento:
        raise AnulacionMovimientoError(
            "Movimiento no encontrado"
        )

    if movimiento.tipo.upper() == 'ENTREGA':
        # Una sola reversión: la oficial repone lotes FIFO y stock de su almacén, y respeta la GRE.
        from app.services.entrega import anular_entrega
        anular_entrega(db=db, movimiento_id=movimiento.id, motivo=motivo, usuario_id=usuario_id)
        db.commit()
        return movimiento
    if movimiento.tipo.upper() == 'APERTURA':
        raise AnulacionMovimientoError('La apertura no admite anulación genérica. Solicita una corrección de inventario autorizada; se conservarán sus lotes e historial.')


    if movimiento.estado != "CONFIRMADO":
        raise AnulacionMovimientoError(
            "Solo se pueden anular movimientos CONFIRMADOS"
        )


    detalles = (
        db.query(MovimientoDetalle)
        .filter(
            MovimientoDetalle.movimiento_id == movimiento_id
        )
        .all()
    )


    if not detalles:
        raise AnulacionMovimientoError(
            "Movimiento sin detalles"
        )


    tipo = movimiento.tipo.upper()
    if tipo == 'DEVOLUCION':
        from app.services.devolucion_epp import anular_reincorporacion
        if anular_reincorporacion(db,movimiento,usuario_id,motivo):
            db.commit()
            return movimiento
    pago_recepcion = None
    if tipo == 'COMPRA':
        from app.services.recepcion_pago import bloquear_para_anulacion
        pago_recepcion = bloquear_para_anulacion(db, movimiento.id)


    # ============================
    # VALIDACION FIFO
    # ============================

    if tipo in [
        "COMPRA",
        "DEVOLUCION",
        "AJUSTE",
        "AJUSTE_POSITIVO",
    ]:

        for d in detalles:

            lote = (
                db.query(Lote)
                .filter(
                    Lote.movimiento_detalle_origen_id == d.id
                )
                .with_for_update()
                .first()
            )

            if lote:

                consumo = (
                    db.query(ConsumoFIFO)
                    .filter(
                        ConsumoFIFO.lote_id == lote.id
                    )
                    .count()
                )

                if consumo > 0:
                    raise AnulacionMovimientoError(
                        "El movimiento tiene consumos FIFO posteriores"
                    )


    # ============================
    # REVERSA STOCK
    # ============================

    for d in detalles:

        stock = (
            db.query(StockAlmacen)
            .filter(
                StockAlmacen.producto_id == d.producto_id,
                StockAlmacen.almacen_id == movimiento.almacen_id,
            )
            .with_for_update()
            .first()
        )


        if not stock:
            continue


        if tipo == "COMPRA":
            stock.cantidad -= d.cantidad


        elif tipo == "ENTREGA":
            stock.cantidad += d.cantidad


        elif tipo == "DEVOLUCION":
            stock.cantidad -= d.cantidad


        elif tipo == "AJUSTE":
            stock.cantidad -= d.cantidad

        elif tipo == "AJUSTE_POSITIVO":
            stock.cantidad -= d.cantidad

        elif tipo == "AJUSTE_NEGATIVO":
            stock.cantidad += d.cantidad
            for consumo in db.query(ConsumoFIFO).filter(ConsumoFIFO.movimiento_detalle_id == d.id).all():
                db.get(Lote, consumo.lote_id, with_for_update=True).cantidad_disponible += consumo.cantidad_consumida


        else:
            raise AnulacionMovimientoError(
                f"Tipo no soportado: {tipo}"
            )


        lote = (
            db.query(Lote)
            .filter(
                Lote.movimiento_detalle_origen_id == d.id
            )
            .first()
        )

        if lote:
            lote.cantidad_disponible = Decimal("0")


    movimiento.estado = "ANULADO"
    movimiento.motivo = motivo
    if pago_recepcion is not None:
        from app.services.recepcion_pago import actualizar_estado_orden
        db.flush()
        actualizar_estado_orden(db, pago_recepcion)


    registrar_auditoria(
        db=db,
        usuario_id=usuario_id,
        accion="ANULACION_MOVIMIENTO",
        entidad="MOVIMIENTO",
        entidad_id=movimiento.id,
        detalle=motivo,
    )


    db.commit()


    return movimiento
