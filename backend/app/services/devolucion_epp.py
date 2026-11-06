"""Worker custody ledger: receiving/inspecting a used EPP never changes available stock."""
import hashlib
import json
from datetime import date
from decimal import Decimal, ROUND_HALF_UP
from fastapi import HTTPException
from sqlalchemy import select, func
from app.models.devolucion_epp import DevolucionEPP, InspeccionDevolucionEPP, PoliticaReusoEPP, ReincorporacionEPP
from app.models.lote import Lote
from app.models.stock import StockAlmacen
from app.models.entrega_epp import EntregaEPP, EntregaEPPDetalle
from app.models.movimiento import Movimiento, MovimientoDetalle
from app.models.consumo_fifo import ConsumoFIFO
from app.models.producto_epp import ProductoEPP
from app.models.producto import Producto
from app.models.tipo_epp import TipoEPP
from app.models.trabajador import Trabajador
from app.models.almacen import Almacen
from app.models.usuario import Usuario
from app.services.proyecto_scope import contexto_operativo_verificado, modulo_contratado
from app.services.permission import resolver_rol_efectivo
from app.services.cantidades import validar_cantidad_por_unidad
from app.services.auditoria import registrar_auditoria
from app.services.almacen_operativo import almacen_por_rol, error_configuracion
from app.services.inventario_fisico import buscar_inventario_activo_por_almacen


def autorizar(db, usuario_id, permiso):
    actor = contexto_operativo_verificado(db, usuario_id, permiso_codigo=permiso)
    if resolver_rol_efectivo(db, actor) not in ('ADMIN', 'HSE') or not modulo_contratado(db, actor.tenant_id, 'hse'):
        raise HTTPException(403, 'Esta operación requiere HSE contratado y un responsable autorizado.')
    return actor


