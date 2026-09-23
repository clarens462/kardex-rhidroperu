from datetime import datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    String,
    func,
)
from sqlalchemy.orm import (
    Mapped,
    mapped_column,
)

from app.database.base import Base


class Usuario(Base):
    __tablename__ = "usuarios"
    __table_args__ = (
        CheckConstraint(
            (
                "rol IN ("
                "'ADMIN', "
                "'ALMACEN', "
                "'HSE', "
                "'CONTABILIDAD', "
                "'CONSULTA', "
                "'PROVEEDOR'"
                ")"
            ),
            name="ck_usuarios_rol_valido",
        ),
        CheckConstraint(
            (
                "("
                "rol = 'PROVEEDOR' "
                "AND proveedor_id IS NOT NULL"
                ") "
                "OR "
                "("
                "rol <> 'PROVEEDOR' "
                "AND proveedor_id IS NULL"
                ")"
            ),
            name="ck_usuarios_proveedor_consistencia",
        ),
    )

    id: Mapped[int] = mapped_column(
        primary_key=True,
    )

    username: Mapped[str] = mapped_column(
        String(50),
        unique=True,
        nullable=False,
        index=True,
    )

    nombre: Mapped[str] = mapped_column(
        String(150),
        nullable=False,
    )

    email: Mapped[str | None] = mapped_column(
        String(150),
        unique=True,
        nullable=True,
    )

    password_hash: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
    )

    rol: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
        default="CONSULTA",
    )

    proveedor_id: Mapped[int | None] = mapped_column(
        ForeignKey(
            "proveedores.id",
            ondelete="RESTRICT",
        ),
        nullable=True,
        index=True,
    )

    activo: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
    )

    creado_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    actualizado_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )
