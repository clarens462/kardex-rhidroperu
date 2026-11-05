from fastapi import HTTPException
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.core.security import (
    generar_hash_password,
)
from app.models.proveedor import Proveedor
from app.models.usuario import Usuario
from app.schemas.usuario import (
    UsuarioCrear,
)


def _validar_tenant_activo(
    db: Session,
    tenant_id: int,
) -> None:
    tenant_activo = db.scalar(
        text(
            """
            SELECT activo
            FROM tenants
            WHERE id = :tenant_id
            """
        ),
        {
            "tenant_id": tenant_id,
        },
    )

    if tenant_activo is None:
        raise HTTPException(
            status_code=409,
            detail=(
                "El tenant del usuario administrador "
                "no existe."
            ),
        )

    if tenant_activo is not True:
        raise HTTPException(
            status_code=409,
            detail=(
                "El tenant del usuario administrador "
                "se encuentra inactivo."
            ),
        )


def _resolver_area_organizacional(
    db: Session,
    *,
    tenant_id: int,
    area_organizacional_id: int,
) -> int:
    area_id = db.scalar(
        text(
            """
            SELECT id
            FROM areas_organizacionales
            WHERE id = :area_id
              AND tenant_id = :tenant_id
              AND activo = true
            """
        ),
        {
            "area_id":
                area_organizacional_id,
            "tenant_id":
                tenant_id,
        },
    )

    if area_id is None:
        raise HTTPException(
            status_code=422,
            detail=(
                "El area organizacional indicada "
                "no esta activa o no pertenece "
                "al tenant actual."
            ),
        )

    return int(area_id)


def _resolver_rol_tenant(
    db: Session,
    *,
    tenant_id: int,
    codigo_rol: str,
) -> int:
    rol_id = db.scalar(
        text(
            """
            SELECT id
            FROM roles
            WHERE tenant_id = :tenant_id
              AND codigo = :codigo
              AND activo = true
              AND es_sistema = true
            """
        ),
        {
            "tenant_id":
                tenant_id,
            "codigo":
                codigo_rol,
        },
    )

    if rol_id is None:
        raise HTTPException(
            status_code=422,
            detail=(
                "El rol indicado no esta disponible "
                "para el tenant actual."
            ),
        )

    return int(rol_id)


def crear_usuario(
    db: Session,
    datos: UsuarioCrear,
    *,
    tenant_id: int,
) -> Usuario:
    """
    Crea un usuario dentro de un tenant.

    No hace commit.

    tenant_id se obtiene del usuario administrador
    autenticado y nunca del payload del cliente.
    """

    if tenant_id <= 0:
        raise HTTPException(
            status_code=409,
            detail=(
                "El usuario administrador no tiene "
                "un tenant valido."
            ),
        )

    username = datos.username.strip().lower()

    email = (
        datos.email.strip().lower()
        if datos.email
        else None
    )

    # =====================================================
    # TENANT
    # =====================================================

    _validar_tenant_activo(
        db,
        tenant_id,
    )

    # =====================================================
    # AREA ORGANIZACIONAL
    # =====================================================

    area_organizacional_id = (
        _resolver_area_organizacional(
            db,
            tenant_id=tenant_id,
            area_organizacional_id=(
                datos.area_organizacional_id
            ),
        )
    )

    # =====================================================
    # ROL TENANT-SCOPED
    # =====================================================

    rol_id = _resolver_rol_tenant(
        db,
        tenant_id=tenant_id,
        codigo_rol=datos.rol,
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

        if (
            proveedor.estado.strip().upper()
            != "ACTIVO"
        ):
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
        tenant_id=tenant_id,
        area_organizacional_id=(
            area_organizacional_id
        ),
        rol_id=rol_id,
        proveedor_id=proveedor_id,
        activo=True,
    )

    db.add(usuario)
    db.flush()

    from app.services.almacen_operativo import sincronizar_lectura_stock
    sincronizar_lectura_stock(db, tenant_id)

    return usuario