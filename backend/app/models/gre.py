"""GRE Remitente inside Entregas: transport masters, series and guide preparation state. No SUNAT emission here."""
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (BigInteger, Boolean, CheckConstraint, Date, DateTime, ForeignKey, ForeignKeyConstraint, Index, Integer, Numeric,
                        String, Text, UniqueConstraint, func)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base

ESTADOS_GRE = ('BORRADOR', 'VALIDADA', 'CORRELATIVO_RESERVADO', 'ENVIADA', 'RESPUESTA_INCIERTA', 'ACEPTADA', 'RECHAZADA', 'ANULADA')


class Conductor(Base):
    __tablename__ = 'conductores'
    __table_args__ = (UniqueConstraint('tenant_id', 'tipo_documento', 'numero_documento', name='uq_conductores_tenant_documento'),
                      CheckConstraint("tipo_documento IN ('1','4','7','A')", name='ck_conductores_tipo_documento'))
    id: Mapped[int] = mapped_column(primary_key=True)
    tenant_id: Mapped[int] = mapped_column(BigInteger, ForeignKey('tenants.id', ondelete='RESTRICT'), nullable=False, index=True)
    tipo_documento: Mapped[str] = mapped_column(String(1), nullable=False)
    numero_documento: Mapped[str] = mapped_column(String(15), nullable=False)
    nombres: Mapped[str] = mapped_column(String(150), nullable=False)
    apellidos: Mapped[str] = mapped_column(String(150), nullable=False)
    licencia: Mapped[str] = mapped_column(String(20), nullable=False)
    activo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default='true')
    creado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    actualizado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now())


class Vehiculo(Base):
    __tablename__ = 'vehiculos'
    __table_args__ = (UniqueConstraint('tenant_id', 'placa', name='uq_vehiculos_tenant_placa'),
                      CheckConstraint("placa ~ '^[A-Z0-9]{5,8}$'", name='ck_vehiculos_placa'))
    id: Mapped[int] = mapped_column(primary_key=True)
    tenant_id: Mapped[int] = mapped_column(BigInteger, ForeignKey('tenants.id', ondelete='RESTRICT'), nullable=False, index=True)
    placa: Mapped[str] = mapped_column(String(8), nullable=False)
    descripcion: Mapped[str | None] = mapped_column(String(150))
    conductor_habitual_id: Mapped[int | None] = mapped_column(ForeignKey('conductores.id', ondelete='RESTRICT'))
    activo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default='true')
    creado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    actualizado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now())


class SerieGre(Base):
    __tablename__ = 'series_gre'
    __table_args__ = (UniqueConstraint('tenant_id', 'empresa_id', 'serie', name='uq_series_gre_tenant_empresa_serie'),
                      CheckConstraint("serie ~ '^T[A-Z0-9]{3}$'", name='ck_series_gre_formato'),
                      CheckConstraint('ultimo_correlativo >= 0 AND ultimo_correlativo <= 99999999', name='ck_series_gre_correlativo'),
                      ForeignKeyConstraint(['empresa_id', 'tenant_id'], ['empresas_gestionadas.id', 'empresas_gestionadas.tenant_id'], name='fk_series_gre_empresa_tenant', ondelete='RESTRICT'))
    id: Mapped[int] = mapped_column(primary_key=True)
    tenant_id: Mapped[int] = mapped_column(BigInteger, ForeignKey('tenants.id', ondelete='RESTRICT'), nullable=False)
    empresa_id: Mapped[int] = mapped_column(nullable=False)
    serie: Mapped[str] = mapped_column(String(4), nullable=False)
    ultimo_correlativo: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default='0')
    activo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default='true')


