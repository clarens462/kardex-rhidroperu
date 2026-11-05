"""MT-10-S03 explicit asset and checklist ownership; separate verified backfill."""
from alembic import op
import sqlalchemy as sa
revision='526c3f01e981'
down_revision='415b2ef0d870'
branch_labels=None
depends_on=None
ROOTS={'activos_hse':(('codigo',),('qr_codigo',)), 'checklists_hse':(('codigo','version'),)}
def upgrade():
    for table,keys in ROOTS.items():
        op.add_column(table,sa.Column('tenant_id',sa.BigInteger(),nullable=True))
        op.create_foreign_key('fk_'+table+'_tenant',table,'tenants',['tenant_id'],['id'],ondelete='RESTRICT')
        op.create_index('ix_'+table+'_tenant_id',table,['tenant_id'])
        for fields in keys:
            suffix='_'.join(fields)
            op.drop_constraint('uq_'+table+'_'+suffix,table,type_='unique')
            op.create_unique_constraint('uq_'+table+'_tenant_'+suffix,table,['tenant_id',*fields])
def downgrade():
    raise RuntimeError('Verified coordinated recovery required; never relax ownership automatically.')
