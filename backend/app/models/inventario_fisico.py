from datetime import date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base


class InventarioFisico(Base):
    __tablename__ = "inventarios_fisicos"

    __table_args__ = (
        CheckConstraint(
            (
                "estado IN ("
                "'BORRADOR', "
                "'EN_CONTEO', "
                "'EN_REVISION', "
                "'CERRADO', "
                "'CANCELADO'"
                ")"
            ),
            name="ck_inventarios_fisicos_estado",
        ),
    )

    id: Mapped[int] = mapped_column(
        primary_key=True,
    )

    codigo: Mapped[str] = mapped_column(
        String(30),
        unique=True,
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

    estado: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default="BORRADOR",
        server_default="BORRADOR",
        index=True,
    )

    creado_por_id: Mapped[int] = mapped_column(
        ForeignKey(
            "usuarios.id",
            ondelete="RESTRICT",
        ),
        nullable=False,
        index=True,
    )

    iniciado_por_id: Mapped[int | None] = mapped_column(
        ForeignKey(
            "usuarios.id",
            ondelete="RESTRICT",
        ),
        nullable=True,
    )

    cerrado_por_id: Mapped[int | None] = mapped_column(
        ForeignKey(
            "usuarios.id",
            ondelete="RESTRICT",
        ),
        nullable=True,
    )

    iniciado_en: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    cerrado_en: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    fecha_ajuste: Mapped[date] = mapped_column(
        Date,
        nullable=False,
    )

    responsable_nombre: Mapped[str] = mapped_column(
        String(150),
        nullable=False,
    )

    observacion: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    movimiento_ajuste_positivo_id: Mapped[int | None] = (
        mapped_column(
            ForeignKey(
                "movimientos.id",
                ondelete="SET NULL",
            ),
            nullable=True,
            unique=True,
        )
    )

    movimiento_ajuste_negativo_id: Mapped[int | None] = (
        mapped_column(
            ForeignKey(
                "movimientos.id",
                ondelete="SET NULL",
            ),
            nullable=True,
            unique=True,
        )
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


class InventarioFisicoDetalle(Base):
    __tablename__ = "inventario_fisico_detalles"

    __table_args__ = (
        UniqueConstraint(
            "inventario_id",
            "producto_id",
            name="uq_invfis_detalle_inventario_producto",
        ),
        CheckConstraint(
            "stock_sistema >= 0",
            name="ck_invfis_detalle_stock_sistema",
        ),
        CheckConstraint(
            (
                "conteo_fisico IS NULL "
                "OR conteo_fisico >= 0"
            ),
            name="ck_invfis_detalle_conteo_fisico",
        ),
        CheckConstraint(
            (
                "resultado IN ("
                "'PENDIENTE', "
                "'SIN_CAMBIO', "
                "'AJUSTE_POSITIVO', "
                "'AJUSTE_NEGATIVO'"
                ")"
            ),
            name="ck_invfis_detalle_resultado",
        ),
    )

    id: Mapped[int] = mapped_column(
        primary_key=True,
    )

    inventario_id: Mapped[int] = mapped_column(
        ForeignKey(
            "inventarios_fisicos.id",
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

    codigo_snapshot: Mapped[str] = mapped_column(
        String(50),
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

    stock_sistema: Mapped[Decimal] = mapped_column(
        Numeric(18, 4),
        nullable=False,
    )

    conteo_fisico: Mapped[Decimal | None] = mapped_column(
        Numeric(18, 4),
        nullable=True,
    )

    diferencia: Mapped[Decimal | None] = mapped_column(
        Numeric(18, 4),
        nullable=True,
    )

    resultado: Mapped[str] = mapped_column(
        String(25),
        nullable=False,
        default="PENDIENTE",
        server_default="PENDIENTE",
        index=True,
    )

    observacion: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    contado_por_id: Mapped[int | None] = mapped_column(
        ForeignKey(
            "usuarios.id",
            ondelete="RESTRICT",
        ),
        nullable=True,
    )

    contado_en: Mapped[datetime | None] = mapped_column(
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


class OperacionPendienteInventario(Base):
    __tablename__ = "operaciones_pendientes_inventario"

    __table_args__ = (
        CheckConstraint(
            (
                "tipo IN ("
                "'COMPRA', "
                "'ENTREGA', "
                "'DEVOLUCION', "
                "'ENTREGA_EPP', 'REPOSICION_HSE'"
                ")"
            ),
            name="ck_op_pend_inv_tipo",
        ),
        CheckConstraint(
            (
                "estado IN ("
                "'PENDIENTE', "
                "'APLICANDO', "
                "'APLICADO', "
                "'ERROR', "
                "'CANCELADO'"
                ")"
            ),
            name="ck_op_pend_inv_estado",
        ),
        CheckConstraint(
            "intentos >= 0",
            name="ck_op_pend_inv_intentos",
        ),
    )

    id: Mapped[int] = mapped_column(
        primary_key=True,
    )

    inventario_id: Mapped[int] = mapped_column(
        ForeignKey(
            "inventarios_fisicos.id",
            ondelete="RESTRICT",
        ),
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

    tipo: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        index=True,
    )

    estado: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default="PENDIENTE",
        server_default="PENDIENTE",
        index=True,
    )

    fecha: Mapped[date] = mapped_column(
        Date,
        nullable=False,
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

    proyecto_id: Mapped[int | None] = mapped_column(
        ForeignKey(
            "proyectos.id",
            ondelete="RESTRICT",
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

    usuario_id: Mapped[int] = mapped_column(
        ForeignKey(
            "usuarios.id",
            ondelete="RESTRICT",
        ),
        nullable=False,
        index=True,
    )

    payload: Mapped[dict[str, Any]] = mapped_column(
        JSONB,
        nullable=False,
    )

    movimiento_id: Mapped[int | None] = mapped_column(
        ForeignKey(
            "movimientos.id",
            ondelete="SET NULL",
        ),
        nullable=True,
        unique=True,
    )

    intentos: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default="0",
    )

    error_detalle: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    aplicado_en: Mapped[datetime | None] = mapped_column(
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
