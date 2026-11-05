from app.services.proyecto_scope import contexto_operativo_verificado,contexto_sesion_verificado
from app.services.cantidades import validar_cantidad_por_unidad
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.almacen import Almacen
from app.models.inventario_fisico import (
    InventarioFisico,
    InventarioFisicoDetalle,
    OperacionPendienteInventario,
)
from app.models.producto import Producto
from app.models.stock import StockAlmacen
from app.schemas.inventario_fisico import (
    InventarioConteosGuardar,
    InventarioFisicoCrear,
)
from app.services.compra import (
    ALMACENES_COMPRA_VALIDOS,
    ALMACENES_POR_ROL,
)


ESTADOS_INVENTARIO_ACTIVO = (
    "EN_CONTEO",
    "EN_REVISION",
)


def _ahora() -> datetime:
    return datetime.now(timezone.utc)


def _codigos_permitidos(
    rol: str,
    *,
    solo_lectura: bool = False,
) -> set[str]:
    rol_normalizado = rol.strip().upper()

    if rol_normalizado == "ADMIN":
        return set(ALMACENES_COMPRA_VALIDOS)

    if (
        solo_lectura
        and rol_normalizado == "CONSULTA"
    ):
        return set(ALMACENES_COMPRA_VALIDOS)

    return set(
        ALMACENES_POR_ROL.get(
            rol_normalizado,
            set(),
        )
    )


def _obtener_almacen_permitido(
    db: Session,
    codigo: str,
    rol: str,
    *,
    bloquear: bool = False,
    solo_lectura: bool = False,
) -> Almacen:
    codigo_normalizado = codigo.strip().upper()

    permitidos = _codigos_permitidos(
        rol,
        solo_lectura=solo_lectura,
    )

    if codigo_normalizado not in permitidos:
        raise HTTPException(
            status_code=403,
            detail=(
                "No tienes permiso para operar "
                "este almacen."
            ),
        )

    stmt = (
        select(Almacen)
        .where(
            Almacen.codigo == codigo_normalizado,
            Almacen.activo.is_(True),
        )
    )

    if bloquear:
        stmt = stmt.with_for_update()

    almacen = db.scalar(stmt)

    if almacen is None:
        raise HTTPException(
            status_code=404,
            detail="Almacen no encontrado o inactivo.",
        )

    return almacen


def _obtener_inventario(
    db: Session,
    inventario_id: int,
    rol: str,
    *,
    bloquear: bool = False,
    solo_lectura: bool = False,
) -> InventarioFisico:
    stmt = select(InventarioFisico).where(
        InventarioFisico.id == inventario_id
    )

    inventario = db.scalar(stmt)

    if inventario is None:
        raise HTTPException(
            status_code=404,
            detail="Inventario fisico no encontrado.",
        )

    almacen = db.get(
        Almacen,
        inventario.almacen_id,
    )

    if almacen is None:
        raise HTTPException(
            status_code=409,
            detail=(
                "El almacen asociado al inventario "
                "ya no existe."
            ),
        )

    permitidos = _codigos_permitidos(
        rol,
        solo_lectura=solo_lectura,
    )

    if almacen.codigo not in permitidos:
        raise HTTPException(
            status_code=403,
            detail=(
                "No tienes permiso para consultar "
                "este inventario."
            ),
        )

    if bloquear:
        inventario = db.scalar(
            select(InventarioFisico)
            .where(
                InventarioFisico.id
                == inventario_id
            )
            .with_for_update()
        )

        if inventario is None:
            raise HTTPException(
                status_code=404,
                detail=(
                    "Inventario fisico no encontrado."
                ),
            )

    return inventario


def buscar_inventario_activo_por_almacen(
    db: Session,
    almacen_id: int,
) -> InventarioFisico | None:
    contexto_sesion_verificado(db)
    return db.scalar(
        select(InventarioFisico)
        .where(
            InventarioFisico.almacen_id
            == almacen_id,
            InventarioFisico.estado.in_(
                ESTADOS_INVENTARIO_ACTIVO
            ),
        )
        .order_by(
            InventarioFisico.id.desc()
        )
    )


