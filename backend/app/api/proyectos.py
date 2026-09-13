from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Query,
)
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.dependencies import requerir_roles
from app.database.connection import get_db
from app.models.proyecto import Proyecto
from app.models.usuario import Usuario
from app.schemas.proyecto import (
    ProyectoCrear,
    ProyectoEstadoActualizar,
    ProyectoNombreActualizar,
    ProyectoRespuesta,
)
from app.services.proyecto import (
    cambiar_estado_proyecto,
    crear_proyecto,
    renombrar_proyecto,
)


router = APIRouter(
    prefix="/api/proyectos",
    tags=["Proyectos"],
)


@router.get(
    "",
    response_model=list[
        ProyectoRespuesta
    ],
)
def listar_proyectos(
    buscar: str | None = Query(
        default=None,
        max_length=100,
    ),
    solo_activos: bool = Query(
        default=False,
    ),
    db: Session = Depends(get_db),
    usuario: Usuario = Depends(
        requerir_roles(
            "ADMIN",
            "ALMACEN",
            "HSE",
            "CONTABILIDAD",
            "CONSULTA",
        )
    ),
):
    stmt = select(Proyecto)

    if solo_activos:
        stmt = stmt.where(
            Proyecto.estado.ilike(
                "ACTIVO"
            )
        )

    if buscar and buscar.strip():
        stmt = stmt.where(
            Proyecto.nombre.ilike(
                f"%{buscar.strip()}%"
            )
        )

    stmt = stmt.order_by(
        Proyecto.nombre,
        Proyecto.id,
    )

    return db.scalars(
        stmt
    ).all()


@router.post(
    "",
    response_model=ProyectoRespuesta,
    status_code=201,
)
def registrar_proyecto(
    datos: ProyectoCrear,
    db: Session = Depends(get_db),
    usuario: Usuario = Depends(
        requerir_roles(
            "ADMIN",
            "ALMACEN",
        )
    ),
):
    try:
        proyecto = crear_proyecto(
            db=db,
            datos=datos,
            usuario_id=usuario.id,
        )

        db.commit()
        db.refresh(proyecto)

        return proyecto

    except HTTPException:
        db.rollback()
        raise

    except Exception:
        db.rollback()
        raise


@router.patch(
    "/{proyecto_id}",
    response_model=ProyectoRespuesta,
)
def editar_nombre_proyecto(
    proyecto_id: int,
    datos: ProyectoNombreActualizar,
    db: Session = Depends(get_db),
    usuario: Usuario = Depends(
        requerir_roles(
            "ADMIN",
            "ALMACEN",
        )
    ),
):
    try:
        proyecto = renombrar_proyecto(
            db=db,
            proyecto_id=proyecto_id,
            nombre=datos.nombre,
            usuario_id=usuario.id,
        )

        db.commit()
        db.refresh(proyecto)

        return proyecto

    except HTTPException:
        db.rollback()
        raise

    except Exception:
        db.rollback()
        raise


@router.patch(
    "/{proyecto_id}/estado",
    response_model=ProyectoRespuesta,
)
def actualizar_estado_proyecto(
    proyecto_id: int,
    datos: ProyectoEstadoActualizar,
    db: Session = Depends(get_db),
    usuario: Usuario = Depends(
        requerir_roles(
            "ADMIN",
            "ALMACEN",
        )
    ),
):
    try:
        proyecto = cambiar_estado_proyecto(
            db=db,
            proyecto_id=proyecto_id,
            activo=datos.activo,
            usuario_id=usuario.id,
        )

        db.commit()
        db.refresh(proyecto)

        return proyecto

    except HTTPException:
        db.rollback()
        raise

    except Exception:
        db.rollback()
        raise
