"""MT-10-S02 explicit personnel/type company roots; backfill precedes enforcement."""
from alembic import op
import sqlalchemy as sa
revision='304a1defc76f'
down_revision='2f390cedb65e'
branch_labels=None
depends_on=None
ROOTS={'cargos':('nombre',),'trabajadores':('documento',),'tipos_epp':('codigo','nombre')}
def upgrade():
    for table,fields in ROOTS.items():
        op.add_column(table,sa.Column('tenant_id',sa.BigInteger(),nullable=True))
        op.create_foreign_key('fk_'+table+'_tenant',table,'tenants',['tenant_id'],['id'],ondelete='RESTRICT')
        op.create_index('ix_'+table+'_tenant_id',table,['tenant_id'])
        for field in fields:
            op.drop_index('ix_'+table+'_'+field,table_name=table)
            op.create_index('ix_'+table+'_'+field,table,[field],unique=False)
            op.create_unique_constraint('uq_'+table+'_tenant_'+field,table,['tenant_id',field])
def downgrade():
    raise RuntimeError('Verified coordinated recovery required; do not relax ownership.')
