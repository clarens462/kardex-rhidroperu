from app.services.cantidades import validar_cantidad_por_unidad
from decimal import Decimal, ROUND_HALF_UP
from typing import Any

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.almacen import Almacen
from app.models.consumo_fifo import ConsumoFIFO
from app.models.lote import Lote
from app.models.movimiento import Movimiento, MovimientoDetalle
from app.models.producto import Producto
from app.models.stock import StockAlmacen
from app.services.auditoria import registrar_auditoria
from app.services.almacen_operativo import ROLES_HSE, almacen_por_rol, codigo_rol, filtro_roles, rol_almacen, rol_de_codigo


# =========================================================
# CONSTANTES
# =========================================================

CANTIDAD_4 = Decimal("0.0001")
MONEDA_4 = Decimal("0.0001")
COSTO_6 = Decimal("0.000001")



# =========================================================
# HELPERS DECIMAL
# =========================================================


def _decimal(valor: Any) -> Decimal:
    if isinstance(valor, Decimal):
        return valor

    return Decimal(str(valor))


def _cantidad(valor: Any) -> Decimal:
    return _decimal(valor).quantize(
        CANTIDAD_4,
        rounding=ROUND_HALF_UP,
    )


def _moneda(valor: Any) -> Decimal:
    return _decimal(valor).quantize(
        MONEDA_4,
        rounding=ROUND_HALF_UP,
    )


def _costo(valor: Any) -> Decimal:
    return _decimal(valor).quantize(
        COSTO_6,
        rounding=ROUND_HALF_UP,
    )


# =========================================================
# OBTENER ALMACEN
# =========================================================


def _obtener_almacen(
    db: Session,
    codigo: str | None = None,
) -> Almacen:

    codigo_normalizado = (
        (codigo or codigo_rol(db, "PRINCIPAL")).strip().upper()
    )

    if rol_de_codigo(db, codigo_normalizado) is None:
        raise HTTPException(
            status_code=400,
            detail=(
                "El ajuste de inventario solo esta habilitado para "
                "almacenes con una funcion asignada en Maestros > Almacenes."
            ),
        )

    almacen = db.scalar(
        select(Almacen)
        .where(
            Almacen.codigo
            == codigo_normalizado,
            Almacen.activo.is_(True),
        )
        .with_for_update()
    )

    if almacen is None:
        raise HTTPException(
            status_code=404,
            detail=(
                f"Almacen {codigo_normalizado} "
                "no encontrado o inactivo."
            ),
        )

    return almacen


# =========================================================
# VALIDAR DATOS GENERALES
# =========================================================


def _validar_datos_ajuste(
    datos: Any,
) -> None:
    if not datos.detalles:
        raise HTTPException(
            status_code=422,
            detail=(
                "El ajuste debe contener "
                "al menos un producto."
            ),
        )

    motivo = (
        datos.motivo.strip()
        if datos.motivo
        else ""
    )

    if not motivo:
        raise HTTPException(
            status_code=422,
            detail=(
                "El motivo del ajuste "
                "es obligatorio."
            ),
        )

    productos_ids = [
        detalle.producto_id
        for detalle in datos.detalles
    ]

    if len(productos_ids) != len(set(productos_ids)):
        raise HTTPException(
            status_code=409,
            detail=(
                "No se puede repetir un producto "
                "dentro del mismo ajuste."
            ),
        )

    for detalle in datos.detalles:
        cantidad = _cantidad(
            detalle.cantidad
        )

        if cantidad <= 0:
            raise HTTPException(
                status_code=422,
                detail=(
                    "Todas las cantidades "
                    "deben ser mayores que cero."
                ),
            )


# =========================================================
# VALIDAR DOCUMENTO DUPLICADO
# =========================================================


def _validar_documento_duplicado(
    db: Session,
    *,
    tipo: str,
    numero_documento: str,
) -> None:
    existente = db.scalar(
        select(Movimiento.id)
        .where(
            Movimiento.tipo == tipo,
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
                f"Ya existe un {tipo} "
                f"confirmado con el documento "
                f"{numero_documento}."
            ),
        )


# =========================================================
# OBTENER PRODUCTO ACTIVO
# =========================================================


