"""Physical receipts allocate paid units; existing financial rows remain unchanged."""
from datetime import datetime
from decimal import Decimal
from sqlalchemy import BigInteger, CheckConstraint, DateTime, ForeignKey, JSON, Numeric, String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column
from app.database.base import Base


class RecepcionPago(Base):
    __tablename__ = 'recepciones_pago'
    __table_args__ = (UniqueConstraint('tenant_id', 'clave_idempotencia', name='uq_recepcion_pago_clave'),
                     CheckConstraint('movimiento_id IS NOT NULL OR pendiente_id IS NOT NULL', name='ck_recepcion_pago_resultado'))
    id: Mapped[int] = mapped_column(primary_key=True)
    tenant_id: Mapped[int] = mapped_column(BigInteger, ForeignKey('tenants.id', ondelete='RESTRICT'), nullable=False)
    pago_id: Mapped[int] = mapped_column(ForeignKey('movimientos_financieros.id', ondelete='RESTRICT'), nullable=False, index=True)
    usuario_id: Mapped[int] = mapped_column(ForeignKey('usuarios.id', ondelete='RESTRICT'), nullable=False)
    clave_idempotencia: Mapped[str] = mapped_column(String(36), nullable=False)
    solicitud_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    solicitud: Mapped[dict] = mapped_column(JSON, nullable=False)
    respuesta: Mapped[dict] = mapped_column(JSON, nullable=False)
    movimiento_id: Mapped[int | None] = mapped_column(ForeignKey('movimientos.id', ondelete='RESTRICT'), unique=True)
    pendiente_id: Mapped[int | None] = mapped_column(ForeignKey('operaciones_pendientes_inventario.id', ondelete='RESTRICT'), unique=True)
    creado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class RecepcionPagoDetalle(Base):
    __tablename__ = 'recepcion_pago_detalles'
    __table_args__ = (UniqueConstraint('recepcion_id', 'pago_detalle_id', name='uq_recepcion_pago_detalle'),
                     CheckConstraint('cantidad > 0', name='ck_recepcion_pago_cantidad'))
    id: Mapped[int] = mapped_column(primary_key=True)
    recepcion_id: Mapped[int] = mapped_column(ForeignKey('recepciones_pago.id', ondelete='RESTRICT'), nullable=False, index=True)
    pago_detalle_id: Mapped[int] = mapped_column(ForeignKey('movimiento_financiero_detalles.id', ondelete='RESTRICT'), nullable=False, index=True)
    cantidad: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
