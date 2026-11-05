"""Add project ownership and revocable same-tenant participation, no default owner.

Revision ID: d4e8b1f205a3
Revises: c2d7a9e41180
"""
from alembic import op
import sqlalchemy as sa

revision = 'd4e8b1f205a3'
down_revision = 'c2d7a9e41180'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column('proyectos', sa.Column('tenant_id', sa.BigInteger(), nullable=True))
    op.create_foreign_key('fk_proyectos_tenant', 'proyectos', 'tenants', ['tenant_id'], ['id'], ondelete='RESTRICT')
    op.create_unique_constraint('uq_proyectos_id_tenant', 'proyectos', ['id', 'tenant_id'])
    op.create_index('ix_proyectos_tenant_nombre', 'proyectos', ['tenant_id', 'nombre'])
    op.create_unique_constraint('uq_usuarios_id_tenant', 'usuarios', ['id', 'tenant_id'])
    op.create_table('usuarios_proyectos',
        sa.Column('usuario_id', sa.Integer(), primary_key=True),
        sa.Column('proyecto_id', sa.Integer(), primary_key=True),
        sa.Column('tenant_id', sa.BigInteger(), nullable=False),
        sa.Column('activo', sa.Boolean(), nullable=False, server_default=sa.text('true')),
        sa.Column('creado_en', sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column('actualizado_en', sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(['usuario_id','tenant_id'], ['usuarios.id','usuarios.tenant_id'], name='fk_usuarios_proyectos_usuario_tenant', ondelete='RESTRICT'),
        sa.ForeignKeyConstraint(['proyecto_id','tenant_id'], ['proyectos.id','proyectos.tenant_id'], name='fk_usuarios_proyectos_proyecto_tenant', ondelete='RESTRICT'))
    op.create_index('ix_usuarios_proyectos_proyecto_activo', 'usuarios_proyectos', ['proyecto_id','activo'])


def downgrade():
    # Resource ownership is security-authoritative after backfill. An automatic
    # downgrade would reopen global reads and discard memberships; refuse it.
    raise RuntimeError('Restore a verified pre-foundation backup with coordinated code rollback; automatic removal of ownership is forbidden.')
