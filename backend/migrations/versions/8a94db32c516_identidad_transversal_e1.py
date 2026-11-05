"""Dormant E1 identity links. No user/grant backfill, seeds or V2 activation."""
from alembic import op
import sqlalchemy as sa

revision = '8a94db32c516'
down_revision = '7f83ca21b405'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table('identidades_acceso',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('activo', sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column('creado_en', sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column('actualizado_en', sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()))
    op.add_column('usuarios', sa.Column('identidad_id', sa.Integer(), nullable=True))
    op.add_column('usuarios', sa.Column('identidad_vinculo_activo', sa.Boolean(),
                                      nullable=False, server_default=sa.false()))
    op.add_column('usuarios', sa.Column('identidad_control', sa.Boolean(),
                                      nullable=False, server_default=sa.false()))
    op.create_foreign_key('fk_usuario_identidad', 'usuarios', 'identidades_acceso',
                          ['identidad_id'], ['id'], ondelete='RESTRICT')
    op.create_unique_constraint('uq_usuarios_identidad_tenant', 'usuarios', ['identidad_id', 'tenant_id'])
    op.create_check_constraint('ck_usuario_identidad_vinculo', 'usuarios',
                               'NOT identidad_vinculo_activo OR identidad_id IS NOT NULL')
    op.create_check_constraint('ck_usuario_identidad_control', 'usuarios',
                               'NOT identidad_control OR identidad_id IS NOT NULL')
    op.create_index('uq_usuario_identidad_control', 'usuarios', ['identidad_id'],
                    unique=True, postgresql_where=sa.text('identidad_control'))


def downgrade():
    raise RuntimeError('E1 identity links require a reviewed recovery plan; destructive downgrade disabled.')