def _resumen(
    db: Session,
    inventario_id: int,
) -> dict[str, Any]:
    detalles = db.scalars(
        select(InventarioFisicoDetalle)
        .where(
            InventarioFisicoDetalle.inventario_id
            == inventario_id
        )
    ).all()

    total = len(detalles)

    pendientes = sum(
        1
        for item in detalles
        if item.conteo_fisico is None
    )

    sin_cambio = sum(
        1
        for item in detalles
        if item.resultado == "SIN_CAMBIO"
    )

    positivos = sum(
        1
        for item in detalles
        if item.resultado == "AJUSTE_POSITIVO"
    )

    negativos = sum(
        1
        for item in detalles
        if item.resultado == "AJUSTE_NEGATIVO"
    )

    sobrantes = sum(
        (
            item.diferencia
            for item in detalles
            if (
                item.diferencia is not None
                and item.diferencia > 0
            )
        ),
        Decimal("0"),
    )

    faltantes = sum(
        (
            abs(item.diferencia)
            for item in detalles
            if (
                item.diferencia is not None
                and item.diferencia < 0
            )
        ),
        Decimal("0"),
    )

    operaciones_pendientes = db.scalar(
        select(func.count())
        .select_from(
            OperacionPendienteInventario
        )
        .where(
            OperacionPendienteInventario.inventario_id
            == inventario_id,
            OperacionPendienteInventario.estado.in_(
                (
                    "PENDIENTE",
                    "APLICANDO",
                    "ERROR",
                )
            ),
        )
    )

    return {
        "total_productos": total,
        "pendientes": pendientes,
        "contados": total - pendientes,
        "sin_cambio": sin_cambio,
        "ajustes_positivos": positivos,
        "ajustes_negativos": negativos,
        "unidades_sobrantes": sobrantes,
        "unidades_faltantes": faltantes,
        "operaciones_pendientes": (
            operaciones_pendientes or 0
        ),
    }


def _detalle_a_dict(
    item: InventarioFisicoDetalle,
) -> dict[str, Any]:
    return {
        "id": item.id,
        "producto_id": item.producto_id,
        "codigo": item.codigo_snapshot,
        "descripcion": (
            item.descripcion_snapshot
        ),
        "marca": item.marca_snapshot,
        "unidad": item.unidad_snapshot,
        "stock_sistema": item.stock_sistema,
        "conteo_fisico": item.conteo_fisico,
        "diferencia": item.diferencia,
        "resultado": item.resultado,
        "observacion": item.observacion,
        "contado_por_id": item.contado_por_id,
        "contado_en": item.contado_en,
    }


def _inventario_a_dict(
    db: Session,
    inventario: InventarioFisico,
    *,
    incluir_detalles: bool,
) -> dict[str, Any]:
    almacen = db.get(
        Almacen,
        inventario.almacen_id,
    )

    if almacen is None:
        raise HTTPException(
            status_code=409,
            detail="Almacen asociado no encontrado.",
        )

    detalles: list[dict[str, Any]] = []

    if incluir_detalles:
        items = db.scalars(
            select(InventarioFisicoDetalle)
            .where(
                InventarioFisicoDetalle.inventario_id
                == inventario.id
            )
            .order_by(
                InventarioFisicoDetalle.codigo_snapshot,
                InventarioFisicoDetalle.id,
            )
        ).all()

        detalles = [
            _detalle_a_dict(item)
            for item in items
        ]

    return {
        "id": inventario.id,
        "codigo": inventario.codigo,
        "almacen_id": inventario.almacen_id,
        "almacen_codigo": almacen.codigo,
        "almacen_nombre": almacen.nombre,
        "estado": inventario.estado,
        "fecha_ajuste": inventario.fecha_ajuste,
        "responsable_nombre": inventario.responsable_nombre,
        "creado_por_id": inventario.creado_por_id,
        "iniciado_por_id": inventario.iniciado_por_id,
        "cerrado_por_id": inventario.cerrado_por_id,
        "iniciado_en": inventario.iniciado_en,
        "cerrado_en": inventario.cerrado_en,
        "observacion": inventario.observacion,
        "movimiento_ajuste_positivo_id": (
            inventario.movimiento_ajuste_positivo_id
        ),
        "movimiento_ajuste_negativo_id": (
            inventario.movimiento_ajuste_negativo_id
        ),
        "creado_en": inventario.creado_en,
        "actualizado_en": inventario.actualizado_en,
        "resumen": _resumen(
            db,
            inventario.id,
        ),
        "detalles": detalles,
    }


