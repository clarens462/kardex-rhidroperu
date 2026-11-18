from __future__ import annotations

import os
import sys
from getpass import getpass
from pathlib import Path

from fastapi import HTTPException
from sqlalchemy import text
from sqlalchemy.orm import Session


BACKEND_ROOT = Path(__file__).resolve().parents[1]

if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(
        0,
        str(BACKEND_ROOT),
    )

os.chdir(BACKEND_ROOT)


from app.core.security import verificar_password
from app.database.connection import SessionLocal
from app.schemas.usuario import UsuarioCrear
from app.services.usuario import crear_usuario


DEFAULT_TENANT_CODE = "RHIDROPERU"
DEFAULT_ADMIN_AREA_CODE = "ADMINISTRACION"


def resolver_contexto_admin(
    db: Session,
    *,
    tenant_codigo: str,
    area_codigo: str,
) -> tuple[int, int]:
    tenant_codigo = (
        tenant_codigo.strip().upper()
    )

    area_codigo = (
        area_codigo.strip().upper()
    )

    tenant = db.execute(
        text(
            """
            SELECT
                id,
                codigo
            FROM tenants
            WHERE codigo = :codigo
              AND activo = true
            """
        ),
        {
            "codigo": tenant_codigo,
        },
    ).mappings().one_or_none()

    if tenant is None:
        raise HTTPException(
            status_code=404,
            detail=(
                "No existe un tenant activo con codigo "
                f"{tenant_codigo}. "
                "Ejecute primero el bootstrap "
                "de autorizacion del tenant."
            ),
        )

    tenant_id = int(
        tenant["id"]
    )

    area = db.execute(
        text(
            """
            SELECT
                id,
                codigo
            FROM areas_organizacionales
            WHERE tenant_id = :tenant_id
              AND codigo = :codigo
              AND activo = true
            """
        ),
        {
            "tenant_id": tenant_id,
            "codigo": area_codigo,
        },
    ).mappings().one_or_none()

    if area is None:
        raise HTTPException(
            status_code=404,
            detail=(
                "No existe un area organizacional activa "
                f"{area_codigo} dentro del tenant "
                f"{tenant_codigo}."
            ),
        )

    return (
        tenant_id,
        int(area["id"]),
    )


def crear_admin_en_tenant(
    db: Session,
    *,
    username: str,
    nombre: str,
    email: str | None,
    password: str,
    tenant_codigo: str,
    area_codigo: str,
):
    tenant_id, area_id = (
        resolver_contexto_admin(
            db,
            tenant_codigo=tenant_codigo,
            area_codigo=area_codigo,
        )
    )

    datos = UsuarioCrear(
        username=username,
        nombre=nombre,
        email=email,
        password=password,
        rol="ADMIN",
        area_organizacional_id=area_id,
        proveedor_id=None,
        # Instalador: mismo comportamiento que antes. El alta de organizaciones clientes la exige aparte (provisionar_organizacion.py).
        exigir_cambio_clave=False,
    )

    usuario = crear_usuario(
        db=db,
        datos=datos,
        tenant_id=tenant_id,
    )

    return usuario


def main() -> None:
    print()
    print("===================================")
    print(" CREAR USUARIO ADMINISTRADOR")
    print("===================================")
    print()

    print(
        "Este script requiere que el tenant y "
        "la fundacion de autorizacion ya existan."
    )

    print()

    tenant_codigo = input(
        f"Tenant [{DEFAULT_TENANT_CODE}]: "
    ).strip().upper()

    if not tenant_codigo:
        tenant_codigo = DEFAULT_TENANT_CODE

    area_codigo = input(
        f"Area administrativa "
        f"[{DEFAULT_ADMIN_AREA_CODE}]: "
    ).strip().upper()

    if not area_codigo:
        area_codigo = DEFAULT_ADMIN_AREA_CODE

    username = input(
        "Username: "
    ).strip().lower()

    nombre = input(
        "Nombre completo: "
    ).strip()

    email = input(
        "Email (opcional): "
    ).strip().lower()

    if not email:
        email = None

    if len(username) < 3:
        print(
            "ERROR: username demasiado corto."
        )
        return

    if not nombre:
        print(
            "ERROR: nombre obligatorio."
        )
        return

    password = getpass(
        "Contraseña: "
    )

    password_confirmacion = getpass(
        "Confirmar contraseña: "
    )

    if password != password_confirmacion:
        print(
            "ERROR: las contraseñas no coinciden."
        )
        return

    if len(password) < 8:
        print(
            "ERROR: la contraseña debe tener "
            "al menos 8 caracteres."
        )
        return

    db = SessionLocal()

    try:
        usuario = crear_admin_en_tenant(
            db,
            username=username,
            nombre=nombre,
            email=email,
            password=password,
            tenant_codigo=tenant_codigo,
            area_codigo=area_codigo,
        )

        if not verificar_password(
            password,
            usuario.password_hash,
        ):
            raise RuntimeError(
                "No fue posible verificar "
                "el hash generado."
            )

        db.commit()

        db.refresh(
            usuario
        )

        print()
        print("ADMIN CREADO CORRECTAMENTE")
        print("---------------------------")
        print(
            f"ID: {usuario.id}"
        )
        print(
            f"Username: {usuario.username}"
        )
        print(
            f"Nombre: {usuario.nombre}"
        )
        print(
            f"Rol legacy: {usuario.rol}"
        )
        print(
            f"Tenant ID: {usuario.tenant_id}"
        )
        print(
            "Area organizacional ID: "
            f"{usuario.area_organizacional_id}"
        )
        print(
            f"Rol ID: {usuario.rol_id}"
        )
        print(
            f"Activo: {usuario.activo}"
        )
        print()
        print(
            "La contraseña NO fue almacenada "
            "en texto plano."
        )

    except HTTPException as exc:
        db.rollback()

        print()
        print(
            f"ERROR: {exc.detail}"
        )

    except Exception as exc:
        db.rollback()

        print()
        print(
            f"ERROR: {exc}"
        )

    finally:
        db.close()


if __name__ == "__main__":
    main()