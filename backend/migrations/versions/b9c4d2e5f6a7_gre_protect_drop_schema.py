"""PROPOSED ONLY. Fixes an R2 finding in a7b3c9d1e2f4 (sealed, unchanged).

The sql_drop guard function lived in schema public, owned (via pg_database_owner) by the database owner kardex_app,
which could therefore DROP the function CASCADE (or DROP SCHEMA public CASCADE), removing the event trigger before it
fired. Here the function moves to schema gre5e_guard owned by the NOLOGIN GRE owner: kardex_app can neither drop nor
replace it. USAGE/EXECUTE stay granted to PUBLIC because an event_trigger function cannot be invoked directly and every
role's DDL must still be inspected. Revision b9c4d2e5f6a7; parent a7b3c9d1e2f4. Requires a superuser procedure.
"""
from alembic import op
revision='b9c4d2e5f6a7'
down_revision='a7b3c9d1e2f4'
branch_labels=None
depends_on=None

BODY=r'''
DECLARE r record;
BEGIN
 IF current_user='kardex_gre_owner' OR (SELECT rolsuper FROM pg_roles WHERE rolname=current_user) THEN RETURN; END IF;
 FOR r IN SELECT * FROM pg_event_trigger_dropped_objects() LOOP
  IF r.object_identity ~ '(gre_outbox_5e|gre_outbox_eventos_5e|gre5e_)' THEN RAISE EXCEPTION 'GRE5E_PROTECTED_OBJECT' USING ERRCODE='42501'; END IF;
 END LOOP;
END '''

def _superuser(c):
 if not c.exec_driver_sql('SELECT rolsuper FROM pg_roles WHERE rolname=current_user').scalar_one():raise RuntimeError('R2_REQUIRES_SUPERUSER_PROCEDURE')

def upgrade():
 c=op.get_bind();_superuser(c)
 for s in ('CREATE SCHEMA gre5e_guard AUTHORIZATION kardex_gre_owner','REVOKE ALL ON SCHEMA gre5e_guard FROM PUBLIC','GRANT USAGE ON SCHEMA gre5e_guard TO PUBLIC',
  f'CREATE FUNCTION gre5e_guard.protect_drop() RETURNS event_trigger LANGUAGE plpgsql SET search_path=pg_catalog,pg_temp AS $${BODY}$$',
  'ALTER FUNCTION gre5e_guard.protect_drop() OWNER TO kardex_gre_owner','REVOKE ALL ON FUNCTION gre5e_guard.protect_drop() FROM PUBLIC',
  'GRANT EXECUTE ON FUNCTION gre5e_guard.protect_drop() TO PUBLIC',
  'DROP EVENT TRIGGER gre5e_protect_drop','CREATE EVENT TRIGGER gre5e_protect_drop ON sql_drop EXECUTE FUNCTION gre5e_guard.protect_drop()',
  'DROP FUNCTION public.gre5e_protect_drop()'):
  c.exec_driver_sql(s.replace('%','%%'))

def downgrade():
 c=op.get_bind();_superuser(c)
 for s in (f'CREATE FUNCTION public.gre5e_protect_drop() RETURNS event_trigger LANGUAGE plpgsql SET search_path=pg_catalog,pg_temp AS $${BODY}$$',
  'REVOKE ALL ON FUNCTION public.gre5e_protect_drop() FROM PUBLIC',
  'DROP EVENT TRIGGER gre5e_protect_drop','CREATE EVENT TRIGGER gre5e_protect_drop ON sql_drop EXECUTE FUNCTION public.gre5e_protect_drop()',
  'DROP FUNCTION gre5e_guard.protect_drop()','DROP SCHEMA gre5e_guard'):
  c.exec_driver_sql(s.replace('%','%%'))
