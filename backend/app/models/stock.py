from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Numeric,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base


class StockAlmacen(Base):
    __tablename__ = "stock_almacen"

    __table_args__ = (
        UniqueConstraint(
            "almacen_id",
            "producto_id",
            name="uq_stock_almacen_producto",
        ),
        CheckConstraint(
            "cantidad >= 0",
            name="ck_stock_cantidad",
        ),
        CheckConstraint(
            "reservado >= 0",
            name="ck_stock_reservado",
        ),
        CheckConstraint(
            "reservado <= cantidad",
            name="ck_stock_reservado_no_supera_cantidad",
        ),
        CheckConstraint(
            "stock_minimo >= 0",
            name="ck_stock_minimo",
        ),
    )

    id: Mapped[int] = mapped_column(
        primary_key=True
    )

    almacen_id: Mapped[int] = mapped_column(
        ForeignKey(
            "almacenes.id",
            ondelete="RESTRICT",
        ),
        nullable=False,
        index=True,
    )

    producto_id: Mapped[int] = mapped_column(
        ForeignKey(
            "productos.id",
            ondelete="RESTRICT",
        ),
        nullable=False,
        index=True,
    )

    cantidad: Mapped[Decimal] = mapped_column(
        Numeric(18, 4),
        nullable=False,
        default=0,
        server_default="0",
    )

    reservado: Mapped[Decimal] = mapped_column(
        Numeric(18, 4),
        nullable=False,
        default=0,
        server_default="0",
    )

    stock_minimo: Mapped[Decimal] = mapped_column(
        Numeric(18, 4),
        nullable=False,
        default=0,
        server_default="0",
    )

    actualizado_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )