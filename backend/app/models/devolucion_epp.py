from datetime import date, datetime
from decimal import Decimal
from sqlalchemy import BigInteger, Boolean, Date, DateTime, ForeignKey, JSON, Numeric, String, Text, UniqueConstraint, CheckConstraint, func
from sqlalchemy.orm import Mapped, mapped_column
from app.database.base import Base


class PoliticaReusoEPP(Base):
    __tablename__ = 'epp_politicas_reuso'
    producto_epp_id: Mapped[int] = mapped_column(ForeignKey('productos_epp.id'), primary_key=True)
    tenant_id: Mapped[int] = mapped_column(BigInteger, ForeignKey('tenants.id'), nullable=False)
    permitido: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    condiciones_categoria: Mapped[str] = mapped_column(Text, nullable=False)
    condiciones_fabricante: Mapped[str] = mapped_column(Text, nullable=False)
    catalogo: Mapped[dict] = mapped_column(JSON, nullable=False)
    usuario_id: Mapped[int] = mapped_column(ForeignKey('usuarios.id'), nullable=False)
    actualizado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())


class DevolucionEPP(Base):
    __tablename__ = 'epp_devoluciones'
    __table_args__ = (UniqueConstraint('tenant_id', 'clave', name='uq_epp_devolucion_clave'),
                     CheckConstraint('cantidad > 0', name='ck_epp_devolucion_cantidad'))
    id: Mapped[int] = mapped_column(primary_key=True)
    tenant_id: Mapped[int] = mapped_column(BigInteger, ForeignKey('tenants.id'), nullable=False)
    trabajador_id: Mapped[int] = mapped_column(ForeignKey('trabajadores.id'), nullable=False)
    entrega_detalle_id: Mapped[int] = mapped_column(ForeignKey('entregas_epp_detalles.id'), nullable=False, index=True)
    consumo_fifo_id: Mapped[int] = mapped_column(ForeignKey('consumos_fifo.id'), nullable=False, index=True)
    cantidad: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
    fecha: Mapped[date] = mapped_column(Date, nullable=False)
    motivo: Mapped[str] = mapped_column(Text, nullable=False)
    condicion: Mapped[str] = mapped_column(String(20), nullable=False)
    receptor_id: Mapped[int] = mapped_column(ForeignKey('usuarios.id'), nullable=False)
    clave: Mapped[str] = mapped_column(String(36), nullable=False)
    huella: Mapped[str] = mapped_column(String(64), nullable=False)
    origen: Mapped[dict] = mapped_column(JSON, nullable=False)
    estado: Mapped[str] = mapped_column(String(30), nullable=False, default='PENDIENTE_INSPECCION')
    motivo_anulacion: Mapped[str | None] = mapped_column(Text)
    anulado_por: Mapped[int | None] = mapped_column(ForeignKey('usuarios.id'))
    creado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class InspeccionDevolucionEPP(Base):
    __tablename__ = 'epp_inspecciones_devolucion'
    id: Mapped[int] = mapped_column(primary_key=True)
    devolucion_id: Mapped[int] = mapped_column(ForeignKey('epp_devoluciones.id'), unique=True, nullable=False)
    inspector_id: Mapped[int] = mapped_column(ForeignKey('usuarios.id'), nullable=False)
    fecha: Mapped[date] = mapped_column(Date, nullable=False)
    resultado: Mapped[str] = mapped_column(String(10), nullable=False)
    observaciones: Mapped[str] = mapped_column(Text, nullable=False)
    destino: Mapped[str] = mapped_column(Text, nullable=False)
    politica: Mapped[dict] = mapped_column(JSON, nullable=False)
    huella: Mapped[str] = mapped_column(String(64), nullable=False)
    creado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class ReincorporacionEPP(Base):
    __tablename__ = 'epp_reincorporaciones'
    __table_args__ = (UniqueConstraint('tenant_id','clave',name='uq_epp_reincorporacion_clave'),)
    id: Mapped[int] = mapped_column(primary_key=True)
    tenant_id: Mapped[int] = mapped_column(BigInteger, ForeignKey('tenants.id'), nullable=False)
    devolucion_id: Mapped[int] = mapped_column(ForeignKey('epp_devoluciones.id'), nullable=False, index=True)
    movimiento_id: Mapped[int] = mapped_column(ForeignKey('movimientos.id'), nullable=False, unique=True)
    aprobado_por: Mapped[int] = mapped_column(ForeignKey('usuarios.id'), nullable=False)
    fecha: Mapped[date] = mapped_column(Date, nullable=False)
    clave: Mapped[str] = mapped_column(String(36), nullable=False)
    huella: Mapped[str] = mapped_column(String(64), nullable=False)
    valoracion: Mapped[dict] = mapped_column(JSON, nullable=False)
    creado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
