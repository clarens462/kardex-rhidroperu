from datetime import date, datetime

from decimal import Decimal

from sqlalchemy import BigInteger, Boolean, CheckConstraint, Date, DateTime, ForeignKey, Integer, Numeric, SmallInteger, String, Text, UniqueConstraint, func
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
    # Gate 2B: datos del traslado tal como figuran en la GRE emitida (instantánea inmutable; NULL en filas históricas).
    datos_traslado_version: Mapped[int | None] = mapped_column(SmallInteger)
    motivo_traslado: Mapped[str | None] = mapped_column(String(2))
    motivo_descripcion: Mapped[str | None] = mapped_column(String(100))
    modalidad_traslado: Mapped[str | None] = mapped_column(String(2))
    destinatario_tipo_documento: Mapped[str | None] = mapped_column(String(1))
    destinatario_documento: Mapped[str | None] = mapped_column(String(15))
    destinatario_nombre: Mapped[str | None] = mapped_column(String(250))
    partida_ubigeo: Mapped[str | None] = mapped_column(String(6))
    partida_direccion: Mapped[str | None] = mapped_column(String(500))
    llegada_ubigeo: Mapped[str | None] = mapped_column(String(6))
    llegada_direccion: Mapped[str | None] = mapped_column(String(500))
    transportista_ruc: Mapped[str | None] = mapped_column(String(11))
    transportista_razon_social: Mapped[str | None] = mapped_column(String(250))
    vehiculo_placa: Mapped[str | None] = mapped_column(String(8))
    vehiculo_m1_l: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default='false')
    conductor_tipo_documento: Mapped[str | None] = mapped_column(String(1))
    conductor_documento: Mapped[str | None] = mapped_column(String(15))
    conductor_nombre: Mapped[str | None] = mapped_column(String(250))
    conductor_licencia: Mapped[str | None] = mapped_column(String(10))
    peso_bruto: Mapped[Decimal | None] = mapped_column(Numeric(16, 3))
    unidad_peso: Mapped[str | None] = mapped_column(String(3))
    documentos_relacionados: Mapped[list] = mapped_column(JSONB, nullable=False, default=list, server_default='[]')
    # Catálogo oficial (GRE_EXT_CATALOGO_V1, datos_traslado_version 2): partes y establecimientos que exige el motivo.
    proveedor_tipo_documento: Mapped[str | None] = mapped_column(String(1))
    proveedor_documento: Mapped[str | None] = mapped_column(String(15))
    proveedor_nombre: Mapped[str | None] = mapped_column(String(250))
    comprador_tipo_documento: Mapped[str | None] = mapped_column(String(1))
    comprador_documento: Mapped[str | None] = mapped_column(String(15))
    comprador_nombre: Mapped[str | None] = mapped_column(String(250))
    partida_establecimiento: Mapped[str | None] = mapped_column(String(4))
    llegada_establecimiento: Mapped[str | None] = mapped_column(String(4))
    catalogo_version: Mapped[str | None] = mapped_column(String(40))
    situacion_fiscal: Mapped[str] = mapped_column(String(20), nullable=False, default='VIGENTE', server_default='VIGENTE')
    pendiente_regularizacion: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default='false')
    salida_aprobada_por_id: Mapped[int | None] = mapped_column(ForeignKey('usuarios.id', ondelete='RESTRICT'))
    salida_aprobada_en: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    salida_habilitacion_id: Mapped[int | None] = mapped_column(ForeignKey('gre_externa_habilitaciones.id', ondelete='RESTRICT'))
    creado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    actualizado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)


