from getpass import getpass

from sqlalchemy import select

from app.core.security import (
    generar_hash_password,
    verificar_password,
)
from app.database.connection import SessionLocal
from app.models.usuario import Usuario


def main() -> None:

    print()
    print("===================================")
    print(" CREAR USUARIO ADMINISTRADOR")
    print("===================================")
    print()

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
            "ERROR: las contraseñas "
            "no coinciden."
        )
        return

    if len(password) < 8:
        print(
            "ERROR: la contraseña debe "
            "tener al menos 8 caracteres."
        )
        return

    db = SessionLocal()

    try:

        existente = db.scalar(
            select(Usuario)
            .where(
                Usuario.username
                == username
            )
        )

        if existente is not None:
            print(
                "ERROR: ese username "
                "ya existe."
            )
            return

        if email:

            existente_email = db.scalar(
                select(Usuario)
                .where(
                    Usuario.email
                    == email
                )
            )

            if existente_email is not None:
                print(
                    "ERROR: ese email "
                    "ya existe."
                )
                return

        hash_generado = generar_hash_password(
            password
        )

        usuario = Usuario(
            username=username,
            nombre=nombre,
            email=email,
            password_hash=hash_generado,
            rol="ADMIN",
            activo=True,
        )

        db.add(
            usuario
        )

        db.flush()

        # Verificación de seguridad antes del commit.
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
            f"Rol: {usuario.rol}"
        )
        print(
            f"Activo: {usuario.activo}"
        )
        print()
        print(
            "La contraseña NO fue almacenada "
            "en texto plano."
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