from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Request,
)
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from app.core import limite_solicitudes
from app.core.dependencies import obtener_usuario_actual
from app.core.security import crear_access_token
from app.database.connection import get_db
from app.models.usuario import Usuario
from app.schemas.auth import (
    LoginCrear,
    TokenRespuesta,
    UsuarioSesion,
)
from app.services.auditoria import registrar_auditoria
from app.services.auth import autenticar_usuario, obtener_usuario_sesion
from app.services import cuentas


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
    request: Request,
    db: Session = Depends(get_db),
):
    # -----------------------------------------------------
    # 1. AUTENTICAR
    # -----------------------------------------------------

    # Límite por IP (también frena a quien prueba muchas cuentas) y bloqueo temporal por cuenta tras intentos fallidos;
    # el contador se guarda aunque la respuesta sea un error.
    ip = limite_solicitudes.exigir_dentro_del_limite(request)
    cuentas.exigir_no_bloqueado(db, datos.username)
    try:
        usuario = autenticar_usuario(
            db=db,
            username=datos.username,
            password=datos.password,
        )
    except HTTPException as error:
        if error.status_code == 401:
            limite_solicitudes.registrar_fallo(ip)
            cuentas.registrar_fallo_login(db, datos.username)
            db.commit()
        raise
    # Contraseña temporal: abre una sola sesión antes de vencer (la consume); esa sesión solo puede cambiarla.
    cuentas.consumir_clave_temporal(usuario)
    cuentas.login_correcto(usuario)
    db.flush()   # la auditoría recarga al actor: sin flush se perdería el reinicio del contador de intentos

    # -----------------------------------------------------
    # 2. CREAR TOKEN
    # -----------------------------------------------------

    access_token, expires_in = crear_access_token(
        usuario_id=usuario.id,
        username=usuario.username,
        rol=usuario.rol,
        sesion_version=usuario.sesion_version,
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
        usuario=obtener_usuario_sesion(db, usuario),
    )


# =========================================================
# USUARIO ACTUAL
# =========================================================


@router.get(
    "/me",
    response_model=UsuarioSesion,
)
def obtener_mi_usuario(
    db: Session = Depends(get_db),
    usuario_actual: Usuario = Depends(
        obtener_usuario_actual
    ),
):
    return obtener_usuario_sesion(db, usuario_actual)


# =========================================================
# CAMBIO DE CONTRASEÑA PROPIA
# =========================================================


class CambioClave(BaseModel):
    model_config = ConfigDict(extra='forbid')
    clave_actual: str = Field(min_length=1, max_length=128)
    clave_nueva: str = Field(min_length=1, max_length=128)


@router.post(
    "/cambiar-clave",
    response_model=TokenRespuesta,
)
def cambiar_mi_clave(
    datos: CambioClave,
    db: Session = Depends(get_db),
    usuario_actual: Usuario = Depends(
        obtener_usuario_actual
    ),
):
    """Exige la contraseña actual; cierra las demás sesiones y devuelve una sesión nueva. Única ruta útil con clave temporal."""
    usuario = cuentas.cambiar_clave_propia(db, usuario_actual, datos.clave_actual, datos.clave_nueva)
    if usuario is None:
        db.commit()   # el intento fallido cuenta para el bloqueo
        raise HTTPException(status_code=400, detail="La contraseña actual no es correcta.")
    db.commit()
    access_token, expires_in = crear_access_token(
        usuario_id=usuario.id,
        username=usuario.username,
        rol=usuario.rol,
        sesion_version=usuario.sesion_version,
    )
    return TokenRespuesta(
        access_token=access_token,
        token_type="bearer",
        expires_in=expires_in,
        usuario=obtener_usuario_sesion(db, usuario),
    )
