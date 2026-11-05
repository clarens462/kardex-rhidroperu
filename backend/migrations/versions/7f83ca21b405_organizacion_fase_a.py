"""Organizational subunits and membership; no seed, grants or business backfill."""
from alembic import op
import sqlalchemy as sa

revision = '7f83ca21b405'
down_revision = '6e72b910a304'
branch_labels = None
depends_on = None


def upgrade():
    op.create_unique_constraint('uq_usuarios_id_tenant_area', 'usuarios', ['id', 'tenant_id', 'area_organizacional_id'])
    op.create_table('subunidades_organizacionales',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('tenant_id', sa.BigInteger(), nullable=False),
        sa.Column('area_organizacional_id', sa.BigInteger(), nullable=False),
        sa.Column('codigo', sa.String(50), nullable=False),
        sa.Column('nombre', sa.String(150), nullable=False),
        sa.Column('activo', sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column('creado_en', sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column('actualizado_en', sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint('id','tenant_id','area_organizacional_id',name='uq_subunidad_id_tenant_area'),
        sa.UniqueConstraint('tenant_id','area_organizacional_id','codigo',name='uq_subunidad_tenant_area_codigo'),
        sa.ForeignKeyConstraint(['area_organizacional_id','tenant_id'],
            ['areas_organizacionales.id','areas_organizacionales.tenant_id'],
            name='fk_subunidad_area_tenant', ondelete='RESTRICT', onupdate='RESTRICT'))
    op.create_table('usuarios_subunidades',
        sa.Column('usuario_id',sa.Integer(),primary_key=True),
        sa.Column('subunidad_id',sa.Integer(),primary_key=True),
        sa.Column('tenant_id',sa.BigInteger(),nullable=False),
        sa.Column('area_organizacional_id',sa.BigInteger(),nullable=False),
        sa.Column('activo',sa.Boolean(),nullable=False,server_default=sa.true()),
        sa.Column('creado_en',sa.DateTime(timezone=True),nullable=False,server_default=sa.func.now()),
        sa.Column('actualizado_en',sa.DateTime(timezone=True),nullable=False,server_default=sa.func.now()),
        sa.ForeignKeyConstraint(['usuario_id','tenant_id','area_organizacional_id'],
            ['usuarios.id','usuarios.tenant_id','usuarios.area_organizacional_id'],
            name='fk_usuario_subunidad_usuario_tenant_area',ondelete='RESTRICT',onupdate='RESTRICT'),
        sa.ForeignKeyConstraint(['subunidad_id','tenant_id','area_organizacional_id'],
            ['subunidades_organizacionales.id','subunidades_organizacionales.tenant_id','subunidades_organizacionales.area_organizacional_id'],
            name='fk_usuario_subunidad_subunidad_tenant_area',ondelete='RESTRICT',onupdate='RESTRICT'))


def downgrade():
    raise RuntimeError('Organizational membership requires an explicitly reviewed recovery plan; automatic destructive downgrade disabled.')