def crear_inventario_fisico(
    db: Session,
    datos: InventarioFisicoCrear,
    usuario_id: int,
    usuario_rol: str,
) -> dict[str, Any]:
    contexto_operativo_verificado(db,usuario_id,usuario_rol,permiso_codigo='inventarios_fisicos.crear')
    almacen = _obtener_almacen_permitido(
        db,
        datos.almacen_codigo,
        usuario_rol,
    )

    activo = buscar_inventario_activo_por_almacen(
        db,
        almacen.id,
    )

    if activo is not None:
        raise HTTPException(
            status_code=409,
            detail=(
                "El almacen ya tiene un inventario "
                f"activo: {activo.codigo}."
            ),
        )

    responsable = datos.responsable_nombre.strip()

    if not responsable:
        raise HTTPException(
            status_code=422,
            detail="El responsable del ajuste es obligatorio.",
        )

    temporal = (
        "TMP-"
        + uuid4().hex[:20].upper()
    )

    inventario = InventarioFisico(
        codigo=temporal,
        almacen_id=almacen.id,
        estado="BORRADOR",
        fecha_ajuste=datos.fecha_ajuste,
        responsable_nombre=responsable,
        creado_por_id=usuario_id,
        observacion=(
            datos.observacion.strip()
            if datos.observacion
            else None
        ),
    )

    db.add(inventario)
    db.flush()

    inventario.codigo = (
        f"INV-{_ahora().year}-"
        f"{inventario.id:06d}"
    )

    db.flush()

    return _inventario_a_dict(
        db,
        inventario,
        incluir_detalles=True,
    )


def iniciar_inventario_fisico(
    db: Session,
    inventario_id: int,
    usuario_id: int,
    usuario_rol: str,
) -> dict[str, Any]:
    contexto_operativo_verificado(db,usuario_id,usuario_rol,permiso_codigo='inventarios_fisicos.iniciar')
    inicial = _obtener_inventario(
        db,
        inventario_id,
        usuario_rol,
    )

    almacen = _obtener_almacen_permitido(
        db,
        db.get(
            Almacen,
            inicial.almacen_id,
        ).codigo,
        usuario_rol,
        bloquear=True,
    )

    inventario = _obtener_inventario(
        db,
        inventario_id,
        usuario_rol,
        bloquear=True,
    )

    if inventario.estado != "BORRADOR":
        raise HTTPException(
            status_code=409,
            detail=(
                "Solo un inventario BORRADOR "
                "puede iniciar conteo."
            ),
        )

    otro = db.scalar(
        select(InventarioFisico)
        .where(
            InventarioFisico.almacen_id
            == almacen.id,
            InventarioFisico.id
            != inventario.id,
            InventarioFisico.estado.in_(
                ESTADOS_INVENTARIO_ACTIVO
            ),
        )
        .order_by(
            InventarioFisico.id.desc()
        )
    )

    if otro is not None:
        raise HTTPException(
            status_code=409,
            detail=(
                "El almacen ya tiene un inventario "
                f"activo: {otro.codigo}."
            ),
        )

    detalles_existentes = db.scalar(
        select(func.count())
        .select_from(
            InventarioFisicoDetalle
        )
        .where(
            InventarioFisicoDetalle.inventario_id
            == inventario.id
        )
    )

    if detalles_existentes:
        raise HTTPException(
            status_code=409,
            detail=(
                "El inventario ya contiene una "
                "fotografia de stock."
            ),
        )

    stmt_stock = (
        select(
            StockAlmacen,
            Producto,
        )
        .join(
            Producto,
            Producto.id
            == StockAlmacen.producto_id,
        )
        .where(
            StockAlmacen.almacen_id
            == almacen.id
        )
        .order_by(
            Producto.codigo,
            Producto.id,
        )
        .with_for_update(
            of=StockAlmacen
        )
    )

    filas = db.execute(
        stmt_stock
    ).all()

    for stock, producto in filas:
        db.add(
            InventarioFisicoDetalle(
                inventario_id=inventario.id,
                producto_id=producto.id,
                codigo_snapshot=producto.codigo,
                descripcion_snapshot=(
                    producto.descripcion
                ),
                marca_snapshot=producto.marca,
                unidad_snapshot=producto.unidad,
                stock_sistema=stock.cantidad,
                resultado="PENDIENTE",
            )
        )

    inventario.estado = "EN_CONTEO"
    inventario.iniciado_por_id = usuario_id
    inventario.iniciado_en = _ahora()

    db.flush()

    return _inventario_a_dict(
        db,
        inventario,
        incluir_detalles=True,
    )


