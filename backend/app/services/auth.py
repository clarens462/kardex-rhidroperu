from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import verificar_password
from app.models.proveedor import Proveedor
from app.models.usuario import Usuario
from app.services.permission import resolver_rol_efectivo
from app.models.authorization import Tenant
from app.schemas.auth import IdentidadTenant, UsuarioSesion


def obtener_usuario_sesion(db: Session, usuario: Usuario) -> UsuarioSesion:
    """Project an already authenticated principal; never resolve tenancy from client input."""
    tenant = db.get(Tenant, usuario.tenant_id) if usuario.tenant_id is not None else None
    identidad = (
        IdentidadTenant(tenant_id=tenant.id, nombre_mostrado=tenant.nombre)
        if tenant is not None and tenant.activo else None
    )
    return UsuarioSesion.model_validate(usuario).model_copy(update={'identidad_tenant': identidad})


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

    try:
        rol = resolver_rol_efectivo(db, usuario)
    except ValueError:
        raise HTTPException(status_code=403, detail="Identidad organizacional invalida.")

    from app.services.proyecto_scope import configurar_scope_proyectos
    configurar_scope_proyectos(db, usuario, rol)

    if rol == "PROVEEDOR":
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
