"""MT-08 derived inventory/FIFO company references; no new ownership columns."""
from alembic import op
import sqlalchemy as sa
import json
revision='2f390cedb65e'
down_revision='1e28fbdca54d'
branch_labels=None
depends_on=None
PARENTS={
 'inventarios_fisicos':('almacenes','almacen_id'),
 'inventario_fisico_detalles':('inventarios_fisicos','inventario_id'),
 'operaciones_pendientes_inventario':('inventarios_fisicos','inventario_id'),
 'lotes':('almacenes','almacen_id'),
 'stock_almacen':('almacenes','almacen_id'),
 'consumos_fifo':('movimiento_detalles','movimiento_detalle_id'),
}
TARGETS=('inventarios_fisicos','inventario_fisico_detalles','operaciones_pendientes_inventario','consumos_fifo')
KNOWN={'almacenes','productos','proveedores','usuarios','proyectos','roles','areas_organizacionales','areas_requerimiento',
 'requerimientos','ordenes_compra','movimientos_financieros','cotizaciones','cotizacion_detalles','requerimiento_detalles',
 'movimientos','movimiento_detalles',*PARENTS}


def upgrade():
    conn=op.get_bind();inspector=sa.inspect(conn)
    cases=''.join("WHEN '"+table+"' THEN SELECT mt08_owner('"+parent+"',"+field+") INTO result FROM "+table+" WHERE id=obj; " for table,(parent,field) in PARENTS.items())
    conn.execute(sa.text('''CREATE FUNCTION mt08_owner(tbl text,obj bigint) RETURNS bigint LANGUAGE plpgsql AS $$
       DECLARE result bigint; BEGIN IF obj IS NULL THEN RETURN NULL; END IF; CASE tbl '''+cases+'''
       ELSE result:=mt07_owner(tbl,obj); END CASE; RETURN result; END $$'''))
    conn.execute(sa.text('''CREATE FUNCTION mt08_references() RETURNS trigger LANGUAGE plpgsql AS $$
       DECLARE owner bigint; reference bigint; item jsonb; payload jsonb;
       BEGIN payload:=to_jsonb(NEW); owner:=mt08_owner(TG_TABLE_NAME,NEW.id);
       IF owner IS NULL THEN RAISE EXCEPTION 'Missing inventory company owner' USING ERRCODE='23514'; END IF;
       FOR item IN SELECT value FROM jsonb_array_elements(TG_ARGV[0]::jsonb) LOOP
           reference:=(payload->>(item->>0))::bigint;
           IF reference IS NOT NULL AND mt08_owner(item->>1,reference) IS DISTINCT FROM owner THEN
               RAISE EXCEPTION 'Cross-company inventory reference' USING ERRCODE='23514';
           END IF;
       END LOOP; RETURN NEW; END $$'''))
    for table in TARGETS:
        specs=[]
        for fk in inspector.get_foreign_keys(table):
            if fk['referred_table'] in KNOWN and fk['referred_columns']==['id']:
                specs.append([fk['constrained_columns'][0],fk['referred_table']])
        for field,parent in specs:
            count=conn.execute(sa.text('SELECT count(*) FROM '+table+' WHERE '+field+" IS NOT NULL AND mt08_owner('"+parent+"',"+field+") IS DISTINCT FROM mt08_owner('"+table+"',id)")).scalar_one()
            if count:raise RuntimeError('Existing contradictory inventory company references: '+table+'.'+field)
        argument=json.dumps(specs).replace("'","''")
        conn.execute(sa.text('CREATE CONSTRAINT TRIGGER mt08_'+table+'_references AFTER INSERT OR UPDATE ON '+table+
          " DEFERRABLE INITIALLY IMMEDIATE FOR EACH ROW EXECUTE FUNCTION mt08_references('"+argument+"')"))


def downgrade():
    raise RuntimeError('Verified coordinated recovery required; inventory company references must not be disabled automatically.')
