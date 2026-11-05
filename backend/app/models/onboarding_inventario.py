"""Onboarding metadata only; products, balances and FIFO retain their owners."""
from datetime import datetime
from sqlalchemy import BigInteger, Boolean, CheckConstraint, DateTime, ForeignKey, ForeignKeyConstraint, JSON, String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column
from app.database.base import Base


class UnidadMedidaTenant(Base):
    __tablename__ = 'unidades_medida_tenant'
    __table_args__ = (UniqueConstraint('tenant_id', 'codigo', name='uq_unidad_medida_tenant_codigo'),
                      ForeignKeyConstraint(['usuario_id', 'tenant_id'], ['usuarios.id', 'usuarios.tenant_id'], ondelete='RESTRICT'),)
    id: Mapped[int] = mapped_column(primary_key=True)
    tenant_id: Mapped[int] = mapped_column(BigInteger, ForeignKey('tenants.id', ondelete='RESTRICT'), index=True)
    usuario_id: Mapped[int] = mapped_column(nullable=False)
    codigo: Mapped[str] = mapped_column(String(30), nullable=False)
    activo: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    creado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class OnboardingInventario(Base):
    __tablename__ = 'onboarding_inventario'
    __table_args__ = (ForeignKeyConstraint(['usuario_id', 'tenant_id'], ['usuarios.id', 'usuarios.tenant_id'], ondelete='RESTRICT'),
                      CheckConstraint("estado IN ('VALIDADO','PRODUCTOS','COMPLETADO')", name='ck_onboarding_estado'),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    tenant_id: Mapped[int] = mapped_column(BigInteger, ForeignKey('tenants.id', ondelete='RESTRICT'), index=True)
    usuario_id: Mapped[int] = mapped_column(nullable=False)
    estado: Mapped[str] = mapped_column(String(20), default='VALIDADO', nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    contenido_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    contenido: Mapped[dict] = mapped_column(JSON, nullable=False)
    resultado_productos: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    resultado_apertura: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    creado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    vence_en: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
