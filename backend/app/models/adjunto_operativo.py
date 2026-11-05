"""Operational attachments (photos/evidence) for products and warehouse movements. Files live in private storage."""
from datetime import datetime

from sqlalchemy import BigInteger, Boolean, CheckConstraint, DateTime, ForeignKey, Index, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base

ENTIDADES_ADJUNTO = ('PRODUCTO', 'COMPRA', 'ENTREGA', 'DEVOLUCION')


class AdjuntoOperativo(Base):
    __tablename__ = 'adjuntos_operativos'
    __table_args__ = (
        CheckConstraint("entidad IN ('PRODUCTO','COMPRA','ENTREGA','DEVOLUCION')", name='ck_adjuntos_operativos_entidad'),
        CheckConstraint("categoria IN ('FOTO','EVIDENCIA')", name='ck_adjuntos_operativos_categoria'),
        CheckConstraint('tamano_bytes > 0', name='ck_adjuntos_operativos_tamano'),
        CheckConstraint("sha256 ~ '^[a-f0-9]{64}$'", name='ck_adjuntos_operativos_sha256'),
        Index('ix_adjuntos_operativos_entidad', 'tenant_id', 'entidad', 'entidad_id', 'activo'),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    tenant_id: Mapped[int] = mapped_column(BigInteger, ForeignKey('tenants.id', ondelete='RESTRICT'), nullable=False)
    entidad: Mapped[str] = mapped_column(String(20), nullable=False)
    entidad_id: Mapped[int] = mapped_column(Integer, nullable=False)
    categoria: Mapped[str] = mapped_column(String(20), nullable=False)
    descripcion: Mapped[str | None] = mapped_column(String(200))
    nombre_original: Mapped[str] = mapped_column(String(255), nullable=False)
    nombre_guardado: Mapped[str] = mapped_column(String(120), nullable=False)
    ruta_relativa: Mapped[str] = mapped_column(String(500), nullable=False)
    mime_type: Mapped[str] = mapped_column(String(80), nullable=False)
    tamano_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    activo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default='true')
    reemplaza_id: Mapped[int | None] = mapped_column(ForeignKey('adjuntos_operativos.id', ondelete='RESTRICT'))
    subido_por_id: Mapped[int] = mapped_column(ForeignKey('usuarios.id', ondelete='RESTRICT'), nullable=False)
    creado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
