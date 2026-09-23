from datetime import datetime
from typing import Any

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import (
    Mapped,
    mapped_column,
)

from app.database.base import Base


class OrdenCompraRespuestaProveedor(Base):
    __tablename__ = (
        "orden_compra_respuestas_proveedor"
    )

    __table_args__ = (
        UniqueConstraint(
            "orden_compra_id",
            name="uq_oc_respuesta_por_version",
        ),
        CheckConstraint(
            (
                "tipo IN ("
                "'ACEPTAR', "
                "'OBSERVAR', "
                "'RECHAZAR'"
                ")"
            ),
            name="ck_oc_respuesta_tipo",
        ),
    )

    id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True,
    )

    orden_compra_id: Mapped[int] = mapped_column(
        ForeignKey(
            "ordenes_compra.id",
            ondelete="RESTRICT",
        ),
        nullable=False,
        unique=True,
    )

    proveedor_id: Mapped[int] = mapped_column(
        ForeignKey(
            "proveedores.id",
            ondelete="RESTRICT",
        ),
        nullable=False,
        index=True,
    )

    usuario_id: Mapped[int | None] = mapped_column(
        ForeignKey(
            "usuarios.id",
            ondelete="SET NULL",
        ),
        nullable=True,
        index=True,
    )

    tipo: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
    )

    comentario: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    propuesta: Mapped[
        dict[str, Any] | None
    ] = mapped_column(
        JSONB,
        nullable=True,
    )

    creado_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
