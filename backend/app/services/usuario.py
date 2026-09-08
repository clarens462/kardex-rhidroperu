from fastapi import HTTPException
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.core.security import (
    generar_hash_password,
)
from app.models.usuario import Usuario
from app.schemas.usuario import (
    UsuarioCrear,
)


def crear_usuario(
    db: Session,
    datos: UsuarioCrear,
) -> Usuario:
    """
    Crea un usuario.

    No hace commit.
    """

    username = datos.username.strip().lower()

    email = (
        datos.email.strip().lower()
        if datos.email
        else None
    )

    # =====================================================
    # USERNAME DUPLICADO
    # =====================================================

    usuario_existente = db.scalar(
        select(Usuario)
        .where(
            Usuario.username
            == username
        )
    )

    if usuario_existente is not None:
        raise HTTPException(
            status_code=409,
            detail=(
                "Ya existe un usuario "
                "con ese username."
            ),
        )

    # =====================================================
    # EMAIL DUPLICADO
    # =====================================================

    if email is not None:

        email_existente = db.scalar(
            select(Usuario)
            .where(
                Usuario.email
                == email
            )
        )

        if email_existente is not None:
            raise HTTPException(
                status_code=409,
                detail=(
                    "Ya existe un usuario "
                    "con ese email."
                ),
            )

    # =====================================================
    # PASSWORD
    # =====================================================

    hash_generado = generar_hash_password(
        datos.password
    )

    # =====================================================
    # USUARIO
    # =====================================================

    usuario = Usuario(
        username=username,
        nombre=datos.nombre.strip(),
        email=email,
        password_hash=hash_generado,
        rol=datos.rol,
        activo=True,
    )

    db.add(usuario)
    db.flush()

    return usuario