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

from sqlalchemy.orm import (
    Mapped,
    mapped_column,
)

from app.database.base import Base


class ReposicionHSE(Base):
    __tablename__ = "reposiciones_hse"

    __table_args__ = (
        UniqueConstraint(
            "inspeccion_detalle_id",
            "movimiento_detalle_id",
            name=(
                "uq_reposicion_hse_"
                "inspeccion_movimiento_detalle"
            ),
        ),
        CheckConstraint(
            "cantidad_repuesta > 0",
            name=(
                "ck_reposicion_hse_"
                "cantidad_positiva"
            ),
        ),
    )

    id: Mapped[int] = mapped_column(
        primary_key=True,
    )

    # -----------------------------------------------------
    # NECESIDAD QUE ORIGINO LA REPOSICION
    # -----------------------------------------------------

    inspeccion_detalle_id: Mapped[
        int
    ] = mapped_column(
        ForeignKey(
            "inspeccion_hse_detalles.id",
            ondelete="RESTRICT",
        ),
        nullable=False,
        index=True,
    )

    # -----------------------------------------------------
    # SALIDA REAL DE INVENTARIO
    #
    # El MovimientoDetalle permite llegar a:
    #
    # Movimiento
    #   → almacen HSE-BOT / HSE-KIT
    #
    # ConsumoFIFO
    #   → lotes realmente consumidos
    #
    # y conserva valorizacion/costos.
    # -----------------------------------------------------

    movimiento_detalle_id: Mapped[
        int
    ] = mapped_column(
        ForeignKey(
            "movimiento_detalles.id",
            ondelete="RESTRICT",
        ),
        nullable=False,
        index=True,
    )

    cantidad_repuesta: Mapped[
        Decimal
    ] = mapped_column(
        Numeric(18, 4),
        nullable=False,
    )

    usuario_id: Mapped[
        int | None
    ] = mapped_column(
        ForeignKey(
            "usuarios.id",
            ondelete="SET NULL",
        ),
        nullable=True,
        index=True,
    )

    creado_en: Mapped[
        datetime
    ] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )