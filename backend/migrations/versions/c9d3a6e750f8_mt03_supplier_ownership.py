"""MT-03 supplier root and company-safe supplier references.

Revision ID: c9d3a6e750f8
Revises: b8c2f5d649e7
Explicit historical backfill precedes enforcement.
"""
from alembic import op
import sqlalchemy as sa
revision='c9d3a6e750f8'
down_revision='b8c2f5d649e7'
branch_labels=None
depends_on=None

def upgrade():
    op.add_column('proveedores',sa.Column('tenant_id',sa.BigInteger(),nullable=True,server_default=sa.text("NULLIF(current_setting('kardex.tenant_id',true),'')::bigint")))
    op.create_foreign_key('fk_proveedores_tenant','proveedores','tenants',['tenant_id'],['id'],ondelete='RESTRICT')
    op.create_index('ix_proveedores_tenant_id','proveedores',['tenant_id'])
    for field in ('razon_social','ruc'):
        op.drop_index('ix_proveedores_'+field,table_name='proveedores')
        op.create_index('uq_proveedores_tenant_'+field,'proveedores',['tenant_id',field],unique=True)
    conn=op.get_bind()
    conn.execute(sa.text('''CREATE FUNCTION mt03_supplier_reference() RETURNS trigger LANGUAGE plpgsql AS $$
        DECLARE owner bigint; supplier bigint;
        BEGIN
            IF NEW.proveedor_id IS NULL THEN RETURN NEW; END IF;
            SELECT tenant_id INTO supplier FROM proveedores WHERE id=NEW.proveedor_id;
            IF TG_TABLE_NAME='usuarios' THEN owner:=NEW.tenant_id;
            ELSE SELECT tenant_id INTO owner FROM almacenes WHERE id=NEW.almacen_id; END IF;
            IF owner IS DISTINCT FROM supplier OR owner IS NULL THEN
                RAISE EXCEPTION 'Cross-company supplier reference' USING ERRCODE='23514';
            END IF; RETURN NEW;
        END $$'''))
    for table in ('usuarios','movimientos'):
        conn.execute(sa.text('CREATE CONSTRAINT TRIGGER mt03_'+table+'_supplier AFTER INSERT OR UPDATE ON '+table+' DEFERRABLE INITIALLY IMMEDIATE FOR EACH ROW EXECUTE FUNCTION mt03_supplier_reference()'))

def downgrade():
    raise RuntimeError('Verified coordinated recovery required; company ownership cannot be removed automatically.')