def guardar_conteos_inventario(
    db: Session,
    inventario_id: int,
    datos: InventarioConteosGuardar,
    usuario_id: int,
    usuario_rol: str,
) -> dict[str, Any]:
    contexto_operativo_verificado(db,usuario_id,usuario_rol,permiso_codigo='inventarios_fisicos.conteos.editar')
    inventario = _obtener_inventario(
        db,
        inventario_id,
        usuario_rol,
        bloquear=True,
    )

    if inventario.estado != "EN_CONTEO":
        raise HTTPException(
            status_code=409,
            detail=(
                "Los conteos solo pueden modificarse "
                "cuando el inventario esta EN_CONTEO."
            ),
        )

    ids = [
        item.detalle_id
        for item in datos.detalles
    ]

    if len(ids) != len(set(ids)):
        raise HTTPException(
            status_code=422,
            detail=(
                "Hay detalles repetidos en "
                "la solicitud."
            ),
        )

    detalles = db.scalars(
        select(InventarioFisicoDetalle)
        .where(
            InventarioFisicoDetalle.inventario_id
            == inventario.id,
            InventarioFisicoDetalle.id.in_(ids),
        )
        .with_for_update()
    ).all()

    por_id = {
        item.id: item
        for item in detalles
    }

    faltantes = [
        detalle_id
        for detalle_id in ids
        if detalle_id not in por_id
    ]

    if faltantes:
        raise HTTPException(
            status_code=404,
            detail=(
                "Uno o mas detalles no pertenecen "
                "a este inventario."
            ),
        )

    ahora = _ahora()

    for entrada in datos.detalles:
        detalle = por_id[entrada.detalle_id]

        conteo = validar_cantidad_por_unidad(
            entrada.conteo_fisico,
            detalle.unidad_snapshot,
            codigo=detalle.codigo_snapshot,
            permitir_cero=True,
        )
        diferencia = (
            conteo
            - detalle.stock_sistema
        )

        if diferencia > 0:
            resultado = "AJUSTE_POSITIVO"
        elif diferencia < 0:
            resultado = "AJUSTE_NEGATIVO"
        else:
            resultado = "SIN_CAMBIO"

        detalle.conteo_fisico = conteo
        detalle.diferencia = diferencia
        detalle.resultado = resultado
        detalle.observacion = (
            entrada.observacion.strip()
            if entrada.observacion
            else None
        )
        detalle.contado_por_id = usuario_id
        detalle.contado_en = ahora

    db.flush()

    return _inventario_a_dict(
        db,
        inventario,
        incluir_detalles=True,
    )