class GreExternaHabilitacion(Base):
    """Habilitación de salidas con GRE externa para UNA empresa emisora, otorgada por el operador con evidencia del representante y firmada
    con el secreto de la instalación, ligada al clúster y a la base. Solo se revoca; nunca se edita ni se borra (guarda en base de datos)."""
    __tablename__ = 'gre_externa_habilitaciones'
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    tenant_id: Mapped[int] = mapped_column(BigInteger, ForeignKey('tenants.id', ondelete='RESTRICT'), nullable=False)
    empresa_id: Mapped[int] = mapped_column(BigInteger, ForeignKey('empresas_gestionadas.id', ondelete='RESTRICT'), nullable=False)
    ruc: Mapped[str] = mapped_column(String(11), nullable=False)
    modo: Mapped[str] = mapped_column(String(10), nullable=False)
    representante_nombre: Mapped[str] = mapped_column(String(250), nullable=False)
    representante_documento: Mapped[str] = mapped_column(String(15), nullable=False)
    representante_cargo: Mapped[str] = mapped_column(String(150), nullable=False)
    facultad_ruta: Mapped[str] = mapped_column(String(300), nullable=False)
    facultad_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    facultad_mime: Mapped[str] = mapped_column(String(100), nullable=False)
    responsables: Mapped[list] = mapped_column(JSONB, nullable=False)
    vigente_desde: Mapped[date] = mapped_column(Date, nullable=False)
    vigente_hasta: Mapped[date] = mapped_column(Date, nullable=False)
    operador: Mapped[str] = mapped_column(String(150), nullable=False)
    identidad_entorno: Mapped[dict] = mapped_column(JSONB, nullable=False)
    firma: Mapped[str] = mapped_column(String(64), nullable=False)
    creado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    revocada_en: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    revocada_por: Mapped[str | None] = mapped_column(String(150))
    revocacion_motivo: Mapped[str | None] = mapped_column(Text)


class GreExternaDocumento(Base):
    """Archivo asociado a una GRE externa (guía, constancia, baja, no conformidad, regularización). Solo inserción."""
    __tablename__ = 'gre_externa_documentos'
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    tenant_id: Mapped[int] = mapped_column(BigInteger, ForeignKey('tenants.id', ondelete='RESTRICT'), nullable=False)
    gre_externa_id: Mapped[int] = mapped_column(BigInteger, ForeignKey('gre_externas.id', ondelete='RESTRICT'), nullable=False, index=True)
    tipo: Mapped[str] = mapped_column(String(30), nullable=False)
    formato: Mapped[str] = mapped_column(String(10), nullable=False)
    ruta: Mapped[str] = mapped_column(String(300), nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    mime: Mapped[str] = mapped_column(String(100), nullable=False)
    tamano_bytes: Mapped[int | None] = mapped_column(BigInteger)
    cotejo: Mapped[dict | None] = mapped_column(JSONB)
    origen: Mapped[str] = mapped_column(String(20), nullable=False, default='CARGA', server_default='CARGA')
    registrado_por_id: Mapped[int] = mapped_column(ForeignKey('usuarios.id', ondelete='RESTRICT'), nullable=False)
    creado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class GreExternaEvento(Base):
    """Hecho fiscal externo registrado en Kardex: baja hecha en SOL, no conformidad del destinatario o regularización. Solo inserción."""
    __tablename__ = 'gre_externa_eventos'
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    tenant_id: Mapped[int] = mapped_column(BigInteger, ForeignKey('tenants.id', ondelete='RESTRICT'), nullable=False)
    gre_externa_id: Mapped[int] = mapped_column(BigInteger, ForeignKey('gre_externas.id', ondelete='RESTRICT'), nullable=False)
    tipo: Mapped[str] = mapped_column(String(20), nullable=False)
    fecha_evento: Mapped[date] = mapped_column(Date, nullable=False)
    motivo_codigo: Mapped[str] = mapped_column(String(40), nullable=False)
    motivo: Mapped[str] = mapped_column(Text, nullable=False)
    responsable_externo: Mapped[str] = mapped_column(String(250), nullable=False)
    alcance: Mapped[str | None] = mapped_column(String(10))
    campos: Mapped[list | None] = mapped_column(JSONB)
    estado_traslado: Mapped[str] = mapped_column(String(20), nullable=False)
    situacion_stock: Mapped[str] = mapped_column(String(30), nullable=False)
    movimiento_id: Mapped[int | None] = mapped_column(ForeignKey('movimientos.id', ondelete='RESTRICT'))
    operacion_pendiente_id: Mapped[int | None] = mapped_column(BigInteger)
    referencia_tipo: Mapped[str | None] = mapped_column(String(20))
    referencia_id: Mapped[int | None] = mapped_column(BigInteger)
    documento_id: Mapped[int] = mapped_column(BigInteger, ForeignKey('gre_externa_documentos.id', ondelete='RESTRICT'), nullable=False)
    registrado_por_id: Mapped[int] = mapped_column(ForeignKey('usuarios.id', ondelete='RESTRICT'), nullable=False)
    creado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