def _obtener_producto_bloqueado(
    db: Session,
    producto_id: int,
) -> Producto:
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
                f"no encontrado."
            ),
        )

    if not producto.activo:
        raise HTTPException(
            status_code=409,
            detail=(
                f"El producto "
                f"{producto.codigo} "
                f"se encuentra inactivo."
            ),
        )

    return producto


# =========================================================
# OBTENER STOCK BLOQUEADO
# =========================================================


def _obtener_stock_bloqueado(
    db: Session,
    *,
    almacen_id: int,
    producto_id: int,
) -> StockAlmacen:
    stock = db.scalar(
        select(StockAlmacen)
        .where(
            StockAlmacen.almacen_id
            == almacen_id,
            StockAlmacen.producto_id
            == producto_id,
        )
        .with_for_update()
    )

    if stock is None:
        raise HTTPException(
            status_code=409,
            detail=(
                f"No existe registro de stock "
                f"para el producto "
                f"{producto_id}."
            ),
        )

    return stock


# =========================================================
# MAYOR COSTO HISTORICO
# =========================================================


def _obtener_mayor_costo_historico(
    db: Session,
    *,
    almacen_id: int,
    producto_id: int,
) -> Decimal:
    costo_maximo = db.scalar(
        select(
            func.max(
                Lote.costo_unitario
            )
        )
        .where(
            Lote.almacen_id
            == almacen_id,
            Lote.producto_id
            == producto_id,
        )
    )

    if costo_maximo is None:
        raise HTTPException(
            status_code=409,
            detail=(
                f"El producto {producto_id} "
                f"no tiene costo histórico "
                f"para valorizar el ajuste."
            ),
        )

    return _costo(
        costo_maximo
    )


# =========================================================
# AJUSTE POSITIVO
# =========================================================


