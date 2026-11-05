from datetime import datetime

from sqlalchemy import BigInteger, Boolean, CheckConstraint, DateTime, ForeignKey, Index, String, UniqueConstraint, func, text
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base


class EmpresaGestionada(Base):
    __tablename__ = 'empresas_gestionadas'
    __table_args__ = (
        UniqueConstraint('id', 'tenant_id', name='uq_empresas_gestionadas_id_tenant'),
        UniqueConstraint('tenant_id', 'ruc', name='uq_empresas_gestionadas_tenant_ruc'),
        CheckConstraint("ruc IS NULL OR kardex_ruc_valido(ruc)", name='ck_empresas_gestionadas_ruc'),
        Index('uq_empresas_gestionadas_tenant_nombre', 'tenant_id', func.lower(text('nombre')), unique=True),
        UniqueConstraint('tenant_id', 'codigo', name='uq_empresas_gestionadas_tenant_codigo'),
        CheckConstraint("tipo IN ('PRINCIPAL', 'VINCULADA')", name='ck_empresas_gestionadas_tipo'),
        CheckConstraint("length(trim(nombre)) >= 2", name='ck_empresas_gestionadas_nombre'),
        Index('uq_empresas_gestionadas_principal', 'tenant_id', unique=True, postgresql_where=text("tipo = 'PRINCIPAL'")),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    tenant_id: Mapped[int] = mapped_column(BigInteger, ForeignKey('tenants.id', ondelete='RESTRICT'), nullable=False)
    ruc: Mapped[str | None] = mapped_column(String(11))
    razon_social: Mapped[str | None] = mapped_column(String(250), nullable=True)
    domicilio_fiscal: Mapped[str | None] = mapped_column(String(300), nullable=True)
    direccion_documentos: Mapped[str | None] = mapped_column(String(300), nullable=True)
    nombre: Mapped[str] = mapped_column(String(200), nullable=False)
    codigo: Mapped[str | None] = mapped_column(String(50))
    tipo: Mapped[str] = mapped_column(String(20), nullable=False, default='VINCULADA', server_default='VINCULADA')
    activo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default=text('true'))
    creado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    actualizado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now())
