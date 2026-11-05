"""Enforce ownership after explicit verified MT-07 transactional backfill."""
from alembic import op
import sqlalchemy as sa
revision='0d17eacb943c'
down_revision='fc06d9ba832b'
branch_labels=None
depends_on=None
ROOTS=('areas_requerimiento','requerimientos','ordenes_compra','movimientos_financieros')
DIRECT=('almacenes','productos','proveedores','usuarios','proyectos','roles','areas_organizacionales',*ROOTS)
PARENTS={
    'areas_requerimiento_almacenes':('areas_requerimiento','area_requerimiento_id'),
    'catalogo_requerimiento_productos':('areas_requerimiento','area_requerimiento_id'),
    'requerimiento_detalles':('requerimientos','requerimiento_id'),
    'requerimiento_eventos':('requerimientos','requerimiento_id'),
    'cotizaciones':('requerimientos','requerimiento_id'),
    'cotizacion_detalles':('cotizaciones','cotizacion_id'),
    'cotizacion_archivos':('cotizaciones','cotizacion_id'),
    'orden_compra_detalles':('ordenes_compra','orden_compra_id'),
    'orden_compra_respuestas_proveedor':('ordenes_compra','orden_compra_id'),
    'movimiento_financiero_detalles':('movimientos_financieros','movimiento_financiero_id'),
    'movimiento_financiero_archivos':('movimientos_financieros','movimiento_financiero_id'),
    'movimientos':('almacenes','almacen_id'),
    'movimiento_detalles':('movimientos','movimiento_id'),
}


def upgrade():
    conn=op.get_bind()
    for table in ROOTS:
        if conn.execute(sa.text('SELECT count(*) FROM '+table+' WHERE tenant_id IS NULL')).scalar_one():
            raise RuntimeError('Explicit MT-07 backfill required: '+table)
        op.alter_column(table,'tenant_id',nullable=False)
        conn.execute(sa.text('CREATE TRIGGER mt07_'+table+'_immutable BEFORE UPDATE OF tenant_id ON '+table+' FOR EACH ROW EXECUTE FUNCTION mt02_immutable_owner()'))
    cases=''.join("WHEN '"+table+"' THEN SELECT tenant_id INTO result FROM "+table+" WHERE id=obj; " for table in DIRECT)
    cases+=''.join("WHEN '"+table+"' THEN SELECT mt07_owner('"+parent+"',"+field+") INTO result FROM "+table+" WHERE id=obj; " for table,(parent,field) in PARENTS.items())
    conn.execute(sa.text('''CREATE FUNCTION mt07_owner(tbl text,obj bigint) RETURNS bigint LANGUAGE plpgsql AS $$
        DECLARE result bigint; BEGIN IF obj IS NULL THEN RETURN NULL; END IF; CASE tbl '''+cases+'''
        ELSE RAISE EXCEPTION 'Unknown ownership table' USING ERRCODE='23514'; END CASE; RETURN result; END $$'''))
    conn.execute(sa.text('''CREATE FUNCTION mt07_references() RETURNS trigger LANGUAGE plpgsql AS $$
        DECLARE owner bigint; reference bigint; specs jsonb; item jsonb; payload jsonb;
        BEGIN payload:=to_jsonb(NEW); owner:=mt07_owner(TG_TABLE_NAME,NEW.id);
        IF owner IS NULL THEN RAISE EXCEPTION 'Missing company owner' USING ERRCODE='23514'; END IF;
        specs:=TG_ARGV[0]::jsonb;
        FOR item IN SELECT value FROM jsonb_array_elements(specs) LOOP
            reference:=(payload->>(item->>0))::bigint;
            IF reference IS NOT NULL AND mt07_owner(item->>1,reference) IS DISTINCT FROM owner THEN
                RAISE EXCEPTION 'Cross-company business reference' USING ERRCODE='23514';
            END IF;
        END LOOP; RETURN NEW; END $$'''))
    # Inspect actual physical FKs, not app model guesses or numeric tenant IDs.
    import json
    inspector=sa.inspect(conn)
    known=set(DIRECT)|set(PARENTS)
    for table in (*ROOTS,*PARENTS):
        if table not in inspector.get_table_names():raise RuntimeError('Unknown actual table: '+table)
        specs=[]
        for fk in inspector.get_foreign_keys(table):
            if fk['referred_table'] in known and fk['referred_columns']==['id']:
                specs.append([fk['constrained_columns'][0],fk['referred_table']])
        argument=json.dumps(specs).replace("'","''")
        conn.execute(sa.text('CREATE CONSTRAINT TRIGGER mt07_'+table+'_references AFTER INSERT OR UPDATE ON '+table+
            " DEFERRABLE INITIALLY IMMEDIATE FOR EACH ROW EXECUTE FUNCTION mt07_references('"+argument+"')"))
        # Every pre-existing reference must satisfy the new contract before commit.
        for field,parent in specs:
            count=conn.execute(sa.text('SELECT count(*) FROM '+table+' WHERE '+field+" IS NOT NULL AND mt07_owner('"+parent+"',"+field+") IS DISTINCT FROM mt07_owner('"+table+"',id)")).scalar_one()
            if count:raise RuntimeError('Contradictory ownership: '+table+'.'+field)


def downgrade():
    raise RuntimeError('Verified coordinated recovery required; company reference constraints must not be disabled automatically.')
