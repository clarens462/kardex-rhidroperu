from datetime import datetime

from sqlalchemy import BigInteger, CheckConstraint, DateTime, ForeignKey, ForeignKeyConstraint, Index, String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base


class Proyecto(Base):
    __tablename__ = "proyectos"
    __table_args__ = (
        UniqueConstraint('id', 'tenant_id', name='uq_proyectos_id_tenant'),
        UniqueConstraint('id', 'tenant_id', 'empresa_id', name='uq_proyectos_id_tenant_empresa'),
        ForeignKeyConstraint(['padre_id', 'tenant_id', 'empresa_id'], ['proyectos.id', 'proyectos.tenant_id', 'proyectos.empresa_id'], name='fk_proyectos_padre_tenant_empresa', ondelete='RESTRICT', onupdate='RESTRICT'),
        CheckConstraint("(tipo = 'PROYECTO' AND padre_id IS NULL) OR (tipo IN ('TORRE','FRENTE','ETAPA') AND padre_id IS NOT NULL AND empresa_id IS NOT NULL AND padre_id <> id)", name='ck_proyectos_jerarquia'),
        Index('ix_proyectos_tenant_padre', 'tenant_id', 'padre_id'),
        Index('ix_proyectos_tenant_nombre', 'tenant_id', 'nombre', unique=True),
        Index('ix_proyectos_tenant_empresa', 'tenant_id', 'empresa_id'),
        ForeignKeyConstraint(['empresa_id', 'tenant_id'], ['empresas_gestionadas.id', 'empresas_gestionadas.tenant_id'], name='fk_proyectos_empresa_tenant', ondelete='RESTRICT'),
        CheckConstraint("ubigeo IS NULL OR ubigeo ~ '^[0-9]{6}$'", name='ck_proyectos_ubigeo_formato'),
        CheckConstraint('(direccion IS NULL) = (ubigeo IS NULL)', name='ck_proyectos_ubicacion_completa'),
        CheckConstraint("codigo_establecimiento_sunat IS NULL OR codigo_establecimiento_sunat ~ '^[0-9]{4}$'", name='ck_proyectos_establecimiento_sunat'),
    )

    id: Mapped[int] = mapped_column(primary_key=True)

    tenant_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey('tenants.id', ondelete='RESTRICT'), nullable=False,
    )

    empresa_id: Mapped[int | None] = mapped_column(nullable=True)
    padre_id: Mapped[int | None] = mapped_column(nullable=True)
    revision_jerarquia: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0, server_default='0')
    tipo: Mapped[str] = mapped_column(String(20), nullable=False, default='PROYECTO', server_default='PROYECTO')

    nombre: Mapped[str] = mapped_column(
        String(200),
        nullable=False,
    )

    # Physical location (optional for legacy rows; a child node without its own inherits from its ancestor). Department/province/district derive from the INEI ubigeo.
    direccion: Mapped[str | None] = mapped_column(String(250), nullable=True)
    ubigeo: Mapped[str | None] = mapped_column(String(6), nullable=True)
    # UAT-005: SUNAT annex establishment code, only if this location is registered as one. NULL = a work site is not assumed to be one.
    codigo_establecimiento_sunat: Mapped[str | None] = mapped_column(String(4), nullable=True)
    # UAT-008: fiscal condition of the place (NULL = not classified; legacy rows keep UAT-005 behaviour) and internal reception point.
    clasificacion_ubicacion: Mapped[str | None] = mapped_column(String(30), nullable=True)
    punto_recepcion: Mapped[str | None] = mapped_column(String(120), nullable=True)

    estado: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default="ACTIVO",
        server_default="ACTIVO",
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