class GuiaRemision(Base):
    __tablename__ = 'guias_remision'
    __table_args__ = (
        UniqueConstraint('tenant_id', 'clave_idempotencia', name='uq_guias_remision_idempotencia'),
        UniqueConstraint('serie_id', 'correlativo', name='uq_guias_remision_serie_correlativo'),
        UniqueConstraint('movimiento_id', name='uq_guias_remision_movimiento'),
        CheckConstraint("estado IN ('BORRADOR','VALIDADA','CORRELATIVO_RESERVADO','ENVIADA','RESPUESTA_INCIERTA','ACEPTADA','RECHAZADA','ANULADA')", name='ck_guias_remision_estado'),
        CheckConstraint("destino_tipo IN ('PROYECTO','ALMACEN','TERCERO')", name='ck_guias_remision_destino'),
        CheckConstraint("modalidad IN ('01','02')", name='ck_guias_remision_modalidad'),
        CheckConstraint('peso_bruto > 0', name='ck_guias_remision_peso'),
        CheckConstraint('(correlativo IS NULL) = (serie_id IS NULL)', name='ck_guias_remision_serie_completa'),
        Index('ix_guias_remision_tenant_estado', 'tenant_id', 'estado'),
        ForeignKeyConstraint(['empresa_id', 'tenant_id'], ['empresas_gestionadas.id', 'empresas_gestionadas.tenant_id'], name='fk_guias_remision_empresa_tenant', ondelete='RESTRICT'),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    tenant_id: Mapped[int] = mapped_column(BigInteger, ForeignKey('tenants.id', ondelete='RESTRICT'), nullable=False)
    empresa_id: Mapped[int] = mapped_column(nullable=False)
    clave_idempotencia: Mapped[str] = mapped_column(String(64), nullable=False)
    hash_contenido: Mapped[str] = mapped_column(String(64), nullable=False)
    estado: Mapped[str] = mapped_column(String(25), nullable=False, default='BORRADOR', server_default='BORRADOR')
    serie_id: Mapped[int | None] = mapped_column(ForeignKey('series_gre.id', ondelete='RESTRICT'))
    correlativo: Mapped[int | None] = mapped_column(Integer)
    origen_almacen_id: Mapped[int] = mapped_column(ForeignKey('almacenes.id', ondelete='RESTRICT'), nullable=False)
    destino_tipo: Mapped[str] = mapped_column(String(10), nullable=False)
    destino_proyecto_id: Mapped[int | None] = mapped_column(ForeignKey('proyectos.id', ondelete='RESTRICT'))
    destino_almacen_id: Mapped[int | None] = mapped_column(ForeignKey('almacenes.id', ondelete='RESTRICT'))
    entrega: Mapped[dict] = mapped_column(JSONB, nullable=False)
    partida: Mapped[dict] = mapped_column(JSONB, nullable=False)
    llegada: Mapped[dict] = mapped_column(JSONB, nullable=False)
    destinatario: Mapped[dict] = mapped_column(JSONB, nullable=False)
    transporte: Mapped[dict] = mapped_column(JSONB, nullable=False)
    motivo: Mapped[str] = mapped_column(String(2), nullable=False)
    descripcion_motivo: Mapped[str | None] = mapped_column(String(100))
    modalidad: Mapped[str] = mapped_column(String(2), nullable=False)
    fecha_inicio_traslado: Mapped[date] = mapped_column(Date, nullable=False)
    peso_bruto: Mapped[Decimal] = mapped_column(Numeric(14, 3), nullable=False)
    unidad_peso: Mapped[str] = mapped_column(String(3), nullable=False, default='KGM', server_default='KGM')
    movimiento_id: Mapped[int | None] = mapped_column(ForeignKey('movimientos.id', ondelete='RESTRICT'))
    operacion_pendiente_id: Mapped[int | None] = mapped_column(BigInteger)
    creado_por_id: Mapped[int] = mapped_column(ForeignKey('usuarios.id', ondelete='RESTRICT'), nullable=False)
    creado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    actualizado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now())


class GuiaRemisionIntento(Base):
    """Every transmission/query attempt and its (possibly uncertain) outcome; nothing is overwritten."""
    __tablename__ = 'guias_remision_intentos'
    __table_args__ = (CheckConstraint("tipo IN ('ENVIO','CONSULTA')", name='ck_gre_intentos_tipo'),
                      CheckConstraint("resultado IN ('ACEPTADA','RECHAZADA','PENDIENTE','INCIERTO','ERROR_LOCAL')", name='ck_gre_intentos_resultado'))
    id: Mapped[int] = mapped_column(primary_key=True)
    guia_id: Mapped[int] = mapped_column(ForeignKey('guias_remision.id', ondelete='RESTRICT'), nullable=False, index=True)
    tenant_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    tipo: Mapped[str] = mapped_column(String(10), nullable=False)
    resultado: Mapped[str] = mapped_column(String(12), nullable=False)
    ticket: Mapped[str | None] = mapped_column(String(64))
    codigo_respuesta: Mapped[str | None] = mapped_column(String(10))
    mensaje: Mapped[str | None] = mapped_column(Text)
    creado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
