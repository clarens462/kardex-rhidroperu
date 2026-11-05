"""MT-07 explicit roots and company-local namespaces; no business-row rewrites."""
from alembic import op
import sqlalchemy as sa
revision='fc06d9ba832b'
down_revision='ebf5c8a9721a'
branch_labels=None
depends_on=None
ROOTS=('areas_requerimiento','requerimientos','ordenes_compra','movimientos_financieros')


def upgrade():
    for table in ROOTS:
        op.add_column(table,sa.Column('tenant_id',sa.BigInteger(),nullable=True,
            server_default=sa.text("NULLIF(current_setting('kardex.tenant_id',true),'')::bigint")))
        op.create_foreign_key('fk_mt07_'+table+'_tenant',table,'tenants',['tenant_id'],['id'],ondelete='RESTRICT')
        op.create_index('ix_'+table+'_tenant_id',table,['tenant_id'])
    for table,name in (('areas_requerimiento','uq_area_requerimiento_tenant_codigo'),('requerimientos','uq_requerimiento_tenant_codigo')):
        op.drop_index('ix_'+table+'_codigo',table_name=table)
        op.create_index('ix_'+table+'_codigo',table,['codigo'])
        op.create_unique_constraint(name,table,['tenant_id','codigo'])
    op.drop_constraint('uq_orden_compra_codigo_version','ordenes_compra',type_='unique')
    op.create_unique_constraint('uq_orden_compra_codigo_version','ordenes_compra',['tenant_id','codigo','version'])


def downgrade():
    raise RuntimeError('Company namespaces cannot be merged automatically; verified coordinated recovery required.')
