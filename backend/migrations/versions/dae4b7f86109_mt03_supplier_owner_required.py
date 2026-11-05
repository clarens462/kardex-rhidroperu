"""MT-03 require reviewed supplier ownership and forbid transfer.
Revision ID: dae4b7f86109
Revises: c9d3a6e750f8
"""
from alembic import op
import sqlalchemy as sa
revision='dae4b7f86109'
down_revision='c9d3a6e750f8'
branch_labels=None
depends_on=None
def upgrade():
    conn=op.get_bind()
    if conn.execute(sa.text('SELECT count(*) FROM proveedores WHERE tenant_id IS NULL')).scalar_one():
        raise RuntimeError('Explicit supplier ownership mapping required')
    op.alter_column('proveedores','tenant_id',existing_type=sa.BigInteger(),nullable=False)
    conn.execute(sa.text('CREATE TRIGGER mt03_proveedores_immutable BEFORE UPDATE OF tenant_id ON proveedores FOR EACH ROW EXECUTE FUNCTION mt02_immutable_owner()'))
def downgrade():
    raise RuntimeError('Required supplier ownership cannot be relaxed automatically.')
