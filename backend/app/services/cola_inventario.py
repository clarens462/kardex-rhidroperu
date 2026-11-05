from app.services.cantidades import validar_cantidad_por_unidad
from typing import Any

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.almacen import Almacen
from app.models.inventario_fisico import (
    InventarioFisico,
    OperacionPendienteInventario,
)
from app.models.movimiento import Movimiento
from app.models.producto import Producto
from app.models.proveedor import Proveedor
from app.models.proyecto import Proyecto
from app.schemas.compra import CompraCrear
from app.schemas.devolucion import DevolucionCrear
from app.schemas.entrega import EntregaCrear
from app.schemas.inventario_fisico import (
    OperacionPendienteInventarioRespuesta,
)
from app.services.inventario_fisico import (
    buscar_inventario_activo_por_almacen,
    encolar_operacion_pendiente,
)
from app.schemas.entrega_epp import EntregaEPPCrear
from app.services.proyecto_scope import contexto_operativo_verificado
from app.services.almacen_operativo import ROLES_POR_ROL_USUARIO, ROLES_HSE, almacen_por_rol, codigo_rol, filtro_roles, rol_almacen, rol_de_codigo


def _bloquear_almacen(
    db: Session,
    codigo: str,
) -> Almacen:
    codigo_normalizado = codigo.strip().upper()

    almacen = db.scalar(
        select(Almacen)
        .where(
            Almacen.codigo == codigo_normalizado
        )
        .with_for_update()
    )

    if almacen is None:
        raise HTTPException(
            status_code=404,
            detail=(
                f"No existe el almacen "
                f"{codigo_normalizado}."
            ),
        )

    if not almacen.activo:
        raise HTTPException(
            status_code=400,
            detail=(
                f"El almacen "
                f"{codigo_normalizado} esta inactivo."
            ),
        )

    return almacen


def _validar_permiso_compra(
    db: Session,
    codigo: str,
    rol: str,
) -> None:
    codigo_normalizado = codigo.strip().upper()
    rol_normalizado = rol.strip().upper()

    rol_destino = rol_de_codigo(db, codigo_normalizado)

    if rol_destino is None:
        raise HTTPException(
            status_code=400,
            detail=(
                "Inventario de destino no valido."
            ),
        )

    if rol_normalizado == "ADMIN":
        return

    permitidos = ROLES_POR_ROL_USUARIO.get(
        rol_normalizado,
        set(),
    )

    if rol_destino not in permitidos:
        raise HTTPException(
            status_code=403,
            detail=(
                "No tiene permiso para registrar "
                "operaciones en ese almacen."
            ),
        )


def _validar_productos(
    db: Session,
    ids: list[int],
) -> None:
    if len(ids) != len(set(ids)):
        raise HTTPException(
            status_code=400,
            detail=(
                "No se puede repetir el mismo "
                "producto dentro de la operacion."
            ),
        )

    productos = db.scalars(
        select(Producto)
        .where(
            Producto.id.in_(ids)
        )
    ).all()

    encontrados = {
        item.id: item
        for item in productos
    }

    faltantes = [
        producto_id
        for producto_id in ids
        if producto_id not in encontrados
    ]

    if faltantes:
        raise HTTPException(
            status_code=404,
            detail=(
                "Uno o mas productos no existen."
            ),
        )

    inactivos = [
        item.codigo
        for item in productos
        if not item.activo
    ]

    if inactivos:
        raise HTTPException(
            status_code=400,
            detail=(
                "Hay productos inactivos en "
                "la operacion."
            ),
        )


def _validar_cantidades_operacion(
    db: Session,
    detalles: list[Any],
) -> None:
    ids = [
        item.producto_id
        for item in detalles
    ]

    productos = db.scalars(
        select(Producto)
        .where(
            Producto.id.in_(ids)
        )
    ).all()

    por_id = {
        producto.id: producto
        for producto in productos
    }

    for item in detalles:
        producto = por_id.get(
            item.producto_id
        )

        if producto is None:
            continue

        validar_cantidad_por_unidad(
            item.cantidad,
            producto.unidad,
            codigo=producto.codigo,
        )


def _validar_proveedor(
    db: Session,
    proveedor_id: int,
) -> Proveedor:
    proveedor = db.get(
        Proveedor,
        proveedor_id,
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

    return proveedor


def _validar_proyecto(
    db: Session,
    proyecto_id: int,
) -> Proyecto:
    proyecto = db.get(
        Proyecto,
        proyecto_id,
    )

    if proyecto is None:
        raise HTTPException(
            status_code=404,
            detail="Proyecto no encontrado.",
        )

    if proyecto.estado.upper() != "ACTIVO":
        raise HTTPException(
            status_code=400,
            detail="El proyecto esta inactivo.",
        )

    return proyecto


def _validar_documento_confirmado(
    db: Session,
    *,
    tipo: str,
    tipo_documento: str | None,
    numero_documento: str | None,
    proveedor_id: int | None = None,
    proyecto_id: int | None = None,
) -> None:
    if not numero_documento:
        return

    stmt = (
        select(Movimiento.id)
        .where(
            Movimiento.tipo == tipo,
            Movimiento.tipo_documento
            == tipo_documento,
            Movimiento.numero_documento
            == numero_documento,
            Movimiento.estado == "CONFIRMADO",
        )
        .limit(1)
    )

    if proveedor_id is not None:
        stmt = stmt.where(
            Movimiento.proveedor_id
            == proveedor_id
        )

    if proyecto_id is not None:
        stmt = stmt.where(
            Movimiento.proyecto_id
            == proyecto_id
        )

    existente = db.scalar(stmt)

    if existente is not None:
        raise HTTPException(
            status_code=409,
            detail=(
                "Ya existe una operacion confirmada "
                "con ese documento."
            ),
        )


def _validar_documento_pendiente(
    db: Session,
    *,
    almacen_id: int,
    tipo: str,
    tipo_documento: str | None,
    numero_documento: str | None,
    proveedor_id: int | None = None,
    proyecto_id: int | None = None,
) -> None:
    if not numero_documento:
        return

    stmt = (
        select(
            OperacionPendienteInventario.id
        )
        .where(
            OperacionPendienteInventario.almacen_id
            == almacen_id,
            OperacionPendienteInventario.tipo
            == tipo,
            OperacionPendienteInventario.tipo_documento
            == tipo_documento,
            OperacionPendienteInventario.numero_documento
            == numero_documento,
            OperacionPendienteInventario.estado.in_(
                (
                    "PENDIENTE",
                    "APLICANDO",
                    "ERROR",
                )
            ),
        )
        .limit(1)
    )

    if proveedor_id is not None:
        stmt = stmt.where(
            OperacionPendienteInventario.proveedor_id
            == proveedor_id
        )

    if proyecto_id is not None:
        stmt = stmt.where(
            OperacionPendienteInventario.proyecto_id
            == proyecto_id
        )

    existente = db.scalar(stmt)

    if existente is not None:
        raise HTTPException(
            status_code=409,
            detail=(
                "Ya existe una operacion pendiente "
                "con ese documento."
            ),
        )


def _respuesta_pendiente(
    pendiente: OperacionPendienteInventario,
    inventario: InventarioFisico,
    almacen: Almacen,
) -> OperacionPendienteInventarioRespuesta:
    return OperacionPendienteInventarioRespuesta(
        id=pendiente.id,
        inventario_id=inventario.id,
        inventario_codigo=inventario.codigo,
        almacen_id=almacen.id,
        almacen_codigo=almacen.codigo,
        tipo=pendiente.tipo,
        estado=pendiente.estado,
        fecha=pendiente.fecha,
        numero_documento=(
            pendiente.numero_documento
        ),
        usuario_id=pendiente.usuario_id,
        creado_en=pendiente.creado_en,
        mensaje=(
            "Operacion registrada. El almacen "
            "esta en inventario fisico, por lo "
            "que el movimiento quedo pendiente "
            "y todavia no modifica el stock."
        ),
    )


def intentar_encolar_compra(
    db: Session,
    *,
    datos: CompraCrear,
    usuario_id: int,
    usuario_rol: str,
) -> (
    OperacionPendienteInventarioRespuesta
    | None
):
    contexto_operativo_verificado(db,usuario_id,usuario_rol,permiso_codigo='compras.crear')
    codigo = (datos.almacen_codigo or codigo_rol(db, "PRINCIPAL")).strip().upper()

    _validar_permiso_compra(
        db,
        codigo,
        usuario_rol,
    )

    almacen = _bloquear_almacen(
        db,
        codigo,
    )

    inventario = (
        buscar_inventario_activo_por_almacen(
            db,
            almacen.id,
        )
    )

    if inventario is None:
        return None

    proveedor = _validar_proveedor(
        db,
        datos.proveedor_id,
    )

    _validar_productos(
        db,
        [
            item.producto_id
            for item in datos.detalles
        ],
    )

    _validar_cantidades_operacion(
        db,
        datos.detalles,
    )

    tipo_documento = (
        datos.tipo_documento.strip()
        if datos.tipo_documento
        else None
    )

    numero_documento = (
        datos.numero_documento.strip()
        if datos.numero_documento
        else None
    )

    _validar_documento_confirmado(
        db,
        tipo="COMPRA",
        tipo_documento=tipo_documento,
        numero_documento=numero_documento,
        proveedor_id=proveedor.id,
    )

    _validar_documento_pendiente(
        db,
        almacen_id=almacen.id,
        tipo="COMPRA",
        tipo_documento=tipo_documento,
        numero_documento=numero_documento,
        proveedor_id=proveedor.id,
    )

    pendiente = encolar_operacion_pendiente(
        db,
        inventario=inventario,
        almacen_id=almacen.id,
        tipo="COMPRA",
        fecha=datos.fecha,
        usuario_id=usuario_id,
        payload=datos.model_dump(
            mode="json"
        ),
        proveedor_id=proveedor.id,
        tipo_documento=tipo_documento,
        numero_documento=numero_documento,
    )

    return _respuesta_pendiente(
        pendiente,
        inventario,
        almacen,
    )


def intentar_encolar_entrega(
    db: Session,
    *,
    datos: EntregaCrear,
    usuario_id: int,
) -> (
    OperacionPendienteInventarioRespuesta
    | None
):
    contexto_operativo_verificado(db, usuario_id,permiso_codigo='movimientos.entregas.crear')
    almacen = _bloquear_almacen(
        db,
        codigo_rol(db, "PRINCIPAL"),
    )

    inventario = (
        buscar_inventario_activo_por_almacen(
            db,
            almacen.id,
        )
    )

    if inventario is None:
        return None

    proyecto = _validar_proyecto(
        db,
        datos.proyecto_id,
    )

    _validar_productos(
        db,
        [
            item.producto_id
            for item in datos.detalles
        ],
    )

    _validar_cantidades_operacion(
        db,
        datos.detalles,
    )

    tipo_documento = (
        (datos.tipo_documento or "").strip() or None
    )

    numero_documento = (
        (datos.numero_documento or "").strip() or None
    )

    _validar_documento_confirmado(
        db,
        tipo="ENTREGA",
        tipo_documento=tipo_documento,
        numero_documento=numero_documento,
        proyecto_id=proyecto.id,
    )

    _validar_documento_pendiente(
        db,
        almacen_id=almacen.id,
        tipo="ENTREGA",
        tipo_documento=tipo_documento,
        numero_documento=numero_documento,
        proyecto_id=proyecto.id,
    )

    pendiente = encolar_operacion_pendiente(
        db,
        inventario=inventario,
        almacen_id=almacen.id,
        tipo="ENTREGA",
        fecha=datos.fecha,
        usuario_id=usuario_id,
        payload=datos.model_dump(
            mode="json"
        ),
        proyecto_id=proyecto.id,
        tipo_documento=tipo_documento,
        numero_documento=numero_documento,
    )

    return _respuesta_pendiente(
        pendiente,
        inventario,
        almacen,
    )


def intentar_encolar_devolucion(
    db: Session,
    *,
    datos: DevolucionCrear,
    usuario_id: int,
) -> (
    OperacionPendienteInventarioRespuesta
    | None
):
    contexto_operativo_verificado(db, usuario_id,permiso_codigo='devoluciones.crear')
    almacen = _bloquear_almacen(
        db,
        codigo_rol(db, "PRINCIPAL"),
    )

    inventario = (
        buscar_inventario_activo_por_almacen(
            db,
            almacen.id,
        )
    )

    if inventario is None:
        return None

    proyecto = _validar_proyecto(
        db,
        datos.proyecto_id,
    )

    _validar_productos(
        db,
        [
            item.producto_id
            for item in datos.detalles
        ],
    )

    _validar_cantidades_operacion(
        db,
        datos.detalles,
    )

    tipo_documento = (
        datos.tipo_documento.strip()
    )

    numero_documento = (
        datos.numero_documento.strip()
    )

    _validar_documento_confirmado(
        db,
        tipo="DEVOLUCION",
        tipo_documento=tipo_documento,
        numero_documento=numero_documento,
        proyecto_id=proyecto.id,
    )

    _validar_documento_pendiente(
        db,
        almacen_id=almacen.id,
        tipo="DEVOLUCION",
        tipo_documento=tipo_documento,
        numero_documento=numero_documento,
        proyecto_id=proyecto.id,
    )

    pendiente = encolar_operacion_pendiente(
        db,
        inventario=inventario,
        almacen_id=almacen.id,
        tipo="DEVOLUCION",
        fecha=datos.fecha,
        usuario_id=usuario_id,
        payload=datos.model_dump(
            mode="json"
        ),
        proyecto_id=proyecto.id,
        tipo_documento=tipo_documento,
        numero_documento=numero_documento,
    )

    return _respuesta_pendiente(
        pendiente,
        inventario,
        almacen,
    )


def intentar_encolar_entrega_epp(
    db: Session,
    *,
    datos: EntregaEPPCrear,
    usuario_id: int,
    usuario_rol: str,
) -> (
    OperacionPendienteInventarioRespuesta
    | None
):
    contexto_operativo_verificado(db,usuario_id,usuario_rol,permiso_codigo='entregas.crear')
    from app.models.movimiento import (
        Movimiento,
    )
    from app.models.producto import (
        Producto,
    )
    from app.models.producto_epp import (
        ProductoEPP,
    )
    from app.models.proyecto import (
        Proyecto,
    )
    from app.models.trabajador import (
        Trabajador,
    )

    rol = (
        usuario_rol.strip().upper()
    )

    if rol not in {
        "ADMIN",
        "HSE",
    }:
        raise HTTPException(
            status_code=403,
            detail=(
                "Solo HSE o Administracion "
                "pueden registrar entregas "
                "de EPP."
            ),
        )

    almacen = _bloquear_almacen(
        db,
        codigo_rol(db, "EPP"),
    )

    inventario = (
        buscar_inventario_activo_por_almacen(
            db,
            almacen.id,
        )
    )

    if inventario is None:
        return None

    trabajador = db.scalar(
        select(Trabajador)
        .where(
            Trabajador.id
            == datos.trabajador_id
        )
    )

    if trabajador is None:
        raise HTTPException(
            status_code=404,
            detail=(
                "Trabajador no encontrado."
            ),
        )

    if not trabajador.activo:
        raise HTTPException(
            status_code=400,
            detail=(
                "El trabajador esta inactivo."
            ),
        )

    if datos.proyecto_id is not None:
        proyecto = db.scalar(
            select(Proyecto)
            .where(
                Proyecto.id
                == datos.proyecto_id
            )
        )

        if proyecto is None:
            raise HTTPException(
                status_code=404,
                detail=(
                    "Proyecto no encontrado."
                ),
            )

        if (
            proyecto.estado.upper()
            != "ACTIVO"
        ):
            raise HTTPException(
                status_code=400,
                detail=(
                    "El proyecto esta inactivo."
                ),
            )

    ids_producto_epp = [
        item.producto_epp_id
        for item in datos.detalles
    ]

    if (
        len(ids_producto_epp)
        != len(
            set(ids_producto_epp)
        )
    ):
        raise HTTPException(
            status_code=400,
            detail=(
                "No puede repetirse el "
                "mismo producto EPP dentro "
                "de una entrega."
            ),
        )

    for producto_epp_id in (
        ids_producto_epp
    ):
        producto_epp = db.scalar(
            select(ProductoEPP)
            .where(
                ProductoEPP.id
                == producto_epp_id
            )
        )

        if (
            producto_epp is None
            or not producto_epp.activo
        ):
            raise HTTPException(
                status_code=400,
                detail=(
                    f"Producto EPP "
                    f"{producto_epp_id} "
                    "no existe o esta "
                    "inactivo."
                ),
            )

        producto = db.scalar(
            select(Producto)
            .where(
                Producto.id
                == producto_epp.producto_id
            )
        )

        if (
            producto is None
            or not producto.activo
        ):
            raise HTTPException(
                status_code=400,
                detail=(
                    "El producto base del "
                    "EPP no existe o esta "
                    "inactivo."
                ),
            )

    tipo_documento = (
        datos.tipo_documento
        .strip()
        .upper()
    )

    numero_documento = (
        datos.numero_documento.strip()
        if datos.numero_documento
        and datos.numero_documento.strip()
        else None
    )

    if numero_documento is not None:
        confirmado = db.scalar(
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

        if confirmado is not None:
            raise HTTPException(
                status_code=409,
                detail=(
                    "Ya existe una entrega "
                    "EPP confirmada con ese "
                    "documento."
                ),
            )

        pendiente_existente = (
            db.scalar(
                select(
                    OperacionPendienteInventario.id
                )
                .where(
                    OperacionPendienteInventario.almacen_id
                    == almacen.id,
                    OperacionPendienteInventario.tipo
                    == "ENTREGA_EPP",
                    OperacionPendienteInventario.estado.in_(
                        (
                            "PENDIENTE",
                            "APLICANDO",
                            "ERROR",
                        )
                    ),
                    OperacionPendienteInventario.tipo_documento
                    == tipo_documento,
                    OperacionPendienteInventario.numero_documento
                    == numero_documento,
                )
                .limit(1)
            )
        )

        if (
            pendiente_existente
            is not None
        ):
            raise HTTPException(
                status_code=409,
                detail=(
                    "Ya existe una entrega "
                    "EPP pendiente con ese "
                    "documento."
                ),
            )

    pendiente = (
        encolar_operacion_pendiente(
            db,
            inventario=inventario,
            almacen_id=almacen.id,
            tipo="ENTREGA_EPP",
            fecha=datos.fecha,
            usuario_id=usuario_id,
            payload=(
                datos.model_dump(
                    mode="json"
                )
            ),
            proyecto_id=(
                datos.proyecto_id
            ),
            tipo_documento=(
                tipo_documento
            ),
            numero_documento=(
                numero_documento
            ),
        )
    )

    return _respuesta_pendiente(
        pendiente,
        inventario,
        almacen,
    )

def intentar_encolar_reposicion_hse(
    db,
    *,
    datos,
    usuario_id: int,
    usuario_rol: str,
):
    actor = contexto_operativo_verificado(db,usuario_id,usuario_rol,permiso_codigo='reposiciones.crear')
    from decimal import Decimal

    from fastapi import HTTPException
    from sqlalchemy import select

    from app.models.almacen import Almacen
    from app.models.inventario_fisico import (
        OperacionPendienteInventario,
    )
    from app.services.inventario_fisico import (
        buscar_inventario_activo_por_almacen,
        encolar_operacion_pendiente,
    )
    from app.services.reposicion_hse import (
        _estado_reposicion_hse,
    )

    rol = usuario_rol.strip().upper()

    if rol not in {
        "ADMIN",
        "HSE",
    }:
        raise HTTPException(
            status_code=403,
            detail=(
                "Solo HSE o Administracion "
                "pueden registrar reposiciones."
            ),
        )

    estado = _estado_reposicion_hse(
        db=db,
        inspeccion_detalle_id=(
            datos.inspeccion_detalle_id
        ),
        actor=actor,
    )

    almacen_por_tipo = {
        "BOTIQUIN": "BOTIQUIN",
        "KIT_ANTIDERRAME": "KIT",
    }

    rol_inventario = almacen_por_tipo.get(
        estado.activo_tipo
    )

    if rol_inventario is None:
        return None

    almacen_codigo = codigo_rol(db, rol_inventario)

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
            detail=f"La empresa no tiene configurado el almacén {almacen_codigo}. Asígnalo en Maestros > Almacenes antes de continuar.",
        )

    if not almacen.activo:
        raise HTTPException(
            status_code=409,
            detail=(
                f"El almacen {almacen_codigo} "
                "esta inactivo."
            ),
        )

    inventario = (
        buscar_inventario_activo_por_almacen(
            db,
            almacen.id,
        )
    )

    if inventario is None:
        return None

    pendiente_real = Decimal(
        estado.cantidad_pendiente
    )

    operaciones = db.scalars(
        select(
            OperacionPendienteInventario
        )
        .where(
            OperacionPendienteInventario.inventario_id
            == inventario.id,
            OperacionPendienteInventario.tipo
            == "REPOSICION_HSE",
            OperacionPendienteInventario.estado.in_(
                (
                    "PENDIENTE",
                    "APLICANDO",
                    "ERROR",
                )
            ),
        )
        .order_by(
            OperacionPendienteInventario.id
        )
    ).all()

    reservado = Decimal("0")

    for operacion in operaciones:
        payload = operacion.payload or {}

        try:
            detalle_id = int(
                payload.get(
                    "inspeccion_detalle_id"
                )
            )
        except (
            TypeError,
            ValueError,
        ):
            continue

        if (
            detalle_id
            != datos.inspeccion_detalle_id
        ):
            continue

        cantidad_payload = payload.get(
            "cantidad"
        )

        if cantidad_payload is None:
            reservado = pendiente_real
            break

        reservado += Decimal(
            str(cantidad_payload)
        )

    disponible_necesidad = max(
        pendiente_real - reservado,
        Decimal("0"),
    )

    if disponible_necesidad <= 0:
        raise HTTPException(
            status_code=409,
            detail=(
                "La necesidad de reposicion ya "
                "esta cubierta por operaciones "
                "pendientes del inventario."
            ),
        )

    cantidad_solicitada = (
        Decimal(datos.cantidad)
        if datos.cantidad is not None
        else disponible_necesidad
    )

    if (
        cantidad_solicitada
        > disponible_necesidad
    ):
        raise HTTPException(
            status_code=409,
            detail=(
                "La cantidad solicitada supera "
                "el saldo disponible considerando "
                "las reposiciones pendientes. "
                f"Disponible: "
                f"{disponible_necesidad}. "
                f"Solicitado: "
                f"{cantidad_solicitada}."
            ),
        )

    pendiente = encolar_operacion_pendiente(
        db,
        inventario=inventario,
        almacen_id=almacen.id,
        tipo="REPOSICION_HSE",
        fecha=datos.fecha,
        usuario_id=usuario_id,
        payload=datos.model_dump(
            mode="json"
        ),
        tipo_documento=(
            "REPOSICION_HSE"
        ),
        numero_documento=None,
    )

    return _respuesta_pendiente(
        pendiente,
        inventario,
        almacen,
    )
