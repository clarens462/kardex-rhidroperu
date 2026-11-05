"""Require complete explicit ownership after reviewed deployment backfill.

Revision ID: e5f9c2a316b4
Revises: d4e8b1f205a3
"""
from alembic import op
import sqlalchemy as sa

revision = 'e5f9c2a316b4'
down_revision = 'd4e8b1f205a3'
branch_labels = None
depends_on = None


def upgrade():
    conn = op.get_bind()
    missing = conn.execute(sa.text('SELECT count(*) FROM proyectos p LEFT JOIN tenants t ON t.id=p.tenant_id WHERE p.tenant_id IS NULL OR t.id IS NULL')).scalar_one()
    if missing:
        raise RuntimeError('Explicit project ownership backfill required; no default owner is inferred.')
    op.alter_column('proyectos', 'tenant_id', existing_type=sa.BigInteger(), nullable=False)


def downgrade():
    raise RuntimeError('Security-authoritative project ownership cannot be relaxed automatically.')
