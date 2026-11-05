"""PROPOSED ONLY. Architecture B: GRE objects owned by a dedicated NOLOGIN owner; backend/worker least privilege.

Revision a7b3c9d1e2f4; parent f6b2a0c1d2e3 (sealed, unchanged). Must run as a SUPERUSER in a controlled procedure
(ownership transfer, event trigger). Roles are created beforehand by ROLES_PRESTEP.sql and only verified here.

Worker isolation does NOT trust session variables: worker policies match current_user against gre5e_worker_scope
(one LOGIN per tenant+empresa, provisioned by the operator). The backend keeps the f6b2 GUC scope: it is the
multi-tenant application and its tenant boundary is application authorization, as for every other ERP table.
"""
from alembic import op
revision='a7b3c9d1e2f4'
down_revision='f6b2a0c1d2e3'
branch_labels=None
depends_on=None

OWNER,BACKEND,WORKER='kardex_gre_owner','kardex_gre_backend','kardex_gre_worker'
GUC="tenant_id=NULLIF(current_setting('kardex.gre5e_tenant',true),'')::bigint AND empresa_id=NULLIF(current_setting('kardex.gre5e_empresa',true),'')::bigint"
ROLE_SCOPE="EXISTS(SELECT 1 FROM public.gre5e_worker_scope s WHERE s.rolname=current_user AND s.tenant_id={t}.tenant_id AND s.empresa_id={t}.empresa_id)"
BACKEND_STATE="estado IN ('PREPARADA','PENDIENTE_ENVIO') AND lease_id IS NULL AND ticket IS NULL"
# FOR SHARE in gre5e_guard (sealed) needs UPDATE on >=1 column of each locked table; least harmful column chosen.
OWNER_ERP={'guias_remision':('id,tenant_id,empresa_id,serie_id,destinatario,estado,correlativo','actualizado_en'),
 'empresas_gestionadas':('id,tenant_id,ruc','actualizado_en'),'series_gre':('id,empresa_id,tenant_id,serie','id')}
OUTBOX_INSERT='id,tenant_id,empresa_id,guia_id,actor_id,ruc,tipo,serie,correlativo,operacion_id,xml,zip,hash_xml,hash_zip'
EVENT_INSERT='envio_id,tenant_id,empresa_id,actor_id,payload,hash_anterior,hash_evento'
WORKER_UPDATE='estado,issue,ticket,recibo,cdr,hash_cdr,version,intentos,lease_id,lease_tipo,lease_hasta,actualizado_en'
FUNCTIONS=('gre5e_guard()','gre5e_audit_guard()','gre5e_retention_guard()')
TABLES=('gre_outbox_5e','gre_outbox_eventos_5e')

def _preconditions(c):
 if not c.exec_driver_sql('SELECT rolsuper FROM pg_roles WHERE rolname=current_user').scalar_one():raise RuntimeError('R1_REQUIRES_SUPERUSER_PROCEDURE')
 rows={r[0]:r[1:] for r in c.exec_driver_sql("SELECT rolname,rolcanlogin,rolsuper,rolbypassrls,rolcreaterole,rolcreatedb,rolreplication FROM pg_roles WHERE rolname IN ('kardex_gre_owner','kardex_gre_backend','kardex_gre_worker')")}
 if set(rows)!={OWNER,BACKEND,WORKER} or any(any(v) for v in rows.values()):raise RuntimeError('R1_ROLES_MISSING_OR_PRIVILEGED')
 # Nobody may hold or inherit the owner; the owner holds no other role.
 if c.exec_driver_sql("SELECT count(*) FROM pg_auth_members m JOIN pg_roles r ON r.oid IN (m.roleid,m.member) WHERE r.rolname='kardex_gre_owner'").scalar_one():raise RuntimeError('R1_OWNER_MEMBERSHIP_FORBIDDEN')
 dba=c.exec_driver_sql("SELECT pg_get_userbyid(datdba) FROM pg_database WHERE datname=current_database()").scalar_one()
 owners=set(c.exec_driver_sql("SELECT pg_get_userbyid(relowner) FROM pg_class WHERE relname IN ('gre_outbox_5e','gre_outbox_eventos_5e') AND relnamespace='public'::regnamespace").scalars())
 if owners!={dba}:raise RuntimeError('R1_UNEXPECTED_GRE_OWNER')

def upgrade():
 c=op.get_bind();_preconditions(c)
 sql=[f'''CREATE TABLE public.gre5e_worker_scope(rolname name PRIMARY KEY,tenant_id bigint NOT NULL,empresa_id bigint NOT NULL,
   creado_en timestamptz NOT NULL DEFAULT clock_timestamp(),FOREIGN KEY(empresa_id,tenant_id) REFERENCES public.empresas_gestionadas(id,tenant_id))''',
  'REVOKE ALL ON public.gre5e_worker_scope FROM PUBLIC',
  'ALTER TABLE public.gre5e_worker_scope ENABLE ROW LEVEL SECURITY','ALTER TABLE public.gre5e_worker_scope FORCE ROW LEVEL SECURITY',
  f'CREATE POLICY gre5e_worker_self ON public.gre5e_worker_scope FOR SELECT TO {WORKER} USING(rolname=current_user)',
  'DROP POLICY gre5e_scope ON public.gre_outbox_5e','DROP POLICY gre5e_scope ON public.gre_outbox_eventos_5e',
  f'CREATE POLICY gre5e_backend_select ON public.gre_outbox_5e FOR SELECT TO {BACKEND} USING({GUC})',
  f'CREATE POLICY gre5e_backend_insert ON public.gre_outbox_5e FOR INSERT TO {BACKEND} WITH CHECK({GUC} AND estado=\'PREPARADA\' AND lease_id IS NULL AND ticket IS NULL)',
  f'CREATE POLICY gre5e_backend_update ON public.gre_outbox_5e FOR UPDATE TO {BACKEND} USING({GUC} AND {BACKEND_STATE}) WITH CHECK({GUC} AND {BACKEND_STATE})',
  f'CREATE POLICY gre5e_worker_select ON public.gre_outbox_5e FOR SELECT TO {WORKER} USING({ROLE_SCOPE.format(t="gre_outbox_5e")})',
  f'CREATE POLICY gre5e_worker_update ON public.gre_outbox_5e FOR UPDATE TO {WORKER} USING({ROLE_SCOPE.format(t="gre_outbox_5e")}) WITH CHECK({ROLE_SCOPE.format(t="gre_outbox_5e")})',
  f'CREATE POLICY gre5e_backend_events ON public.gre_outbox_eventos_5e FOR ALL TO {BACKEND} USING({GUC}) WITH CHECK({GUC})',
  f'CREATE POLICY gre5e_worker_events ON public.gre_outbox_eventos_5e FOR ALL TO {WORKER} USING({ROLE_SCOPE.format(t="gre_outbox_eventos_5e")}) WITH CHECK({ROLE_SCOPE.format(t="gre_outbox_eventos_5e")})']
 sql+=[f'ALTER TABLE public.{t} OWNER TO {OWNER}' for t in TABLES+('gre5e_worker_scope',)]
 sql+=[f'ALTER FUNCTION public.{f} OWNER TO {OWNER}' for f in FUNCTIONS]
 for t,(cols,lock) in OWNER_ERP.items():sql+=[f'GRANT SELECT({cols}) ON public.{t} TO {OWNER}',f'GRANT UPDATE({lock}) ON public.{t} TO {OWNER}']
 sql+=[f'GRANT SELECT,INSERT({OUTBOX_INSERT}),UPDATE(estado,version,actualizado_en) ON public.gre_outbox_5e TO {BACKEND}',
  f'GRANT SELECT,INSERT({EVENT_INSERT}) ON public.gre_outbox_eventos_5e TO {BACKEND}',
  f'GRANT SELECT,UPDATE({WORKER_UPDATE}) ON public.gre_outbox_5e TO {WORKER}',
  f'GRANT SELECT,INSERT({EVENT_INSERT}) ON public.gre_outbox_eventos_5e TO {WORKER}',
  f'GRANT SELECT ON public.gre5e_worker_scope TO {WORKER}',
  f'GRANT USAGE ON SEQUENCE public.gre_outbox_eventos_5e_secuencia_seq TO {BACKEND},{WORKER}',
  # The DB owner (backend login) is also schema owner via pg_database_owner and could DROP GRE tables or CASCADE their FKs.
  r'''CREATE FUNCTION public.gre5e_protect_drop() RETURNS event_trigger LANGUAGE plpgsql SET search_path=pg_catalog,pg_temp AS $$
DECLARE r record;
BEGIN
 IF current_user='kardex_gre_owner' OR (SELECT rolsuper FROM pg_roles WHERE rolname=current_user) THEN RETURN; END IF;
 FOR r IN SELECT * FROM pg_event_trigger_dropped_objects() LOOP
  IF r.object_identity ~ '(gre_outbox_5e|gre_outbox_eventos_5e|gre5e_)' THEN RAISE EXCEPTION 'GRE5E_PROTECTED_OBJECT' USING ERRCODE='42501'; END IF;
 END LOOP;
END $$''','REVOKE ALL ON FUNCTION public.gre5e_protect_drop() FROM PUBLIC',
  'CREATE EVENT TRIGGER gre5e_protect_drop ON sql_drop EXECUTE FUNCTION public.gre5e_protect_drop()']
 for s in sql:c.exec_driver_sql(s.replace('%','%%'))

