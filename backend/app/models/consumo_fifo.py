from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    DateTime,
    ForeignKey,
    Numeric,
    String,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base


class ConsumoFIFO(Base):
    __tablename__ = "consumos_fifo"

    id: Mapped[int] = mapped_column(
        primary_key=True
    )

    legacy_id: Mapped[str | None] = mapped_column(
        String(80),
        unique=True,
        nullable=True,
        index=True,
    )

    movimiento_detalle_id: Mapped[int] = mapped_column(
        ForeignKey(
            "movimiento_detalles.id",
            ondelete="RESTRICT",
        ),
        nullable=False,
        index=True,
    )

    lote_id: Mapped[int] = mapped_column(
        ForeignKey(
            "lotes.id",
            ondelete="RESTRICT",
        ),
        nullable=False,
        index=True,
    )

    cantidad_consumida: Mapped[Decimal] = mapped_column(
        Numeric(18, 4),
        nullable=False,
    )

    costo_unitario_real: Mapped[Decimal] = mapped_column(
        Numeric(18, 6),
        nullable=False,
    )

    costo_total_real: Mapped[Decimal] = mapped_column(
        Numeric(18, 4),
        nullable=False,
    )

    metodo: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
        default="FIFO",
        server_default="FIFO",
    )

    creado_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )