from app.services.proyecto_scope import contexto_operativo_verificado, contexto_sesion_verificado
from fastapi import HTTPException

from sqlalchemy import (
    func,
    select,
)

from sqlalchemy.orm import Session

from app.models.activo_hse import (
    ActivoHSE,
    ActivoHSEAsignacion,
)

from app.models.lote import Lote
from app.models.producto import Producto
from app.models.proyecto import Proyecto
from app.models.trabajador import Trabajador

from app.schemas.activo_hse import (
    ActivoHSEActualizar,
    ActivoHSEAsignacionRespuesta,
    ActivoHSEAsignar,
    ActivoHSECerrarAsignacion,
    ActivoHSECrear,
    ActivoHSEHistorialRespuesta,
    ActivoHSERespuesta,
)

from app.services.auditoria import (
    registrar_auditoria,
)


TIPOS_VALIDOS = {
    "EXTINTOR",
    "BOTIQUIN",
    "KIT_ANTIDERRAME",
}


ESTADOS_VALIDOS = {
    "OPERATIVO",
    "OBSERVADO",
    "MANTENIMIENTO",
    "FUERA_SERVICIO",
    "BAJA",
}


# =========================================================
# UTILIDADES
# =========================================================


def _texto(
    valor: str | None,
) -> str | None:

    if valor is None:
        return None

    valor = valor.strip()

    return valor or None


def _alcance_activos(db: Session):
    from app.services.proyecto_scope import proyectos_visibles
    tenant, usuario, rol = db.info['project_principal']
    a = ActivoHSEAsignacion.__table__.c
    return ~select(a.id).where(
        a.activo_hse_id == ActivoHSE.id,
        a.fecha_hasta.is_(None),
        a.proyecto_id.is_not(None),
        a.proyecto_id.not_in(proyectos_visibles(tenant, usuario, rol)),
    ).exists()


def _obtener_activo(
    db: Session,
    activo_id: int,
    bloquear: bool = False,
) -> ActivoHSE:

    stmt = select(
        ActivoHSE
    ).where(
        ActivoHSE.id == activo_id,
        _alcance_activos(db),
    )

    if bloquear:
        stmt = stmt.with_for_update()

    activo = db.scalar(stmt)

    if activo is None:
        raise HTTPException(
            status_code=404,
            detail="Activo HSE no encontrado.",
        )

    return activo


def _obtener_asignacion_actual(
    db: Session,
    activo_id: int,
    bloquear: bool = False,
) -> ActivoHSEAsignacion | None:

    stmt = select(
        ActivoHSEAsignacion
    ).where(
        ActivoHSEAsignacion.activo_hse_id
        == activo_id,

        ActivoHSEAsignacion.fecha_hasta.is_(
            None
        ),
    )

    if bloquear:
        stmt = stmt.with_for_update()

    return db.scalar(stmt)


def _nombre_proyecto(
    proyecto: Proyecto | None,
) -> str | None:

    if proyecto is None:
        return None

    # Evitamos asumir un solo nombre de campo.
    for atributo in (
        "nombre",
        "proyecto",
        "descripcion",
    ):
        valor = getattr(
            proyecto,
            atributo,
            None,
        )

        if valor:
            return str(valor)

    return f"Proyecto {proyecto.id}"


def _respuesta_asignacion(
    db: Session,
    asignacion: ActivoHSEAsignacion,
) -> ActivoHSEAsignacionRespuesta:

    proyecto = None
    responsable = None

    if asignacion.proyecto_id is not None:
        proyecto = db.get(
            Proyecto,
            asignacion.proyecto_id,
        )

    if (
        asignacion
        .responsable_trabajador_id
        is not None
    ):
        responsable = db.get(
            Trabajador,
            asignacion
            .responsable_trabajador_id,
        )

    return ActivoHSEAsignacionRespuesta(
        id=asignacion.id,
        activo_hse_id=(
            asignacion.activo_hse_id
        ),
        proyecto_id=(
            asignacion.proyecto_id
        ),
        proyecto=_nombre_proyecto(
            proyecto
        ),
        responsable_trabajador_id=(
            asignacion
            .responsable_trabajador_id
        ),
        responsable=(
            responsable.nombre_completo
            if responsable is not None
            else None
        ),
        ubicacion=asignacion.ubicacion,
        fecha_desde=(
            asignacion.fecha_desde
        ),
        fecha_hasta=(
            asignacion.fecha_hasta
        ),
        motivo=asignacion.motivo,
        observacion=(
            asignacion.observacion
        ),
        vigente=(
            asignacion.fecha_hasta
            is None
        ),
    )


def _respuesta_activo(
    db: Session,
    activo: ActivoHSE,
) -> ActivoHSERespuesta:

    actual = (
        _obtener_asignacion_actual(
            db=db,
            activo_id=activo.id,
        )
    )

    return ActivoHSERespuesta(
        id=activo.id,
        codigo=activo.codigo,
        qr_codigo=activo.qr_codigo,
        tipo=activo.tipo,
        nombre=activo.nombre,
        descripcion=activo.descripcion,
        marca=activo.marca,
        modelo=activo.modelo,
        serie=activo.serie,
        producto_id=activo.producto_id,
        lote_origen_id=(
            activo.lote_origen_id
        ),
        fecha_alta=activo.fecha_alta,
        fecha_baja=activo.fecha_baja,
        estado=activo.estado,
        observacion=activo.observacion,
        activo=activo.activo,
        asignacion_actual=(
            _respuesta_asignacion(
                db,
                actual,
            )
            if actual is not None
            else None
        ),
    )


# =========================================================
# VALIDAR ORIGEN INVENTARIO
# =========================================================


def _validar_origen(
    db: Session,
    producto_id: int | None,
    lote_origen_id: int | None,
):

    producto = None
    lote = None

    if producto_id is not None:
        producto = db.get(
            Producto,
            producto_id,
        )

        if producto is None:
            raise HTTPException(
                status_code=404,
                detail=(
                    "Producto de origen "
                    "no encontrado."
                ),
            )

    if lote_origen_id is not None:
        lote = db.get(
            Lote,
            lote_origen_id,
        )

        if lote is None:
            raise HTTPException(
                status_code=404,
                detail=(
                    "Lote de origen "
                    "no encontrado."
                ),
            )

        if (
            producto_id is not None
            and lote.producto_id
            != producto_id
        ):
            raise HTTPException(
                status_code=409,
                detail=(
                    "El lote de origen no pertenece "
                    "al producto indicado."
                ),
            )

        # Si solo se indicó lote,
        # derivamos el producto de él.
        if producto_id is None:
            producto_id = lote.producto_id

    return (
        producto_id,
        lote_origen_id,
    )


# =========================================================
# CREAR ACTIVO
# =========================================================


def crear_activo_hse(
    db: Session,
    datos: ActivoHSECrear,
    usuario_id: int,
) -> ActivoHSERespuesta:

    contexto_operativo_verificado(db, usuario_id, permiso_codigo='activos.crear')
    codigo = (
        datos.codigo
        .strip()
        .upper()
    )

    tipo = (
        datos.tipo
        .strip()
        .upper()
    )

    if tipo not in TIPOS_VALIDOS:
        raise HTTPException(
            status_code=400,
            detail=(
                "Tipo de activo HSE no valido."
            ),
        )

    duplicado = db.scalar(
        select(ActivoHSE.id)
        .where(
            func.upper(
                ActivoHSE.codigo
            )
            == codigo
        )
    )

    if duplicado is not None:
        raise HTTPException(
            status_code=409,
            detail=(
                "Ya existe un activo HSE "
                "con ese codigo."
            ),
        )

    qr_codigo = (
        _texto(datos.qr_codigo)
        or f"HSE:{codigo}"
    )

    duplicado_qr = db.scalar(
        select(ActivoHSE.id)
        .where(
            ActivoHSE.qr_codigo
            == qr_codigo
        )
    )

    if duplicado_qr is not None:
        raise HTTPException(
            status_code=409,
            detail=(
                "Ya existe un activo HSE "
                "con ese codigo QR."
            ),
        )

    (
        producto_id,
        lote_origen_id,
    ) = _validar_origen(
        db=db,
        producto_id=datos.producto_id,
        lote_origen_id=(
            datos.lote_origen_id
        ),
    )

    activo = ActivoHSE(
        codigo=codigo,
        qr_codigo=qr_codigo,
        tipo=tipo,
        nombre=datos.nombre.strip(),
        descripcion=_texto(
            datos.descripcion
        ),
        marca=_texto(datos.marca),
        modelo=_texto(datos.modelo),
        serie=_texto(datos.serie),
        producto_id=producto_id,
        lote_origen_id=lote_origen_id,
        fecha_alta=datos.fecha_alta,
        fecha_baja=None,
        estado="OPERATIVO",
        observacion=_texto(
            datos.observacion
        ),
        activo=True,
    )

    db.add(activo)
    db.flush()

    registrar_auditoria(
        db=db,
        usuario_id=usuario_id,
        accion="CREAR_ACTIVO_HSE",
        entidad="ACTIVO_HSE",
        entidad_id=activo.id,
        detalle=(
            f"Creado activo HSE "
            f"{activo.codigo} "
            f"({activo.tipo})"
        ),
    )

    db.flush()

    return _respuesta_activo(
        db,
        activo,
    )


