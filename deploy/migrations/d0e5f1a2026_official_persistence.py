"""GRE_OFFICIAL_PERSISTENCE_SUCCESSOR_V1; held outside automatic Alembic discovery.

Only an approved superuser procedure may apply this successor. Development approval
covers disposable PostgreSQL, not pilot/principal/QA. Historical revisions are read,
never edited. No new table/column, RLS policy, context writer or broad grant.
"""
from pathlib import Path
import importlib.util
from alembic import op

revision = 'd0e5f1a2026'
down_revision = 'c8f4e2a6d1b3'
branch_labels = depends_on = None
OFFLINE = "'PREPARADA','PENDIENTE_ENVIO','ENVIADA_CON_TICKET','EN_PROCESAMIENTO','ERROR_VALIDACION','ERROR_TRANSPORTE','RESULTADO_DESCONOCIDO'"
TERMINAL = "'ACEPTADA','ACEPTADA_CON_OBSERVACIONES','RECHAZADA','EXCEPCION'"
OLD_CHECKS = {
    'gre_outbox_5e_estado_check': f'estado IN ({OFFLINE})',
    'gre_outbox_5e_simulado_check': 'simulado',
    'gre_outbox_5e_aceptacion_sunat_check': 'NOT aceptacion_sunat',
    'gre_outbox_5e_cdr_confiable_check': 'NOT cdr_confiable',
}


def _precondition(c):
    if not c.exec_driver_sql('SELECT rolsuper FROM pg_roles WHERE rolname=current_user').scalar_one():
        raise RuntimeError('OFFICIAL_SUCCESSOR_REQUIRES_SUPERUSER_PROCEDURE')
    assert c.exec_driver_sql("SELECT pg_get_userbyid(relowner) FROM pg_class WHERE oid='public.gre_outbox_5e'::regclass").scalar_one() == 'kardex_gre_owner'
    assert c.exec_driver_sql("SELECT relrowsecurity AND relforcerowsecurity FROM pg_class WHERE oid='public.gre_outbox_5e'::regclass").scalar_one()


def _guard_original():
    path = Path(__file__).resolve().parents[2] / 'backend/migrations/versions/e5c1f09a2026_gre_outbox_offline.py'
    spec = importlib.util.spec_from_file_location('gre_official_predecessor', path)
    module = importlib.util.module_from_spec(spec); spec.loader.exec_module(module)
    sql = module.DDL.split('CREATE FUNCTION __S__.gre5e_guard()', 1)[1].split('CREATE TRIGGER gre5e_guard', 1)[0]
    return ('CREATE OR REPLACE FUNCTION public.gre5e_guard()' + sql).replace('__S__', 'public').replace(
        'LANGUAGE plpgsql AS', 'LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS')


