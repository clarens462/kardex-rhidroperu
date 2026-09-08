from fastapi import (
    APIRouter,
    Depends,
)
from sqlalchemy.orm import Session

from app.core.dependencies import obtener_usuario_actual
from app.core.security import crear_access_token
from app.database.connection import get_db
from app.models.usuario import Usuario
from app.schemas.auth import (
    LoginCrear,
    TokenRespuesta,
)
from app.schemas.usuario import UsuarioRespuesta
from app.services.auditoria import registrar_auditoria
from app.services.auth import autenticar_usuario


router = APIRouter(
    prefix="/api/auth",
    tags=["Autenticacion"],
)


# =========================================================
# LOGIN
# =========================================================


@router.post(
    "/login",
    response_model=TokenRespuesta,
)
def login(
    datos: LoginCrear,
    db: Session = Depends(get_db),
):
    # -----------------------------------------------------
    # 1. AUTENTICAR
    # -----------------------------------------------------

    usuario = autenticar_usuario(
        db=db,
        username=datos.username,
        password=datos.password,
    )

    # -----------------------------------------------------
    # 2. CREAR TOKEN
    # -----------------------------------------------------

    access_token, expires_in = crear_access_token(
        usuario_id=usuario.id,
        username=usuario.username,
        rol=usuario.rol,
    )

    # -----------------------------------------------------
    # 3. REGISTRAR AUDITORIA
    # -----------------------------------------------------

    try:
        registrar_auditoria(
            db=db,
            usuario_id=usuario.id,
            accion="LOGIN",
            entidad="USUARIO",
            entidad_id=usuario.id,
            detalle=(
                f"Inicio de sesion exitoso "
                f"del usuario {usuario.username}"
            ),
        )

        db.commit()

    except Exception:
        db.rollback()
        raise

    # -----------------------------------------------------
    # 4. RESPUESTA
    # -----------------------------------------------------

    return TokenRespuesta(
        access_token=access_token,
        token_type="bearer",
        expires_in=expires_in,
        usuario=UsuarioRespuesta.model_validate(
            usuario
        ),
    )


# =========================================================
# USUARIO ACTUAL
# =========================================================


@router.get(
    "/me",
    response_model=UsuarioRespuesta,
)
def obtener_mi_usuario(
    usuario_actual: Usuario = Depends(
        obtener_usuario_actual
    ),
):
    return usuario_actual