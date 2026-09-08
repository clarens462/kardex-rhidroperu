from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    Date,
    DateTime,
    ForeignKey,
    Numeric,
    String,
    Text,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base


class Movimiento(Base):
    __tablename__ = "movimientos"

    id: Mapped[int] = mapped_column(
        primary_key=True
    )

    tipo: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
        index=True,
    )

    fecha: Mapped[date] = mapped_column(
        Date,
        nullable=False,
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

    proyecto_id: Mapped[int | None] = mapped_column(
        ForeignKey(
            "proyectos.id",
            ondelete="RESTRICT",
        ),
        nullable=True,
        index=True,
    )

    proveedor_id: Mapped[int | None] = mapped_column(
        ForeignKey(
            "proveedores.id",
            ondelete="RESTRICT",
        ),
        nullable=True,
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

    tipo_documento: Mapped[str | None] = mapped_column(
        String(30),
        nullable=True,
    )

    numero_documento: Mapped[str | None] = mapped_column(
        String(60),
        nullable=True,
        index=True,
    )

    observacion: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    motivo: Mapped[str | None] = mapped_column(
    Text,
    nullable=True,
    )

    estado: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
        default="CONFIRMADO",
        server_default="CONFIRMADO",
        index=True,
    )

    origen: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
        default="SISTEMA",
        server_default="SISTEMA",
    )

    usuario_legacy: Mapped[str | None] = mapped_column(
        String(150),
        nullable=True,
    )

    fecha_registro_legacy: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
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


class MovimientoDetalle(Base):
    __tablename__ = "movimiento_detalles"

    id: Mapped[int] = mapped_column(
        primary_key=True
    )

    movimiento_id: Mapped[int] = mapped_column(
        ForeignKey(
            "movimientos.id",
            ondelete="RESTRICT",
        ),
        nullable=False,
        index=True,
    )

    legacy_id: Mapped[str | None] = mapped_column(
        String(60),
        nullable=True,
        unique=True,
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
    )

    descripcion_snapshot: Mapped[str] = mapped_column(
        String(300),
        nullable=False,
    )

    marca_snapshot: Mapped[str | None] = mapped_column(
        String(100),
        nullable=True,
    )

    unidad_snapshot: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
    )

    costo_unitario: Mapped[Decimal | None] = mapped_column(
        Numeric(18, 6),
        nullable=True,
    )

    costo_total: Mapped[Decimal | None] = mapped_column(
        Numeric(18, 4),
        nullable=True,
    )

    metodo_valorizacion: Mapped[str | None] = mapped_column(
        String(50),
        nullable=True,
    )

    id_lote_legacy: Mapped[str | None] = mapped_column(
        String(80),
        nullable=True,
    )

    cantidad_neta_legacy: Mapped[Decimal | None] = mapped_column(
        Numeric(18, 4),
        nullable=True,
    )

    usuario_legacy: Mapped[str | None] = mapped_column(
        String(150),
        nullable=True,
    )

    fecha_registro_legacy: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    observacion_legacy: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    creado_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )