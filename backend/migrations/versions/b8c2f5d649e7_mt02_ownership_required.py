"""MT-02 enforce reviewed root ownership and prevent transfer.

Revision ID: b8c2f5d649e7
Revises: a7b1e4c538d6
"""
from alembic import op
import sqlalchemy as sa

revision='b8c2f5d649e7'
down_revision='a7b1e4c538d6'
branch_labels=None
depends_on=None


def upgrade():
    conn=op.get_bind()
    for table in ('almacenes','productos','auditoria'):
        if conn.execute(sa.text('SELECT count(*) FROM '+table+' WHERE tenant_id IS NULL')).scalar_one():
            raise RuntimeError('Explicit historical ownership backfill required: '+table)
        op.alter_column(table,'tenant_id',existing_type=sa.BigInteger(),nullable=False)
        conn.execute(sa.text('CREATE TRIGGER mt02_'+table+'_immutable BEFORE UPDATE OF tenant_id ON '+table+' FOR EACH ROW EXECUTE FUNCTION mt02_immutable_owner()'))


def downgrade():
    raise RuntimeError('Required company ownership cannot be relaxed automatically.')
