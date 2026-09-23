from fastapi import HTTPException
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.core.security import (
    generar_hash_password,
)
from app.models.proveedor import Proveedor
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
    # PROVEEDOR
    # =====================================================

    proveedor_id = datos.proveedor_id

    if datos.rol == "PROVEEDOR":
        if proveedor_id is None:
            raise HTTPException(
                status_code=422,
                detail=(
                    "Un usuario PROVEEDOR debe "
                    "tener proveedor_id."
                ),
            )

        proveedor = db.get(
            Proveedor,
            proveedor_id,
        )

        if proveedor is None:
            raise HTTPException(
                status_code=404,
                detail="Proveedor no encontrado.",
            )

        if proveedor.estado.strip().upper() != "ACTIVO":
            raise HTTPException(
                status_code=409,
                detail=(
                    "El proveedor se encuentra "
                    "inactivo."
                ),
            )
    elif proveedor_id is not None:
        raise HTTPException(
            status_code=422,
            detail=(
                "Solo un usuario PROVEEDOR puede "
                "tener proveedor_id."
            ),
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
        proveedor_id=proveedor_id,
        activo=True,
    )

    db.add(usuario)
    db.flush()

    return usuario
