from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Query,
)
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.dependencies import requerir_permiso
from app.database.connection import get_db
from app.models.proyecto import Proyecto
from app.models.usuario import Usuario
from app.schemas.proyecto import (
    ProyectoCrear,
    ProyectoAsignacionActualizar,
    ProyectoEstadoActualizar,
    ProyectoNombreActualizar,
    ProyectoRespuesta,
)
from app.services.proyecto import (
    cambiar_estado_proyecto,
    crear_proyecto,
    renombrar_proyecto,
)
from app.services.usuario_proyecto import inventario_asignaciones, establecer_asignacion
from app.services.permission import tiene_permiso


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
    empresa_id: int | None = Query(default=None, gt=0),
    db: Session = Depends(get_db),
    usuario: Usuario = Depends(
        requerir_permiso(
            "proyectos.ver",
            roles_permitidos=("ADMIN", "ALMACEN", "HSE", "CONTABILIDAD", "CONSULTA"),
            validar_query_antes=True,
        )
    ),
):
    stmt = select(Proyecto)
    if empresa_id is not None:
        stmt = stmt.where(Proyecto.empresa_id == empresa_id)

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


@router.get('/capacidades', response_model=dict[str, bool])
def consultar_capacidades_proyectos(
    db: Session = Depends(get_db),
    usuario: Usuario = Depends(requerir_permiso(
        'proyectos.ver', roles_permitidos=('ADMIN', 'ALMACEN', 'HSE', 'CONTABILIDAD', 'CONSULTA'),
    )),
):
    """Current principal only; grants and project scope remain backend authority."""
    return {accion: tiene_permiso(db, usuario, codigo) for accion, codigo in (
        ('ver', 'proyectos.ver'), ('crear', 'proyectos.crear'),
        ('editar', 'proyectos.editar'), ('cambiar_estado', 'proyectos.estado.editar'),
    )}


@router.get('/asignaciones')
def consultar_asignaciones_proyectos(
    db: Session = Depends(get_db),
    usuario: Usuario = Depends(requerir_permiso('proyectos.asignaciones.gestionar', roles_permitidos=('ADMIN',))),
):
    return inventario_asignaciones(db, usuario)


@router.put('/{proyecto_id}/usuarios/{usuario_id}')
def gestionar_asignacion_proyecto(
    proyecto_id: int,
    usuario_id: int,
    datos: ProyectoAsignacionActualizar,
    db: Session = Depends(get_db),
    usuario: Usuario = Depends(requerir_permiso('proyectos.asignaciones.gestionar', roles_permitidos=('ADMIN',))),
):
    try:
        result = establecer_asignacion(db, actor=usuario, usuario_id=usuario_id, proyecto_id=proyecto_id, activo=datos.activo)
        db.commit()
        return result
    except Exception:
        db.rollback()
        raise


@router.post(
    "",
    response_model=ProyectoRespuesta,
    status_code=201,
)
def registrar_proyecto(
    datos: ProyectoCrear,
    db: Session = Depends(get_db),
    usuario: Usuario = Depends(
        requerir_permiso('proyectos.crear')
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
        requerir_permiso("proyectos.editar")
    ),
):
    try:
        proyecto = renombrar_proyecto(
            db=db,
            proyecto_id=proyecto_id,
            nombre=datos.nombre,
            empresa_id=datos.empresa_id,
            tipo=datos.tipo,
            padre_id=datos.padre_id,
            actualizar_padre='padre_id' in datos.model_fields_set,
            # Location changes only when sent, so older clients never erase it.
            ubicacion=datos.model_dump(include={'direccion', 'ubigeo'}) if {'direccion', 'ubigeo'} & datos.model_fields_set else None,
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
        requerir_permiso('proyectos.estado.editar')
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
