"""Tenant-owned organizational subunits; membership never grants permissions."""
from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKeyConstraint, Integer, BigInteger, String, UniqueConstraint, func, true
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base


class SubunidadOrganizacional(Base):
    __tablename__ = 'subunidades_organizacionales'
    __table_args__ = (
        UniqueConstraint('id', 'tenant_id', 'area_organizacional_id', name='uq_subunidad_id_tenant_area'),
        UniqueConstraint('tenant_id', 'area_organizacional_id', 'codigo', name='uq_subunidad_tenant_area_codigo'),
        ForeignKeyConstraint(['area_organizacional_id', 'tenant_id'],
            ['areas_organizacionales.id', 'areas_organizacionales.tenant_id'],
            name='fk_subunidad_area_tenant', ondelete='RESTRICT', onupdate='RESTRICT'),
    )
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    tenant_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    area_organizacional_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    codigo: Mapped[str] = mapped_column(String(50), nullable=False)
    nombre: Mapped[str] = mapped_column(String(150), nullable=False)
    activo: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=true())
    creado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    actualizado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now())


class UsuarioSubunidad(Base):
    __tablename__ = 'usuarios_subunidades'
    __table_args__ = (
        ForeignKeyConstraint(['usuario_id', 'tenant_id', 'area_organizacional_id'],
            ['usuarios.id', 'usuarios.tenant_id', 'usuarios.area_organizacional_id'],
            name='fk_usuario_subunidad_usuario_tenant_area', ondelete='RESTRICT', onupdate='RESTRICT'),
        ForeignKeyConstraint(['subunidad_id', 'tenant_id', 'area_organizacional_id'],
            ['subunidades_organizacionales.id', 'subunidades_organizacionales.tenant_id', 'subunidades_organizacionales.area_organizacional_id'],
            name='fk_usuario_subunidad_subunidad_tenant_area', ondelete='RESTRICT', onupdate='RESTRICT'),
    )
    usuario_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    subunidad_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    tenant_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    area_organizacional_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    activo: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=true())
    creado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    actualizado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now())
