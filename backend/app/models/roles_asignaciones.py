"""E2-B relationships; Usuario remains the tenant operational membership."""
from datetime import datetime
from sqlalchemy import BigInteger, Boolean, CheckConstraint, DateTime, ForeignKey, ForeignKeyConstraint, Index, Integer, String, UniqueConstraint, func, true
from sqlalchemy.orm import Mapped, mapped_column
from app.database.base import Base

TIPOS_RECURSO_SQL = "tipo_recurso IN ('tenant','empresa','area','subunidad','proyecto','almacen','usuario')"


class Vigencia:
    activo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default=true())
    vigente_desde: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    vigente_hasta: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    creado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    actualizado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now())


class AsignacionRol(Vigencia, Base):
    __tablename__ = 'asignaciones_rol'
    __table_args__ = (
        UniqueConstraint('id','tenant_id',name='uq_asignacion_rol_id_tenant'),
        ForeignKeyConstraint(['usuario_id','tenant_id'],['usuarios.id','usuarios.tenant_id'],name='fk_asignacion_rol_usuario_tenant',ondelete='RESTRICT',onupdate='RESTRICT'),
        ForeignKeyConstraint(['rol_id','tenant_id'],['roles.id','roles.tenant_id'],name='fk_asignacion_rol_rol_tenant',ondelete='RESTRICT',onupdate='RESTRICT'),
        ForeignKeyConstraint(['otorgado_por_usuario_id','tenant_id'],['usuarios.id','usuarios.tenant_id'],name='fk_asignacion_rol_actor_tenant',ondelete='RESTRICT',onupdate='RESTRICT'),
        CheckConstraint('vigente_hasta IS NULL OR vigente_hasta > vigente_desde',name='ck_asignacion_rol_vigencia'),
        Index('ix_asignacion_rol_usuario_activo','tenant_id','usuario_id','activo'),
    )
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    tenant_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    usuario_id: Mapped[int] = mapped_column(Integer, nullable=False)
    rol_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    otorgado_por_usuario_id: Mapped[int] = mapped_column(Integer, nullable=False)


class AlcanceAsignacionRol(Base):
    __tablename__ = 'alcances_asignacion_rol'
    __table_args__ = (
        ForeignKeyConstraint(['asignacion_rol_id','tenant_id'],['asignaciones_rol.id','asignaciones_rol.tenant_id'],name='fk_alcance_asignacion_rol_tenant',ondelete='RESTRICT',onupdate='RESTRICT'),
        CheckConstraint(TIPOS_RECURSO_SQL,name='ck_alcance_asignacion_rol_tipo'),
        CheckConstraint('length(trim(recurso_clave)) > 0',name='ck_alcance_asignacion_rol_clave'),
    )
    asignacion_rol_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    tenant_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    tipo_recurso: Mapped[str] = mapped_column(String(50), primary_key=True)
    recurso_clave: Mapped[str] = mapped_column(String(128), primary_key=True)


class DenegacionPermiso(Vigencia, Base):
    __tablename__ = 'denegaciones_permiso'
    __table_args__ = (
        ForeignKeyConstraint(['usuario_id','tenant_id'],['usuarios.id','usuarios.tenant_id'],name='fk_denegacion_usuario_tenant',ondelete='RESTRICT',onupdate='RESTRICT'),
        ForeignKeyConstraint(['rol_id','tenant_id'],['roles.id','roles.tenant_id'],name='fk_denegacion_rol_tenant',ondelete='RESTRICT',onupdate='RESTRICT'),
        ForeignKeyConstraint(['otorgado_por_usuario_id','tenant_id'],['usuarios.id','usuarios.tenant_id'],name='fk_denegacion_actor_tenant',ondelete='RESTRICT',onupdate='RESTRICT'),
        CheckConstraint('(usuario_id IS NOT NULL AND rol_id IS NULL) OR (usuario_id IS NULL AND rol_id IS NOT NULL)',name='ck_denegacion_principal'),
        CheckConstraint('vigente_hasta IS NULL OR vigente_hasta > vigente_desde',name='ck_denegacion_vigencia'),
        CheckConstraint(TIPOS_RECURSO_SQL,name='ck_denegacion_tipo'),
        CheckConstraint('length(trim(recurso_clave)) > 0',name='ck_denegacion_clave'),
        Index('ix_denegacion_tenant_permiso_activo','tenant_id','permiso_id','activo'),
    )
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    tenant_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    usuario_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    rol_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    permiso_id: Mapped[int] = mapped_column(BigInteger, ForeignKey('permisos.id',ondelete='RESTRICT'), nullable=False)
    tipo_recurso: Mapped[str] = mapped_column(String(50), nullable=False)
    recurso_clave: Mapped[str] = mapped_column(String(128), nullable=False)
    otorgado_por_usuario_id: Mapped[int] = mapped_column(Integer, nullable=False)
