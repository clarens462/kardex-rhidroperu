from datetime import datetime

from sqlalchemy import BigInteger, CheckConstraint, DateTime, ForeignKey, Integer, String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base

# UAT-007: aprobación interna de las salidas de almacén. No es la aceptación de SUNAT ni un estado tributario.
OBLIGATORIA, SIN_ADICIONAL = 'APROBACION_OBLIGATORIA', 'SIN_APROBACION_ADICIONAL'
POLITICAS = (OBLIGATORIA, SIN_ADICIONAL)


class PoliticaAprobacionEntrega(Base):
    """Política de aprobación interna de una organización. Solo se agrega: cada cambio es una versión nueva con quién, cuándo, la política
    anterior y el motivo, y la base impide editarla o borrarla. Sin filas, la organización usa APROBACION_OBLIGATORIA (predeterminado
    seguro): no se inventa un historial. SIN_APROBACION_ADICIONAL solo existe con ámbito ENSAYO_SINTETICO."""
    __tablename__ = 'politicas_aprobacion_entrega'
    __table_args__ = (
        UniqueConstraint('tenant_id', 'version', name='uq_politicas_aprobacion_version'),
        UniqueConstraint('tenant_id', 'clave_idempotencia', name='uq_politicas_aprobacion_clave'),
        CheckConstraint("politica IN ('APROBACION_OBLIGATORIA','SIN_APROBACION_ADICIONAL')", name='ck_politicas_aprobacion_politica'),
        CheckConstraint("politica_anterior IN ('APROBACION_OBLIGATORIA','SIN_APROBACION_ADICIONAL') AND politica_anterior <> politica", name='ck_politicas_aprobacion_anterior'),
        CheckConstraint("ambito IN ('GENERAL','ENSAYO_SINTETICO') AND (politica = 'APROBACION_OBLIGATORIA' OR ambito = 'ENSAYO_SINTETICO')", name='ck_politicas_aprobacion_ambito'),
        CheckConstraint('version > 0', name='ck_politicas_aprobacion_version'),
        CheckConstraint('char_length(btrim(motivo)) >= 10', name='ck_politicas_aprobacion_motivo'),
    )
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    tenant_id: Mapped[int] = mapped_column(BigInteger, ForeignKey('tenants.id', ondelete='RESTRICT'), nullable=False, index=True)
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    politica: Mapped[str] = mapped_column(String(30), nullable=False)
    politica_anterior: Mapped[str] = mapped_column(String(30), nullable=False)
    ambito: Mapped[str] = mapped_column(String(20), nullable=False)
    motivo: Mapped[str] = mapped_column(String(500), nullable=False)
    establecida_por_id: Mapped[int] = mapped_column(ForeignKey('usuarios.id', ondelete='RESTRICT'), nullable=False)
    responsable_id: Mapped[int] = mapped_column(ForeignKey('usuarios.id', ondelete='RESTRICT'), nullable=False)
    clave_idempotencia: Mapped[str] = mapped_column(String(64), nullable=False)
    vigente_desde: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