def huella(datos):
    return hashlib.sha256(json.dumps(datos.model_dump(mode='json'), sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def origen(db, detalle_id, consumo_id, *, bloquear=False):
    consulta = select(EntregaEPPDetalle, EntregaEPP, MovimientoDetalle, Movimiento, ConsumoFIFO, Producto, ProductoEPP, TipoEPP, Trabajador, Almacen).join(EntregaEPP, EntregaEPP.id == EntregaEPPDetalle.entrega_epp_id).join(MovimientoDetalle, MovimientoDetalle.id == EntregaEPPDetalle.movimiento_detalle_id).join(Movimiento, Movimiento.id == MovimientoDetalle.movimiento_id).join(ConsumoFIFO, ConsumoFIFO.movimiento_detalle_id == MovimientoDetalle.id).join(Producto, Producto.id == MovimientoDetalle.producto_id).join(ProductoEPP, ProductoEPP.id == EntregaEPPDetalle.producto_epp_id).join(TipoEPP, TipoEPP.id == ProductoEPP.tipo_epp_id).join(Trabajador, Trabajador.id == EntregaEPP.trabajador_id).join(Almacen, Almacen.id == Movimiento.almacen_id).where(EntregaEPPDetalle.id == detalle_id, ConsumoFIFO.id == consumo_id)
    fila = db.execute(consulta).first()
    if fila is None:
        raise HTTPException(404, 'Entrega y lote original no encontrados en tu ámbito autorizado.')
    if bloquear:
        # Match delivery annulment lock order: movement, EPP detail, FIFO consumption.
        db.refresh(fila[3], with_for_update=True)
        db.refresh(fila[0], with_for_update=True)
        db.refresh(fila[4], with_for_update=True)
    return fila


def politica(db, producto_epp_id, tenant_id):
    p = db.scalar(select(PoliticaReusoEPP).where(PoliticaReusoEPP.producto_epp_id == producto_epp_id, PoliticaReusoEPP.tenant_id == tenant_id))
    return dict(permitido=p.permitido, condiciones_categoria=p.condiciones_categoria, condiciones_fabricante=p.condiciones_fabricante, catalogo=p.catalogo) if p else dict(permitido=False, condiciones_categoria='', condiciones_fabricante='', catalogo=None)


def contexto_catalogo(epp,producto,tipo):
    return dict(producto_id=producto.id,tipo_epp_id=tipo.id,categoria=tipo.categoria,marca=producto.marca,norma=tipo.norma)


def cantidades_devueltas(db, detalle_id, consumo_id):
    return tuple(db.scalar(select(func.coalesce(func.sum(DevolucionEPP.cantidad), 0)).where(DevolucionEPP.estado != 'ANULADO', condicion)) for condicion in (DevolucionEPP.entrega_detalle_id == detalle_id, DevolucionEPP.consumo_fifo_id == consumo_id))


def respuesta(db, d):
    i = db.scalar(select(InspeccionDevolucionEPP).where(InspeccionDevolucionEPP.devolucion_id == d.id))
    receptor = db.get(Usuario, d.receptor_id)
    inspector = db.get(Usuario, i.inspector_id) if i else None
    ingresos = historial_reincorporaciones(db,d)
    estado = 'REINTEGRADO' if any(r['estado']=='CONFIRMADO' for r in ingresos) else d.estado
    return dict(id=d.id, documento=f'DEV-EPP-{d.id:08}', tenant_id=d.tenant_id, trabajador_id=d.trabajador_id, entrega_detalle_id=d.entrega_detalle_id, consumo_fifo_id=d.consumo_fifo_id, cantidad=d.cantidad, fecha=d.fecha, motivo=d.motivo, condicion=d.condicion, receptor_id=d.receptor_id, receptor=receptor.nombre if receptor else str(d.receptor_id), estado=estado, origen=d.origen, politica_actual=politica(db,d.origen['producto_epp_id'],d.tenant_id), motivo_anulacion=d.motivo_anulacion, anulado_por=d.anulado_por, reincorporaciones=ingresos, inspeccion=None if i is None else dict(inspector_id=i.inspector_id, inspector=inspector.nombre if inspector else str(i.inspector_id), fecha=i.fecha, resultado=i.resultado, observaciones=i.observaciones, destino=i.destino, politica=i.politica))


def lote_consumido(db,lote_id):
    # A verified own lot must see later FIFO use even in an unassigned project; expose only existence.
    tabla=ConsumoFIFO.__table__
    return db.scalar(select(tabla.c.id).where(tabla.c.lote_id==lote_id).limit(1)) is not None


def historial_reincorporaciones(db,d):
    items=[]
    for r in db.scalars(select(ReincorporacionEPP).where(ReincorporacionEPP.devolucion_id==d.id,ReincorporacionEPP.tenant_id==d.tenant_id).order_by(ReincorporacionEPP.id)):
        m=db.get(Movimiento,r.movimiento_id);u=db.get(Usuario,r.aprobado_por)
        consumido=lote_consumido(db,r.valoracion['lote_recuperado_id'])
        items.append(dict(id=r.id,movimiento_id=m.id,documento=m.numero_documento,estado=m.estado,fecha=r.fecha,aprobado_por=u.nombre if u else str(r.aprobado_por),valoracion=r.valoracion,anulable=m.estado=='CONFIRMADO' and not consumido))
    return items


def registrar(db, datos, usuario_id):
    actor = autorizar(db, usuario_id, 'entregas.crear')
    fila = origen(db, datos.entrega_detalle_id, datos.consumo_fifo_id, bloquear=True)
    detalle, entrega, linea, movimiento, consumo, producto, epp, tipo, trabajador, almacen = fila
    if producto.tenant_id != actor.tenant_id or trabajador.tenant_id != actor.tenant_id or almacen.tenant_id != actor.tenant_id:
        raise HTTPException(404, 'Entrega no encontrada en tu empresa.')
    anterior = db.scalar(select(DevolucionEPP).where(DevolucionEPP.tenant_id == actor.tenant_id, DevolucionEPP.clave == str(datos.clave)))
    if anterior:
        if anterior.huella != huella(datos):
            raise HTTPException(409, 'La clave de devolución ya fue utilizada con otros datos.')
        return respuesta(db, anterior)
    if movimiento.estado != 'CONFIRMADO':
        raise HTTPException(409, 'Solo se devuelve EPP de una entrega confirmada.')
    if datos.fecha < movimiento.fecha or datos.fecha > date.today():
        raise HTTPException(422, 'La devolución debe fecharse entre la entrega original y hoy.')
    cantidad = validar_cantidad_por_unidad(datos.cantidad, linea.unidad_snapshot, codigo=producto.codigo)
    devuelta, del_lote = cantidades_devueltas(db, detalle.id, consumo.id)
    if cantidad + devuelta > linea.cantidad or cantidad + del_lote > consumo.cantidad_consumida:
        raise HTTPException(422, 'La cantidad devuelta supera el saldo de la entrega o del lote original.')
    foto = dict(entrega_id=entrega.id, movimiento_id=movimiento.id, documento=movimiento.numero_documento, proyecto_id=movimiento.proyecto_id, almacen_id=almacen.id, almacen_codigo=almacen.codigo, producto_id=producto.id, producto_epp_id=epp.id, tipo_epp_id=tipo.id, categoria=tipo.categoria, trabajador=trabajador.nombre_completo, codigo=producto.codigo, descripcion=linea.descripcion_snapshot, unidad=linea.unidad_snapshot, cantidad_entregada=str(linea.cantidad), cantidad_ya_devuelta=str(devuelta), cantidad_lote_entregada=str(consumo.cantidad_consumida), lote_id=consumo.lote_id, costo_unitario_fifo=str(consumo.costo_unitario_real), costo_total_fifo=str(consumo.costo_total_real))
    d = DevolucionEPP(tenant_id=actor.tenant_id, trabajador_id=trabajador.id, entrega_detalle_id=detalle.id, consumo_fifo_id=consumo.id, cantidad=cantidad, fecha=datos.fecha, motivo=datos.motivo, condicion=datos.condicion, receptor_id=actor.id, clave=str(datos.clave), huella=huella(datos), origen=foto, estado='PENDIENTE_INSPECCION')
    db.add(d);db.flush()
    registrar_auditoria(db=db, usuario_id=actor.id, accion='RECIBIR_DEVOLUCION_EPP', entidad='DEVOLUCION_EPP', entidad_id=d.id, detalle=f'Entrega {entrega.id}; trabajador {trabajador.id}; lote {consumo.lote_id}; cantidad {cantidad}. Custodia pendiente de inspección; sin ingreso de stock.')
    return respuesta(db, d)


def cargar(db, devolucion_id, actor):
    d = db.scalar(select(DevolucionEPP).where(DevolucionEPP.id == devolucion_id, DevolucionEPP.tenant_id == actor.tenant_id))
    if d is None:
        raise HTTPException(404, 'Devolución no encontrada.')
    fila = origen(db, d.entrega_detalle_id, d.consumo_fifo_id, bloquear=True)
    db.refresh(d, with_for_update=True)
    return d, fila


def inspeccionar(db, devolucion_id, datos, usuario_id):
    actor = autorizar(db, usuario_id, 'inspecciones.crear')
    d, fila = cargar(db, devolucion_id, actor)
    anterior = db.scalar(select(InspeccionDevolucionEPP).where(InspeccionDevolucionEPP.devolucion_id == d.id))
    if anterior:
        if anterior.huella != huella(datos) or d.estado == 'ANULADO':
            raise HTTPException(409, 'La inspección ya quedó registrada; se conserva sin sobrescribirla.')
        return respuesta(db, d)
    if d.estado != 'PENDIENTE_INSPECCION' or fila[3].estado != 'CONFIRMADO':
        raise HTTPException(409, 'La devolución no está pendiente de inspección válida.')
    if not d.fecha <= datos.fecha <= date.today():
        raise HTTPException(422, 'La inspección debe fecharse entre la devolución y hoy.')
    regla = politica(db, fila[6].id, actor.tenant_id)
    if datos.resultado == 'APTO' and (not regla['permitido'] or d.condicion in ('DANADO', 'INUTILIZABLE')):
        raise HTTPException(422, 'Este EPP no admite reutilización: revisa categoría, fabricante y condición física.')
    if datos.resultado=='APTO' and regla['catalogo']!=contexto_catalogo(fila[6],fila[5],fila[7]):
        raise HTTPException(409,'El catálogo cambió desde que se definieron las condiciones de reutilización. Solicita revisar categoría y fabricante.')
    i = InspeccionDevolucionEPP(devolucion_id=d.id, inspector_id=actor.id, fecha=datos.fecha, resultado=datos.resultado, observaciones=datos.observaciones, destino=datos.destino, politica=regla, huella=huella(datos))
    db.add(i);db.flush()
    d.estado = datos.resultado;db.flush()
    registrar_auditoria(db=db, usuario_id=actor.id, accion='INSPECCIONAR_DEVOLUCION_EPP', entidad='DEVOLUCION_EPP', entidad_id=d.id, detalle=f'{datos.resultado}; destino: {datos.destino}. Sin modificación de stock ni consumos FIFO.')
    return respuesta(db, d)


def guardar_politica(db, producto_epp_id, datos, usuario_id):
    actor = autorizar(db, usuario_id, 'productos.editar')
    autorizar(db, usuario_id, 'tipos.editar')
    epp = db.scalar(select(ProductoEPP).where(ProductoEPP.id == producto_epp_id).with_for_update())
    if epp is None:
        raise HTTPException(404, 'Producto EPP no encontrado en tu empresa.')
    producto = db.get(Producto, epp.producto_id);tipo = db.get(TipoEPP, epp.tipo_epp_id)
    if producto is None or tipo is None or producto.tenant_id != actor.tenant_id or tipo.tenant_id != actor.tenant_id:
        raise HTTPException(404, 'Producto EPP no encontrado en tu empresa.')
    p = db.scalar(select(PoliticaReusoEPP).where(PoliticaReusoEPP.producto_epp_id == epp.id, PoliticaReusoEPP.tenant_id == actor.tenant_id))
    if p is None:
        p = PoliticaReusoEPP(producto_epp_id=epp.id, tenant_id=actor.tenant_id);db.add(p)
    for k, v in datos.model_dump().items():setattr(p, k, v)
    p.catalogo=contexto_catalogo(epp,producto,tipo)
    p.usuario_id = actor.id;db.flush()
    registrar_auditoria(db=db, usuario_id=actor.id, accion='CONFIGURAR_REUSO_EPP', entidad='PRODUCTO_EPP', entidad_id=epp.id, detalle=json.dumps(datos.model_dump(), ensure_ascii=False))
    return politica(db, epp.id, actor.tenant_id)


def anular(db, devolucion_id, datos, usuario_id):
    actor = autorizar(db, usuario_id, 'movimientos.anular')
    d, _ = cargar(db, devolucion_id, actor)
    if d.estado == 'ANULADO':
        return respuesta(db, d)
    if any(r['estado']=='CONFIRMADO' for r in historial_reincorporaciones(db,d)):
        raise HTTPException(409,'Anula primero la reincorporación vigente. La custodia no puede anularse mientras tiene stock ingresado.')
    d.estado = 'ANULADO';d.motivo_anulacion = datos.motivo;d.anulado_por = actor.id;db.flush()
    registrar_auditoria(db=db, usuario_id=actor.id, accion='ANULAR_DEVOLUCION_EPP', entidad='DEVOLUCION_EPP', entidad_id=d.id, detalle=datos.motivo+'; custodia revertida sin modificar stock ni FIFO original.')
    return respuesta(db, d)


def bloquear_anulacion_entrega(db, movimiento_id):
    detalles = db.scalars(select(EntregaEPPDetalle).join(EntregaEPP, EntregaEPP.id == EntregaEPPDetalle.entrega_epp_id).where(EntregaEPP.movimiento_id == movimiento_id).with_for_update(of=EntregaEPPDetalle)).all()
    if detalles and db.scalar(select(DevolucionEPP.id).where(DevolucionEPP.entrega_detalle_id.in_([d.id for d in detalles]), DevolucionEPP.estado != 'ANULADO').limit(1)):
        raise HTTPException(409, 'La entrega conserva devoluciones EPP. Resuelve sus retornos antes de anular; se evita duplicar existencias.')


def listar(db, trabajador_id, usuario_id, offset=0, origen_offset=0, limite=50):
    actor = autorizar(db, usuario_id, 'trabajadores.historial.ver')
    trabajador = db.scalar(select(Trabajador).where(Trabajador.id == trabajador_id, Trabajador.tenant_id == actor.tenant_id))
    if trabajador is None:raise HTTPException(404, 'Trabajador no encontrado.')
    consulta = select(EntregaEPPDetalle.id, ConsumoFIFO.id).join(EntregaEPP, EntregaEPP.id == EntregaEPPDetalle.entrega_epp_id).join(MovimientoDetalle, MovimientoDetalle.id == EntregaEPPDetalle.movimiento_detalle_id).join(Movimiento, Movimiento.id == MovimientoDetalle.movimiento_id).join(ConsumoFIFO, ConsumoFIFO.movimiento_detalle_id == MovimientoDetalle.id).where(EntregaEPP.trabajador_id == trabajador_id, Movimiento.estado == 'CONFIRMADO')
    total_fuentes = db.scalar(select(func.count()).select_from(consulta.subquery()))
    fuentes = []
    for detalle_id, consumo_id in db.execute(consulta.order_by(EntregaEPPDetalle.id.desc(), ConsumoFIFO.id).offset(origen_offset).limit(limite)):
        d, e, md, m, c, p, pe, t, w, a = origen(db, detalle_id, consumo_id)
        devuelta, del_lote = cantidades_devueltas(db, d.id, c.id)
        fuentes.append(dict(entrega_detalle_id=d.id, consumo_fifo_id=c.id, entrega_id=e.id, documento=m.numero_documento, fecha=m.fecha, codigo=p.codigo, descripcion=md.descripcion_snapshot, unidad=md.unidad_snapshot, producto_epp_id=pe.id, categoria=t.categoria, cantidad_entregada=md.cantidad, cantidad_devuelta=devuelta, cantidad_lote=c.cantidad_consumida, saldo_lote=c.cantidad_consumida-del_lote, lote_id=c.lote_id, costo_unitario_fifo=c.costo_unitario_real, politica=politica(db, pe.id, actor.tenant_id)))
    consulta_d = select(DevolucionEPP).where(DevolucionEPP.trabajador_id == trabajador_id, DevolucionEPP.tenant_id == actor.tenant_id)
    total_d = db.scalar(select(func.count()).select_from(consulta_d.subquery()))
    capacidades = {}
    for nombre, permiso in [('registrar','entregas.crear'),('inspeccionar','inspecciones.crear'),('configurar','productos.editar'),('anular','movimientos.anular'),('reincorporar','reposiciones.crear')]:
        try:
            autorizar(db, usuario_id, permiso)
            if nombre == 'configurar':autorizar(db, usuario_id, 'tipos.editar')
            capacidades[nombre] = True
        except HTTPException as error:
            if error.status_code != 403:raise
            capacidades[nombre] = False
    return dict(trabajador=trabajador.nombre_completo, fuentes=fuentes, total_fuentes=total_fuentes, devoluciones=[respuesta(db,d) for d in db.scalars(consulta_d.order_by(DevolucionEPP.id.desc()).offset(offset).limit(limite))], total_devoluciones=total_d, capacidades=capacidades, valoracion_reincorporacion='FIFO_ORIGINAL_APPROVED', mensaje_valoracion='APTO no incrementa stock automáticamente. Un responsable autorizado debe confirmar la reincorporación, al costo FIFO de la entrega original.')


def reincorporar(db,devolucion_id,datos,usuario_id):
    actor=autorizar(db,usuario_id,'reposiciones.crear')
    d,fila=cargar(db,devolucion_id,actor)
    anterior=db.scalar(select(ReincorporacionEPP).where(ReincorporacionEPP.tenant_id==actor.tenant_id,ReincorporacionEPP.clave==str(datos.clave)))
    if anterior:
        if anterior.devolucion_id!=d.id or anterior.huella!=huella(datos):raise HTTPException(409,'La clave de reincorporación ya se utilizó con otros datos.')
        return respuesta(db,d)
    inspeccion=db.scalar(select(InspeccionDevolucionEPP).where(InspeccionDevolucionEPP.devolucion_id==d.id))
    if d.estado!='APTO' or not inspeccion or inspeccion.resultado!='APTO' or d.condicion in ('DANADO','INUTILIZABLE'):
        raise HTTPException(409,'La reincorporación requiere devolución vigente e inspección APTO.')
    if any(r['estado']=='CONFIRMADO' for r in historial_reincorporaciones(db,d)):
        raise HTTPException(409,'La devolución ya tiene una reincorporación vigente. Consulta su movimiento.')
    if not inspeccion.fecha<=datos.fecha<=date.today():raise HTTPException(422,'La fecha de reincorporación debe estar entre la inspección y hoy.')
    almacen=almacen_por_rol(db,'EPP',bloquear=True)
    if almacen is None:raise error_configuracion('EPP')
    if not almacen.activo or almacen.tenant_id!=actor.tenant_id:raise HTTPException(409,'El almacén EPP configurado no está activo en tu empresa.')
    if buscar_inventario_activo_por_almacen(db,almacen.id):raise HTTPException(409,'Cierra o cancela el inventario físico del almacén EPP antes de reincorporar. El stock sigue sin cambios.')
    producto,epp,tipo=fila[5:8]
    for item in (epp,producto,tipo):db.refresh(item,with_for_update=True)
    regla=db.scalar(select(PoliticaReusoEPP).where(PoliticaReusoEPP.producto_epp_id==epp.id,PoliticaReusoEPP.tenant_id==actor.tenant_id).with_for_update())
    if not regla or not regla.permitido or not all(x.activo for x in (producto,epp,tipo)) or fila[3].estado!='CONFIRMADO':
        raise HTTPException(409,'La categoría, el fabricante, el catálogo y la entrega deben seguir habilitados para esta reincorporación.')
    actual=politica(db,epp.id,actor.tenant_id)
    if actual!=inspeccion.politica or actual['catalogo']!=contexto_catalogo(epp,producto,tipo):raise HTTPException(409,'Las condiciones o el catálogo cambiaron desde la inspección. No se reincorporará con una aprobación desactualizada.')
    costo=fila[4].costo_unitario_real
    if costo!=Decimal(d.origen['costo_unitario_fifo']) or fila[4].lote_id!=d.origen['lote_id'] or fila[4].cantidad_consumida!=Decimal(d.origen['cantidad_lote_entregada']) or producto.id!=d.origen['producto_id']:
        raise HTTPException(409,'La referencia FIFO original cambió. Solicita revisión; no se fabricará una valoración para reincorporar.')
    total=(d.cantidad*costo).quantize(Decimal('0.0001'),rounding=ROUND_HALF_UP)
    stock=db.scalar(select(StockAlmacen).where(StockAlmacen.almacen_id==almacen.id,StockAlmacen.producto_id==producto.id).with_for_update())
    if stock is None:
        stock=StockAlmacen(almacen_id=almacen.id,producto_id=producto.id,cantidad=Decimal('0'));db.add(stock);db.flush()
    m=Movimiento(tipo='DEVOLUCION',fecha=datos.fecha,almacen_id=almacen.id,proyecto_id=fila[3].proyecto_id,usuario_id=actor.id,tipo_documento='REINTEGRO_EPP',observacion=f'Devolución EPP {d.id}; entrega {fila[1].id}. '+datos.observacion,estado='CONFIRMADO')
    db.add(m);db.flush();m.numero_documento=f'REI-EPP-{m.id:08}'
    md=MovimientoDetalle(movimiento_id=m.id,producto_id=producto.id,cantidad=d.cantidad,descripcion_snapshot=fila[2].descripcion_snapshot,marca_snapshot=fila[2].marca_snapshot,unidad_snapshot=fila[2].unidad_snapshot,costo_unitario=costo,costo_total=total,metodo_valorizacion='FIFO_ORIGINAL_EPP')
    db.add(md);db.flush()
    lote=Lote(almacen_id=almacen.id,producto_id=producto.id,movimiento_detalle_origen_id=md.id,fecha_entrada=datos.fecha,tipo_entrada='DEVOLUCION',cantidad_inicial=d.cantidad,cantidad_disponible=d.cantidad,costo_unitario=costo)
    db.add(lote);stock.cantidad+=d.cantidad;db.flush()
    valoracion=dict(regla='FIFO_ORIGINAL_EPP_V10',consumo_fifo_id=d.consumo_fifo_id,lote_original_id=fila[4].lote_id,lote_recuperado_id=lote.id,cantidad=str(d.cantidad),costo_unitario=str(costo),costo_total=str(total),politica=actual)
    r=ReincorporacionEPP(tenant_id=actor.tenant_id,devolucion_id=d.id,movimiento_id=m.id,aprobado_por=actor.id,fecha=datos.fecha,clave=str(datos.clave),huella=huella(datos),valoracion=valoracion)
    db.add(r);db.flush()
    registrar_auditoria(db=db,usuario_id=actor.id,accion='REINCORPORAR_EPP_AUTORIZADO',entidad='DEVOLUCION_EPP',entidad_id=d.id,detalle=f'Movimiento {m.id}; lote recuperado {lote.id}; costo FIFO original {costo}; cantidad {d.cantidad}. Consumos históricos intactos.')
    return respuesta(db,d)


def anular_reincorporacion(db,movimiento,usuario_id,motivo):
    # Detect provenance even when an unrelated warehouse operator lacks EPP read scope.
    tabla=ReincorporacionEPP.__table__
    devolucion_id=db.scalar(select(tabla.c.devolucion_id).where(tabla.c.movimiento_id==movimiento.id))
    if devolucion_id is None:return False
    actor=autorizar(db,usuario_id,'movimientos.anular')
    d,_=cargar(db,devolucion_id,actor)
    almacen=db.scalar(select(Almacen).where(Almacen.id==movimiento.almacen_id).with_for_update())
    if buscar_inventario_activo_por_almacen(db,almacen.id):raise HTTPException(409,'No se anula una reincorporación durante el inventario físico del almacén EPP.')
    detalle=db.scalar(select(MovimientoDetalle).where(MovimientoDetalle.movimiento_id==movimiento.id))
    stock=db.scalar(select(StockAlmacen).where(StockAlmacen.almacen_id==almacen.id,StockAlmacen.producto_id==detalle.producto_id).with_for_update())
    lote=db.scalar(select(Lote).where(Lote.movimiento_detalle_origen_id==detalle.id).with_for_update())
    if lote_consumido(db,lote.id) or lote.cantidad_disponible!=d.cantidad:
        raise HTTPException(409,'El EPP recuperado ya tiene consumo FIFO posterior. No se puede anular su reincorporación.')
    if stock is None or stock.cantidad-stock.reservado<d.cantidad:raise HTTPException(409,'El stock disponible no permite revertir esta reincorporación.')
    stock.cantidad-=d.cantidad;lote.cantidad_disponible=Decimal('0');movimiento.estado='ANULADO';movimiento.motivo=motivo
    registrar_auditoria(db=db,usuario_id=actor.id,accion='ANULAR_REINCORPORACION_EPP',entidad='DEVOLUCION_EPP',entidad_id=d.id,detalle=f'Movimiento {movimiento.id}; {motivo}. El artículo vuelve a custodia APTO; FIFO original intacto.')
    db.flush();return True
