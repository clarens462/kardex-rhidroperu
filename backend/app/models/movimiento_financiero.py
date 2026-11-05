from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    BigInteger,
    text,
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
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base


class MovimientoFinanciero(Base):
    __tablename__ = "movimientos_financieros"

    tenant_id: Mapped[int] = mapped_column(BigInteger, ForeignKey('tenants.id', ondelete='RESTRICT'), nullable=False, index=True, server_default=text("NULLIF(current_setting('kardex.tenant_id',true),'')::bigint"))

    __table_args__ = (
        CheckConstraint(
            "tipo IN ('INGRESO', 'SALIDA')",
            name="ck_mov_fin_tipo",
        ),
        CheckConstraint(
            "tipo_tercero IN ("
            "'CLIENTE', "
            "'PROVEEDOR', "
            "'BENEFICIARIO', "
            "'OTRO'"
            ")",
            name="ck_mov_fin_tipo_tercero",
        ),
        CheckConstraint(
            "moneda IN ('PEN', 'USD')",
            name="ck_mov_fin_moneda",
        ),
        CheckConstraint(
            "monto > 0",
            name="ck_mov_fin_monto",
        ),
        CheckConstraint(
            "estado IN ('ACTIVO', 'ANULADO')",
            name="ck_mov_fin_estado",
        ),
        UniqueConstraint(
            "compra_movimiento_id",
            name="uq_mov_fin_compra_movimiento",
        ),
    )

    id: Mapped[int] = mapped_column(
        primary_key=True,
    )

    tipo: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        index=True,
    )

    fecha: Mapped[date] = mapped_column(
        Date,
        nullable=False,
        index=True,
    )

    categoria: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
        index=True,
    )

    descripcion: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )

    tipo_tercero: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        index=True,
    )

    tercero_nombre: Mapped[str] = mapped_column(
        String(200),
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

    medio_pago: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        index=True,
    )

    numero_documento: Mapped[str | None] = mapped_column(
        String(100),
        nullable=True,
        index=True,
    )

    numero_operacion: Mapped[str | None] = mapped_column(
        String(100),
        nullable=True,
        index=True,
    )

    moneda: Mapped[str] = mapped_column(
        String(3),
        nullable=False,
        default="PEN",
        server_default="PEN",
    )

    monto: Mapped[Decimal] = mapped_column(
        Numeric(18, 2),
        nullable=False,
    )

    observacion: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    cotizacion_id: Mapped[int | None] = mapped_column(
        ForeignKey(
            "cotizaciones.id",
            ondelete="RESTRICT",
        ),
        nullable=True,
        index=True,
    )

    orden_compra_id: Mapped[int | None] = mapped_column(
        ForeignKey(
            "ordenes_compra.id",
            ondelete="RESTRICT",
        ),
        nullable=True,
        index=True,
    )

    compra_movimiento_id: Mapped[int | None] = mapped_column(
        ForeignKey(
            "movimientos.id",
            ondelete="RESTRICT",
        ),
        nullable=True,
        index=True,
    )

    estado: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default="ACTIVO",
        server_default="ACTIVO",
        index=True,
    )

    usuario_registro_id: Mapped[int | None] = mapped_column(
        ForeignKey(
            "usuarios.id",
            ondelete="SET NULL",
        ),
        nullable=True,
        index=True,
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


class MovimientoFinancieroArchivo(Base):
    __tablename__ = "movimiento_financiero_archivos"

    __table_args__ = (
        UniqueConstraint(
            "movimiento_financiero_id",
            "version",
            name="uq_mov_fin_archivo_version",
        ),
        CheckConstraint(
            "tamano_bytes > 0",
            name="ck_mov_fin_archivo_tamano",
        ),
    )

    id: Mapped[int] = mapped_column(
        primary_key=True,
    )

    movimiento_financiero_id: Mapped[int] = mapped_column(
        ForeignKey(
            "movimientos_financieros.id",
            ondelete="RESTRICT",
        ),
        nullable=False,
        index=True,
    )

    nombre_original: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
    )

    nombre_guardado: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
    )

    ruta_relativa: Mapped[str] = mapped_column(
        String(500),
        nullable=False,
    )

    mime_type: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
    )

    tamano_bytes: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )

    hash_sha256: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
        index=True,
    )

    version: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=1,
        server_default="1",
    )

    activo: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        server_default="true",
        index=True,
    )

    usuario_subida_id: Mapped[int | None] = mapped_column(
        ForeignKey(
            "usuarios.id",
            ondelete="SET NULL",
        ),
        nullable=True,
        index=True,
    )

    observacion: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    fecha_subida: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

class MovimientoFinancieroDetalle(Base):
    __tablename__ = "movimiento_financiero_detalles"

    __table_args__ = (
        UniqueConstraint(
            "movimiento_financiero_id",
            "cotizacion_detalle_id",
            name="uq_mov_fin_detalle_cotizacion_detalle",
        ),
        CheckConstraint(
            "cantidad > 0",
            name="ck_mov_fin_detalle_cantidad",
        ),
        CheckConstraint(
            "precio_unitario >= 0",
            name="ck_mov_fin_detalle_precio",
        ),
        CheckConstraint(
            "subtotal >= 0",
            name="ck_mov_fin_detalle_subtotal",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)

    movimiento_financiero_id: Mapped[int] = mapped_column(
        ForeignKey("movimientos_financieros.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )

    cotizacion_detalle_id: Mapped[int] = mapped_column(
        ForeignKey("cotizacion_detalles.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )

    producto_id: Mapped[int] = mapped_column(
        ForeignKey("productos.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )

    cantidad: Mapped[Decimal] = mapped_column(
        Numeric(18, 4),
        nullable=False,
    )

    precio_unitario: Mapped[Decimal] = mapped_column(
        Numeric(18, 6),
        nullable=False,
    )

    subtotal: Mapped[Decimal] = mapped_column(
        Numeric(18, 2),
        nullable=False,
    )

    creado_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
