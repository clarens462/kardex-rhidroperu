from datetime import datetime
from typing import Any

from sqlalchemy import BigInteger, CheckConstraint, DateTime, ForeignKey, Integer, String, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base


class EntregaOperacion(Base):
    """Una salida física solicitada: su clave, su justificación documental y su resultado. No mueve stock."""
    __tablename__ = 'entrega_operaciones'
    __table_args__ = (
        UniqueConstraint('tenant_id', 'clave_idempotencia', name='uq_entrega_operaciones_clave'),
        UniqueConstraint('movimiento_id', name='uq_entrega_operaciones_movimiento'),
        UniqueConstraint('gre_externa_id', name='uq_entrega_operaciones_gre_externa'),
        UniqueConstraint('gre_simulada_id', name='uq_entrega_operaciones_gre_simulada'),
        CheckConstraint("modo_documental IN ('GRE','GRE_ENSAYO','EXCEPCION','EXCEPCION_ENSAYO','GRE_EXTERNA','GRE_EXTERNA_ENSAYO','GRE_SIMULADA_ENSAYO')", name='ck_entrega_operaciones_modo'),
        CheckConstraint("(modo_documental LIKE 'EXCEPCION%') = (excepcion_codigo IS NOT NULL) AND (modo_documental IN ('GRE','GRE_ENSAYO')) = (guia_id IS NOT NULL) AND (modo_documental LIKE 'GRE_EXTERNA%') = (gre_externa_id IS NOT NULL) AND (modo_documental = 'GRE_SIMULADA_ENSAYO') = (gre_simulada_id IS NOT NULL)", name='ck_entrega_operaciones_documento'),
    )
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    tenant_id: Mapped[int] = mapped_column(BigInteger, ForeignKey('tenants.id', ondelete='RESTRICT'), nullable=False, index=True)
    clave_idempotencia: Mapped[str] = mapped_column(String(64), nullable=False)
    hash_operacion: Mapped[str] = mapped_column(String(64), nullable=False)
    modo_documental: Mapped[str] = mapped_column(String(32), nullable=False)
    guia_id: Mapped[int | None] = mapped_column(ForeignKey('guias_remision.id', ondelete='RESTRICT'), index=True)
    gre_externa_id: Mapped[int | None] = mapped_column(ForeignKey('gre_externas.id', ondelete='RESTRICT'))
    # UAT-004: GRE simulada; solo sustenta salidas rotuladas de ensayo.
    gre_simulada_id: Mapped[int | None] = mapped_column(ForeignKey('gre_simuladas.id', ondelete='RESTRICT'))
    excepcion_codigo: Mapped[str | None] = mapped_column(String(40))
    excepcion_motivo: Mapped[str | None] = mapped_column(String(500))
    movimiento_id: Mapped[int | None] = mapped_column(ForeignKey('movimientos.id', ondelete='RESTRICT'))
    operacion_pendiente_id: Mapped[int | None] = mapped_column(BigInteger, index=True)
    respuesta: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    usuario_id: Mapped[int] = mapped_column(ForeignKey('usuarios.id', ondelete='RESTRICT'), nullable=False)
    creado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    # UAT-007: política de aprobación interna con la que se evaluó esta salida (solo GRE simulada). Inmutable; nula en las anteriores.
    politica_aprobacion: Mapped[str | None] = mapped_column(String(30))
    politica_version: Mapped[int | None] = mapped_column(Integer)
