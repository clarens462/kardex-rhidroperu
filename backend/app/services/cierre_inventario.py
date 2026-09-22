from datetime import datetime, timezone
from decimal import Decimal
from typing import Any

from fastapi import HTTPException
from sqlalchemy import case, select
from sqlalchemy.orm import Session

from app.models.almacen import Almacen
from app.models.inventario_fisico import (
    InventarioFisico,
    InventarioFisicoDetalle,
    OperacionPendienteInventario,
)
from app.models.stock import StockAlmacen
from app.models.usuario import Usuario
from app.schemas.ajuste import (
    AjusteDetalleCrear,
    AjusteNegativoCrear,
    AjustePositivoCrear,
)
from app.schemas.compra import CompraCrear
from app.schemas.devolucion import DevolucionCrear
from app.schemas.entrega import EntregaCrear
from app.schemas.inventario_fisico import (
    InventarioCerrarCrear,
)
from app.services.ajuste import (
    registrar_ajuste_negativo,
    registrar_ajuste_positivo,
)
from app.services.compra import registrar_compra
from app.services.compra_requerimiento import (
    finalizar_compra_requerimiento_desde_cola,
)
from app.services.devolucion import (
    registrar_devolucion,
)
from app.services.entrega import registrar_entrega
from app.services.integridad import validar_integridad_kardex
from app.services.inventario_fisico import (
    _inventario_a_dict,
)
from app.schemas.entrega_epp import EntregaEPPCrear
from app.services.entrega_epp import registrar_entrega_epp
from app.schemas.reposicion_hse import ReposicionHSECrear
from app.services.reposicion_hse import registrar_reposicion_hse


def _ahora() -> datetime:
    return datetime.now(timezone.utc)


def _cargar_inventario_y_bloquear_almacen(
    db: Session,
    inventario_id: int,
) -> tuple[InventarioFisico, Almacen]:
    inicial = db.get(
        InventarioFisico,
        inventario_id,
    )

    if inicial is None:
        raise HTTPException(
            status_code=404,
            detail="Inventario fisico no encontrado.",
        )

    almacen = db.scalar(
        select(Almacen)
        .where(
            Almacen.id == inicial.almacen_id
        )
        .with_for_update()
    )

    if almacen is None:
        raise HTTPException(
            status_code=409,
            detail=(
                "El almacen asociado al inventario "
                "ya no existe."
            ),
        )

    inventario = db.scalar(
        select(InventarioFisico)
        .where(
            InventarioFisico.id == inventario_id
        )
        .with_for_update()
    )

    if inventario is None:
        raise HTTPException(
            status_code=404,
            detail="Inventario fisico no encontrado.",
        )

    return inventario, almacen


def _validar_permiso(
    almacen: Almacen,
    usuario_rol: str,
) -> None:
    rol = usuario_rol.strip().upper()
    codigo = almacen.codigo.strip().upper()

    if rol == "ADMIN":
        return

    if (
        rol == "ALMACEN"
        and codigo == "ALM-001"
    ):
        return

    if (
        rol == "HSE"
        and codigo.startswith("HSE-")
    ):
        return

    raise HTTPException(
        status_code=403,
        detail=(
            "No tienes permiso para cerrar "
            "este inventario."
        ),
    )