def upgrade():
    c = op.get_bind(); _precondition(c)
    # Fail closed if the expected offline checks are absent. No IF EXISTS masking drift.
    names = set(c.exec_driver_sql("SELECT conname FROM pg_constraint WHERE conrelid='public.gre_outbox_5e'::regclass").scalars())
    assert set(OLD_CHECKS) <= names, 'OFFICIAL_PREDECESSOR_CONSTRAINT_DRIFT'
    for name in OLD_CHECKS:
        c.exec_driver_sql(f'ALTER TABLE public.gre_outbox_5e DROP CONSTRAINT {name}')
    c.exec_driver_sql(f"""ALTER TABLE public.gre_outbox_5e ADD CONSTRAINT gre5e_official_states CHECK (
        (simulado AND estado IN ({OFFLINE}) AND NOT aceptacion_sunat AND NOT cdr_confiable)
        OR (NOT simulado AND estado IN ({OFFLINE},{TERMINAL})
          AND jsonb_typeof(recibo)='object' AND recibo->>'origen'='SUNAT_HTTPS'
          AND COALESCE(recibo->>'perfil_sha256','') ~ '^[a-f0-9]{{64}}$'
          AND COALESCE(recibo->>'firma_sha256','') ~ '^[a-f0-9]{{64}}$'
          AND length(COALESCE(recibo->>'aprobacion_referencia','')) BETWEEN 1 AND 200
          AND ((estado NOT IN ({TERMINAL}) AND NOT aceptacion_sunat AND NOT cdr_confiable)
            OR (estado IN ({TERMINAL}) AND ticket IS NOT NULL AND cdr IS NOT NULL AND hash_cdr IS NOT NULL
              AND hash_cdr=encode(sha256(cdr),'hex') AND recibo->>'cdr_sha256'=hash_cdr
              AND recibo->>'ticket'=ticket::text AND recibo->>'estado_cdr'=estado
              AND COALESCE(recibo->>'codigo_cdr_observado','') ~ '^[0-9]{{1,4}}$'
              AND recibo->'cdr_confiable'='true'::jsonb AND cdr_confiable
              AND recibo->'aceptacion_sunat'=to_jsonb(aceptacion_sunat)
              AND aceptacion_sunat=(estado IN ('ACEPTADA','ACEPTADA_CON_OBSERVACIONES'))))) IS TRUE)""")
    # Extend only the existing state guard; every other source/identity/ticket/version rule stays verbatim.
    guard = _guard_original()
    anchor = "THEN RAISE EXCEPTION 'GRE5E_ILLEGAL_STATE_TRANSITION'"
    assert guard.count(anchor) == 1
    guard = guard.replace(anchor, "AND NOT (NOT OLD.simulado AND OLD.ticket IS NOT NULL AND OLD.lease_tipo='CONSULTA' "
                          f"AND OLD.estado IN ('ENVIADA_CON_TICKET','EN_PROCESAMIENTO','RESULTADO_DESCONOCIDO','ERROR_TRANSPORTE') AND NEW.estado IN ({TERMINAL})) " + anchor)
    c.exec_driver_sql(guard)
    c.exec_driver_sql("""CREATE FUNCTION public.gre5e_provenance_guard() RETURNS trigger LANGUAGE plpgsql
        SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$ BEGIN
        IF TG_OP='UPDATE' THEN
          IF NEW.simulado IS DISTINCT FROM OLD.simulado OR
             (NOT OLD.simulado AND
               (NEW.recibo->'origen',NEW.recibo->'perfil_sha256',NEW.recibo->'firma_sha256',NEW.recibo->'aprobacion_referencia')
               IS DISTINCT FROM
               (OLD.recibo->'origen',OLD.recibo->'perfil_sha256',OLD.recibo->'firma_sha256',OLD.recibo->'aprobacion_referencia'))
          THEN RAISE EXCEPTION 'GRE5E_IMMUTABLE_PROVENANCE' USING ERRCODE='23514'; END IF;
          IF OLD.cdr IS NOT NULL AND (NEW.cdr,NEW.hash_cdr) IS DISTINCT FROM (OLD.cdr,OLD.hash_cdr)
          THEN RAISE EXCEPTION 'GRE5E_IMMUTABLE_CDR' USING ERRCODE='23514'; END IF;
        END IF;
        IF NOT NEW.simulado AND TG_OP='INSERT' AND
           (NEW.estado<>'PREPARADA' OR NEW.ticket IS NOT NULL OR NEW.cdr IS NOT NULL OR NEW.version<>0 OR NEW.intentos<>0)
        THEN RAISE EXCEPTION 'GRE5E_OFFICIAL_INSERT_REQUIRES_PREPARATION' USING ERRCODE='23514'; END IF;
        RETURN NEW; END $$""")
    c.exec_driver_sql('ALTER FUNCTION public.gre5e_provenance_guard() OWNER TO kardex_gre_owner')
    c.exec_driver_sql('REVOKE ALL ON FUNCTION public.gre5e_provenance_guard() FROM PUBLIC')
    c.exec_driver_sql('CREATE TRIGGER gre5e_provenance_guard BEFORE INSERT OR UPDATE ON public.gre_outbox_5e FOR EACH ROW EXECUTE FUNCTION public.gre5e_provenance_guard()')
    c.exec_driver_sql('GRANT INSERT(simulado,recibo) ON public.gre_outbox_5e TO kardex_gre_backend')
    c.exec_driver_sql('GRANT UPDATE(aceptacion_sunat,cdr_confiable) ON public.gre_outbox_5e TO kardex_gre_worker')


def downgrade():
    c = op.get_bind(); _precondition(c)
    # Refuse even pending official rows: reverting must never erase their provenance/evidence.
    if c.exec_driver_sql('SELECT EXISTS(SELECT 1 FROM public.gre_outbox_5e WHERE NOT simulado)').scalar_one():
        raise RuntimeError('OFFICIAL_ROWS_REQUIRE_EXPLICIT_RECOVERY')
    c.exec_driver_sql('REVOKE INSERT(simulado,recibo) ON public.gre_outbox_5e FROM kardex_gre_backend')
    c.exec_driver_sql('REVOKE UPDATE(aceptacion_sunat,cdr_confiable) ON public.gre_outbox_5e FROM kardex_gre_worker')
    c.exec_driver_sql('DROP TRIGGER gre5e_provenance_guard ON public.gre_outbox_5e')
    c.exec_driver_sql('DROP FUNCTION public.gre5e_provenance_guard()')
    c.exec_driver_sql(_guard_original())
    c.exec_driver_sql('ALTER TABLE public.gre_outbox_5e DROP CONSTRAINT gre5e_official_states')
    for name, predicate in OLD_CHECKS.items():
        c.exec_driver_sql(f'ALTER TABLE public.gre_outbox_5e ADD CONSTRAINT {name} CHECK ({predicate})')
