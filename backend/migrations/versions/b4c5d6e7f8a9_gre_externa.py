"""POST_V9_SUCCESSOR_V10, solo para clones hasta su autorización. Registro de GRE emitida fuera de Kardex y su vínculo con la entrega. Solo añade."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

revision = 'b4c5d6e7f8a9'
down_revision = 'a3b4c5d6e7f8'
branch_labels = None
depends_on = None

DOCUMENTO_V7 = "(modo_documental LIKE 'EXCEPCION%') = (excepcion_codigo IS NOT NULL) AND (modo_documental LIKE 'EXCEPCION%') = (guia_id IS NULL)"
DOCUMENTO = "(modo_documental LIKE 'EXCEPCION%') = (excepcion_codigo IS NOT NULL) AND (modo_documental IN ('GRE','GRE_ENSAYO')) = (guia_id IS NOT NULL) AND (modo_documental LIKE 'GRE_EXTERNA%') = (gre_externa_id IS NOT NULL)"


def upgrade():
    op.create_table('gre_externas',
        sa.Column('id', sa.BigInteger(), primary_key=True),
        sa.Column('tenant_id', sa.BigInteger(), sa.ForeignKey('tenants.id', ondelete='RESTRICT'), nullable=False, index=True),
        sa.Column('empresa_id', sa.BigInteger(), sa.ForeignKey('empresas_gestionadas.id', ondelete='RESTRICT'), nullable=False),
        sa.Column('proyecto_id', sa.Integer(), sa.ForeignKey('proyectos.id', ondelete='RESTRICT'), nullable=False, index=True),
        sa.Column('ruc_emisor', sa.String(11), nullable=False), sa.Column('serie', sa.String(4), nullable=False), sa.Column('correlativo', sa.Integer(), nullable=False),
        sa.Column('fecha_emision', sa.Date(), nullable=False), sa.Column('fecha_traslado', sa.Date(), nullable=False), sa.Column('materiales', JSONB(), nullable=False),
        sa.Column('estado', sa.String(30), nullable=False, server_default='PENDIENTE'), sa.Column('consulta_fecha', sa.Date()), sa.Column('emisor_contrastado', sa.Boolean(), nullable=False, server_default=sa.false()), sa.Column('traslado_contrastado', sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column('evidencia_ruta', sa.String(300)), sa.Column('evidencia_sha256', sa.String(64)), sa.Column('evidencia_mime', sa.String(100)),
        sa.Column('consulta_ruta', sa.String(300)), sa.Column('consulta_sha256', sa.String(64)), sa.Column('consulta_mime', sa.String(100)), sa.Column('consulta_resultado', sa.String(20)), sa.Column('consulta_observacion', sa.Text()),
        sa.Column('registrado_por_id', sa.Integer(), sa.ForeignKey('usuarios.id', ondelete='RESTRICT'), nullable=False), sa.Column('verificado_por_id', sa.Integer(), sa.ForeignKey('usuarios.id', ondelete='RESTRICT')), sa.Column('verificado_en', sa.DateTime(timezone=True)),
        sa.Column('movimiento_id', sa.Integer(), sa.ForeignKey('movimientos.id', ondelete='RESTRICT')),
        sa.Column('creado_en', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False), sa.Column('actualizado_en', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint('tenant_id', 'ruc_emisor', 'serie', 'correlativo', name='uq_gre_externas_documento'), sa.UniqueConstraint('movimiento_id', name='uq_gre_externas_movimiento'),
        sa.CheckConstraint("estado IN ('PENDIENTE','PENDIENTE_VERIFICACION','VERIFICADA_MANUAL','INCIERTA','RECHAZADA')", name='ck_gre_externas_estado'),
        sa.CheckConstraint("estado <> 'VERIFICADA_MANUAL' OR (verificado_por_id IS NOT NULL AND verificado_por_id <> registrado_por_id AND consulta_sha256 IS NOT NULL AND consulta_sha256 <> evidencia_sha256 AND consulta_fecha IS NOT NULL AND emisor_contrastado AND traslado_contrastado)", name='ck_gre_externas_doble_control'))
    op.add_column('entrega_operaciones', sa.Column('gre_externa_id', sa.BigInteger(), sa.ForeignKey('gre_externas.id', ondelete='RESTRICT'), nullable=True))
    op.create_unique_constraint('uq_entrega_operaciones_gre_externa', 'entrega_operaciones', ['gre_externa_id'])
    op.drop_constraint('ck_entrega_operaciones_modo', 'entrega_operaciones'); op.drop_constraint('ck_entrega_operaciones_documento', 'entrega_operaciones')
    op.alter_column('entrega_operaciones', 'modo_documental', existing_type=sa.String(16), type_=sa.String(32), existing_nullable=False)
    op.create_check_constraint('ck_entrega_operaciones_modo', 'entrega_operaciones', "modo_documental IN ('GRE','GRE_ENSAYO','EXCEPCION','EXCEPCION_ENSAYO','GRE_EXTERNA','GRE_EXTERNA_ENSAYO')")
    op.create_check_constraint('ck_entrega_operaciones_documento', 'entrega_operaciones', DOCUMENTO)
    op.execute('GRANT SELECT, INSERT, UPDATE ON gre_externas TO kardex_app'); op.execute('GRANT USAGE, SELECT ON SEQUENCE gre_externas_id_seq TO kardex_app')


def downgrade():
    op.drop_constraint('ck_entrega_operaciones_documento', 'entrega_operaciones'); op.drop_constraint('ck_entrega_operaciones_modo', 'entrega_operaciones')
    op.create_check_constraint('ck_entrega_operaciones_modo', 'entrega_operaciones', "modo_documental IN ('GRE','GRE_ENSAYO','EXCEPCION','EXCEPCION_ENSAYO')")
    op.create_check_constraint('ck_entrega_operaciones_documento', 'entrega_operaciones', DOCUMENTO_V7)
    op.alter_column('entrega_operaciones', 'modo_documental', existing_type=sa.String(32), type_=sa.String(16), existing_nullable=False)
    op.drop_constraint('uq_entrega_operaciones_gre_externa', 'entrega_operaciones'); op.drop_column('entrega_operaciones', 'gre_externa_id'); op.drop_table('gre_externas')