def _validar_fotografia_sin_cambios(
    db: Session,
    inventario: InventarioFisico,
) -> None:
    detalles = db.scalars(
        select(InventarioFisicoDetalle)
        .where(
            InventarioFisicoDetalle.inventario_id
            == inventario.id
        )
        .order_by(
            InventarioFisicoDetalle.id
        )
    ).all()

    if not detalles:
        raise HTTPException(
            status_code=409,
            detail=(
                "El inventario no contiene "
                "productos para conciliar."
            ),
        )

    # La fotografia debe representar exactamente
    # las filas de stock existentes al iniciar el conteo.
    # No basta con comparar cantidades: tambien se
    # detectan filas agregadas o eliminadas durante
    # el inventario.
    stocks = db.scalars(
        select(StockAlmacen)
        .where(
            StockAlmacen.almacen_id
            == inventario.almacen_id
        )
        .order_by(
            StockAlmacen.producto_id
        )
        .with_for_update()
    ).all()

    por_producto = {
        item.producto_id: item
        for item in stocks
    }

    ids_fotografia = {
        item.producto_id
        for item in detalles
    }

    ids_stock_actual = {
        item.producto_id
        for item in stocks
    }

    agregados = (
        ids_stock_actual
        - ids_fotografia
    )

    eliminados = (
        ids_fotografia
        - ids_stock_actual
    )

    if agregados or eliminados:
        cambios: list[str] = []

        if agregados:
            muestra = ", ".join(
                str(producto_id)
                for producto_id in sorted(agregados)[:5]
            )
            cambios.append(
                "filas nuevas de stock para producto_id: "
                + muestra
            )

        if eliminados:
            muestra = ", ".join(
                str(producto_id)
                for producto_id in sorted(eliminados)[:5]
            )
            cambios.append(
                "filas de stock eliminadas para producto_id: "
                + muestra
            )

        raise HTTPException(
            status_code=409,
            detail=(
                "La estructura del stock cambio durante "
                "el conteo. No se puede cerrar el "
                "inventario. "
                + "; ".join(cambios)
            ),
        )

    inconsistencias: list[str] = []

    for detalle in detalles:
        stock = por_producto[
            detalle.producto_id
        ]

        cantidad_actual = Decimal(
            stock.cantidad
        )

        esperado = Decimal(
            detalle.stock_sistema
        )

        if cantidad_actual != esperado:
            inconsistencias.append(
                (
                    f"{detalle.codigo_snapshot}: "
                    f"corte={esperado}, "
                    f"actual={cantidad_actual}"
                )
            )

    if inconsistencias:
        muestra = "; ".join(
            inconsistencias[:5]
        )

        raise HTTPException(
            status_code=409,
            detail=(
                "El stock cambio durante el conteo. "
                "No se puede cerrar el inventario. "
                f"Ejemplos: {muestra}"
            ),
        )


def _detalles_ajuste(
    db: Session,
    inventario_id: int,
    resultado: str,
) -> list[AjusteDetalleCrear]:
    items = db.scalars(
        select(InventarioFisicoDetalle)
        .where(
            InventarioFisicoDetalle.inventario_id
            == inventario_id,
            InventarioFisicoDetalle.resultado
            == resultado,
        )
        .order_by(
            InventarioFisicoDetalle.id
        )
    ).all()

    respuesta: list[AjusteDetalleCrear] = []

    for item in items:
        if item.diferencia is None:
            continue

        cantidad = abs(
            Decimal(item.diferencia)
        )

        if cantidad <= 0:
            continue

        respuesta.append(
            AjusteDetalleCrear(
                producto_id=item.producto_id,
                cantidad=cantidad,
            )
        )

    return respuesta


def _aplicar_ajustes(
    db: Session,
    inventario: InventarioFisico,
    almacen: Almacen,
    datos: InventarioCerrarCrear,
    usuario_id: int,
) -> tuple[int | None, int | None]:
    # Los servicios actuales de ajuste trabajan
    # sobre ALM-001. Se protege explicitamente
    # hasta generalizar esos servicios para HSE.
    if almacen.codigo not in {
        "ALM-001",
        "HSE-EPP",
        "HSE-BOT",
        "HSE-KIT",
    }:
        raise HTTPException(
            status_code=409,
            detail=(
                "El cierre automatico con ajustes "
                "esta habilitado para ALM-001, "
                "HSE-EPP, HSE-BOT y HSE-KIT."
            ),
        )

    positivos = _detalles_ajuste(
        db,
        inventario.id,
        "AJUSTE_POSITIVO",
    )

    negativos = _detalles_ajuste(
        db,
        inventario.id,
        "AJUSTE_NEGATIVO",
    )

    movimiento_positivo_id: int | None = None
    movimiento_negativo_id: int | None = None

    if positivos:
        respuesta_positiva = (
            registrar_ajuste_positivo(
                db=db,
                datos=AjustePositivoCrear(
                    fecha=datos.fecha,
                    motivo=(
                        "Conciliacion de inventario "
                        f"fisico {inventario.codigo}"
                    ),
                    observacion=(
                        "Ajuste automatico generado "
                        "por cierre de inventario."
                    ),
                    numero_documento=(
                        f"{inventario.codigo}-POS"
                    ),
                    detalles=positivos,
                ),
                usuario_id=usuario_id,
                almacen_codigo=almacen.codigo,
            )
        )

        movimiento_positivo_id = int(
            respuesta_positiva["movimiento_id"]
        )

    if negativos:
        respuesta_negativa = (
            registrar_ajuste_negativo(
                db=db,
                datos=AjusteNegativoCrear(
                    fecha=datos.fecha,
                    motivo=(
                        "Conciliacion de inventario "
                        f"fisico {inventario.codigo}"
                    ),
                    observacion=(
                        "Ajuste automatico generado "
                        "por cierre de inventario."
                    ),
                    numero_documento=(
                        f"{inventario.codigo}-NEG"
                    ),
                    detalles=negativos,
                ),
                usuario_id=usuario_id,
                almacen_codigo=almacen.codigo,
            )
        )

        movimiento_negativo_id = int(
            respuesta_negativa["movimiento_id"]
        )

    return (
        movimiento_positivo_id,
        movimiento_negativo_id,
    )