# =========================================================
# LISTAR / OBTENER
# =========================================================


def listar_activos_hse(
    db: Session,
    tipo: str | None = None,
    estado: str | None = None,
    solo_activos: bool = True,
) -> list[ActivoHSERespuesta]:

    contexto_sesion_verificado(db, permiso_codigo='activos.ver')
    stmt = select(
        ActivoHSE
    ).where(_alcance_activos(db))

    if tipo is not None:
        tipo_limpio = (
            tipo.strip().upper()
        )

        if tipo_limpio not in TIPOS_VALIDOS:
            raise HTTPException(
                status_code=400,
                detail=(
                    "Tipo de activo HSE "
                    "no valido."
                ),
            )

        stmt = stmt.where(
            ActivoHSE.tipo
            == tipo_limpio
        )

    if estado is not None:
        estado_limpio = (
            estado.strip().upper()
        )

        if (
            estado_limpio
            not in ESTADOS_VALIDOS
        ):
            raise HTTPException(
                status_code=400,
                detail=(
                    "Estado de activo HSE "
                    "no valido."
                ),
            )

        stmt = stmt.where(
            ActivoHSE.estado
            == estado_limpio
        )

    if solo_activos:
        stmt = stmt.where(
            ActivoHSE.activo.is_(True)
        )

    stmt = stmt.order_by(
        ActivoHSE.tipo,
        ActivoHSE.codigo,
        ActivoHSE.id,
    )

    activos = db.scalars(
        stmt
    ).all()

    return [
        _respuesta_activo(
            db,
            activo,
        )
        for activo in activos
    ]


def obtener_activo_hse(
    db: Session,
    activo_id: int,
) -> ActivoHSERespuesta:

    contexto_sesion_verificado(db, permiso_codigo='activos.ver')
    activo = _obtener_activo(
        db,
        activo_id,
    )

    return _respuesta_activo(
        db,
        activo,
    )


# =========================================================
# ACTUALIZAR
# =========================================================


