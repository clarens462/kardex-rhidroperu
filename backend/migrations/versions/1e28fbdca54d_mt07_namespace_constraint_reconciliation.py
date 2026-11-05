"""Remove verified historical redundant global code constraints, retain tenant UQs."""
from alembic import op
import sqlalchemy as sa
revision='1e28fbdca54d'
down_revision='0d17eacb943c'
branch_labels=None
depends_on=None


def upgrade():
    inspector=sa.inspect(op.get_bind())
    for table,global_name,tenant_name in (
        ('areas_requerimiento','uq_areas_requerimiento_codigo','uq_area_requerimiento_tenant_codigo'),
        ('requerimientos','uq_requerimientos_codigo','uq_requerimiento_tenant_codigo')):
        constraints={c['name']:c['column_names'] for c in inspector.get_unique_constraints(table)}
        if constraints.get(global_name)!=['codigo'] or constraints.get(tenant_name)!=['tenant_id','codigo']:
            raise RuntimeError('Namespace reconciliation contract changed: '+table)
        op.drop_constraint(global_name,table,type_='unique')


def downgrade():
    raise RuntimeError('Company namespaces cannot be merged automatically; verified coordinated recovery required.')
