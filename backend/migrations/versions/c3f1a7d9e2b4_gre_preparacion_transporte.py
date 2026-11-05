"""GRE Remitente preparation inside Entregas: transport masters, series, guides, attempts; catalog-only capabilities, no grants."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

revision = 'c3f1a7d9e2b4'
down_revision = 'ad84c3e1b26f'
branch_labels = depends_on = None
CODES = {
    'gre.ver': 'Consultar guías de remisión electrónicas preparadas en entregas.',
    'gre.preparar': 'Preparar, validar y reservar correlativo de guías de remisión; sin emisión SUNAT.',
    'transporte.ver': 'Consultar vehículos y conductores del tenant.',
    'transporte.gestionar': 'Registrar y editar vehículos y conductores del tenant.',
}
EMPRESA_FK = (['empresa_id', 'tenant_id'], ['empresas_gestionadas.id', 'empresas_gestionadas.tenant_id'])


def stamps():
    return [sa.Column('creado_en', sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
            sa.Column('actualizado_en', sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now())]


def upgrade():
    op.create_table('conductores',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('tenant_id', sa.BigInteger(), sa.ForeignKey('tenants.id', ondelete='RESTRICT'), nullable=False, index=True),
        sa.Column('tipo_documento', sa.String(1), nullable=False), sa.Column('numero_documento', sa.String(15), nullable=False),
        sa.Column('nombres', sa.String(150), nullable=False), sa.Column('apellidos', sa.String(150), nullable=False),
        sa.Column('licencia', sa.String(20), nullable=False), sa.Column('activo', sa.Boolean(), nullable=False, server_default='true'), *stamps(),
        sa.UniqueConstraint('tenant_id', 'tipo_documento', 'numero_documento', name='uq_conductores_tenant_documento'),
        sa.CheckConstraint("tipo_documento IN ('1','4','7','A')", name='ck_conductores_tipo_documento'))
    op.create_table('vehiculos',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('tenant_id', sa.BigInteger(), sa.ForeignKey('tenants.id', ondelete='RESTRICT'), nullable=False, index=True),
        sa.Column('placa', sa.String(8), nullable=False), sa.Column('descripcion', sa.String(150)),
        sa.Column('conductor_habitual_id', sa.Integer(), sa.ForeignKey('conductores.id', ondelete='RESTRICT')),
        sa.Column('activo', sa.Boolean(), nullable=False, server_default='true'), *stamps(),
        sa.UniqueConstraint('tenant_id', 'placa', name='uq_vehiculos_tenant_placa'),
        sa.CheckConstraint("placa ~ '^[A-Z0-9]{5,8}$'", name='ck_vehiculos_placa'))
    op.create_table('series_gre',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('tenant_id', sa.BigInteger(), sa.ForeignKey('tenants.id', ondelete='RESTRICT'), nullable=False),
        sa.Column('empresa_id', sa.Integer(), nullable=False), sa.Column('serie', sa.String(4), nullable=False),
        sa.Column('ultimo_correlativo', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('activo', sa.Boolean(), nullable=False, server_default='true'),
        sa.UniqueConstraint('tenant_id', 'empresa_id', 'serie', name='uq_series_gre_tenant_empresa_serie'),
        sa.CheckConstraint("serie ~ '^T[A-Z0-9]{3}$'", name='ck_series_gre_formato'),
        sa.CheckConstraint('ultimo_correlativo >= 0 AND ultimo_correlativo <= 99999999', name='ck_series_gre_correlativo'),
        sa.ForeignKeyConstraint(*EMPRESA_FK, name='fk_series_gre_empresa_tenant', ondelete='RESTRICT'))
    op.create_table('guias_remision',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('tenant_id', sa.BigInteger(), sa.ForeignKey('tenants.id', ondelete='RESTRICT'), nullable=False),
        sa.Column('empresa_id', sa.Integer(), nullable=False),
        sa.Column('clave_idempotencia', sa.String(64), nullable=False), sa.Column('hash_contenido', sa.String(64), nullable=False),
        sa.Column('estado', sa.String(25), nullable=False, server_default='BORRADOR'),
        sa.Column('serie_id', sa.Integer(), sa.ForeignKey('series_gre.id', ondelete='RESTRICT')), sa.Column('correlativo', sa.Integer()),
        sa.Column('origen_almacen_id', sa.Integer(), sa.ForeignKey('almacenes.id', ondelete='RESTRICT'), nullable=False),
        sa.Column('destino_tipo', sa.String(10), nullable=False),
        sa.Column('destino_proyecto_id', sa.Integer(), sa.ForeignKey('proyectos.id', ondelete='RESTRICT')),
        sa.Column('destino_almacen_id', sa.Integer(), sa.ForeignKey('almacenes.id', ondelete='RESTRICT')),
        sa.Column('entrega', JSONB(), nullable=False), sa.Column('partida', JSONB(), nullable=False), sa.Column('llegada', JSONB(), nullable=False),
        sa.Column('destinatario', JSONB(), nullable=False), sa.Column('transporte', JSONB(), nullable=False),
        sa.Column('motivo', sa.String(2), nullable=False), sa.Column('descripcion_motivo', sa.String(100)),
        sa.Column('modalidad', sa.String(2), nullable=False), sa.Column('fecha_inicio_traslado', sa.Date(), nullable=False),
        sa.Column('peso_bruto', sa.Numeric(14, 3), nullable=False), sa.Column('unidad_peso', sa.String(3), nullable=False, server_default='KGM'),
        sa.Column('movimiento_id', sa.Integer(), sa.ForeignKey('movimientos.id', ondelete='RESTRICT')),
        sa.Column('operacion_pendiente_id', sa.BigInteger()),
        sa.Column('creado_por_id', sa.Integer(), sa.ForeignKey('usuarios.id', ondelete='RESTRICT'), nullable=False), *stamps(),
        sa.UniqueConstraint('tenant_id', 'clave_idempotencia', name='uq_guias_remision_idempotencia'),
        sa.UniqueConstraint('serie_id', 'correlativo', name='uq_guias_remision_serie_correlativo'),
        sa.UniqueConstraint('movimiento_id', name='uq_guias_remision_movimiento'),
        sa.CheckConstraint("estado IN ('BORRADOR','VALIDADA','CORRELATIVO_RESERVADO','ENVIADA','RESPUESTA_INCIERTA','ACEPTADA','RECHAZADA','ANULADA')", name='ck_guias_remision_estado'),
        sa.CheckConstraint("destino_tipo IN ('PROYECTO','ALMACEN','TERCERO')", name='ck_guias_remision_destino'),
        sa.CheckConstraint("modalidad IN ('01','02')", name='ck_guias_remision_modalidad'),
        sa.CheckConstraint('peso_bruto > 0', name='ck_guias_remision_peso'),
        sa.CheckConstraint('(correlativo IS NULL) = (serie_id IS NULL)', name='ck_guias_remision_serie_completa'),
        sa.ForeignKeyConstraint(*EMPRESA_FK, name='fk_guias_remision_empresa_tenant', ondelete='RESTRICT'))
    op.create_index('ix_guias_remision_tenant_estado', 'guias_remision', ['tenant_id', 'estado'])
    op.create_table('guias_remision_intentos',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('guia_id', sa.Integer(), sa.ForeignKey('guias_remision.id', ondelete='RESTRICT'), nullable=False, index=True),
        sa.Column('tenant_id', sa.BigInteger(), nullable=False),
        sa.Column('tipo', sa.String(10), nullable=False), sa.Column('resultado', sa.String(12), nullable=False),
        sa.Column('ticket', sa.String(64)), sa.Column('codigo_respuesta', sa.String(10)), sa.Column('mensaje', sa.Text()),
        sa.Column('creado_en', sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("tipo IN ('ENVIO','CONSULTA')", name='ck_gre_intentos_tipo'),
        sa.CheckConstraint("resultado IN ('ACEPTADA','RECHAZADA','PENDIENTE','INCIERTO','ERROR_LOCAL')", name='ck_gre_intentos_resultado'))
    conn = op.get_bind()
    for code, description in CODES.items():
        pid = conn.execute(sa.text("INSERT INTO permisos(codigo,descripcion,origen,activo) VALUES(:c,:d,'SYSTEM_DEFINED',true) RETURNING id"),
                           {'c': code, 'd': description}).scalar_one()
        conn.execute(sa.text("INSERT INTO permiso_tipos_alcance(permiso_id,tipo_recurso) VALUES(:p,'tenant')"), {'p': pid})


def downgrade():
    conn = op.get_bind()
    for code in CODES:
        if conn.execute(sa.text('SELECT EXISTS(SELECT 1 FROM asignaciones_permiso a JOIN permisos p ON p.id=a.permiso_id WHERE p.codigo=:c)'), {'c': code}).scalar_one():
            raise RuntimeError('GRE capability has grants; revoke them before downgrading: ' + code)
        conn.execute(sa.text('DELETE FROM permiso_tipos_alcance WHERE permiso_id=(SELECT id FROM permisos WHERE codigo=:c)'), {'c': code})
        conn.execute(sa.text('DELETE FROM permisos WHERE codigo=:c'), {'c': code})
    for table in ('guias_remision_intentos', 'guias_remision', 'series_gre', 'vehiculos', 'conductores'):
        op.drop_table(table)