def _registrar_ajuste_positivo_verificado(
    db: Session,
    datos: Any,
    usuario_id: int,
    almacen_codigo: str | None = None,
):
    """
    Registra un AJUSTE_POSITIVO.

    Regla de valorización:
    MAYOR_COSTO_HISTORICO.

    Crea:
    - Movimiento
    - MovimientoDetalle
    - Lote
    - Incremento de stock
    - Auditoría

    NO realiza commit.
    """

    _validar_datos_ajuste(
        datos
    )

    almacen = _obtener_almacen(
        db,
        almacen_codigo,
    )

    numero_documento = (
        datos.numero_documento.strip()
        if datos.numero_documento
        else ""
    )

    if not numero_documento:
        raise HTTPException(
            status_code=422,
            detail=(
                "El número de documento "
                "es obligatorio."
            ),
        )

    _validar_documento_duplicado(
        db,
        tipo="AJUSTE_POSITIVO",
        numero_documento=numero_documento,
    )

    # -----------------------------------------------------
    # BLOQUEAR Y VALIDAR PRODUCTOS ANTES DE CREAR
    # -----------------------------------------------------

    preparados = []

    for item in datos.detalles:
        producto = (
            _obtener_producto_bloqueado(
                db,
                item.producto_id,
            )
        )

        stock = (
            _obtener_stock_bloqueado(
                db,
                almacen_id=almacen.id,
                producto_id=producto.id,
            )
        )

        costo_unitario = (
            _obtener_mayor_costo_historico(
                db,
                almacen_id=almacen.id,
                producto_id=producto.id,
            )
        )

        cantidad = _cantidad(
            item.cantidad
        )

        cantidad = validar_cantidad_por_unidad(
            cantidad,
            producto.unidad,
            codigo=producto.codigo,
        )

        preparados.append(
            {
                "producto": producto,
                "stock": stock,
                "cantidad": cantidad,
                "costo_unitario": costo_unitario,
            }
        )

    # -----------------------------------------------------
    # MOVIMIENTO
    # -----------------------------------------------------

    movimiento = Movimiento(
        tipo="AJUSTE_POSITIVO",
        fecha=datos.fecha,
        almacen_id=almacen.id,
        proyecto_id=None,
        proveedor_id=None,
        usuario_id=usuario_id,
        tipo_documento="AJUSTE",
        numero_documento=numero_documento,
        motivo=datos.motivo.strip(),
        observacion=(
            datos.observacion.strip()
            if datos.observacion
            and datos.observacion.strip()
            else None
        ),
        estado="CONFIRMADO",
        origen="SISTEMA",
    )

    db.add(
        movimiento
    )

    db.flush()

    # -----------------------------------------------------
    # DETALLES
    # -----------------------------------------------------

    detalles_respuesta = []

    cantidad_total = Decimal("0")
    costo_total_general = Decimal("0")

    for preparado in preparados:
        producto = preparado[
            "producto"
        ]

        stock = preparado[
            "stock"
        ]

        cantidad = preparado[
            "cantidad"
        ]

        costo_unitario = preparado[
            "costo_unitario"
        ]

        costo_total = _moneda(
            cantidad
            * costo_unitario
        )

        stock_anterior = _cantidad(
            stock.cantidad
        )

        stock_nuevo = _cantidad(
            stock_anterior
            + cantidad
        )

        # ---------------------------------------------
        # DETALLE
        # ---------------------------------------------

        detalle = MovimientoDetalle(
            movimiento_id=movimiento.id,
            producto_id=producto.id,
            cantidad=cantidad,
            descripcion_snapshot=(
                producto.descripcion
            ),
            marca_snapshot=(
                producto.marca
            ),
            unidad_snapshot=(
                producto.unidad
            ),
            costo_unitario=costo_unitario,
            costo_total=costo_total,
            metodo_valorizacion=(
                "MAYOR_COSTO_HISTORICO"
            ),
        )

        db.add(
            detalle
        )

        db.flush()

        # ---------------------------------------------
        # NUEVO LOTE
        # ---------------------------------------------

        lote = Lote(
            almacen_id=almacen.id,
            producto_id=producto.id,
            movimiento_detalle_origen_id=(
                detalle.id
            ),
            fecha_entrada=datos.fecha,
            tipo_entrada=(
                "AJUSTE_POSITIVO"
            ),
            cantidad_inicial=cantidad,
            cantidad_disponible=cantidad,
            costo_unitario=costo_unitario,
        )

        db.add(
            lote
        )

        db.flush()

        # ---------------------------------------------
        # STOCK
        # ---------------------------------------------

        stock.cantidad = (
            stock_nuevo
        )

        db.flush()

        cantidad_total += (
            cantidad
        )

        costo_total_general += (
            costo_total
        )

        detalles_respuesta.append(
            {
                "detalle_id": detalle.id,
                "lote_id": lote.id,

                "producto_id": (
                    producto.id
                ),

                "codigo": (
                    producto.codigo
                ),

                "descripcion": (
                    producto.descripcion
                ),

                "marca": (
                    producto.marca
                ),

                "unidad": (
                    producto.unidad
                ),

                "cantidad": (
                    cantidad
                ),

                "costo_unitario": (
                    costo_unitario
                ),

                "costo_total": (
                    costo_total
                ),

                "metodo_valorizacion": (
                    "MAYOR_COSTO_HISTORICO"
                ),

                "stock_anterior": (
                    stock_anterior
                ),

                "stock_nuevo": (
                    stock_nuevo
                ),

                # Se incluye para que la estructura
                # también sea trazable.
                "consumos_fifo": [],
            }
        )

    cantidad_total = _cantidad(
        cantidad_total
    )

    costo_total_general = _moneda(
        costo_total_general
    )

    # -----------------------------------------------------
    # AUDITORIA
    # IMPORTANTE: ANTES DEL RETURN
    # -----------------------------------------------------

    registrar_auditoria(
        db=db,
        usuario_id=usuario_id,
        accion="AJUSTE_POSITIVO",
        entidad="MOVIMIENTO",
        entidad_id=movimiento.id,
        detalle=(
            f"Ajuste positivo "
            f"{movimiento.numero_documento or movimiento.id}. "
            f"Motivo: {movimiento.motivo or '-'}"
        ),
    )

    # -----------------------------------------------------
    # RESPUESTA
    # -----------------------------------------------------

    return {
        "movimiento_id": movimiento.id,
        "fecha": movimiento.fecha,
        "tipo": movimiento.tipo,
        "tipo_documento": (
            movimiento.tipo_documento
        ),
        "numero_documento": (
            movimiento.numero_documento
        ),
        "motivo": (
            movimiento.motivo
        ),
        "total_productos": len(
            detalles_respuesta
        ),
        "cantidad_total": (
            cantidad_total
        ),
        "costo_total": (
            costo_total_general
        ),
        "detalles": (
            detalles_respuesta
        ),
    }


# =========================================================
# AJUSTE NEGATIVO
# =========================================================