def downgrade():
 c=op.get_bind()
 if not c.exec_driver_sql('SELECT rolsuper FROM pg_roles WHERE rolname=current_user').scalar_one():raise RuntimeError('R1_REQUIRES_SUPERUSER_PROCEDURE')
 for t in TABLES:c.exec_driver_sql(f'ALTER TABLE public.{t} NO FORCE ROW LEVEL SECURITY')
 if c.exec_driver_sql('SELECT (SELECT count(*) FROM public.gre_outbox_5e)+(SELECT count(*) FROM public.gre_outbox_eventos_5e)').scalar_one():
  raise RuntimeError('NONEMPTY_OUTBOX_REQUIRES_EXPLICIT_RECOVERY')
 dba=c.exec_driver_sql("SELECT quote_ident(pg_get_userbyid(datdba)) FROM pg_database WHERE datname=current_database()").scalar_one()
 sql=['DROP EVENT TRIGGER gre5e_protect_drop','DROP FUNCTION public.gre5e_protect_drop()']
 sql+=[f'REVOKE ALL ON public.{t} FROM {BACKEND},{WORKER}' for t in TABLES]
 sql+=[f'REVOKE ALL ON SEQUENCE public.gre_outbox_eventos_5e_secuencia_seq FROM {BACKEND},{WORKER}']
 for t,(cols,lock) in OWNER_ERP.items():sql+=[f'REVOKE SELECT({cols}),UPDATE({lock}) ON public.{t} FROM {OWNER}']
 sql+=[f'ALTER TABLE public.{t} OWNER TO {dba}' for t in TABLES]+[f'ALTER FUNCTION public.{f} OWNER TO {dba}' for f in FUNCTIONS]
 sql+=[f'DROP POLICY {p} ON public.gre_outbox_5e' for p in ('gre5e_backend_select','gre5e_backend_insert','gre5e_backend_update','gre5e_worker_select','gre5e_worker_update')]
 sql+=[f'DROP POLICY {p} ON public.gre_outbox_eventos_5e' for p in ('gre5e_backend_events','gre5e_worker_events')]
 sql+=[f'CREATE POLICY gre5e_scope ON public.{t} USING({GUC}) WITH CHECK({GUC})' for t in TABLES]
 sql+=['DROP TABLE public.gre5e_worker_scope']+[f'ALTER TABLE public.{t} FORCE ROW LEVEL SECURITY' for t in TABLES]
 for s in sql:c.exec_driver_sql(s.replace('%','%%'))
