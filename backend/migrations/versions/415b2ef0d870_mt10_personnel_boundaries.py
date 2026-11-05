"""MT-10-S02 immutable roots and derived HSE personnel/type references."""
from alembic import op
import sqlalchemy as sa
import json
revision='415b2ef0d870'
down_revision='304a1defc76f'
branch_labels=None
depends_on=None
ROOTS=('cargos','trabajadores','tipos_epp')
PARENTS={'productos_epp':('productos','producto_id'),'matrices_epp':('cargos','cargo_id'),
 'matriz_epp_detalles':('matrices_epp','matriz_epp_id'),
 'entregas_epp':('movimientos','movimiento_id'),'entregas_epp_detalles':('entregas_epp','entrega_epp_id'),
 'maar_reportes':('proyectos','proyecto_id'),'maar_seguimientos':('maar_reportes','maar_id'),
 'maar_evidencias':('maar_reportes','maar_id')}
KNOWN=set(ROOTS)|set(PARENTS)|{'productos','almacenes','usuarios','proyectos','movimientos','movimiento_detalles','lotes','inventarios_fisicos','consumos_fifo'}
def upgrade():
    conn=op.get_bind()
    for table in ROOTS:
        if conn.execute(sa.text('SELECT count(*) FROM '+table+' WHERE tenant_id IS NULL')).scalar_one():
            raise RuntimeError('Verified explicit personnel backfill required: '+table)
        op.alter_column(table,'tenant_id',existing_type=sa.BigInteger(),nullable=False)
        conn.execute(sa.text('CREATE TRIGGER mt10s02_'+table+'_immutable BEFORE UPDATE OF tenant_id ON '+table+' FOR EACH ROW EXECUTE FUNCTION mt02_immutable_owner()'))
    cases=''.join("WHEN '"+t+"' THEN SELECT tenant_id INTO result FROM "+t+" WHERE id=obj; " for t in ROOTS)
    cases+=''.join("WHEN '"+t+"' THEN SELECT mt10s02_owner('"+p+"',"+field+") INTO result FROM "+t+" WHERE id=obj; " for t,(p,field) in PARENTS.items())
    conn.execute(sa.text('''CREATE FUNCTION mt10s02_owner(tbl text,obj bigint) RETURNS bigint LANGUAGE plpgsql AS $$
      DECLARE result bigint; BEGIN IF obj IS NULL THEN RETURN NULL; END IF; CASE tbl '''+cases+'''
      ELSE result:=mt08_owner(tbl,obj); END CASE; RETURN result; END $$'''))
    conn.execute(sa.text('''CREATE FUNCTION mt10s02_references() RETURNS trigger LANGUAGE plpgsql AS $$
      DECLARE owner bigint; reference bigint; item jsonb; payload jsonb;
      BEGIN payload:=to_jsonb(NEW); owner:=mt10s02_owner(TG_TABLE_NAME,NEW.id);
      IF owner IS NULL THEN RAISE EXCEPTION 'Missing personnel company owner' USING ERRCODE='23514'; END IF;
      FOR item IN SELECT value FROM jsonb_array_elements(TG_ARGV[0]::jsonb) LOOP
        reference:=(payload->>(item->>0))::bigint;
        IF reference IS NOT NULL AND mt10s02_owner(item->>1,reference) IS DISTINCT FROM owner THEN
          RAISE EXCEPTION 'Cross-company personnel reference' USING ERRCODE='23514'; END IF;
      END LOOP; RETURN NEW; END $$'''))
    conn.execute(sa.text('''CREATE FUNCTION mt10s02_derived_immutable() RETURNS trigger LANGUAGE plpgsql AS $$
      DECLARE previous_owner bigint; next_owner bigint;
      BEGIN previous_owner:=mt10s02_owner(TG_ARGV[0],(to_jsonb(OLD)->>TG_ARGV[1])::bigint);
      next_owner:=mt10s02_owner(TG_ARGV[0],(to_jsonb(NEW)->>TG_ARGV[1])::bigint);
      IF previous_owner IS DISTINCT FROM next_owner THEN
        RAISE EXCEPTION 'Company ownership transfer forbidden' USING ERRCODE='23514';
      END IF; RETURN NEW; END $$'''))
    for table,(parent,field) in PARENTS.items():
        conn.execute(sa.text('CREATE TRIGGER mt10s02_'+table+'_owner BEFORE UPDATE OF '+field+' ON '+table+
            " FOR EACH ROW EXECUTE FUNCTION mt10s02_derived_immutable('"+parent+"','"+field+"')"))
    inspector=sa.inspect(conn)
    for table in (*ROOTS,*PARENTS):
        specs=[[f['constrained_columns'][0],f['referred_table']] for f in inspector.get_foreign_keys(table)
            if f['referred_table'] in KNOWN and f['referred_columns']==['id']]
        for field,parent in specs:
            count=conn.execute(sa.text('SELECT count(*) FROM '+table+' WHERE '+field+" IS NOT NULL AND mt10s02_owner('"+parent+"',"+field+") IS DISTINCT FROM mt10s02_owner('"+table+"',id)")).scalar_one()
            if count:raise RuntimeError('Existing contradictory personnel reference: '+table+'.'+field)
        arg=json.dumps(specs).replace("'","''")
        conn.execute(sa.text('CREATE CONSTRAINT TRIGGER mt10s02_'+table+'_references AFTER INSERT OR UPDATE ON '+table+
            " DEFERRABLE INITIALLY IMMEDIATE FOR EACH ROW EXECUTE FUNCTION mt10s02_references('"+arg+"')"))
def downgrade():
    raise RuntimeError('Verified coordinated recovery required; never disable reference protection automatically.')
