from datetime import date, datetime
from typing import Any

from sqlalchemy import BigInteger, CheckConstraint, Date, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base

# UAT-004: estados propios del simulador. Ninguno es un estado tributario y ninguno se convierte en GRE oficial.
ESTADOS = ('SIMULADA_PREPARADA', 'SIMULADA_ACEPTADA', 'SIMULADA_RECHAZADA', 'SIMULADA_ERROR_TECNICO')


class GreSimulada(Base):
    """Ensayo local de una GRE remitente, solo en una instancia sintética comprobada. No se envía, no se firma y no lleva serie oficial:
    su número es ENSAYO-SIM-NNNNNN. Vive en su propia tabla, sin enlace con guias_remision, y la base impide convertirla en otra cosa."""
    __tablename__ = 'gre_simuladas'
    __table_args__ = (
        UniqueConstraint('tenant_id', 'numero_ensayo', name='uq_gre_simuladas_numero'),
        UniqueConstraint('tenant_id', 'clave_idempotencia', name='uq_gre_simuladas_clave'),
        UniqueConstraint('movimiento_id', name='uq_gre_simuladas_movimiento'),
        CheckConstraint("estado IN ('SIMULADA_PREPARADA','SIMULADA_ACEPTADA','SIMULADA_RECHAZADA','SIMULADA_ERROR_TECNICO')", name='ck_gre_simuladas_estado'),
        CheckConstraint("origen = 'SIMULADOR_LOCAL'", name='ck_gre_simuladas_origen'),
        CheckConstraint("numero_ensayo > 0", name='ck_gre_simuladas_numero'),
        CheckConstraint("aprobada_por_id IS NULL OR (estado = 'SIMULADA_ACEPTADA' AND aprobada_por_id <> emitida_por_id AND aprobada_en IS NOT NULL)", name='ck_gre_simuladas_aprobacion'),
    )
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    tenant_id: Mapped[int] = mapped_column(BigInteger, ForeignKey('tenants.id', ondelete='RESTRICT'), nullable=False, index=True)
    empresa_id: Mapped[int] = mapped_column(BigInteger, ForeignKey('empresas_gestionadas.id', ondelete='RESTRICT'), nullable=False)
    proyecto_id: Mapped[int] = mapped_column(ForeignKey('proyectos.id', ondelete='RESTRICT'), nullable=False, index=True)
    almacen_id: Mapped[int] = mapped_column(ForeignKey('almacenes.id', ondelete='RESTRICT'), nullable=False)
    numero_ensayo: Mapped[int] = mapped_column(Integer, nullable=False)
    clave_idempotencia: Mapped[str] = mapped_column(String(64), nullable=False)
    hash_contenido: Mapped[str] = mapped_column(String(64), nullable=False)
    origen: Mapped[str] = mapped_column(String(20), nullable=False, default='SIMULADOR_LOCAL', server_default='SIMULADOR_LOCAL')
    estado: Mapped[str] = mapped_column(String(30), nullable=False, default='SIMULADA_PREPARADA', server_default='SIMULADA_PREPARADA')
    fecha_emision: Mapped[date] = mapped_column(Date, nullable=False)
    fecha_traslado: Mapped[date] = mapped_column(Date, nullable=False)
    materiales: Mapped[list] = mapped_column(JSONB, nullable=False)
    traslado: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    remitente: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    observacion: Mapped[str | None] = mapped_column(String(500))
    emitida_por_id: Mapped[int] = mapped_column(ForeignKey('usuarios.id', ondelete='RESTRICT'), nullable=False)
    aprobada_por_id: Mapped[int | None] = mapped_column(ForeignKey('usuarios.id', ondelete='RESTRICT'))
    aprobada_en: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    movimiento_id: Mapped[int | None] = mapped_column(ForeignKey('movimientos.id', ondelete='RESTRICT'))
    creado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    # UAT-007: instantánea inmutable de la política de aprobación interna al emitir. Nula en las anteriores: rige la obligatoria.
    politica_aprobacion: Mapped[str | None] = mapped_column(String(30))
    politica_version: Mapped[int | None] = mapped_column(Integer)


class GreSimuladaRespuesta(Base):
    """Cada respuesta generada por el simulador local. Nunca es una CDR ni una respuesta de SUNAT. Solo se agrega."""
    __tablename__ = 'gre_simulada_respuestas'
    __table_args__ = (
        UniqueConstraint('gre_simulada_id', 'clave_idempotencia', name='uq_gre_simulada_respuestas_clave'),
        CheckConstraint("escenario IN ('ACEPTACION','RECHAZO','ERROR_TECNICO')", name='ck_gre_simulada_respuestas_escenario'),
        CheckConstraint("origen = 'SIMULADOR_LOCAL'", name='ck_gre_simulada_respuestas_origen'),
    )
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    tenant_id: Mapped[int] = mapped_column(BigInteger, ForeignKey('tenants.id', ondelete='RESTRICT'), nullable=False, index=True)
    gre_simulada_id: Mapped[int] = mapped_column(BigInteger, ForeignKey('gre_simuladas.id', ondelete='RESTRICT'), nullable=False, index=True)
    clave_idempotencia: Mapped[str] = mapped_column(String(64), nullable=False)
    escenario: Mapped[str] = mapped_column(String(20), nullable=False)
    estado_resultante: Mapped[str] = mapped_column(String(30), nullable=False)
    codigo: Mapped[str] = mapped_column(String(20), nullable=False)
    mensaje: Mapped[str] = mapped_column(Text, nullable=False)
    origen: Mapped[str] = mapped_column(String(20), nullable=False, default='SIMULADOR_LOCAL', server_default='SIMULADOR_LOCAL')
    usuario_id: Mapped[int] = mapped_column(ForeignKey('usuarios.id', ondelete='RESTRICT'), nullable=False)
    creado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