def actualizar_activo_hse(
    db: Session,
    activo_id: int,
    datos: ActivoHSEActualizar,
    usuario_id: int,
) -> ActivoHSERespuesta:

    contexto_operativo_verificado(db, usuario_id, permiso_codigo='activos.editar')
    activo = _obtener_activo(
        db=db,
        activo_id=activo_id,
        bloquear=True,
    )

    cambios = datos.model_dump(
        exclude_unset=True
    )

    if "nombre" in cambios:
        activo.nombre = (
            cambios["nombre"].strip()
        )

    if "qr_codigo" in cambios:
        nuevo_qr = _texto(
            cambios["qr_codigo"]
        )

        if nuevo_qr is None:
            nuevo_qr = (
                f"HSE:{activo.codigo}"
            )

        duplicado = db.scalar(
            select(ActivoHSE.id)
            .where(
                ActivoHSE.qr_codigo
                == nuevo_qr,
                ActivoHSE.id
                != activo.id,
            )
        )

        if duplicado is not None:
            raise HTTPException(
                status_code=409,
                detail=(
                    "Ya existe otro activo "
                    "con ese codigo QR."
                ),
            )

        activo.qr_codigo = nuevo_qr

    for campo in (
        "descripcion",
        "marca",
        "modelo",
        "serie",
        "observacion",
    ):
        if campo in cambios:
            setattr(
                activo,
                campo,
                _texto(
                    cambios[campo]
                ),
            )

    if "estado" in cambios:

        estado = (
            cambios["estado"]
            .strip()
            .upper()
        )

        if estado not in ESTADOS_VALIDOS:
            raise HTTPException(
                status_code=400,
                detail=(
                    "Estado de activo HSE "
                    "no valido."
                ),
            )

        activo.estado = estado

    if "fecha_baja" in cambios:
        activo.fecha_baja = (
            cambios["fecha_baja"]
        )

    if (
        activo.fecha_alta is not None
        and activo.fecha_baja is not None
        and activo.fecha_baja
        < activo.fecha_alta
    ):
        raise HTTPException(
            status_code=400,
            detail=(
                "La fecha de baja no puede "
                "ser anterior a la fecha de alta."
            ),
        )

    if "activo" in cambios:
        activo.activo = cambios[
            "activo"
        ]

    # BAJA debe ser coherente.
    if activo.estado == "BAJA":

        if activo.fecha_baja is None:
            raise HTTPException(
                status_code=400,
                detail=(
                    "Un activo en estado BAJA "
                    "debe tener fecha de baja."
                ),
            )

        activo.activo = False

        actual = (
            _obtener_asignacion_actual(
                db=db,
                activo_id=activo.id,
                bloquear=True,
            )
        )

        if actual is not None:
            actual.fecha_hasta = (
                activo.fecha_baja
            )

            if actual.motivo is None:
                actual.motivo = (
                    "BAJA DEL ACTIVO"
                )

    elif (
        activo.fecha_baja is not None
        and activo.activo
    ):
        raise HTTPException(
            status_code=400,
            detail=(
                "Un activo activo no debe "
                "tener fecha de baja."
            ),
        )

    db.flush()

    registrar_auditoria(
        db=db,
        usuario_id=usuario_id,
        accion="ACTUALIZAR_ACTIVO_HSE",
        entidad="ACTIVO_HSE",
        entidad_id=activo.id,
        detalle=(
            f"Actualizado activo "
            f"{activo.codigo}"
        ),
    )

    db.flush()

    return _respuesta_activo(
        db,
        activo,
    )


# =========================================================
# ASIGNAR / TRASLADAR
# =========================================================


def asignar_activo_hse(
    db: Session,
    activo_id: int,
    datos: ActivoHSEAsignar,
    usuario_id: int,
) -> ActivoHSERespuesta:

    contexto_operativo_verificado(db, usuario_id, permiso_codigo='activos.asignaciones.crear')
    activo = _obtener_activo(
        db=db,
        activo_id=activo_id,
        bloquear=True,
    )

    if not activo.activo:
        raise HTTPException(
            status_code=409,
            detail=(
                "El activo HSE esta inactivo."
            ),
        )

    if activo.estado == "BAJA":
        raise HTTPException(
            status_code=409,
            detail=(
                "No puede asignarse un activo "
                "dado de baja."
            ),
        )

    proyecto = None

    if datos.proyecto_id is not None:

        proyecto = db.get(
            Proyecto,
            datos.proyecto_id,
        )

        if proyecto is None:
            raise HTTPException(
                status_code=404,
                detail=(
                    "Proyecto no encontrado."
                ),
            )

        estado_proyecto = getattr(
            proyecto,
            "estado",
            None,
        )

        if (
            estado_proyecto is not None
            and str(
                estado_proyecto
            ).upper()
            != "ACTIVO"
        ):
            raise HTTPException(
                status_code=400,
                detail=(
                    "El proyecto esta inactivo."
                ),
            )

    responsable = None

    if (
        datos.responsable_trabajador_id
        is not None
    ):

        responsable = db.get(
            Trabajador,
            datos.responsable_trabajador_id,
        )

        if responsable is None:
            raise HTTPException(
                status_code=404,
                detail=(
                    "Trabajador responsable "
                    "no encontrado."
                ),
            )

        if not responsable.activo:
            raise HTTPException(
                status_code=400,
                detail=(
                    "El trabajador responsable "
                    "esta inactivo."
                ),
            )

    actual = (
        _obtener_asignacion_actual(
            db=db,
            activo_id=activo.id,
            bloquear=True,
        )
    )

    if actual is not None:

        if (
            datos.fecha_desde
            < actual.fecha_desde
        ):
            raise HTTPException(
                status_code=409,
                detail=(
                    "La fecha del traslado "
                    "no puede ser anterior "
                    "a la asignacion vigente."
                ),
            )

        # Semántica:
        # fecha_hasta = fecha del cambio.
        # La nueva asignación inicia ese mismo día.
        actual.fecha_hasta = (
            datos.fecha_desde
        )

        if actual.motivo is None:
            actual.motivo = (
                "TRASLADO"
            )

        db.flush()

    nueva = ActivoHSEAsignacion(
        activo_hse_id=activo.id,
        proyecto_id=(
            proyecto.id
            if proyecto is not None
            else None
        ),
        responsable_trabajador_id=(
            responsable.id
            if responsable is not None
            else None
        ),
        ubicacion=_texto(
            datos.ubicacion
        ),
        fecha_desde=(
            datos.fecha_desde
        ),
        fecha_hasta=None,
        motivo=(
            _texto(datos.motivo)
            or (
                "TRASLADO"
                if actual is not None
                else "ASIGNACION_INICIAL"
            )
        ),
        observacion=_texto(
            datos.observacion
        ),
        usuario_id=usuario_id,
    )

    db.add(nueva)
    db.flush()

    registrar_auditoria(
        db=db,
        usuario_id=usuario_id,
        accion=(
            "TRASLADAR_ACTIVO_HSE"
            if actual is not None
            else "ASIGNAR_ACTIVO_HSE"
        ),
        entidad="ACTIVO_HSE",
        entidad_id=activo.id,
        detalle=(
            f"{activo.codigo} asignado a "
            f"{_texto(datos.ubicacion) or 'ubicacion no especificada'}"
        ),
    )

    db.flush()

    return _respuesta_activo(
        db,
        activo,
    )


