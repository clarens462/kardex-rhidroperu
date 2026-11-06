"""Partial physical receipt of paid units; finance, historical receipts and FIFO stay separate."""
import hashlib
import json
from decimal import Decimal
from fastapi import HTTPException
from sqlalchemy import select
from app.models.inventario_fisico import OperacionPendienteInventario
from app.models.movimiento import Movimiento, MovimientoDetalle
from app.models.movimiento_financiero import MovimientoFinanciero, MovimientoFinancieroDetalle
from app.models.producto import Producto
from app.models.recepcion_pago import RecepcionPago, RecepcionPagoDetalle
from app.schemas.compra import CompraDetalleCrear, CompraRespuesta
from app.schemas.inventario_fisico import OperacionPendienteInventarioRespuesta
from app.services.almacen_operativo import codigos_habilitados
from app.services.auditoria import registrar_auditoria
from app.services.cantidades import validar_cantidad_por_unidad
from app.services.proyecto_scope import contexto_operativo_verificado, contexto_sesion_verificado


def resumen_pago(db, pago, detalles):
    actor = contexto_sesion_verificado(db)
    if not detalles:
        raise HTTPException(409, 'El pago no tiene cantidades trazables. Solicita revisión antes de recibir.')
    recibidas = {d.id: Decimal('0') for d in detalles}
    reservadas = dict(recibidas)
    historial = []
    legado = db.get(Movimiento, pago.compra_movimiento_id) if pago.compra_movimiento_id else None
    if pago.compra_movimiento_id and legado is None:
        raise HTTPException(409, 'No se pudo recuperar la recepción histórica del pago. Solicita revisión.')
    if legado:
        cantidades = {d.producto_id: d.cantidad for d in db.scalars(select(MovimientoDetalle).where(MovimientoDetalle.movimiento_id == legado.id)).all()}
        lineas = [dict(pago_detalle_id=d.id, producto_id=d.producto_id, cotizacion_detalle_id=d.cotizacion_detalle_id, cantidad=cantidades.get(d.producto_id, Decimal('0'))) for d in detalles]
        if legado.estado == 'CONFIRMADO':
            recibidas.update({d.id: cantidades.get(d.producto_id, Decimal('0')) for d in detalles})
        historial.append(dict(id=f'legado:{legado.id}', fecha=legado.fecha, estado=legado.estado, movimiento_id=legado.id, pendiente_id=None, observacion=legado.observacion, numero_documento=legado.numero_documento, detalles=lineas))
    registros = db.scalars(select(RecepcionPago).where(RecepcionPago.pago_id == pago.id, RecepcionPago.tenant_id == actor.tenant_id).order_by(RecepcionPago.id)).all()
    por_id = {d.id: d for d in detalles}
    for recibo in registros:
        movimiento = db.get(Movimiento, recibo.movimiento_id) if recibo.movimiento_id else None
        pendiente = db.get(OperacionPendienteInventario, recibo.pendiente_id) if recibo.pendiente_id else None
        estado = movimiento.estado if movimiento else pendiente.estado if pendiente else None
        if estado is None:
            raise HTTPException(409, 'La trazabilidad de una recepción está incompleta. Solicita revisión.')
        lineas = []
        for d in db.scalars(select(RecepcionPagoDetalle).where(RecepcionPagoDetalle.recepcion_id == recibo.id)).all():
            origen = por_id.get(d.pago_detalle_id)
            if origen is None:
                raise HTTPException(409, 'Un detalle de recepción no corresponde al pago. Solicita revisión.')
            lineas.append(dict(pago_detalle_id=origen.id, producto_id=origen.producto_id, cotizacion_detalle_id=origen.cotizacion_detalle_id, cantidad=d.cantidad))
            if movimiento and estado == 'CONFIRMADO':
                recibidas[origen.id] += d.cantidad
            elif not movimiento and estado != 'CANCELADO':
                reservadas[origen.id] += d.cantidad
        historial.append(dict(id=str(recibo.id), fecha=recibo.solicitud['fecha'], estado=estado, movimiento_id=recibo.movimiento_id, pendiente_id=recibo.pendiente_id, observacion=recibo.solicitud.get('observacion'), numero_documento=recibo.solicitud.get('numero_documento'), detalles=lineas))
    lineas = []
    for d in detalles:
        disponible = d.cantidad - recibidas[d.id] - reservadas[d.id]
        if disponible < 0:
            raise HTTPException(409, 'Las recepciones superan las unidades pagadas. Solicita revisión; no se registrará otro ingreso.')
        lineas.append(dict(id=d.id, cotizacion_detalle_id=d.cotizacion_detalle_id, producto_id=d.producto_id, cantidad=d.cantidad, cantidad_recibida=recibidas[d.id], cantidad_reservada=reservadas[d.id], cantidad_pendiente=disponible))
    return dict(detalles_pagados=lineas, recepciones=historial, recepcion_completa=all(recibidas[d.id] == d.cantidad for d in detalles), recepcion_habilitada=(not legado or legado.estado == 'ANULADO') and any(d['cantidad_pendiente'] > 0 for d in lineas))


