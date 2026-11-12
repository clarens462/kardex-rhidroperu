from sqlalchemy import Boolean, false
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


class AreaRequerimiento(Base):
    __tablename__ = "areas_requerimiento"
    __table_args__ = (UniqueConstraint("tenant_id","codigo",name="uq_area_requerimiento_tenant_codigo"),)

    tenant_id: Mapped[int] = mapped_column(BigInteger, ForeignKey('tenants.id', ondelete='RESTRICT'), nullable=False, index=True, server_default=text("NULLIF(current_setting('kardex.tenant_id',true),'')::bigint"))

    id: Mapped[int] = mapped_column(
        primary_key=True,
    )

    codigo: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
        unique=False,
        index=True,
    )

    nombre: Mapped[str] = mapped_column(
        String(120),
        nullable=False,
    )

    habilitada: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default="false",
        index=True,
    )

    # UAT-010: vínculo manual 1:1 con el área de la empresa (FK compuesta con la organización e índice único parcial en la base,
    # c0d1e2f3a4b5). Nulo en las configuraciones anteriores hasta que un administrador las vincule.
    area_organizacional_id: Mapped[int | None] = mapped_column(
        BigInteger,
        nullable=True,
    )

    # UAT-010B: «Solo usuarios de esta área». Apagada por defecto (comportamiento histórico); encendida exige el vínculo con un área
    # (CHECK ck_areas_req_solo_area_vinculada, d1e2f3a4b5c6). La aplica crear_requerimiento con la fila bloqueada.
    solo_usuarios_area: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default="false",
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


class AreaRequerimientoAlmacen(Base):
    __tablename__ = "areas_requerimiento_almacenes"

    __table_args__ = (
        UniqueConstraint(
            "area_requerimiento_id",
            "almacen_id",
            name="uq_area_req_almacen",
        ),
    )

    id: Mapped[int] = mapped_column(
        primary_key=True,
    )

    area_requerimiento_id: Mapped[int] = mapped_column(
        ForeignKey(
            "areas_requerimiento.id",
            ondelete="RESTRICT",
        ),
        nullable=False,
        index=True,
    )

    catalogo_abierto: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default=false(),
    )

    almacen_id: Mapped[int] = mapped_column(
        ForeignKey(
            "almacenes.id",
            ondelete="RESTRICT",
        ),
        nullable=False,
        index=True,
    )

    activo: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        server_default="true",
    )


class CatalogoRequerimientoProducto(Base):
    __tablename__ = "catalogo_requerimiento_productos"

    __table_args__ = (
        UniqueConstraint(
            "area_requerimiento_id",
            "almacen_id",
            "producto_id",
            name="uq_catalogo_req_producto",
        ),
    )

    id: Mapped[int] = mapped_column(
        primary_key=True,
    )

    area_requerimiento_id: Mapped[int] = mapped_column(
        ForeignKey(
            "areas_requerimiento.id",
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

    producto_id: Mapped[int] = mapped_column(
        ForeignKey(
            "productos.id",
            ondelete="RESTRICT",
        ),
        nullable=False,
        index=True,
    )

    activo: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        server_default="true",
        index=True,
    )

    creado_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )


class Requerimiento(Base):
    __tablename__ = "requerimientos"

    tenant_id: Mapped[int] = mapped_column(BigInteger, ForeignKey('tenants.id', ondelete='RESTRICT'), nullable=False, index=True, server_default=text("NULLIF(current_setting('kardex.tenant_id',true),'')::bigint"))

    __table_args__ = (
        CheckConstraint(
            "estado_actual IN ("
            "'BORRADOR', "
            "'ENVIADO', "
            "'EN_COTIZACION', "
            "'PENDIENTE_APROBACION', "
            "'APROBADO_PAGO', "
            "'PAGADO', "
            "'COMPRA_REGISTRADA', "
            "'CERRADO', "
            "'OBSERVADO', "
            "'RECHAZADO', "
            "'CANCELADO'"
            ")",
            name="ck_requerimiento_estado",
        ),
        UniqueConstraint("tenant_id","codigo",name="uq_requerimiento_tenant_codigo"),
    )

    id: Mapped[int] = mapped_column(
        primary_key=True,
    )

    codigo: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
        unique=False,
        index=True,
    )

    area_requerimiento_id: Mapped[int] = mapped_column(
        ForeignKey(
            "areas_requerimiento.id",
            ondelete="RESTRICT",
        ),
        nullable=False,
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

    proyecto_id: Mapped[int | None] = mapped_column(
        ForeignKey(
            "proyectos.id",
            ondelete="SET NULL",
        ),
        nullable=True,
        index=True,
    )

    solicitante_usuario_id: Mapped[int | None] = mapped_column(
        ForeignKey(
            "usuarios.id",
            ondelete="SET NULL",
        ),
        nullable=True,
        index=True,
    )

    fecha: Mapped[date] = mapped_column(
        Date,
        nullable=False,
        index=True,
    )

    obra_frente: Mapped[str | None] = mapped_column(
        String(200),
        nullable=True,
    )

    observacion: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    estado_actual: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
        default="BORRADOR",
        server_default="BORRADOR",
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


class RequerimientoDetalle(Base):
    __tablename__ = "requerimiento_detalles"

    __table_args__ = (
        CheckConstraint(
            "cantidad > 0",
            name="ck_req_det_cantidad",
        ),
    )

    id: Mapped[int] = mapped_column(
        primary_key=True,
    )

    requerimiento_id: Mapped[int] = mapped_column(
        ForeignKey(
            "requerimientos.id",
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

    observacion: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    creado_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )


class RequerimientoEvento(Base):
    __tablename__ = "requerimiento_eventos"

    id: Mapped[int] = mapped_column(
        primary_key=True,
    )

    requerimiento_id: Mapped[int] = mapped_column(
        ForeignKey(
            "requerimientos.id",
            ondelete="RESTRICT",
        ),
        nullable=False,
        index=True,
    )

    tipo_evento: Mapped[str] = mapped_column(
        String(40),
        nullable=False,
        index=True,
    )

    estado_anterior: Mapped[str | None] = mapped_column(
        String(30),
        nullable=True,
    )

    estado_nuevo: Mapped[str | None] = mapped_column(
        String(30),
        nullable=True,
    )

    usuario_id: Mapped[int | None] = mapped_column(
        ForeignKey(
            "usuarios.id",
            ondelete="SET NULL",
        ),
        nullable=True,
        index=True,
    )

    comentario: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    entidad_tipo: Mapped[str | None] = mapped_column(
        String(40),
        nullable=True,
    )

    entidad_id: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True,
    )

    creado_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        index=True,
    )


