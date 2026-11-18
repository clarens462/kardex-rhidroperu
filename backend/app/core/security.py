from datetime import (
    datetime,
    timedelta,
    timezone,
)

import jwt
from jwt.exceptions import InvalidTokenError
from pwdlib import PasswordHash

from app.database.connection import settings


# =========================================================
# CONFIGURACION DE PASSWORD HASH
# =========================================================

password_hash = PasswordHash.recommended()


# =========================================================
# CONTRASEÑAS
# =========================================================


def generar_hash_password(
    password: str,
) -> str:
    """
    Genera un hash seguro para una contraseña.

    La contraseña en texto plano nunca debe
    almacenarse en la base de datos.
    """

    if not password:
        raise ValueError(
            "La contraseña no puede estar vacía."
        )

    return password_hash.hash(
        password
    )


def verificar_password(
    password: str,
    password_hash_guardado: str,
) -> bool:
    """
    Verifica una contraseña en texto plano
    contra un hash almacenado.
    """

    if not password:
        return False

    if not password_hash_guardado:
        return False

    try:
        return password_hash.verify(
            password,
            password_hash_guardado,
        )

    except Exception:
        return False


# =========================================================
# CONFIGURACION JWT
# =========================================================


def obtener_jwt_secret() -> str:
    """
    Obtiene la clave secreta JWT desde Settings.
    """

    secret = settings.jwt_secret_key

    if not secret:
        raise RuntimeError(
            "JWT_SECRET_KEY no esta configurada."
        )

    return secret


def obtener_jwt_algorithm() -> str:
    """
    Obtiene el algoritmo JWT configurado.
    """

    algorithm = settings.jwt_algorithm

    if not algorithm:
        raise RuntimeError(
            "JWT_ALGORITHM no esta configurado."
        )

    return algorithm


def obtener_jwt_expire_minutes() -> int:
    """
    Obtiene la duración del access token
    expresada en minutos.
    """

    minutos = settings.jwt_expire_minutes

    if minutos <= 0:
        raise RuntimeError(
            "JWT_EXPIRE_MINUTES debe ser mayor que cero."
        )

    return minutos


# =========================================================
# CREAR ACCESS TOKEN
# =========================================================


def crear_access_token(
    usuario_id: int,
    username: str,
    rol: str,
    sesion_version: int = 0,
) -> tuple[str, int]:
    """
    Genera un access token JWT.

    Retorna:
    - token
    - tiempo de expiracion en segundos
    """

    minutos = obtener_jwt_expire_minutes()

    ahora = datetime.now(
        timezone.utc
    )

    expiracion = (
        ahora
        + timedelta(
            minutes=minutos
        )
    )

    payload = {
        "sub": str(usuario_id),
        "username": username,
        "rol": rol,
        "type": "access",
        # Versión de sesión del usuario: si cambia (contraseña, restablecimiento, rol) el token deja de valer.
        "sv": int(sesion_version or 0),
        "iat": ahora,
        "exp": expiracion,
    }

    token = jwt.encode(
        payload,
        obtener_jwt_secret(),
        algorithm=obtener_jwt_algorithm(),
    )

    expires_in = (
        minutos
        * 60
    )

    return (
        token,
        expires_in,
    )


# =========================================================
# DECODIFICAR ACCESS TOKEN
# =========================================================


def decodificar_access_token(
    token: str,
) -> dict:
    """
    Valida y decodifica un access token JWT.

    Lanza ValueError si:
    - el token es invalido
    - el token expiro
    - no es un access token
    - no contiene usuario
    """

    if not token:
        raise ValueError(
            "Token no proporcionado."
        )

    try:
        payload = jwt.decode(
            token,
            obtener_jwt_secret(),
            algorithms=[
                obtener_jwt_algorithm(),
            ],
        )

    except InvalidTokenError as exc:
        raise ValueError(
            "Token invalido o expirado."
        ) from exc

    if (
        payload.get("type")
        != "access"
    ):
        raise ValueError(
            "Tipo de token invalido."
        )

    if not payload.get("sub"):
        raise ValueError(
            "Token sin identificador de usuario."
        )

    if not payload.get("username"):
        raise ValueError(
            "Token sin username."
        )

    if not payload.get("rol"):
        raise ValueError(
            "Token sin rol."
        )

    return payload