def _registrar_ajuste_negativo_verificado(
    db: Session,
    datos: Any,
    usuario_id: int,
    almacen_codigo: str | None = None,
):
    """
    Registra un AJUSTE_NEGATIVO.

    Regla:
    - Consume lotes por FIFO.
    - Disminuye stock.
    - No genera un nuevo lote.
    - Genera ConsumoFIFO.
    - Registra auditoría.

    NO realiza commit.
    """

    _validar_datos_ajuste(
        datos
    )

    almacen = _obtener_almacen(
        db,
        almacen_codigo,
    )

    numero_documento = (
        datos.numero_documento.strip()
        if datos.numero_documento
        else ""
    )

    if not numero_documento:
        raise HTTPException(
            status_code=422,
            detail=(
                "El número de documento "
                "es obligatorio."
            ),
        )

    _validar_documento_duplicado(
        db,
        tipo="AJUSTE_NEGATIVO",
        numero_documento=numero_documento,
    )

    # -----------------------------------------------------
    # PREPARAR Y BLOQUEAR PRODUCTOS / STOCK / LOTES
    # -----------------------------------------------------

    preparados = []

    for item in datos.detalles:
        producto = (
            _obtener_producto_bloqueado(
                db,
                item.producto_id,
            )
        )

        stock = (
            _obtener_stock_bloqueado(
                db,
                almacen_id=almacen.id,
                producto_id=producto.id,
            )
        )

        cantidad = _cantidad(
            item.cantidad
        )

        cantidad = validar_cantidad_por_unidad(
            cantidad,
            producto.unidad,
            codigo=producto.codigo,
        )

        stock_anterior = _cantidad(
            stock.cantidad
        )

        reservado = _cantidad(
            stock.reservado
            or Decimal("0")
        )

        disponible_operacion = _cantidad(
            stock_anterior
            - reservado
        )

        if cantidad > disponible_operacion:
            raise HTTPException(
                status_code=409,
                detail=(
                    f"Stock insuficiente para "
                    f"{producto.codigo}. "
                    f"Disponible: "
                    f"{disponible_operacion}. "
                    f"Solicitado: {cantidad}."
                ),
            )

        # ---------------------------------------------
        # BLOQUEAR LOTES POSITIVOS EN ORDEN FIFO
        # ---------------------------------------------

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

        total_lotes = _cantidad(
            sum(
                (
                    _decimal(
                        lote.cantidad_disponible
                    )
                    for lote in lotes
                ),
                Decimal("0"),
            )
        )

        # ---------------------------------------------
        # CONTROL DE INTEGRIDAD ANTES DEL AJUSTE
        # ---------------------------------------------

        if total_lotes != stock_anterior:
            raise HTTPException(
                status_code=409,
                detail=(
                    f"Inconsistencia de inventario "
                    f"para {producto.codigo}. "
                    f"Stock: {stock_anterior}. "
                    f"Lotes: {total_lotes}."
                ),
            )

        if cantidad > total_lotes:
            raise HTTPException(
                status_code=409,
                detail=(
                    f"No existen lotes suficientes "
                    f"para {producto.codigo}."
                ),
            )

        # ---------------------------------------------
        # CALCULAR PLAN FIFO SIN MODIFICAR AUN
        # ---------------------------------------------

        restante = cantidad

        plan_fifo = []

        for lote in lotes:
            if restante <= 0:
                break

            disponible_lote = _cantidad(
                lote.cantidad_disponible
            )

            consumir = min(
                restante,
                disponible_lote,
            )

            consumir = _cantidad(
                consumir
            )

            if consumir <= 0:
                continue

            costo_unitario_real = _costo(
                lote.costo_unitario
            )

            costo_total_real = _moneda(
                consumir
                * costo_unitario_real
            )

            plan_fifo.append(
                {
                    "lote": lote,
                    "cantidad": consumir,
                    "costo_unitario": (
                        costo_unitario_real
                    ),
                    "costo_total": (
                        costo_total_real
                    ),
                }
            )

            restante = _cantidad(
                restante
                - consumir
            )

        if restante > 0:
            raise HTTPException(
                status_code=409,
                detail=(
                    f"No fue posible completar "
                    f"el consumo FIFO del producto "
                    f"{producto.codigo}. "
                    f"Cantidad pendiente: "
                    f"{restante}."
                ),
            )

        costo_total = _moneda(
            sum(
                (
                    plan[
                        "costo_total"
                    ]
                    for plan
                    in plan_fifo
                ),
                Decimal("0"),
            )
        )

        costo_unitario_promedio = _costo(
            costo_total
            / cantidad
        )

        preparados.append(
            {
                "producto": producto,
                "stock": stock,
                "cantidad": cantidad,
                "stock_anterior": (
                    stock_anterior
                ),
                "plan_fifo": (
                    plan_fifo
                ),
                "costo_total": (
                    costo_total
                ),
                "costo_unitario": (
                    costo_unitario_promedio
                ),
            }
        )

    # -----------------------------------------------------
    # MOVIMIENTO
    # -----------------------------------------------------

    movimiento = Movimiento(
        tipo="AJUSTE_NEGATIVO",
        fecha=datos.fecha,
        almacen_id=almacen.id,
        proyecto_id=None,
        proveedor_id=None,
        usuario_id=usuario_id,
        tipo_documento="AJUSTE",
        numero_documento=numero_documento,
        motivo=datos.motivo.strip(),
        observacion=(
            datos.observacion.strip()
            if datos.observacion
            and datos.observacion.strip()
            else None
        ),
        estado="CONFIRMADO",
        origen="SISTEMA",
    )

    db.add(
        movimiento
    )

    db.flush()

    # -----------------------------------------------------
    # APLICAR FIFO
    # -----------------------------------------------------

    detalles_respuesta = []

    cantidad_total = Decimal("0")
    costo_total_general = Decimal("0")

    for preparado in preparados:
        producto = preparado[
            "producto"
        ]

        stock = preparado[
            "stock"
        ]

        cantidad = preparado[
            "cantidad"
        ]

        stock_anterior = preparado[
            "stock_anterior"
        ]

        plan_fifo = preparado[
            "plan_fifo"
        ]

        costo_total = preparado[
            "costo_total"
        ]

        costo_unitario = preparado[
            "costo_unitario"
        ]

        # ---------------------------------------------
        # DETALLE
        # ---------------------------------------------

        detalle = MovimientoDetalle(
            movimiento_id=movimiento.id,
            producto_id=producto.id,
            cantidad=cantidad,
            descripcion_snapshot=(
                producto.descripcion
            ),
            marca_snapshot=(
                producto.marca
            ),
            unidad_snapshot=(
                producto.unidad
            ),
            costo_unitario=costo_unitario,
            costo_total=costo_total,
            metodo_valorizacion="FIFO",
        )

        db.add(
            detalle
        )

        db.flush()

        # ---------------------------------------------
        # CONSUMOS FIFO
        # ---------------------------------------------

        consumos_respuesta = []

        for plan in plan_fifo:
            lote = plan[
                "lote"
            ]

            cantidad_consumida = plan[
                "cantidad"
            ]

            costo_unitario_real = plan[
                "costo_unitario"
            ]

            costo_total_real = plan[
                "costo_total"
            ]

            lote.cantidad_disponible = (
                _cantidad(
                    lote.cantidad_disponible
                    - cantidad_consumida
                )
            )

            consumo = ConsumoFIFO(
                movimiento_detalle_id=(
                    detalle.id
                ),
                lote_id=lote.id,
                cantidad_consumida=(
                    cantidad_consumida
                ),
                costo_unitario_real=(
                    costo_unitario_real
                ),
                costo_total_real=(
                    costo_total_real
                ),
                metodo="FIFO",
            )

            db.add(
                consumo
            )

            db.flush()

            consumos_respuesta.append(
                {
                    "consumo_id": (
                        consumo.id
                    ),
                    "lote_legacy_id": lote.legacy_id,

                    "lote_id": (
                        lote.id
                    ),

                    "fecha_entrada": (
                        lote.fecha_entrada
                    ),

                    "tipo_entrada": (
                        lote.tipo_entrada
                    ),

                    "cantidad": (
                        cantidad_consumida
                    ),

                    "cantidad_consumida": (
                        cantidad_consumida
                    ),

                    "costo_unitario": (
                        costo_unitario_real
                    ),

                    "costo_unitario_real": (
                        costo_unitario_real
                    ),

                    "costo_total": (
                        costo_total_real
                    ),

                    "costo_total_real": (
                        costo_total_real
                    ),

                    "metodo": "FIFO",
                }
            )

        # ---------------------------------------------
        # STOCK
        # ---------------------------------------------

        stock_nuevo = _cantidad(
            stock_anterior
            - cantidad
        )

        stock.cantidad = (
            stock_nuevo
        )

        db.flush()

        cantidad_total += (
            cantidad
        )

        costo_total_general += (
            costo_total
        )

        detalles_respuesta.append(
            {
                "detalle_id": (
                    detalle.id
                ),

                "lote_id": None,

                "producto_id": (
                    producto.id
                ),

                "codigo": (
                    producto.codigo
                ),

                "descripcion": (
                    producto.descripcion
                ),

                "marca": (
                    producto.marca
                ),

                "unidad": (
                    producto.unidad
                ),

                "cantidad": (
                    cantidad
                ),

                "costo_unitario": (
                    costo_unitario
                ),

                "costo_total": (
                    costo_total
                ),

                "metodo_valorizacion": (
                    "FIFO"
                ),

                "stock_anterior": (
                    stock_anterior
                ),

                "stock_nuevo": (
                    stock_nuevo
                ),

                "costo_unitario_promedio": costo_unitario,
                "lotes_consumidos": len(consumos_respuesta),
                "consumos_fifo": (
                    consumos_respuesta
                ),

                # Alias útil si el schema anterior
                # utilizaba "fifo".
                "fifo": (
                    consumos_respuesta
                ),
            }
        )

    cantidad_total = _cantidad(
        cantidad_total
    )

    costo_total_general = _moneda(
        costo_total_general
    )

    # -----------------------------------------------------
    # AUDITORIA
    # IMPORTANTE: ANTES DEL RETURN
    # -----------------------------------------------------

    registrar_auditoria(
        db=db,
        usuario_id=usuario_id,
        accion="AJUSTE_NEGATIVO",
        entidad="MOVIMIENTO",
        entidad_id=movimiento.id,
        detalle=(
            f"Ajuste negativo "
            f"{movimiento.numero_documento or movimiento.id}. "
            f"Motivo: {movimiento.motivo or '-'}"
        ),
    )

    # -----------------------------------------------------
    # RESPUESTA
    # -----------------------------------------------------

    return {
        "movimiento_id": movimiento.id,
        "fecha": movimiento.fecha,
        "tipo": movimiento.tipo,
        "tipo_documento": (
            movimiento.tipo_documento
        ),
        "numero_documento": (
            movimiento.numero_documento
        ),
        "motivo": (
            movimiento.motivo
        ),
        "total_productos": len(
            detalles_respuesta
        ),
        "cantidad_total": (
            cantidad_total
        ),
        "costo_total": (
            costo_total_general
        ),
        "detalles": (
            detalles_respuesta
        ),
    }


