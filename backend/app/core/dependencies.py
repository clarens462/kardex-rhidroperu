from collections.abc import Callable

from fastapi import (
    Depends,
    HTTPException,
)
from fastapi.security import (
    HTTPAuthorizationCredentials,
    HTTPBearer,
)
from sqlalchemy.orm import Session

from app.core.security import (
    decodificar_access_token,
)
from app.database.connection import get_db
from app.models.proveedor import Proveedor
from app.models.usuario import Usuario


bearer_scheme = HTTPBearer(
    auto_error=False,
)


def obtener_usuario_actual(
    credentials: HTTPAuthorizationCredentials
    | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> Usuario:
    """
    Obtiene el usuario autenticado desde
    el token Bearer JWT.
    """

    if credentials is None:
        raise HTTPException(
            status_code=401,
            detail=(
                "Se requiere autenticación."
            ),
            headers={
                "WWW-Authenticate": "Bearer"
            },
        )

    if (
        credentials.scheme.lower()
        != "bearer"
    ):
        raise HTTPException(
            status_code=401,
            detail=(
                "Esquema de autenticación inválido."
            ),
            headers={
                "WWW-Authenticate": "Bearer"
            },
        )

    token = credentials.credentials

    try:
        payload = (
            decodificar_access_token(
                token
            )
        )

        usuario_id = int(
            payload["sub"]
        )

    except (
        ValueError,
        TypeError,
        KeyError,
    ):
        raise HTTPException(
            status_code=401,
            detail=(
                "Token inválido o expirado."
            ),
            headers={
                "WWW-Authenticate": "Bearer"
            },
        )

    usuario = db.get(
        Usuario,
        usuario_id,
    )

    if usuario is None:
        raise HTTPException(
            status_code=401,
            detail=(
                "El usuario del token "
                "ya no existe."
            ),
            headers={
                "WWW-Authenticate": "Bearer"
            },
        )

    if not usuario.activo:
        raise HTTPException(
            status_code=403,
            detail=(
                "El usuario se encuentra inactivo."
            ),
        )

    return usuario


def requerir_roles(
    *roles_permitidos: str,
) -> Callable:
    """
    Crea una dependencia para restringir
    endpoints según rol.

    Ejemplo:

    Depends(
        requerir_roles(
            "ADMIN",
            "ALMACEN",
        )
    )
    """

    roles = {
        rol.strip().upper()
        for rol in roles_permitidos
    }

    def verificar_rol(
        usuario: Usuario = Depends(
            obtener_usuario_actual
        ),
    ) -> Usuario:

        if (
            usuario.rol
            not in roles
        ):
            raise HTTPException(
                status_code=403,
                detail=(
                    "No tiene permisos "
                    "para realizar esta operación."
                ),
            )

        return usuario

    return verificar_rol

def requerir_usuario_proveedor(
    usuario: Usuario = Depends(
        requerir_roles("PROVEEDOR")
    ),
    db: Session = Depends(get_db),
) -> Usuario:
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

    if proveedor is None:
        raise HTTPException(
            status_code=403,
            detail=(
                "El proveedor asociado "
                "ya no existe."
            ),
        )

    if proveedor.estado.strip().upper() != "ACTIVO":
        raise HTTPException(
            status_code=403,
            detail=(
                "El proveedor asociado "
                "se encuentra inactivo."
            ),
        )

    return usuario
