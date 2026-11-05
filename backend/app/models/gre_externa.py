from datetime import date, datetime

from sqlalchemy import BigInteger, Boolean, CheckConstraint, Date, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base


class GreExterna(Base):
    """GRE emitida por el cliente fuera de Kardex, en SUNAT SEE-SOL. Es un registro con evidencia: Kardex no la emite ni numera."""
    __tablename__ = 'gre_externas'
    __table_args__ = (
        UniqueConstraint('tenant_id', 'ruc_emisor', 'serie', 'correlativo', name='uq_gre_externas_documento'),
        UniqueConstraint('movimiento_id', name='uq_gre_externas_movimiento'),
        CheckConstraint("estado IN ('PENDIENTE','PENDIENTE_VERIFICACION','VERIFICADA_MANUAL','INCIERTA','RECHAZADA')", name='ck_gre_externas_estado'),
        CheckConstraint("estado <> 'VERIFICADA_MANUAL' OR (verificado_por_id IS NOT NULL AND verificado_por_id <> registrado_por_id AND consulta_sha256 IS NOT NULL AND consulta_sha256 <> evidencia_sha256 AND consulta_fecha IS NOT NULL AND emisor_contrastado AND traslado_contrastado)", name='ck_gre_externas_doble_control'),
    )
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    tenant_id: Mapped[int] = mapped_column(BigInteger, ForeignKey('tenants.id', ondelete='RESTRICT'), nullable=False, index=True)
    empresa_id: Mapped[int] = mapped_column(BigInteger, ForeignKey('empresas_gestionadas.id', ondelete='RESTRICT'), nullable=False)
    proyecto_id: Mapped[int] = mapped_column(ForeignKey('proyectos.id', ondelete='RESTRICT'), nullable=False, index=True)
    ruc_emisor: Mapped[str] = mapped_column(String(11), nullable=False)
    serie: Mapped[str] = mapped_column(String(4), nullable=False)
    correlativo: Mapped[int] = mapped_column(Integer, nullable=False)
    fecha_emision: Mapped[date] = mapped_column(Date, nullable=False)
    fecha_traslado: Mapped[date] = mapped_column(Date, nullable=False)
    materiales: Mapped[list] = mapped_column(JSONB, nullable=False)
    estado: Mapped[str] = mapped_column(String(30), nullable=False, default='PENDIENTE', server_default='PENDIENTE')
    consulta_fecha: Mapped[date | None] = mapped_column(Date)
    emisor_contrastado: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default='false')
    traslado_contrastado: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default='false')
    evidencia_ruta: Mapped[str | None] = mapped_column(String(300))
    evidencia_sha256: Mapped[str | None] = mapped_column(String(64))
    evidencia_mime: Mapped[str | None] = mapped_column(String(100))
    consulta_ruta: Mapped[str | None] = mapped_column(String(300))
    consulta_sha256: Mapped[str | None] = mapped_column(String(64))
    consulta_mime: Mapped[str | None] = mapped_column(String(100))
    consulta_resultado: Mapped[str | None] = mapped_column(String(20))
    consulta_observacion: Mapped[str | None] = mapped_column(Text)
    registrado_por_id: Mapped[int] = mapped_column(ForeignKey('usuarios.id', ondelete='RESTRICT'), nullable=False)
    verificado_por_id: Mapped[int | None] = mapped_column(ForeignKey('usuarios.id', ondelete='RESTRICT'))
    verificado_en: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    movimiento_id: Mapped[int | None] = mapped_column(ForeignKey('movimientos.id', ondelete='RESTRICT'))
    creado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    actualizado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)
