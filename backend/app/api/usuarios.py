from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
)
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.dependencies import requerir_roles
from app.database.connection import get_db
from app.models.usuario import Usuario
from app.schemas.usuario import (
    UsuarioCrear,
    UsuarioEstadoActualizar,
    UsuarioRespuesta,
)
from app.services.auditoria import registrar_auditoria
from app.services.usuario import crear_usuario


router = APIRouter(
    prefix="/api/usuarios",
    tags=["Usuarios"],
)


# =========================================================
# LISTAR USUARIOS
# SOLO ADMIN
# =========================================================


@router.get(
    "",
    response_model=list[UsuarioRespuesta],
)
def listar_usuarios(
    db: Session = Depends(get_db),
    usuario_actual: Usuario = Depends(
        requerir_roles("ADMIN")
    ),
):
    usuarios = db.scalars(
        select(Usuario).order_by(
            Usuario.nombre,
            Usuario.id,
        )
    ).all()

    return usuarios


# =========================================================
# CREAR USUARIO
# SOLO ADMIN
# =========================================================


@router.post(
    "",
    response_model=UsuarioRespuesta,
    status_code=201,
)
def registrar_usuario(
    datos: UsuarioCrear,
    db: Session = Depends(get_db),
    usuario_actual: Usuario = Depends(
        requerir_roles("ADMIN")
    ),
):
    try:
        usuario = crear_usuario(
            db=db,
            datos=datos,
        )

        registrar_auditoria(
            db=db,
            usuario_id=usuario_actual.id,
            accion="CREAR_USUARIO",
            entidad="USUARIO",
            entidad_id=usuario.id,
            detalle=(
                f"Creado usuario {usuario.username} "
                f"con rol {usuario.rol}"
            ),
        )

        db.commit()

        db.refresh(usuario)

        return usuario

    except HTTPException:
        db.rollback()
        raise

    except Exception:
        db.rollback()
        raise


# =========================================================
# ACTIVAR / DESACTIVAR USUARIO
# SOLO ADMIN
# =========================================================


@router.patch(
    "/{usuario_id}/estado",
    response_model=UsuarioRespuesta,
)
def cambiar_estado_usuario(
    usuario_id: int,
    datos: UsuarioEstadoActualizar,
    db: Session = Depends(get_db),
    usuario_actual: Usuario = Depends(
        requerir_roles("ADMIN")
    ),
):
    usuario = db.get(
        Usuario,
        usuario_id,
    )

    if usuario is None:
        raise HTTPException(
            status_code=404,
            detail="Usuario no encontrado.",
        )

    # -----------------------------------------------------
    # EVITAR QUE UN ADMIN SE DESACTIVE A SI MISMO
    # -----------------------------------------------------

    if (
        usuario.id == usuario_actual.id
        and datos.activo is False
    ):
        raise HTTPException(
            status_code=409,
            detail=(
                "No puede desactivar "
                "su propio usuario."
            ),
        )

    estado_anterior = usuario.activo

    # -----------------------------------------------------
    # SI YA TIENE EL ESTADO SOLICITADO
    # -----------------------------------------------------

    if estado_anterior == datos.activo:
        return usuario

    try:
        usuario.activo = datos.activo

        registrar_auditoria(
            db=db,
            usuario_id=usuario_actual.id,
            accion=(
                "ACTIVAR_USUARIO"
                if datos.activo
                else "DESACTIVAR_USUARIO"
            ),
            entidad="USUARIO",
            entidad_id=usuario.id,
            detalle=(
                f"Usuario {usuario.username}: "
                f"activo {estado_anterior} "
                f"-> {datos.activo}"
            ),
        )

        db.commit()

        db.refresh(usuario)

        return usuario

    except HTTPException:
        db.rollback()
        raise

    except Exception:
        db.rollback()
        raise