class Cotizacion(Base):
    __tablename__ = "cotizaciones"

    __table_args__ = (
        CheckConstraint(
            "prioridad IN ("
            "'NORMAL', "
            "'IMPORTANTE', "
            "'URGENTE'"
            ")",
            name="ck_cotizacion_prioridad",
        ),
        CheckConstraint(
            "estado IN ("
            "'REGISTRADA', "
            "'PENDIENTE_REVISION', "
            "'APROBADA_PAGO', "
            "'OBSERVADA', "
            "'RECHAZADA', "
            "'PAGADA', "
            "'VENCIDA', "
            "'CANCELADA'"
            ")",
            name="ck_cotizacion_estado",
        ),
        CheckConstraint(
            "importe_total >= 0",
            name="ck_cotizacion_total",
        ),
        UniqueConstraint(
            "proveedor_id",
            "numero",
            name="uq_cotizacion_proveedor_numero",
        ),
    )

    id: Mapped[int] = mapped_column(
        primary_key=True,
    )

    requerimiento_id: Mapped[int] = mapped_column(
        ForeignKey(
            "requerimientos.id",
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

    numero: Mapped[str | None] = mapped_column(
        String(80),
        nullable=True,
        index=True,
    )

    fecha: Mapped[date] = mapped_column(
        Date,
        nullable=False,
        index=True,
    )

    moneda: Mapped[str] = mapped_column(
        String(3),
        nullable=False,
        default="PEN",
        server_default="PEN",
    )

    importe_total: Mapped[Decimal] = mapped_column(
        Numeric(18, 2),
        nullable=False,
        default=Decimal("0"),
        server_default="0",
    )

    prioridad: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default="NORMAL",
        server_default="NORMAL",
        index=True,
    )

    motivo_prioridad: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    estado: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
        default="REGISTRADA",
        server_default="REGISTRADA",
        index=True,
    )

    usuario_cotizador_id: Mapped[int | None] = mapped_column(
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


class CotizacionDetalle(Base):
    __tablename__ = "cotizacion_detalles"

    __table_args__ = (
        UniqueConstraint(
            "cotizacion_id",
            "requerimiento_detalle_id",
            name="uq_cot_det_req_det",
        ),
        CheckConstraint(
            "cantidad > 0",
            name="ck_cot_det_cantidad",
        ),
        CheckConstraint(
            "precio_unitario >= 0",
            name="ck_cot_det_precio",
        ),
        CheckConstraint(
            "subtotal >= 0",
            name="ck_cot_det_subtotal",
        ),
    )

    id: Mapped[int] = mapped_column(
        primary_key=True,
    )

    cotizacion_id: Mapped[int] = mapped_column(
        ForeignKey(
            "cotizaciones.id",
            ondelete="RESTRICT",
        ),
        nullable=False,
        index=True,
    )

    requerimiento_detalle_id: Mapped[int] = mapped_column(
        ForeignKey(
            "requerimiento_detalles.id",
            ondelete="RESTRICT",
        ),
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


class CotizacionArchivo(Base):
    __tablename__ = "cotizacion_archivos"

    __table_args__ = (
        UniqueConstraint(
            "cotizacion_id",
            "version",
            name="uq_cot_archivo_version",
        ),
        CheckConstraint(
            "tamano_bytes > 0",
            name="ck_cot_archivo_tamano",
        ),
    )

    id: Mapped[int] = mapped_column(
        primary_key=True,
    )

    cotizacion_id: Mapped[int] = mapped_column(
        ForeignKey(
            "cotizaciones.id",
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

