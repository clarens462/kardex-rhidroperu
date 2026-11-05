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
from app.models.movimiento import Movimiento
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
    _registrar_ajuste_negativo_verificado as registrar_ajuste_negativo,
    _registrar_ajuste_positivo_verificado as registrar_ajuste_positivo,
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
from app.services.almacen_operativo import ROLES_HSE, almacen_por_rol, codigo_rol, filtro_roles, rol_almacen, rol_de_codigo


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
        and rol_almacen(almacen) == "PRINCIPAL"
    ):
        return

    if (
        rol == "HSE"
        and rol_almacen(almacen) in ROLES_HSE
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
    # Solo almacenes con una funcion asignada admiten el cierre con ajustes.
    if rol_almacen(almacen) is None:
        raise HTTPException(
            status_code=409,
            detail=(
                "El cierre automatico con ajustes esta habilitado para "
                "almacenes con una funcion asignada en Maestros > Almacenes."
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
    from app.services.proyecto_scope import contexto_sesion_verificado,contexto_operativo_verificado
    codes={'COMPRA':'compras.crear','ENTREGA':'movimientos.entregas.crear','DEVOLUCION':'devoluciones.crear',
           'ENTREGA_EPP':'entregas.crear','REPOSICION_HSE':'reposiciones.crear'}
    # The caller supplies only an ID. Reload and lock the stored message before
    # selecting a capability or trusting its actor, payload or state. A detached
    # object (or stale ORM identity) is not an authorized message envelope.
    processor=contexto_sesion_verificado(db)
    if usuario_aplicacion_id is not None and usuario_aplicacion_id!=processor.id:
        raise HTTPException(status_code=403,detail='Ejecutor de cola no valido.')
    with db.no_autoflush:
        pendiente=db.scalar(select(OperacionPendienteInventario).where(
            OperacionPendienteInventario.id==pendiente.id).with_for_update()
            .execution_options(populate_existing=True))
    if pendiente is None:
        raise HTTPException(status_code=404,detail='Operacion pendiente no encontrada.')
    code=codes.get(pendiente.tipo)
    if code is None:
        raise HTTPException(status_code=409,detail='Tipo de operacion pendiente no soportado.')
    contexto_sesion_verificado(db,permiso_codigo=code)
    actor=contexto_operativo_verificado(db,pendiente.usuario_id,permiso_codigo=code)
    if pendiente.tipo in {'ENTREGA_EPP','REPOSICION_HSE'}:
        from app.services.permission import resolver_rol_efectivo
        if resolver_rol_efectivo(db,actor) not in {'ADMIN','HSE'}:
            raise HTTPException(status_code=403,detail='Actor no autorizado para operaciones HSE.')
    if pendiente.proyecto_id is not None:
        from app.services.proyecto_scope import proyectos_visibles
        from app.services.permission import resolver_rol_efectivo
        from app.models.proyecto import Proyecto
        allowed=proyectos_visibles(actor.tenant_id,actor.id,resolver_rol_efectivo(db,actor))
        if db.scalar(select(Proyecto.__table__.c.id).where(
                Proyecto.__table__.c.id==pendiente.proyecto_id,
                Proyecto.__table__.c.id.in_(allowed))) is None:
            raise HTTPException(status_code=403,detail='Proyecto del actor de cola fuera de alcance.')
    almacen=db.get(Almacen,pendiente.almacen_id,populate_existing=True)
    inventario=db.get(InventarioFisico,pendiente.inventario_id,populate_existing=True)
    if almacen is None or inventario is None or inventario.almacen_id!=almacen.id:
        raise HTTPException(status_code=409,detail='Contexto de inventario pendiente invalido.')
    payload=pendiente.payload
    if not isinstance(payload,dict):
        raise HTTPException(status_code=409,detail='Mensaje pendiente invalido.')
    if 'tenant_id' in payload and (type(payload['tenant_id']) is not int or payload['tenant_id']!=almacen.tenant_id):
        raise HTTPException(status_code=403,detail='Empresa del mensaje pendiente invalida.')
    # Historical messages derive company from the verified warehouse, inventory
    # and actor; no company default is used. New producers add the server value.
    if pendiente.estado=='APLICADO':
        movimiento=db.get(Movimiento,
            pendiente.movimiento_id) if pendiente.movimiento_id is not None else None
        expected_type = 'COMPRA' if pendiente.tipo=='COMPRA' else 'DEVOLUCION' if pendiente.tipo=='DEVOLUCION' else 'ENTREGA'
        if (movimiento is None or movimiento.almacen_id!=almacen.id
                or movimiento.usuario_id!=pendiente.usuario_id or movimiento.tipo!=expected_type
                or (pendiente.tipo!='REPOSICION_HSE' and movimiento.proyecto_id!=pendiente.proyecto_id)
                or (pendiente.tipo=='COMPRA' and movimiento.proveedor_id!=pendiente.proveedor_id)):
            raise HTTPException(status_code=409,detail='Resultado de operacion pendiente invalido.')
        return movimiento.id
    if pendiente.estado not in {'PENDIENTE','ERROR'} or pendiente.movimiento_id is not None:
        raise HTTPException(status_code=409,detail='Estado de operacion pendiente no procesable.')
    schemas={'COMPRA':CompraCrear,'ENTREGA':EntregaCrear,'DEVOLUCION':DevolucionCrear,
        'ENTREGA_EPP':EntregaEPPCrear,'REPOSICION_HSE':ReposicionHSECrear}
    datos=schemas[pendiente.tipo].model_validate(payload)
    if pendiente.tipo=='REPOSICION_HSE':
        from app.services.reposicion_hse import _obtener_contexto, ALMACEN_POR_TIPO_ACTIVO
        _, _, activo, _ = _obtener_contexto(db,datos.inspeccion_detalle_id,actor=actor)
        if ALMACEN_POR_TIPO_ACTIVO.get(activo.tipo)!=rol_almacen(almacen):
            raise HTTPException(status_code=409,detail='Almacen del mensaje HSE invalido.')
    expected_warehouse = ((datos.almacen_codigo or codigo_rol(db,'PRINCIPAL')).strip().upper() if pendiente.tipo=='COMPRA'
        else codigo_rol(db,'EPP') if pendiente.tipo=='ENTREGA_EPP'
        else codigo_rol(db,'PRINCIPAL') if pendiente.tipo in {'ENTREGA','DEVOLUCION'} else None)
    if expected_warehouse is not None and expected_warehouse!=almacen.codigo:
        raise HTTPException(status_code=409,detail='Almacen del mensaje pendiente invalido.')
    for field in ('proveedor_id','proyecto_id'):
        if hasattr(datos,field) and getattr(datos,field)!=getattr(pendiente,field):
            raise HTTPException(status_code=409,detail='Referencias del mensaje pendiente invalidas.')
    pendiente.estado = "APLICANDO"
    pendiente.intentos += 1
    pendiente.error_detalle = None

    db.flush()

    transaction=db.begin_nested()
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

            from app.services.salida_entrega import exigir_ensayo_en_cola
            exigir_ensayo_en_cola(db, pendiente.id, pendiente.usuario_id)

            respuesta = registrar_entrega(
                db=db,
                datos=datos,
                usuario_id=pendiente.usuario_id,
            )
            from app.services.salida_entrega import completar_pendiente
            completar_pendiente(db, pendiente.id, respuesta)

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
        # Every dispatcher result must belong to the exact queue warehouse and
        # original actor before releasing the savepoint. This also covers the
        # HSE services that derive a warehouse from an inspection's asset type.
        movimiento=db.get(Movimiento,movimiento_id,populate_existing=True)
        if (movimiento is None or movimiento.almacen_id!=pendiente.almacen_id
                or movimiento.usuario_id!=pendiente.usuario_id):
            raise HTTPException(status_code=409,detail='Resultado de cola empresarial invalido.')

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

        transaction.commit()
        return movimiento_id

    except Exception:
        # Roll back stock, lots, movement, audit and linked purchasing together,
        # even when a direct caller catches the error and commits its Session.
        transaction.rollback()
        pendiente.estado = "ERROR"
        pendiente.error_detalle = 'No se pudo aplicar la operacion pendiente.'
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


def _cerrar_inventario_verificado(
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


def cerrar_inventario_fisico(db, inventario_id, datos, usuario_id, usuario_rol, *, simular=False):
    from app.services.proyecto_scope import contexto_operativo_verificado
    code='inventarios_fisicos.cerrar.simular' if simular else 'inventarios_fisicos.cerrar'
    contexto_operativo_verificado(db,usuario_id,usuario_rol,permiso_codigo=code)
    if not simular:
        return _cerrar_inventario_verificado(db,inventario_id,datos,usuario_id,usuario_rol)
    transaction=db.begin_nested()
    try:
        result=_cerrar_inventario_verificado(db,inventario_id,datos,usuario_id,usuario_rol)
        db.flush()
        return result
    finally:
        transaction.rollback()
