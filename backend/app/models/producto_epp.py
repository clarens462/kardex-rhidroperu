from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    DateTime,
    ForeignKey,
    Numeric,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import (
    Mapped,
    mapped_column,
)

from app.database.base import Base


class ProductoEPP(Base):
    __tablename__ = "productos_epp"

    __table_args__ = (
        UniqueConstraint(
            "producto_id",
            name="uq_productos_epp_producto",
        ),
    )

    id: Mapped[int] = mapped_column(
        primary_key=True,
    )

    producto_id: Mapped[int] = mapped_column(
        ForeignKey(
            "productos.id",
            ondelete="RESTRICT",
        ),
        nullable=False,
        index=True,
    )

    tipo_epp_id: Mapped[int] = mapped_column(
        ForeignKey(
            "tipos_epp.id",
            ondelete="RESTRICT",
        ),
        nullable=False,
        index=True,
    )

    talla: Mapped[str | None] = mapped_column(
        String(30),
        nullable=True,
        index=True,
    )

    stock_minimo: Mapped[Decimal] = mapped_column(
        Numeric(18, 4),
        nullable=False,
        default=0,
        server_default="0",
    )

    activo: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        server_default="true",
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