# =========================================================
# CERRAR ASIGNACION SIN NUEVO DESTINO
# =========================================================


def cerrar_asignacion_activo_hse(
    db: Session,
    activo_id: int,
    datos: ActivoHSECerrarAsignacion,
    usuario_id: int,
) -> ActivoHSERespuesta:

    contexto_operativo_verificado(db, usuario_id, permiso_codigo='activos.cerrar_asignacion')
    activo = _obtener_activo(
        db=db,
        activo_id=activo_id,
        bloquear=True,
    )

    actual = (
        _obtener_asignacion_actual(
            db=db,
            activo_id=activo.id,
            bloquear=True,
        )
    )

    if actual is None:
        raise HTTPException(
            status_code=409,
            detail=(
                "El activo no tiene una "
                "asignacion abierta."
            ),
        )

    if (
        datos.fecha_hasta
        < actual.fecha_desde
    ):
        raise HTTPException(
            status_code=400,
            detail=(
                "La fecha de cierre no puede "
                "ser anterior a la asignacion."
            ),
        )

    actual.fecha_hasta = (
        datos.fecha_hasta
    )

    if datos.motivo is not None:
        actual.motivo = _texto(
            datos.motivo
        )

    if datos.observacion is not None:
        actual.observacion = _texto(
            datos.observacion
        )

    db.flush()

    registrar_auditoria(
        db=db,
        usuario_id=usuario_id,
        accion="CERRAR_ASIGNACION_HSE",
        entidad="ACTIVO_HSE",
        entidad_id=activo.id,
        detalle=(
            f"Cerrada asignacion de "
            f"{activo.codigo}"
        ),
    )

    db.flush()

    return _respuesta_activo(
        db,
        activo,
    )


# =========================================================
# HISTORIAL
# =========================================================


def obtener_historial_activo_hse(
    db: Session,
    activo_id: int,
) -> ActivoHSEHistorialRespuesta:

    contexto_sesion_verificado(db, permiso_codigo='activos.historial.ver')
    activo = _obtener_activo(
        db,
        activo_id,
    )

    asignaciones = db.scalars(
        select(
            ActivoHSEAsignacion
        )
        .where(
            ActivoHSEAsignacion.activo_hse_id
            == activo.id
        )
        .order_by(
            ActivoHSEAsignacion.fecha_desde.desc(),
            ActivoHSEAsignacion.id.desc(),
        )
    ).all()

    return ActivoHSEHistorialRespuesta(
        activo=_respuesta_activo(
            db,
            activo,
        ),
        total_asignaciones=len(
            asignaciones
        ),
        historial=[
            _respuesta_asignacion(
                db,
                asignacion,
            )
            for asignacion
            in asignaciones
        ],
    )