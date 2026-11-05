"""Supplier declared offerings; no catalogue products, stock, grants or backfill."""
from alembic import op
import sqlalchemy as sa

revision = '6e72b910a304'
down_revision = '5d91a04c2f12'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column('proveedores', sa.Column('detalle_oferta', sa.Text(), nullable=True))
    op.create_unique_constraint('uq_proveedores_tenant_id','proveedores',['tenant_id','id'])
    op.create_table('proveedores_oferta_categorias',
        sa.Column('tenant_id',sa.BigInteger(),nullable=False),
        sa.Column('proveedor_id',sa.Integer(),nullable=False),
        sa.Column('categoria',sa.String(30),nullable=False),
        sa.PrimaryKeyConstraint('tenant_id','proveedor_id','categoria'),
        sa.ForeignKeyConstraint(['tenant_id','proveedor_id'],['proveedores.tenant_id','proveedores.id'],name='fk_proveedor_oferta_owner',ondelete='CASCADE'),
        sa.CheckConstraint("categoria IN ('EPP','HERRAMIENTAS','REPUESTOS','ELECTRICOS','CONSTRUCCION','MANTENIMIENTO','TRANSPORTE','OTROS')",name='ck_proveedor_oferta_categoria'))


def downgrade():
    db=op.get_bind()
    db.execute(sa.text('LOCK TABLE public.proveedores,public.proveedores_oferta_categorias IN ACCESS EXCLUSIVE MODE'))
    if db.execute(sa.text('SELECT EXISTS(SELECT 1 FROM proveedores WHERE detalle_oferta IS NOT NULL) OR EXISTS(SELECT 1 FROM proveedores_oferta_categorias)')).scalar_one():
        raise RuntimeError('Supplier offerings exist; refuse lossy downgrade.')
    op.drop_table('proveedores_oferta_categorias')
    op.drop_constraint('uq_proveedores_tenant_id','proveedores',type_='unique')
    op.drop_column('proveedores','detalle_oferta')
