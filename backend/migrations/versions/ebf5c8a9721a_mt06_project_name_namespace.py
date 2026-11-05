"""MT-06 company-local project names, preserving all project/business rows.

Revision ID: ebf5c8a9721a
Revises: dae4b7f86109
"""
from alembic import op
revision='ebf5c8a9721a'
down_revision='dae4b7f86109'
branch_labels=None
depends_on=None


def upgrade():
    op.drop_index('ix_proyectos_nombre',table_name='proyectos')
    op.drop_index('ix_proyectos_tenant_nombre',table_name='proyectos')
    op.create_index('ix_proyectos_tenant_nombre','proyectos',['tenant_id','nombre'],unique=True)


def downgrade():
    # Independent companies may legitimately have equal names after upgrade.
    # Recreating global uniqueness is not a safe automatic security downgrade.
    raise RuntimeError('Verified coordinated recovery required; project company namespaces cannot be merged automatically.')