def analizar_inventario_fisico(
    db: Session,
    inventario_id: int,
    usuario_rol: str,
) -> dict[str, Any]:
    contexto_sesion_verificado(db,usuario_rol,permiso_codigo='inventarios_fisicos.analizar')
    inventario = _obtener_inventario(
        db,
        inventario_id,
        usuario_rol,
        bloquear=True,
    )

    if inventario.estado != "EN_CONTEO":
        raise HTTPException(
            status_code=409,
            detail=(
                "Solo un inventario EN_CONTEO "
                "puede pasar a revision."
            ),
        )

    pendientes = db.scalar(
        select(func.count())
        .select_from(
            InventarioFisicoDetalle
        )
        .where(
            InventarioFisicoDetalle.inventario_id
            == inventario.id,
            InventarioFisicoDetalle.conteo_fisico
            .is_(None),
        )
    )

    if pendientes:
        raise HTTPException(
            status_code=409,
            detail=(
                f"Faltan {pendientes} productos "
                "por contar."
            ),
        )

    inventario.estado = "EN_REVISION"
    db.flush()

    return _inventario_a_dict(
        db,
        inventario,
        incluir_detalles=True,
    )


def volver_a_conteo_inventario(
    db: Session,
    inventario_id: int,
    usuario_rol: str,
) -> dict[str, Any]:
    contexto_sesion_verificado(db,usuario_rol,permiso_codigo='inventarios_fisicos.volver_conteo')
    inventario = _obtener_inventario(
        db,
        inventario_id,
        usuario_rol,
        bloquear=True,
    )

    if inventario.estado != "EN_REVISION":
        raise HTTPException(
            status_code=409,
            detail=(
                "Solo un inventario EN_REVISION "
                "puede volver a conteo."
            ),
        )

    inventario.estado = "EN_CONTEO"
    db.flush()

    return _inventario_a_dict(
        db,
        inventario,
        incluir_detalles=True,
    )


def cancelar_inventario_fisico(
    db: Session,
    inventario_id: int,
    usuario_rol: str,
) -> dict[str, Any]:
    contexto_sesion_verificado(db,usuario_rol,permiso_codigo='inventarios_fisicos.cancelar')
    inventario = _obtener_inventario(
        db,
        inventario_id,
        usuario_rol,
        bloquear=True,
    )

    if inventario.estado not in (
        "BORRADOR",
        "EN_CONTEO",
        "EN_REVISION",
    ):
        raise HTTPException(
            status_code=409,
            detail=(
                "Este inventario ya no puede "
                "cancelarse."
            ),
        )

    pendientes = db.scalar(
        select(func.count())
        .select_from(
            OperacionPendienteInventario
        )
        .where(
            OperacionPendienteInventario.inventario_id
            == inventario.id,
            OperacionPendienteInventario.estado.in_(
                (
                    "PENDIENTE",
                    "APLICANDO",
                    "ERROR",
                )
            ),
        )
    )

    if pendientes:
        raise HTTPException(
            status_code=409,
            detail=(
                "El inventario tiene operaciones "
                "pendientes. No puede cancelarse "
                "hasta resolverlas."
            ),
        )

    inventario.estado = "CANCELADO"
    inventario.cerrado_en = _ahora()

    db.flush()

    return _inventario_a_dict(
        db,
        inventario,
        incluir_detalles=True,
    )


def obtener_inventario_fisico(
    db: Session,
    inventario_id: int,
    usuario_rol: str,
) -> dict[str, Any]:
    contexto_sesion_verificado(db,usuario_rol,permiso_codigo='inventarios_fisicos.ver')
    inventario = _obtener_inventario(
        db,
        inventario_id,
        usuario_rol,
        solo_lectura=True,
    )

    return _inventario_a_dict(
        db,
        inventario,
        incluir_detalles=True,
    )


