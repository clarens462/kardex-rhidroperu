"""MT-10-S03 immutable company roots and consistent asset/checklist references."""
from alembic import op
import sqlalchemy as sa
import json
revision='637d4012fa92'
down_revision='526c3f01e981'
branch_labels=None
depends_on=None
ROOTS=('activos_hse','checklists_hse')
PARENTS={'activos_hse_asignaciones':('activos_hse','activo_hse_id'),
 'checklist_hse_items':('checklists_hse','checklist_id'),
 'inspecciones_hse':('activos_hse','activo_hse_id'),
 'inspeccion_hse_detalles':('inspecciones_hse','inspeccion_id'),
 'reposiciones_hse':('inspeccion_hse_detalles','inspeccion_detalle_id')}
def upgrade():
    c=op.get_bind()
    for t in ROOTS:
        if c.execute(sa.text('SELECT count(*) FROM '+t+' WHERE tenant_id IS NULL')).scalar_one():raise RuntimeError('Explicit verified backfill required: '+t)
        op.alter_column(t,'tenant_id',existing_type=sa.BigInteger(),nullable=False)
        c.execute(sa.text('CREATE TRIGGER mt10s03_'+t+'_immutable BEFORE UPDATE OF tenant_id ON '+t+' FOR EACH ROW EXECUTE FUNCTION mt02_immutable_owner()'))
    cases=''.join("WHEN '"+t+"' THEN SELECT tenant_id INTO result FROM "+t+" WHERE id=obj; " for t in ROOTS)
    cases+=''.join("WHEN '"+t+"' THEN SELECT mt10s03_owner('"+p+"',"+f+") INTO result FROM "+t+" WHERE id=obj; " for t,(p,f) in PARENTS.items())
    c.execute(sa.text('''CREATE FUNCTION mt10s03_owner(tbl text,obj bigint) RETURNS bigint LANGUAGE plpgsql AS $$
      DECLARE result bigint; BEGIN IF obj IS NULL THEN RETURN NULL; END IF; CASE tbl '''+cases+'''
      ELSE result:=mt10s02_owner(tbl,obj); END CASE; RETURN result; END $$'''))
    c.execute(sa.text('''CREATE FUNCTION mt10s03_references() RETURNS trigger LANGUAGE plpgsql AS $$
      DECLARE owner bigint; reference bigint; item jsonb; payload jsonb;
      BEGIN payload:=to_jsonb(NEW); owner:=mt10s03_owner(TG_TABLE_NAME,NEW.id);
      IF owner IS NULL THEN RAISE EXCEPTION 'Missing HSE company owner' USING ERRCODE='23514'; END IF;
      FOR item IN SELECT value FROM jsonb_array_elements(TG_ARGV[0]::jsonb) LOOP
        reference:=(payload->>(item->>0))::bigint;
        IF reference IS NOT NULL AND mt10s03_owner(item->>1,reference) IS DISTINCT FROM owner THEN
          RAISE EXCEPTION 'Cross-company HSE reference' USING ERRCODE='23514'; END IF;
      END LOOP; RETURN NEW; END $$'''))
    c.execute(sa.text('''CREATE FUNCTION mt10s03_derived_immutable() RETURNS trigger LANGUAGE plpgsql AS $$
      BEGIN IF mt10s03_owner(TG_ARGV[0],(to_jsonb(OLD)->>TG_ARGV[1])::bigint)
        IS DISTINCT FROM mt10s03_owner(TG_ARGV[0],(to_jsonb(NEW)->>TG_ARGV[1])::bigint) THEN
        RAISE EXCEPTION 'Company ownership transfer forbidden' USING ERRCODE='23514';
      END IF; RETURN NEW; END $$'''))
    for t,(parent,field) in PARENTS.items():
        c.execute(sa.text('CREATE TRIGGER mt10s03_'+t+'_owner BEFORE UPDATE OF '+field+' ON '+t+" FOR EACH ROW EXECUTE FUNCTION mt10s03_derived_immutable('"+parent+"','"+field+"')"))
    inspector=sa.inspect(c)
    known=set(ROOTS)|set(PARENTS)|{'productos','lotes','almacenes','usuarios','proyectos','trabajadores','movimientos','movimiento_detalles'}
    for t in (*ROOTS,*PARENTS):
        specs=[[f['constrained_columns'][0],f['referred_table']] for f in inspector.get_foreign_keys(t) if f['referred_table'] in known and f['referred_columns']==['id']]
        for field,parent in specs:
            if c.execute(sa.text('SELECT count(*) FROM '+t+' WHERE '+field+" IS NOT NULL AND mt10s03_owner('"+parent+"',"+field+") IS DISTINCT FROM mt10s03_owner('"+t+"',id)")).scalar_one():raise RuntimeError('Existing contradictory HSE reference: '+t+'.'+field)
        arg=json.dumps(specs).replace("'","''")
        c.execute(sa.text('CREATE CONSTRAINT TRIGGER mt10s03_'+t+'_references AFTER INSERT OR UPDATE ON '+t+" DEFERRABLE INITIALLY IMMEDIATE FOR EACH ROW EXECUTE FUNCTION mt10s03_references('"+arg+"')"))
def downgrade():
    raise RuntimeError('Verified coordinated recovery required; never relax reference protection automatically.')
