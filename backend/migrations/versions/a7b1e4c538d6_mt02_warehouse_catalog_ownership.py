"""MT-02 company roots and warehouse/product/origin integrity.

Revision ID: a7b1e4c538d6
Revises: f6a0d3b427c5
Backfill is a separate explicitly reviewed deployment transaction.
"""
from alembic import op
import sqlalchemy as sa

revision='a7b1e4c538d6'
down_revision='f6a0d3b427c5'
branch_labels=None
depends_on=None


def upgrade():
    for table in ('almacenes','productos','auditoria'):
        op.add_column(table,sa.Column('tenant_id',sa.BigInteger(),nullable=True,
            server_default=sa.text("NULLIF(current_setting('kardex.tenant_id',true),'')::bigint")))
        op.create_foreign_key('fk_'+table+'_tenant',table,'tenants',['tenant_id'],['id'],ondelete='RESTRICT')
        op.create_index('ix_'+table+'_tenant_id',table,['tenant_id'])
    for table in ('almacenes','productos'):
        # Identical canonical warehouse/SKU codes are independent company data.
        # Preserve uniqueness within each company, not a cross-company namespace.
        op.drop_index('ix_'+table+'_codigo',table_name=table)
        op.create_index('uq_'+table+'_tenant_codigo',table,['tenant_id','codigo'],unique=True)
    conn=op.get_bind()
    conn.execute(sa.text("INSERT INTO modulos(codigo,nombre,activo) VALUES ('warehouse','Almacenes y catalogos',TRUE)"))
    # No tenant enablement and no operational grants are inserted.
    conn.execute(sa.text('''CREATE FUNCTION mt02_immutable_owner() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN IF OLD.tenant_id IS DISTINCT FROM NEW.tenant_id THEN
            RAISE EXCEPTION 'Company ownership cannot be transferred' USING ERRCODE='23514';
        END IF; RETURN NEW; END $$'''))
    conn.execute(sa.text('''CREATE FUNCTION mt02_audit_owner() RETURNS trigger LANGUAGE plpgsql AS $$
        DECLARE actor bigint; context_id bigint;
        BEGIN
            context_id := NULLIF(current_setting('kardex.tenant_id',true),'')::bigint;
            IF NEW.usuario_id IS NOT NULL THEN SELECT tenant_id INTO actor FROM usuarios WHERE id=NEW.usuario_id; END IF;
            NEW.tenant_id := COALESCE(NEW.tenant_id,context_id,actor);
            IF (actor IS NOT NULL AND actor <> NEW.tenant_id) OR (context_id IS NOT NULL AND context_id <> NEW.tenant_id) THEN
                RAISE EXCEPTION 'Cross-company audit actor' USING ERRCODE='23514';
            END IF; RETURN NEW;
        END $$'''))
    conn.execute(sa.text('CREATE TRIGGER mt02_audit_owner BEFORE INSERT ON auditoria FOR EACH ROW EXECUTE FUNCTION mt02_audit_owner()'))
    conn.execute(sa.text('''CREATE FUNCTION mt02_stock_references() RETURNS trigger LANGUAGE plpgsql AS $$
        DECLARE warehouse bigint; product bigint; source_warehouse bigint;
        BEGIN
            SELECT tenant_id INTO warehouse FROM almacenes WHERE id=NEW.almacen_id;
            SELECT tenant_id INTO product FROM productos WHERE id=NEW.producto_id;
            IF warehouse IS DISTINCT FROM product OR warehouse IS NULL THEN
                RAISE EXCEPTION 'Cross-company warehouse/product reference' USING ERRCODE='23514';
            END IF;
            IF TG_TABLE_NAME='lotes' THEN
              IF NEW.movimiento_detalle_origen_id IS NOT NULL THEN
                SELECT a.tenant_id INTO source_warehouse
                FROM movimiento_detalles d JOIN movimientos m ON m.id=d.movimiento_id JOIN almacenes a ON a.id=m.almacen_id
                WHERE d.id=NEW.movimiento_detalle_origen_id;
                IF source_warehouse IS DISTINCT FROM warehouse THEN
                    RAISE EXCEPTION 'Cross-company lot origin' USING ERRCODE='23514';
                END IF;
              END IF;
            END IF; RETURN NEW;
        END $$'''))
    conn.execute(sa.text('''CREATE FUNCTION mt02_movement_references() RETURNS trigger LANGUAGE plpgsql AS $$
        DECLARE owner bigint; project bigint; actor bigint; product bigint;
        BEGIN
            IF TG_TABLE_NAME='movimientos' THEN
                SELECT tenant_id INTO owner FROM almacenes WHERE id=NEW.almacen_id;
                IF NEW.proyecto_id IS NOT NULL THEN SELECT tenant_id INTO project FROM proyectos WHERE id=NEW.proyecto_id;
                    IF project IS DISTINCT FROM owner THEN RAISE EXCEPTION 'Cross-company project reference' USING ERRCODE='23514'; END IF;
                END IF;
                IF NEW.usuario_id IS NOT NULL THEN SELECT tenant_id INTO actor FROM usuarios WHERE id=NEW.usuario_id;
                    IF actor IS DISTINCT FROM owner THEN RAISE EXCEPTION 'Cross-company movement actor' USING ERRCODE='23514'; END IF;
                END IF;
            ELSE
                SELECT a.tenant_id INTO owner FROM movimientos m JOIN almacenes a ON a.id=m.almacen_id WHERE m.id=NEW.movimiento_id;
                SELECT tenant_id INTO product FROM productos WHERE id=NEW.producto_id;
                IF owner IS DISTINCT FROM product OR owner IS NULL THEN RAISE EXCEPTION 'Cross-company movement product' USING ERRCODE='23514'; END IF;
            END IF; RETURN NEW;
        END $$'''))
    for table in ('stock_almacen','lotes'):
        conn.execute(sa.text('CREATE CONSTRAINT TRIGGER mt02_'+table+'_references AFTER INSERT OR UPDATE ON '+table+' DEFERRABLE INITIALLY IMMEDIATE FOR EACH ROW EXECUTE FUNCTION mt02_stock_references()'))
    for table in ('movimientos','movimiento_detalles'):
        conn.execute(sa.text('CREATE CONSTRAINT TRIGGER mt02_'+table+'_references AFTER INSERT OR UPDATE ON '+table+' DEFERRABLE INITIALLY IMMEDIATE FOR EACH ROW EXECUTE FUNCTION mt02_movement_references()'))


def downgrade():
    raise RuntimeError('Security-authoritative ownership requires coordinated verified recovery, not automatic downgrade.')