def _movimiento_id(
    respuesta: Any,
) -> int:
    if isinstance(respuesta, dict):
        return int(
            respuesta["movimiento_id"]
        )

    return int(
        respuesta.movimiento_id
    )


def _aplicar_operacion_pendiente(
    db: Session,
    pendiente: OperacionPendienteInventario,
    usuario_aplicacion_id: int | None = None,
) -> int:
    pendiente.estado = "APLICANDO"
    pendiente.intentos += 1
    pendiente.error_detalle = None

    db.flush()

    try:
        if pendiente.tipo == "COMPRA":
            datos = CompraCrear.model_validate(
                pendiente.payload
            )

            usuario = db.get(
                Usuario,
                pendiente.usuario_id,
            )

            if usuario is None:
                raise HTTPException(
                    status_code=409,
                    detail=(
                        "El usuario que registro la "
                        "compra pendiente ya no existe."
                    ),
                )

            respuesta = registrar_compra(
                db=db,
                datos=datos,
                usuario_id=pendiente.usuario_id,
                usuario_rol=usuario.rol,
            )

        elif pendiente.tipo == "ENTREGA_EPP":
            datos = (
                EntregaEPPCrear.model_validate(
                    pendiente.payload
                )
            )

            usuario = db.get(
                Usuario,
                pendiente.usuario_id,
            )

            if usuario is None:
                raise HTTPException(
                    status_code=409,
                    detail=(
                        "El usuario que registro "
                        "la entrega EPP pendiente "
                        "ya no existe."
                    ),
                )

            respuesta = registrar_entrega_epp(
                db=db,
                datos=datos,
                usuario_id=(
                    pendiente.usuario_id
                ),
                usuario_rol=usuario.rol,
            )

        elif pendiente.tipo == "REPOSICION_HSE":
            datos = (
                ReposicionHSECrear.model_validate(
                    pendiente.payload
                )
            )

            usuario = db.get(
                Usuario,
                pendiente.usuario_id,
            )

            if usuario is None:
                raise HTTPException(
                    status_code=409,
                    detail=(
                        "El usuario que registro "
                        "la reposicion HSE pendiente "
                        "ya no existe."
                    ),
                )

            respuesta = registrar_reposicion_hse(
                db=db,
                datos=datos,
                usuario_id=(
                    pendiente.usuario_id
                ),
                usuario_rol=usuario.rol,
            )

        elif pendiente.tipo == "ENTREGA":
            datos = EntregaCrear.model_validate(
                pendiente.payload
            )

            respuesta = registrar_entrega(
                db=db,
                datos=datos,
                usuario_id=pendiente.usuario_id,
            )

        elif pendiente.tipo == "DEVOLUCION":
            datos = DevolucionCrear.model_validate(
                pendiente.payload
            )

            respuesta = registrar_devolucion(
                db=db,
                datos=datos,
                usuario_id=pendiente.usuario_id,
            )

        else:
            raise HTTPException(
                status_code=409,
                detail=(
                    "Tipo de operacion pendiente "
                    f"no soportado: {pendiente.tipo}."
                ),
            )

        movimiento_id = _movimiento_id(
            respuesta
        )

        if pendiente.tipo == "COMPRA":
            finalizar_compra_requerimiento_desde_cola(
                db,
                pendiente=pendiente,
                movimiento_id=movimiento_id,
                usuario_id=(
                    usuario_aplicacion_id
                    if usuario_aplicacion_id is not None
                    else pendiente.usuario_id
                ),
            )

        pendiente.movimiento_id = movimiento_id
        pendiente.estado = "APLICADO"
        pendiente.aplicado_en = _ahora()

        db.flush()

        return movimiento_id

    except Exception as error:
        pendiente.estado = "ERROR"
        pendiente.error_detalle = str(error)[:4000]
        db.flush()
        raise


