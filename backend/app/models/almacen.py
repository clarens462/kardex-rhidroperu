from datetime import datetime

from sqlalchemy import BigInteger, Boolean, CheckConstraint, DateTime, ForeignKey, Index, String, func, text
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base


class Almacen(Base):
    __tablename__ = "almacenes"
    __table_args__ = (Index('uq_almacenes_tenant_codigo','tenant_id','codigo',unique=True),
        CheckConstraint("ubigeo IS NULL OR ubigeo ~ '^[0-9]{6}$'", name='ck_almacenes_ubigeo_formato'),
        CheckConstraint('(direccion IS NULL) = (ubigeo IS NULL)', name='ck_almacenes_ubicacion_completa'),
        CheckConstraint("codigo_establecimiento_sunat IS NULL OR codigo_establecimiento_sunat ~ '^[0-9]{4}$'", name='ck_almacenes_establecimiento_sunat'))

    tenant_id: Mapped[int] = mapped_column(BigInteger, ForeignKey('tenants.id',name='fk_almacenes_tenant',ondelete='RESTRICT'), nullable=False,index=True,
        server_default=text("NULLIF(current_setting('kardex.tenant_id',true),'')::bigint"))

    id: Mapped[int] = mapped_column(primary_key=True)

    codigo: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
    )

    nombre: Mapped[str] = mapped_column(
        String(150),
        nullable=False,
    )

    # Physical location (optional for legacy rows). Department/province/district derive from the INEI ubigeo.
    direccion: Mapped[str | None] = mapped_column(String(250), nullable=True)
    ubigeo: Mapped[str | None] = mapped_column(String(6), nullable=True)
    # SUNAT annex establishment code (4 digits, e.g. 0000 fiscal address); only where an operation requires it.
    codigo_establecimiento_sunat: Mapped[str | None] = mapped_column(String(4), nullable=True)

    rol_operativo: Mapped[str | None] = mapped_column(String(20), nullable=True)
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
