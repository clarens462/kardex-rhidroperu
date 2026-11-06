from datetime import date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    Boolean,
    BigInteger,
    text,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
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


class OrdenCompra(Base):
    __tablename__ = "ordenes_compra"

    tenant_id: Mapped[int] = mapped_column(BigInteger, ForeignKey('tenants.id', ondelete='RESTRICT'), nullable=False, index=True, server_default=text("NULLIF(current_setting('kardex.tenant_id',true),'')::bigint"))

    __table_args__ = (
        ForeignKeyConstraint(['empresa_compradora_id', 'tenant_id'], ['empresas_gestionadas.id', 'empresas_gestionadas.tenant_id'], name='fk_oc_compradora_tenant', ondelete='RESTRICT'),
        UniqueConstraint(
            "tenant_id",
            "codigo",
            "version",
            name="uq_orden_compra_codigo_version",
        ),
        UniqueConstraint(
            "cotizacion_id",
            "version",
            name="uq_orden_compra_cotizacion_version",
        ),
        CheckConstraint(
            "version >= 1",
            name="ck_orden_compra_version",
        ),
        CheckConstraint(
            "correlativo >= 1",
            name="ck_orden_compra_correlativo",
        ),
        CheckConstraint(
            "mes BETWEEN 1 AND 12",
            name="ck_orden_compra_mes",
        ),
        CheckConstraint(
            "igv_porcentaje >= 0 AND igv_porcentaje <= 100",
            name="ck_orden_compra_igv",
        ),
        CheckConstraint(
            "subtotal >= 0 AND igv_monto >= 0 AND total >= 0",
            name="ck_orden_compra_montos",
        ),
        CheckConstraint(
            (
                "estado IN ("
                "'BORRADOR', "
                "'PENDIENTE_APROBACION', "
                "'APROBADA', "
                "'ENVIADA_PROVEEDOR', "
                "'VISTA_PROVEEDOR', "
                "'OBSERVADA_PROVEEDOR', "
                "'ACEPTADA_PROVEEDOR', "
                "'RECHAZADA_PROVEEDOR', "
                "'CANCELADA', "
                "'CERRADA'"
                ")"
            ),
            name="ck_orden_compra_estado",
        ),
    )

    empresa_compradora_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    comprador_razon_social_snapshot: Mapped[str | None] = mapped_column(String(250), nullable=True)
    comprador_ruc_snapshot: Mapped[str | None] = mapped_column(String(11), nullable=True)
    comprador_domicilio_snapshot: Mapped[str | None] = mapped_column(String(300), nullable=True)
    comprador_direccion_documentos_snapshot: Mapped[str | None] = mapped_column(String(300), nullable=True)

    id: Mapped[int] = mapped_column(primary_key=True)

    codigo: Mapped[str] = mapped_column(
        String(60),
        nullable=False,
        index=True,
    )

    anio: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        index=True,
    )

    mes: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        index=True,
    )

    correlativo: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        index=True,
    )

    version: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=1,
        server_default="1",
    )

    es_actual: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        server_default="true",
        index=True,
    )

    orden_origen_id: Mapped[int | None] = mapped_column(
        ForeignKey(
            "ordenes_compra.id",
            ondelete="RESTRICT",
        ),
        nullable=True,
        index=True,
    )

    requerimiento_id: Mapped[int] = mapped_column(
        ForeignKey(
            "requerimientos.id",
            ondelete="RESTRICT",
        ),
        nullable=False,
        index=True,
    )

    cotizacion_id: Mapped[int] = mapped_column(
        ForeignKey(
            "cotizaciones.id",
            ondelete="RESTRICT",
        ),
        nullable=False,
        index=True,
    )

    proveedor_id: Mapped[int] = mapped_column(
        ForeignKey(
            "proveedores.id",
            ondelete="RESTRICT",
        ),
        nullable=False,
        index=True,
    )

    proyecto_id: Mapped[int | None] = mapped_column(
        ForeignKey(
            "proyectos.id",
            ondelete="SET NULL",
        ),
        nullable=True,
        index=True,
    )

    almacen_destino_id: Mapped[int] = mapped_column(
        ForeignKey(
            "almacenes.id",
            ondelete="RESTRICT",
        ),
        nullable=False,
        index=True,
    )

    fecha_emision: Mapped[date] = mapped_column(
        Date,
        nullable=False,
        index=True,
    )

    moneda: Mapped[str] = mapped_column(
        String(3),
        nullable=False,
    )

    proveedor_razon_social_snapshot: Mapped[str] = mapped_column(
        String(200),
        nullable=False,
    )

    proveedor_ruc_snapshot: Mapped[str | None] = mapped_column(
        String(11),
        nullable=True,
    )

    cotizacion_numero_snapshot: Mapped[str | None] = mapped_column(
        String(80),
        nullable=True,
    )

    proyecto_nombre_snapshot: Mapped[str | None] = mapped_column(
        String(200),
        nullable=True,
    )

    datos_pdf: Mapped[dict[str, Any]] = mapped_column(
        JSONB,
        nullable=False,
        default=dict,
        server_default="{}",
    )

    subtotal: Mapped[Decimal] = mapped_column(
        Numeric(18, 2),
        nullable=False,
        default=Decimal("0"),
        server_default="0",
    )

    igv_porcentaje: Mapped[Decimal] = mapped_column(
        Numeric(7, 4),
        nullable=False,
        default=Decimal("18.0000"),
        server_default="18.0000",
    )

    igv_monto: Mapped[Decimal] = mapped_column(
        Numeric(18, 2),
        nullable=False,
        default=Decimal("0"),
        server_default="0",
    )

    total: Mapped[Decimal] = mapped_column(
        Numeric(18, 2),
        nullable=False,
        default=Decimal("0"),
        server_default="0",
    )

    condiciones_generales: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    condiciones_pago: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    plazo_entrega: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    garantia: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    lugar_entrega: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    observacion: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    estado: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
        default="BORRADOR",
        server_default="BORRADOR",
        index=True,
    )

    creado_por_id: Mapped[int | None] = mapped_column(
        ForeignKey(
            "usuarios.id",
            ondelete="SET NULL",
        ),
        nullable=True,
        index=True,
    )

    aprobado_por_id: Mapped[int | None] = mapped_column(
        ForeignKey(
            "usuarios.id",
            ondelete="SET NULL",
        ),
        nullable=True,
        index=True,
    )

    aprobado_en: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    enviado_proveedor_por_id: Mapped[int | None] = mapped_column(
        ForeignKey(
            "usuarios.id",
            ondelete="SET NULL",
        ),
        nullable=True,
        index=True,
    )

    enviado_proveedor_en: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    visto_proveedor_en: Mapped[datetime | None] = mapped_column(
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


class OrdenCompraDetalle(Base):
    __tablename__ = "orden_compra_detalles"

    __table_args__ = (
        UniqueConstraint(
            "orden_compra_id",
            "cotizacion_detalle_id",
            name="uq_oc_det_cot_det",
        ),
        CheckConstraint(
            "item_numero >= 1",
            name="ck_oc_det_item",
        ),
        CheckConstraint(
            "cantidad > 0",
            name="ck_oc_det_cantidad",
        ),
        CheckConstraint(
            "precio_unitario >= 0 AND subtotal >= 0",
            name="ck_oc_det_montos",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)

    orden_compra_id: Mapped[int] = mapped_column(
        ForeignKey(
            "ordenes_compra.id",
            ondelete="RESTRICT",
        ),
        nullable=False,
        index=True,
    )

    cotizacion_detalle_id: Mapped[int] = mapped_column(
        ForeignKey(
            "cotizacion_detalles.id",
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

    item_numero: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )

    descripcion_snapshot: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )

    unidad_snapshot: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
    )

    cantidad_cotizada_snapshot: Mapped[Decimal] = mapped_column(
        Numeric(18, 4),
        nullable=False,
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