def _liberar_cola(
    db: Session,
    inventario: InventarioFisico,
    usuario_aplicacion_id: int | None = None,
) -> list[int]:
    pendientes = db.scalars(
        select(OperacionPendienteInventario)
        .where(
            OperacionPendienteInventario.inventario_id
            == inventario.id,
            OperacionPendienteInventario.estado
            == "PENDIENTE",
        )
        .order_by(
            case(
                (
                    OperacionPendienteInventario.tipo
                    == "COMPRA",
                    1,
                ),
                (
                    OperacionPendienteInventario.tipo
                    == "REPOSICION_HSE",
                    2,
                ),
                (
                    OperacionPendienteInventario.tipo
                    == "ENTREGA_EPP",
                    2,
                ),
                (
                    OperacionPendienteInventario.tipo
                    == "ENTREGA",
                    3,
                ),
                (
                    OperacionPendienteInventario.tipo
                    == "DEVOLUCION",
                    4,
                ),
                else_=99,
            ),
            OperacionPendienteInventario.creado_en,
            OperacionPendienteInventario.id,
        )
        .with_for_update()
    ).all()

    movimientos: list[int] = []

    for pendiente in pendientes:
        movimientos.append(
            _aplicar_operacion_pendiente(
                db,
                pendiente,
                usuario_aplicacion_id=(
                    usuario_aplicacion_id
                ),
            )
        )

    return movimientos


def cerrar_inventario_fisico(
    db: Session,
    inventario_id: int,
    datos: InventarioCerrarCrear,
    usuario_id: int,
    usuario_rol: str,
) -> dict[str, Any]:
    inventario, almacen = (
        _cargar_inventario_y_bloquear_almacen(
            db,
            inventario_id,
        )
    )

    _validar_permiso(
        almacen,
        usuario_rol,
    )

    if inventario.estado != "EN_REVISION":
        raise HTTPException(
            status_code=409,
            detail=(
                "Solo un inventario EN_REVISION "
                "puede cerrarse."
            ),
        )

    pendientes_conteo = db.scalars(
        select(InventarioFisicoDetalle.id)
        .where(
            InventarioFisicoDetalle.inventario_id
            == inventario.id,
            InventarioFisicoDetalle.conteo_fisico
            .is_(None),
        )
        .limit(1)
    ).first()

    if pendientes_conteo is not None:
        raise HTTPException(
            status_code=409,
            detail=(
                "Todavia existen productos "
                "sin conteo fisico."
            ),
        )

    _validar_fotografia_sin_cambios(
        db,
        inventario,
    )

    (
        movimiento_positivo_id,
        movimiento_negativo_id,
    ) = _aplicar_ajustes(
        db=db,
        inventario=inventario,
        almacen=almacen,
        datos=datos,
        usuario_id=usuario_id,
    )

    _liberar_cola(
        db,
        inventario,
        usuario_aplicacion_id=usuario_id,
    )

    inventario.movimiento_ajuste_positivo_id = (
        movimiento_positivo_id
    )

    inventario.movimiento_ajuste_negativo_id = (
        movimiento_negativo_id
    )

    inventario.estado = "CERRADO"
    inventario.cerrado_por_id = usuario_id
    inventario.cerrado_en = _ahora()

    db.flush()

    # Ultima barrera antes del commit del cierre.
    # Valida el estado resultante de ajustes + cola
    # dentro de la misma transaccion.
    resultado_integridad = validar_integridad_kardex(db)

    if resultado_integridad.total_problemas != 0:
        raise HTTPException(
            status_code=409,
            detail=(
                "El cierre genero inconsistencias de Kardex. "
                "La operacion completa debe revertirse. "
                f"Problemas detectados: "
                f"{resultado_integridad.total_problemas}."
            ),
        )

    return _inventario_a_dict(
        db,
        inventario,
        incluir_detalles=True,
    )
