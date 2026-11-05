from app.services.cantidades import validar_cantidad_por_unidad
from decimal import Decimal

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.almacen import Almacen
from app.models.documento_compra import ExpedienteCompra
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
from app.services.proyecto_scope import contexto_operativo_verificado
from app.services.almacen_operativo import ROLES_POR_ROL_USUARIO, ROLES_HSE, almacen_por_rol, codigo_rol, filtro_roles, rol_almacen, rol_de_codigo


ROLES_POR_ROL = ROLES_POR_ROL_USUARIO


def registrar_compra(
    db: Session,
    datos: CompraCrear,
    usuario_id: int,
    usuario_rol: str,
) -> CompraRespuesta:
    """
    Construye una compra completa dentro de la transaccion
    actual.

    Incluye:
    - movimiento de compra
    - detalles
    - lotes
    - actualizacion de stock
    - expediente documental
    - auditoria

    IMPORTANTE:
    - Hace flush para obtener IDs.
    - NO hace commit.
    - El caller decide commit o rollback.
    """

    # =====================================================
    # 1. VALIDAR INVENTARIO DESTINO Y PERMISOS
    # =====================================================

    contexto_operativo_verificado(db,usuario_id,usuario_rol)
    almacen_codigo = (datos.almacen_codigo or codigo_rol(db, "PRINCIPAL")).strip().upper()
    rol = usuario_rol.strip().upper()

    rol_destino = rol_de_codigo(db, almacen_codigo)

    if rol_destino is None:
        raise HTTPException(
            status_code=400,
            detail=(
                "Inventario de destino no valido. "
                "Usa un almacen con funcion asignada en Maestros > Almacenes."
            ),
        )

    if rol != "ADMIN":
        almacenes_permitidos = ROLES_POR_ROL.get(
            rol,
            set(),
        )

        if rol_destino not in almacenes_permitidos:
            raise HTTPException(
                status_code=403,
                detail=(
                    "No tiene permiso para registrar compras "
                    "en ese inventario."
                ),
            )

    almacen = db.scalar(
        select(Almacen)
        .where(
            Almacen.codigo == almacen_codigo
        )
        .with_for_update()
    )

    if almacen is None:
        raise HTTPException(
            status_code=409,
            detail=(
                f"La empresa no tiene configurado el almacén {almacen_codigo}. Créalo en Almacenes antes de continuar."
            ),
        )

    if not almacen.activo:
        raise HTTPException(
            status_code=400,
            detail=(
                f"El almacen {almacen_codigo} esta inactivo."
            ),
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
    # 4. NORMALIZAR Y VALIDAR DOCUMENTO
    # =====================================================

    documento_pendiente = datos.documento_pendiente

    tipo_documento = None

    if (
        datos.tipo_documento
        and datos.tipo_documento.strip()
    ):
        tipo_documento = (
            datos.tipo_documento
            .strip()
            .upper()
        )

    numero_documento = None

    if (
        datos.numero_documento
        and datos.numero_documento.strip()
    ):
        numero_documento = (
            datos.numero_documento.strip()
        )

    if not documento_pendiente:
        if not tipo_documento:
            raise HTTPException(
                status_code=400,
                detail=(
                    "Debe indicar el tipo de documento "
                    "cuando el documento esta disponible."
                ),
            )

        if not numero_documento:
            raise HTTPException(
                status_code=400,
                detail=(
                    "Debe indicar el numero de documento "
                    "cuando el documento esta disponible."
                ),
            )

    if documento_pendiente:
        if (
            not datos.motivo_factura_pendiente
            or not datos.motivo_factura_pendiente.strip()
        ):
            raise HTTPException(
                status_code=400,
                detail=(
                    "Debe indicar el motivo por el cual "
                    "el documento esta pendiente."
                ),
            )

    # =====================================================
    # 5. EVITAR DOCUMENTO DUPLICADO
    #
    # Solo se valida cuando existe un documento completo.
    # =====================================================

    if tipo_documento and numero_documento:
        documento_existente = db.scalar(
            select(Movimiento.id)
            .where(
                Movimiento.tipo == "COMPRA",
                Movimiento.proveedor_id
                == datos.proveedor_id,
                Movimiento.tipo_documento
                == tipo_documento,
                Movimiento.numero_documento
                == numero_documento,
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
    # 7. CREAR CABECERA DEL MOVIMIENTO
    # =====================================================

    movimiento = Movimiento(
        tipo="COMPRA",
        fecha=datos.fecha,
        almacen_id=almacen.id,
        proyecto_id=None,
        proveedor_id=proveedor.id,
        usuario_id=usuario_id,
        tipo_documento=tipo_documento,
        numero_documento=numero_documento,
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
    # 8. CREAR EXPEDIENTE DOCUMENTAL
    #
    # Toda compra nace PENDIENTE hasta que se adjunte
    # la factura/documentacion correspondiente.
    # =====================================================

    motivo_pendiente = None

    if documento_pendiente:
        motivo_pendiente = (
            datos.motivo_factura_pendiente.strip()
            if datos.motivo_factura_pendiente
            else None
        )

    expediente = ExpedienteCompra(
        movimiento_id=movimiento.id,
        estado_documental="PENDIENTE",
        motivo_pendiente=motivo_pendiente,
        observacion_contabilidad=None,
        usuario_revision_id=None,
        fecha_revision=None,
    )

    db.add(expediente)
    db.flush()

    # =====================================================
    # 9. DETALLES + LOTES + STOCK
    # =====================================================

    detalles_respuesta = []

    cantidad_total = Decimal("0")
    costo_total_compra = Decimal("0")

    for entrada in datos.detalles:
        producto = productos[
            entrada.producto_id
        ]

        cantidad = validar_cantidad_por_unidad(
            entrada.cantidad,
            producto.unidad,
            codigo=producto.codigo,
        )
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
        # BLOQUEAR STOCK DEL PRODUCTO EN ESE INVENTARIO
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
    # 10. AUDITORIA
    # =====================================================

    referencia_documental = (
        numero_documento
        if numero_documento
        else "DOCUMENTO PENDIENTE"
    )

    registrar_auditoria(
        db=db,
        usuario_id=usuario_id,
        accion="REGISTRAR_COMPRA",
        entidad="MOVIMIENTO",
        entidad_id=movimiento.id,
        detalle=(
            f"Compra {referencia_documental} "
            f"registrada en {almacen.codigo}. "
            f"Expediente documental "
            f"{expediente.id}: PENDIENTE."
        ),
    )

    db.flush()

    # =====================================================
    # 11. RESPUESTA
    # =====================================================

    return CompraRespuesta(
        movimiento_id=movimiento.id,
        fecha=movimiento.fecha,
        tipo=movimiento.tipo,
        proveedor_id=proveedor.id,
        almacen_id=almacen.id,
        almacen_codigo=almacen.codigo,
        documento_pendiente=documento_pendiente,
        tipo_documento=movimiento.tipo_documento,
        numero_documento=movimiento.numero_documento,
        expediente_compra_id=expediente.id,
        estado_documental=expediente.estado_documental,
        total_productos=len(detalles_respuesta),
        cantidad_total=cantidad_total,
        costo_total=costo_total_compra,
        detalles=detalles_respuesta,
    )