def registrar_ajuste_positivo(db,datos,usuario_id,almacen_codigo=None,*,simular=False):
    from app.services.proyecto_scope import contexto_operativo_verificado
    code='positivos.simular' if simular else 'positivos.crear'
    # The physical inventory close is independently authorized by its wrapper;
    # its trusted adjustment worker carries the same verified principal.
    contexto_operativo_verificado(db,usuario_id,permiso_codigo=code)
    if not simular:return _registrar_ajuste_positivo_verificado(db,datos,usuario_id,almacen_codigo)
    transaction=db.begin_nested()
    try:
        result=_registrar_ajuste_positivo_verificado(db,datos,usuario_id,almacen_codigo)
        db.flush()
        return result
    finally:transaction.rollback()


def registrar_ajuste_negativo(db,datos,usuario_id,almacen_codigo=None,*,simular=False):
    from app.services.proyecto_scope import contexto_operativo_verificado
    code='negativos.simular' if simular else 'negativos.crear'
    # The physical inventory close is independently authorized by its wrapper;
    # its trusted adjustment worker carries the same verified principal.
    contexto_operativo_verificado(db,usuario_id,permiso_codigo=code)
    if not simular:return _registrar_ajuste_negativo_verificado(db,datos,usuario_id,almacen_codigo)
    transaction=db.begin_nested()
    try:
        result=_registrar_ajuste_negativo_verificado(db,datos,usuario_id,almacen_codigo)
        db.flush()
        return result
    finally:transaction.rollback()
