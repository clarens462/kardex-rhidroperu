"""PROPOSED ONLY. Two inert offline tables; not in the principal Alembic versions directory.

Revision e5c1f09a2026; parent d4a8e2f6b019. No permission/stock/schema changes to existing tables.
Fixture schema argument is Python-test-only, never an environment activation switch.
"""
from alembic import op
import re
revision='e5c1f09a2026'
down_revision='d4a8e2f6b019'
branch_labels=None
depends_on=None

DDL='''
CREATE TABLE __S__.gre_outbox_5e (
 id uuid PRIMARY KEY, tenant_id bigint NOT NULL REFERENCES __S__.tenants(id),
 empresa_id bigint NOT NULL, guia_id bigint NOT NULL REFERENCES __S__.guias_remision(id),actor_id bigint NOT NULL,
 ruc varchar(11) NOT NULL CHECK(ruc ~ '^[0-9]{11}$'),tipo varchar(2) NOT NULL DEFAULT '09' CHECK(tipo='09'),
 serie varchar(4) NOT NULL CHECK(serie ~ '^T[A-Z0-9]{3}$'),correlativo integer NOT NULL CHECK(correlativo BETWEEN 1 AND 99999999),
 operacion_id uuid NOT NULL,xml bytea NOT NULL CHECK(octet_length(xml) BETWEEN 1 AND 5000000),zip bytea NOT NULL CHECK(octet_length(zip) BETWEEN 1 AND 6000000),
 hash_xml varchar(64) NOT NULL CHECK(hash_xml ~ '^[a-f0-9]{64}$' AND hash_xml=encode(sha256(xml),'hex')),
 hash_zip varchar(64) NOT NULL CHECK(hash_zip ~ '^[a-f0-9]{64}$' AND hash_zip=encode(sha256(zip),'hex')),
 estado varchar(32) NOT NULL DEFAULT 'PREPARADA' CHECK(estado IN ('PREPARADA','PENDIENTE_ENVIO','ENVIADA_CON_TICKET','EN_PROCESAMIENTO',
 'ERROR_VALIDACION','ERROR_TRANSPORTE','RESULTADO_DESCONOCIDO')),
 simulado boolean NOT NULL DEFAULT true CHECK(simulado),aceptacion_sunat boolean NOT NULL DEFAULT false CHECK(NOT aceptacion_sunat),
 cdr_confiable boolean NOT NULL DEFAULT false CHECK(NOT cdr_confiable),
 ticket uuid UNIQUE,recibo jsonb NOT NULL DEFAULT '{}',cdr bytea CHECK(cdr IS NULL OR octet_length(cdr)<=5000000),
 hash_cdr varchar(64) CHECK(hash_cdr IS NULL OR hash_cdr=encode(sha256(cdr),'hex')),
 version integer NOT NULL DEFAULT 0 CHECK(version>=0),intentos integer NOT NULL DEFAULT 0 CHECK(intentos>=0),
 issue varchar(64) CHECK(issue IS NULL OR issue ~ '^[A-Z0-9_]{1,64}$'),lease_id uuid,lease_tipo varchar(8),lease_hasta timestamptz,
 creado_en timestamptz NOT NULL DEFAULT clock_timestamp(),actualizado_en timestamptz NOT NULL DEFAULT clock_timestamp(),
 CHECK((lease_id IS NULL AND lease_tipo IS NULL AND lease_hasta IS NULL) OR (lease_id IS NOT NULL AND lease_tipo IN ('ENVIO','CONSULTA') AND lease_hasta IS NOT NULL)),
 CHECK(estado NOT IN ('ENVIADA_CON_TICKET','EN_PROCESAMIENTO') OR ticket IS NOT NULL),
 CHECK((cdr IS NULL)=(hash_cdr IS NULL)),
 UNIQUE(tenant_id,ruc,tipo,serie,correlativo),UNIQUE(tenant_id,guia_id),UNIQUE(tenant_id,empresa_id,operacion_id),UNIQUE(id,tenant_id,empresa_id),
 FOREIGN KEY(empresa_id,tenant_id) REFERENCES __S__.empresas_gestionadas(id,tenant_id),
 FOREIGN KEY(actor_id,tenant_id) REFERENCES __S__.usuarios(id,tenant_id)
);
CREATE INDEX ix_gre_outbox_5e_pending ON __S__.gre_outbox_5e(tenant_id,empresa_id,estado);
CREATE TABLE __S__.gre_outbox_eventos_5e (
 secuencia bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,envio_id uuid NOT NULL,tenant_id bigint NOT NULL,empresa_id bigint NOT NULL,actor_id bigint NOT NULL,
 payload jsonb NOT NULL,hash_anterior varchar(64) NOT NULL,hash_evento varchar(64) NOT NULL,
 FOREIGN KEY(envio_id,tenant_id,empresa_id) REFERENCES __S__.gre_outbox_5e(id,tenant_id,empresa_id),
 FOREIGN KEY(actor_id,tenant_id) REFERENCES __S__.usuarios(id,tenant_id)
);
CREATE INDEX ix_gre_outbox_eventos_5e ON __S__.gre_outbox_eventos_5e(envio_id,secuencia);
CREATE FUNCTION __S__.gre5e_guard() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
 IF TG_OP='INSERT' THEN
  PERFORM 1 FROM __S__.guias_remision g JOIN __S__.empresas_gestionadas e ON e.id=g.empresa_id AND e.tenant_id=g.tenant_id
   JOIN __S__.series_gre s ON s.id=g.serie_id AND s.empresa_id=e.id AND s.tenant_id=e.tenant_id
   WHERE g.id=NEW.guia_id AND g.tenant_id=NEW.tenant_id AND g.empresa_id=NEW.empresa_id AND e.ruc=NEW.ruc
    AND (g.destinatario->'remitente'->>'ruc')=NEW.ruc
    AND g.estado='CORRELATIVO_RESERVADO' AND g.correlativo=NEW.correlativo AND s.serie=NEW.serie FOR SHARE OF g,e,s;
  IF NOT FOUND THEN RAISE EXCEPTION 'GRE5E_SOURCE_SCOPE_MISMATCH' USING ERRCODE='23514'; END IF;
 ELSE
  IF (NEW.id,NEW.tenant_id,NEW.empresa_id,NEW.guia_id,NEW.actor_id,NEW.ruc,NEW.tipo,NEW.serie,NEW.correlativo,NEW.operacion_id,NEW.xml,NEW.zip,NEW.hash_xml,NEW.hash_zip,NEW.creado_en)
   IS DISTINCT FROM (OLD.id,OLD.tenant_id,OLD.empresa_id,OLD.guia_id,OLD.actor_id,OLD.ruc,OLD.tipo,OLD.serie,OLD.correlativo,OLD.operacion_id,OLD.xml,OLD.zip,OLD.hash_xml,OLD.hash_zip,OLD.creado_en)
   THEN RAISE EXCEPTION 'GRE5E_IMMUTABLE_DOCUMENT' USING ERRCODE='23514'; END IF;
  IF OLD.ticket IS NOT NULL AND NEW.ticket IS DISTINCT FROM OLD.ticket THEN RAISE EXCEPTION 'GRE5E_IMMUTABLE_TICKET' USING ERRCODE='23514'; END IF;
  IF NEW.version<>OLD.version+1 THEN RAISE EXCEPTION 'GRE5E_VERSION_REQUIRED' USING ERRCODE='23514'; END IF;
  IF NOT ((OLD.estado='PREPARADA' AND NEW.estado IN ('PENDIENTE_ENVIO','ERROR_VALIDACION')) OR
    (OLD.estado='PENDIENTE_ENVIO' AND NEW.estado IN ('PENDIENTE_ENVIO','RESULTADO_DESCONOCIDO','ERROR_VALIDACION')) OR
    (OLD.estado IN ('ENVIADA_CON_TICKET','EN_PROCESAMIENTO','RESULTADO_DESCONOCIDO','ERROR_TRANSPORTE') AND NEW.estado IN ('ENVIADA_CON_TICKET','EN_PROCESAMIENTO','RESULTADO_DESCONOCIDO','ERROR_TRANSPORTE','ERROR_VALIDACION')))
    THEN RAISE EXCEPTION 'GRE5E_ILLEGAL_STATE_TRANSITION' USING ERRCODE='23514'; END IF;
 END IF;
 RETURN NEW;
END $$;
CREATE TRIGGER gre5e_guard BEFORE INSERT OR UPDATE ON __S__.gre_outbox_5e FOR EACH ROW EXECUTE FUNCTION __S__.gre5e_guard();
CREATE FUNCTION __S__.gre5e_audit_guard() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN RAISE EXCEPTION 'GRE5E_IMMUTABLE_AUDIT' USING ERRCODE='23514'; END $$;
CREATE TRIGGER gre5e_audit_guard BEFORE UPDATE OR DELETE ON __S__.gre_outbox_eventos_5e FOR EACH ROW EXECUTE FUNCTION __S__.gre5e_audit_guard();
'''

def _schema(schema):
 if schema!='public' and not re.fullmatch('gre5e_test_[a-f0-9]{12}',schema):raise ValueError('Invalid fixture schema')
 return '"'+schema+'"'

def upgrade(schema='public'):
 op.execute(DDL.replace('__S__',_schema(schema)))

def downgrade(schema='public'):
 s=_schema(schema)
 # Never silently discard an outbox that may contain a real or uncertain operation.
 c=op.get_bind()
 if c.exec_driver_sql(f'SELECT count(*) FROM {s}.gre_outbox_5e').scalar_one():raise RuntimeError('NONEMPTY_OUTBOX_REQUIRES_EXPLICIT_RECOVERY')
 op.execute(f'DROP TABLE {s}.gre_outbox_eventos_5e; DROP TABLE {s}.gre_outbox_5e; DROP FUNCTION {s}.gre5e_audit_guard(); DROP FUNCTION {s}.gre5e_guard();')