def actualizar_estado_orden(db, pago):
    from app.models.orden_compra import OrdenCompra
    from app.models.requerimiento import Requerimiento, Cotizacion
    orden = db.get(OrdenCompra, pago.orden_compra_id)
    requerimiento = db.get(Requerimiento, orden.requerimiento_id)
    cotizacion = db.get(Cotizacion, orden.cotizacion_id)
    pagos = db.scalars(select(MovimientoFinanciero).where(MovimientoFinanciero.orden_compra_id == orden.id, MovimientoFinanciero.estado == 'ACTIVO', MovimientoFinanciero.categoria == 'PAGO_PROVEEDOR')).all()
    completos = bool(pagos) and all(resumen_pago(db, p, db.scalars(select(MovimientoFinancieroDetalle).where(MovimientoFinancieroDetalle.movimiento_financiero_id == p.id)).all())['recepcion_completa'] for p in pagos)
    if completos and cotizacion.estado == 'PAGADA':
        requerimiento.estado_actual = 'COMPRA_REGISTRADA'
    elif requerimiento.estado_actual == 'COMPRA_REGISTRADA':
        requerimiento.estado_actual = 'PAGADO' if cotizacion.estado == 'PAGADA' else 'PAGO_PARCIAL'


def validar_resultado(db, movimiento_id, esperados):
    detalles = db.scalars(select(MovimientoDetalle).where(MovimientoDetalle.movimiento_id == movimiento_id)).all()
    if len(detalles) != len(esperados) or {d.producto_id for d in detalles} != set(esperados):
        raise HTTPException(409, 'Los productos recibidos no coinciden con la recepción física autorizada.')
    if any((d.cantidad, d.costo_unitario) != esperados[d.producto_id] for d in detalles):
        raise HTTPException(409, 'Las cantidades o costos recibidos no coinciden con la recepción física autorizada.')


