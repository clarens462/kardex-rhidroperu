"""PROPOSED ONLY. Hardening of the two inert offline outbox tables; not in the principal Alembic versions directory.

Revision f6b2a0c1d2e3; parent e5c1f09a2026. Touches ONLY gre_outbox_5e/gre_outbox_eventos_5e and their functions.
- FORCE row level security by tenant+empresa transaction scope (adapter sets it; superusers still bypass).
- Guard functions SECURITY DEFINER with fixed search_path, so a worker needs no ERP table privileges.
- No PUBLIC privileges; worker grants are a separate DBA step (GRANTS_TEMPLATE.sql).
- DELETE/TRUNCATE denied (retention hold); receipts may not carry secret-like keys; lease bounded.
Fixture schema argument is Python-test-only, never an environment activation switch.
"""
from alembic import op
import re
revision='f6b2a0c1d2e3'
down_revision='e5c1f09a2026'
branch_labels=None
depends_on=None

SCOPE="tenant_id=NULLIF(current_setting('kardex.gre5e_tenant',true),'')::bigint AND empresa_id=NULLIF(current_setting('kardex.gre5e_empresa',true),'')::bigint"
SECRET_KEYS="ARRAY['access_token','token','refresh_token','client_secret','clave_sol','usuario_sol','password','authorization','cookie','set-cookie']"

DDL=f'''
REVOKE ALL ON __S__.gre_outbox_5e,__S__.gre_outbox_eventos_5e FROM PUBLIC;
REVOKE ALL ON FUNCTION __S__.gre5e_guard(),__S__.gre5e_audit_guard() FROM PUBLIC;
ALTER FUNCTION __S__.gre5e_guard() SECURITY DEFINER SET search_path=pg_catalog,pg_temp;
ALTER FUNCTION __S__.gre5e_audit_guard() SECURITY DEFINER SET search_path=pg_catalog,pg_temp;
ALTER TABLE __S__.gre_outbox_5e ADD CONSTRAINT ck_gre_outbox_5e_recibo_saneado
 CHECK(jsonb_typeof(recibo)='object' AND NOT (recibo ?| {SECRET_KEYS}) AND octet_length(recibo::text)<=8000);
ALTER TABLE __S__.gre_outbox_5e ADD CONSTRAINT ck_gre_outbox_5e_lease_acotado
 CHECK(lease_hasta IS NULL OR lease_hasta<=actualizado_en+interval '301 seconds');
ALTER TABLE __S__.gre_outbox_eventos_5e ADD CONSTRAINT ck_gre_outbox_eventos_5e_saneado
 CHECK(jsonb_typeof(payload)='object' AND NOT (payload ?| {SECRET_KEYS}) AND NOT (coalesce(payload->'recibo','{{}}'::jsonb) ?| {SECRET_KEYS}));
CREATE FUNCTION __S__.gre5e_retention_guard() RETURNS trigger LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
BEGIN RAISE EXCEPTION 'GRE5E_RETENTION_HOLD' USING ERRCODE='23514'; END $$;
REVOKE ALL ON FUNCTION __S__.gre5e_retention_guard() FROM PUBLIC;
CREATE TRIGGER gre5e_retention_guard BEFORE DELETE ON __S__.gre_outbox_5e FOR EACH ROW EXECUTE FUNCTION __S__.gre5e_retention_guard();
CREATE TRIGGER gre5e_truncate_guard BEFORE TRUNCATE ON __S__.gre_outbox_5e FOR EACH STATEMENT EXECUTE FUNCTION __S__.gre5e_retention_guard();
CREATE TRIGGER gre5e_audit_truncate_guard BEFORE TRUNCATE ON __S__.gre_outbox_eventos_5e FOR EACH STATEMENT EXECUTE FUNCTION __S__.gre5e_audit_guard();
ALTER TABLE __S__.gre_outbox_5e ENABLE ROW LEVEL SECURITY;
ALTER TABLE __S__.gre_outbox_5e FORCE ROW LEVEL SECURITY;
CREATE POLICY gre5e_scope ON __S__.gre_outbox_5e USING({SCOPE}) WITH CHECK({SCOPE});
ALTER TABLE __S__.gre_outbox_eventos_5e ENABLE ROW LEVEL SECURITY;
ALTER TABLE __S__.gre_outbox_eventos_5e FORCE ROW LEVEL SECURITY;
CREATE POLICY gre5e_scope ON __S__.gre_outbox_eventos_5e USING({SCOPE}) WITH CHECK({SCOPE});
'''

def _schema(schema):
 if schema!='public' and not re.fullmatch('gre5e_test_[a-f0-9]{12}',schema):raise ValueError('Invalid fixture schema')
 return '"'+schema+'"'

def upgrade(schema='public'):
 op.execute(DDL.replace('__S__',_schema(schema)))

def downgrade(schema='public'):
 s=_schema(schema);c=op.get_bind()
 # Lift FORCE first INSIDE the migration transaction: an unscoped owner count would otherwise read 0 rows.
 c.exec_driver_sql(f'ALTER TABLE {s}.gre_outbox_5e NO FORCE ROW LEVEL SECURITY; ALTER TABLE {s}.gre_outbox_eventos_5e NO FORCE ROW LEVEL SECURITY')
 if c.exec_driver_sql(f'SELECT (SELECT count(*) FROM {s}.gre_outbox_5e)+(SELECT count(*) FROM {s}.gre_outbox_eventos_5e)').scalar_one():
  raise RuntimeError('NONEMPTY_OUTBOX_REQUIRES_EXPLICIT_RECOVERY')
 op.execute(f'''DROP POLICY gre5e_scope ON {s}.gre_outbox_eventos_5e; DROP POLICY gre5e_scope ON {s}.gre_outbox_5e;
  ALTER TABLE {s}.gre_outbox_eventos_5e DISABLE ROW LEVEL SECURITY; ALTER TABLE {s}.gre_outbox_5e DISABLE ROW LEVEL SECURITY;
  DROP TRIGGER gre5e_audit_truncate_guard ON {s}.gre_outbox_eventos_5e; DROP TRIGGER gre5e_truncate_guard ON {s}.gre_outbox_5e;
  DROP TRIGGER gre5e_retention_guard ON {s}.gre_outbox_5e; DROP FUNCTION {s}.gre5e_retention_guard();
  ALTER TABLE {s}.gre_outbox_eventos_5e DROP CONSTRAINT ck_gre_outbox_eventos_5e_saneado;
  ALTER TABLE {s}.gre_outbox_5e DROP CONSTRAINT ck_gre_outbox_5e_lease_acotado, DROP CONSTRAINT ck_gre_outbox_5e_recibo_saneado;
  ALTER FUNCTION {s}.gre5e_audit_guard() SECURITY INVOKER RESET search_path; ALTER FUNCTION {s}.gre5e_guard() SECURITY INVOKER RESET search_path;''')