def listar_inventarios_fisicos(
    db: Session,
    usuario_rol: str,
    almacen_codigo: str | None = None,
    estado: str | None = None,
) -> dict[str, Any]:
    contexto_sesion_verificado(db,usuario_rol,permiso_codigo='inventarios_fisicos.ver')
    permitidos = _codigos_permitidos(
        usuario_rol,
        solo_lectura=True,
    )

    if not permitidos:
        return {
            "total": 0,
            "items": [],
        }

    stmt = (
        select(InventarioFisico)
        .join(
            Almacen,
            Almacen.id
            == InventarioFisico.almacen_id,
        )
        .where(
            Almacen.codigo.in_(permitidos)
        )
    )

    if almacen_codigo:
        codigo = almacen_codigo.strip().upper()

        if codigo not in permitidos:
            raise HTTPException(
                status_code=403,
                detail=(
                    "No tienes permiso para "
                    "consultar este almacen."
                ),
            )

        stmt = stmt.where(
            Almacen.codigo == codigo
        )

    if estado:
        estado_normalizado = (
            estado.strip().upper()
        )

        stmt = stmt.where(
            InventarioFisico.estado
            == estado_normalizado
        )

    items = db.scalars(
        stmt.order_by(
            InventarioFisico.id.desc()
        )
    ).all()

    return {
        "total": len(items),
        "items": [
            _inventario_a_dict(
                db,
                item,
                incluir_detalles=False,
            )
            for item in items
        ],
    }


def encolar_operacion_pendiente(
    db: Session,
    *,
    inventario: InventarioFisico,
    almacen_id: int,
    tipo: str,
    fecha: Any,
    usuario_id: int,
    payload: dict[str, Any],
    proveedor_id: int | None = None,
    proyecto_id: int | None = None,
    tipo_documento: str | None = None,
    numero_documento: str | None = None,
) -> OperacionPendienteInventario:
    codes={'COMPRA':'compras.crear','ENTREGA':'movimientos.entregas.crear','DEVOLUCION':'devoluciones.crear',
           'ENTREGA_EPP':'entregas.crear','REPOSICION_HSE':'reposiciones.crear'}
    code=codes.get(tipo.strip().upper())
    actor=contexto_operativo_verificado(db,usuario_id,permiso_codigo=code)
    tipo_normalizado = tipo.strip().upper()

    if tipo_normalizado not in (
        "COMPRA",
        "ENTREGA",
        "DEVOLUCION",
        "ENTREGA_EPP",
        "REPOSICION_HSE",
    ):
        raise ValueError(
            "Tipo de operacion pendiente invalido."
        )

    # Persist authoritative company attribution, never a client/message default.
    almacen=db.get(Almacen,almacen_id,populate_existing=True)
    actual=db.get(InventarioFisico,inventario.id,populate_existing=True)
    if (almacen is None or actual is None or actual.almacen_id!=almacen.id
            or almacen.tenant_id!=actor.tenant_id):
        raise HTTPException(status_code=403,detail='Contexto de cola empresarial invalido.')
    if not isinstance(payload,dict):
        raise HTTPException(status_code=409,detail='Mensaje pendiente invalido.')
    if 'tenant_id' in payload and (type(payload['tenant_id']) is not int or payload['tenant_id']!=actor.tenant_id):
        raise HTTPException(status_code=403,detail='Empresa del mensaje pendiente invalida.')
    payload={**payload,'tenant_id':actor.tenant_id}
    if proyecto_id is not None:
        from app.models.proyecto import Proyecto
        from app.services.permission import resolver_rol_efectivo
        from app.services.proyecto_scope import proyectos_visibles
        visible=proyectos_visibles(actor.tenant_id,actor.id,resolver_rol_efectivo(db,actor))
        if db.scalar(select(Proyecto.__table__.c.id).where(
                Proyecto.__table__.c.id==proyecto_id,Proyecto.__table__.c.id.in_(visible))) is None:
            raise HTTPException(status_code=403,detail='Proyecto del actor de cola fuera de alcance.')

    pendiente = OperacionPendienteInventario(
        inventario_id=inventario.id,
        almacen_id=almacen_id,
        tipo=tipo_normalizado,
        estado="PENDIENTE",
        fecha=fecha,
        proveedor_id=proveedor_id,
        proyecto_id=proyecto_id,
        tipo_documento=tipo_documento,
        numero_documento=numero_documento,
        usuario_id=usuario_id,
        payload=payload,
    )

    db.add(pendiente)
    db.flush()

    return pendiente