def registrar(db, *, pago_id, datos, usuario_id, usuario_rol):
    from app.services.compra_requerimiento import _cargar_contexto_pago_oc, _datos_compra_desde_pago, _buscar_compra_pendiente_del_pago
    from app.services.cola_inventario import intentar_encolar_compra
    from app.services.compra import registrar_compra
    from app.services.movimiento_financiero import _crear_evento
    actor = contexto_operativo_verificado(db, usuario_id, usuario_rol, permiso_codigo='compras.crear')
    orden, cotizacion, requerimiento, pago, almacen, detalles = _cargar_contexto_pago_oc(db, pago_id, permitir_recepciones_parciales=True)
    if pago.tenant_id != actor.tenant_id or almacen.tenant_id != actor.tenant_id:
        raise HTTPException(404, 'Pago no encontrado en tu organización.')
    if almacen.codigo not in codigos_habilitados(db, usuario_rol):
        raise HTTPException(403, 'No tienes permiso para recibir en este almacén.')
    solicitud = datos.model_dump(mode='json', exclude={'clave_idempotencia'})
    huella = hashlib.sha256(json.dumps(solicitud, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
    anterior = db.scalar(select(RecepcionPago).where(RecepcionPago.tenant_id == actor.tenant_id, RecepcionPago.clave_idempotencia == str(datos.clave_idempotencia)))
    if anterior:
        if anterior.pago_id != pago.id or anterior.solicitud_hash != huella:
            raise HTTPException(409, 'La clave de recepción ya se utilizó con otros datos. Revisa el resultado anterior.')
        db.info['recepcion_pago_repetida'] = True
        tipo = OperacionPendienteInventarioRespuesta if 'inventario_codigo' in anterior.respuesta else CompraRespuesta
        return tipo.model_validate(anterior.respuesta)
    if pago.compra_movimiento_id and db.get(Movimiento, pago.compra_movimiento_id).estado != 'ANULADO':
        raise HTTPException(409, 'El pago ya conserva una recepción íntegra vinculada.')
    if _buscar_compra_pendiente_del_pago(db, almacen_id=almacen.id, movimiento_financiero_id=pago.id) is not None:
        raise HTTPException(409, 'Este pago ya tiene una compra pendiente por inventario físico.')
    saldo = resumen_pago(db, pago, detalles)
    if len({d.producto_id for d in detalles}) != len(detalles):
        raise HTTPException(409, 'El pago tiene productos repetidos; solicita revisar su trazabilidad.')
    disponibles = {d['id']: d['cantidad_pendiente'] for d in saldo['detalles_pagados']}
    origenes = {d.id: d for d in detalles}
    cantidades = {}
    for entrada in datos.detalles:
        origen = origenes.get(entrada.pago_detalle_id)
        if origen is None:
            raise HTTPException(422, 'Un detalle seleccionado no pertenece a este pago.')
        producto = db.get(Producto, origen.producto_id)
        cantidad = validar_cantidad_por_unidad(entrada.cantidad, producto.unidad, codigo=producto.codigo)
        if cantidad > disponibles[origen.id]:
            raise HTTPException(422, f'La cantidad de {producto.codigo} supera el saldo físico disponible de este pago.')
        cantidades[origen.id] = cantidad
    parcial = any(cantidades.get(d.id, 0) < disponibles[d.id] for d in detalles)
    if parcial and len((datos.observacion or '').strip()) < 3:
        raise HTTPException(422, 'Indica el motivo de la recepción parcial, faltante, daño o rechazo.')
    compra = _datos_compra_desde_pago(entrada=datos, cotizacion=cotizacion, requerimiento=requerimiento, movimiento_financiero=pago, almacen=almacen, detalles_pagados=detalles)
    compra.detalles = [CompraDetalleCrear(producto_id=origenes[k].producto_id, cantidad=v, costo_unitario=origenes[k].precio_unitario) for k, v in cantidades.items()]
    estado_anterior = requerimiento.estado_actual
    respuesta = intentar_encolar_compra(db=db, datos=compra, usuario_id=usuario_id, usuario_rol=usuario_rol)
    pendiente = None
    if respuesta is not None:
        pendiente = db.get(OperacionPendienteInventario, respuesta.id)
        pendiente.payload = {**pendiente.payload, '_recepcion_parcial_pago': {'pago_id': pago.id}}
        db.flush()
    else:
        respuesta = registrar_compra(db=db, datos=compra, usuario_id=usuario_id, usuario_rol=usuario_rol)
        validar_resultado(db, respuesta.movimiento_id, {origenes[k].producto_id: (v, origenes[k].precio_unitario) for k, v in cantidades.items()})
    recibo = RecepcionPago(tenant_id=actor.tenant_id, pago_id=pago.id, usuario_id=usuario_id, clave_idempotencia=str(datos.clave_idempotencia), solicitud_hash=huella, solicitud=solicitud, respuesta=respuesta.model_dump(mode='json'), movimiento_id=None if pendiente else respuesta.movimiento_id, pendiente_id=pendiente.id if pendiente else None)
    db.add(recibo); db.flush()
    for k, v in cantidades.items():
        db.add(RecepcionPagoDetalle(recepcion_id=recibo.id, pago_detalle_id=k, cantidad=v))
    db.flush()
    if pendiente:
        pendiente.payload = {**pendiente.payload, '_recepcion_parcial_pago': {'pago_id': pago.id, 'recepcion_id': recibo.id}}
    else:
        actualizar_estado_orden(db, pago)
    _crear_evento(db, requerimiento_id=requerimiento.id, tipo_evento='RECEPCION_FISICA_PAGO', usuario_id=usuario_id, estado_anterior=estado_anterior, estado_nuevo=requerimiento.estado_actual, comentario=f'Recepción {recibo.id} del pago {pago.id}. ' + ('En cola; stock sin cambios.' if pendiente else 'Ingreso de cantidades físicamente aceptadas.'), entidad_tipo='OPERACION_PENDIENTE_INVENTARIO' if pendiente else 'MOVIMIENTO', entidad_id=pendiente.id if pendiente else respuesta.movimiento_id)
    registrar_auditoria(db=db, usuario_id=usuario_id, accion='REGISTRAR_RECEPCION_PARCIAL_PAGO', entidad='RECEPCION_PAGO', entidad_id=recibo.id, detalle=f'Pago {pago.id}; clave {recibo.clave_idempotencia}; cantidades aceptadas registradas con trazabilidad.')
    return respuesta


def finalizar_cola(db, *, pendiente, movimiento_id, usuario_id):
    actor = contexto_operativo_verificado(db, usuario_id, permiso_codigo='compras.crear')
    metadata = (pendiente.payload or {}).get('_recepcion_parcial_pago', {})
    recibo = db.scalar(select(RecepcionPago).where(RecepcionPago.id == metadata.get('recepcion_id'), RecepcionPago.tenant_id == actor.tenant_id).with_for_update())
    if recibo is None or recibo.pago_id != metadata.get('pago_id') or recibo.pendiente_id != pendiente.id or recibo.usuario_id != pendiente.usuario_id:
        raise HTTPException(409, 'La cola no coincide con la recepción física original.')
    pago = db.scalar(select(MovimientoFinanciero).where(MovimientoFinanciero.id == recibo.pago_id).with_for_update())
    if recibo.movimiento_id is not None:
        if recibo.movimiento_id != movimiento_id:
            raise HTTPException(409, 'La recepción ya tiene otro movimiento aplicado.')
        return
    from app.services.compra_requerimiento import _cargar_contexto_pago_oc
    _orden, _cotizacion, _requerimiento, _pago, _almacen, detalles = _cargar_contexto_pago_oc(db, recibo.pago_id, permitir_recepciones_parciales=True)
    origenes = {d.id: d for d in detalles}
    aceptados = db.scalars(select(RecepcionPagoDetalle).where(RecepcionPagoDetalle.recepcion_id == recibo.id)).all()
    if not aceptados or any(d.pago_detalle_id not in origenes for d in aceptados):
        raise HTTPException(409, 'No se pudo verificar el detalle original de la recepción en cola.')
    validar_resultado(db, movimiento_id, {origenes[d.pago_detalle_id].producto_id: (d.cantidad, origenes[d.pago_detalle_id].precio_unitario) for d in aceptados})
    recibo.movimiento_id = movimiento_id
    db.flush()
    actualizar_estado_orden(db, pago)


def bloquear_para_anulacion(db, movimiento_id):
    actor = contexto_sesion_verificado(db)
    recibo = db.scalar(select(RecepcionPago).where(RecepcionPago.movimiento_id == movimiento_id, RecepcionPago.tenant_id == actor.tenant_id))
    return db.scalar(select(MovimientoFinanciero).where(MovimientoFinanciero.id == recibo.pago_id).with_for_update()) if recibo else None
