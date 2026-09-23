from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import verificar_password
from app.models.proveedor import Proveedor
from app.models.usuario import Usuario


def autenticar_usuario(
    db: Session,
    username: str,
    password: str,
) -> Usuario:
    """
    Valida username + password.

    Retorna el usuario si las credenciales
    son correctas.

    No hace commit.
    """

    username_normalizado = (
        username
        .strip()
        .lower()
    )

    usuario = db.scalar(
        select(Usuario)
        .where(
            Usuario.username
            == username_normalizado
        )
    )

    # -----------------------------------------------------
    # NO REVELAR SI EL USERNAME EXISTE O NO
    # -----------------------------------------------------

    if (
        usuario is None
        or not verificar_password(
            password,
            usuario.password_hash
        )
    ):
        raise HTTPException(
            status_code=401,
            detail=(
                "Usuario o contraseña incorrectos."
            ),
            headers={
                "WWW-Authenticate": "Bearer"
            },
        )

    # -----------------------------------------------------
    # USUARIO INACTIVO
    # -----------------------------------------------------

    if not usuario.activo:
        raise HTTPException(
            status_code=403,
            detail=(
                "El usuario se encuentra inactivo."
            ),
        )

    if usuario.rol == "PROVEEDOR":
        if usuario.proveedor_id is None:
            raise HTTPException(
                status_code=403,
                detail=(
                    "El usuario proveedor no tiene "
                    "un proveedor asociado."
                ),
            )

        proveedor = db.get(
            Proveedor,
            usuario.proveedor_id,
        )

        if (
            proveedor is None
            or proveedor.estado.strip().upper()
            != "ACTIVO"
        ):
            raise HTTPException(
                status_code=403,
                detail=(
                    "El acceso del proveedor "
                    "se encuentra inactivo."
                ),
            )

    return usuario
