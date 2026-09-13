from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.proyecto import Proyecto
from app.schemas.proyecto import ProyectoCrear
from app.services.auditoria import registrar_auditoria


def crear_proyecto(
    db: Session,
    *,
    datos: ProyectoCrear,
    usuario_id: int,
) -> Proyecto:
    nombre = " ".join(
        datos.nombre.strip().split()
    )

    existente = db.scalar(
        select(Proyecto)
        .where(
            func.lower(
                Proyecto.nombre
            )
            == nombre.lower()
        )
        .limit(1)
    )

    if existente is not None:
        raise HTTPException(
            status_code=409,
            detail=(
                "Ya existe un proyecto "
                "con ese nombre."
            ),
        )

    proyecto = Proyecto(
        nombre=nombre,
        estado="ACTIVO",
    )

    db.add(proyecto)
    db.flush()

    registrar_auditoria(
        db=db,
        usuario_id=usuario_id,
        accion="CREAR_PROYECTO",
        entidad="PROYECTO",
        entidad_id=proyecto.id,
        detalle=(
            f"Proyecto {proyecto.nombre} creado."
        ),
    )

    db.flush()

    return proyecto


def cambiar_estado_proyecto(
    db: Session,
    *,
    proyecto_id: int,
    activo: bool,
    usuario_id: int,
) -> Proyecto:
    proyecto = db.scalar(
        select(Proyecto)
        .where(
            Proyecto.id == proyecto_id
        )
        .with_for_update()
    )

    if proyecto is None:
        raise HTTPException(
            status_code=404,
            detail="Proyecto no encontrado.",
        )

    estado_nuevo = (
        "ACTIVO"
        if activo
        else "INACTIVO"
    )

    estado_anterior = (
        proyecto.estado.strip().upper()
    )

    if estado_anterior == estado_nuevo:
        return proyecto

    proyecto.estado = estado_nuevo

    registrar_auditoria(
        db=db,
        usuario_id=usuario_id,
        accion=(
            "ACTIVAR_PROYECTO"
            if activo
            else "DESACTIVAR_PROYECTO"
        ),
        entidad="PROYECTO",
        entidad_id=proyecto.id,
        detalle=(
            f"Proyecto {proyecto.nombre}: "
            f"{estado_anterior} -> {estado_nuevo}"
        ),
    )

    db.flush()

    return proyecto



def renombrar_proyecto(
    db: Session,
    *,
    proyecto_id: int,
    nombre: str,
    usuario_id: int,
) -> Proyecto:
    proyecto = db.scalar(
        select(Proyecto)
        .where(
            Proyecto.id == proyecto_id
        )
        .with_for_update()
    )

    if proyecto is None:
        raise HTTPException(
            status_code=404,
            detail="Proyecto no encontrado.",
        )

    nombre_nuevo = " ".join(
        nombre.strip().split()
    )

    duplicado = db.scalar(
        select(Proyecto.id)
        .where(
            func.lower(
                Proyecto.nombre
            )
            == nombre_nuevo.lower(),
            Proyecto.id != proyecto.id,
        )
        .limit(1)
    )

    if duplicado is not None:
        raise HTTPException(
            status_code=409,
            detail=(
                "Ya existe otro proyecto "
                "con ese nombre."
            ),
        )

    nombre_anterior = proyecto.nombre

    if (
        nombre_anterior.strip()
        == nombre_nuevo
    ):
        return proyecto

    proyecto.nombre = nombre_nuevo

    registrar_auditoria(
        db=db,
        usuario_id=usuario_id,
        accion="EDITAR_PROYECTO",
        entidad="PROYECTO",
        entidad_id=proyecto.id,
        detalle=(
            f"Proyecto renombrado: "
            f"{nombre_anterior} -> "
            f"{nombre_nuevo}"
        ),
    )

    db.flush()

    return proyecto
