from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Numeric,
    String,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base


class Lote(Base):
    __tablename__ = "lotes"

    __table_args__ = (
        CheckConstraint(
            "cantidad_inicial >= 0",
            name="ck_lotes_cantidad_inicial",
        ),
        CheckConstraint(
            "cantidad_disponible >= 0",
            name="ck_lotes_cantidad_disponible",
        ),
        CheckConstraint(
            "cantidad_disponible <= cantidad_inicial",
            name="ck_lotes_disponible_no_supera_inicial",
        ),
    )

    id: Mapped[int] = mapped_column(
        primary_key=True
    )

    legacy_id: Mapped[str | None] = mapped_column(
        String(80),
        unique=True,
        nullable=True,
        index=True,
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

    movimiento_detalle_origen_id: Mapped[int | None] = mapped_column(
        ForeignKey(
            "movimiento_detalles.id",
            ondelete="RESTRICT",
        ),
        nullable=True,
        index=True,
    )

    fecha_entrada: Mapped[date] = mapped_column(
        Date,
        nullable=False,
        index=True,
    )

    tipo_entrada: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
        index=True,
    )

    documento_legacy: Mapped[str | None] = mapped_column(
        String(80),
        nullable=True,
    )

    referencia_legacy: Mapped[str | None] = mapped_column(
        String(200),
        nullable=True,
    )

    cantidad_inicial: Mapped[Decimal] = mapped_column(
        Numeric(18, 4),
        nullable=False,
    )

    cantidad_disponible: Mapped[Decimal] = mapped_column(
        Numeric(18, 4),
        nullable=False,
    )

    costo_unitario: Mapped[Decimal] = mapped_column(
        Numeric(18, 6),
        nullable=False,
    )

    creado_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )