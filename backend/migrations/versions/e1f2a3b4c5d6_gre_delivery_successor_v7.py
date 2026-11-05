"""GRE_DELIVERY_SUCCESSOR_V7, solo para clones hasta su autorización.

Expansión compatible: una tabla nueva y dos disparadores de pertenencia. No altera columnas de movimientos ni borra números
históricos. Enlaza una sola vez las guías cuyo vínculo quedó solo en la observación de una entrega confirmada: después
ningún proceso depende de ese texto.
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects import postgresql

revision = 'e1f2a3b4c5d6'
down_revision = 'd0e5f1a2026'
branch_labels = None
depends_on = None

TENANT_MOVIMIENTO = "(SELECT a.tenant_id FROM movimientos m JOIN almacenes a ON a.id = m.almacen_id WHERE m.id = {})"


def upgrade():
    op.create_table(
        'entrega_operaciones',
        sa.Column('id', sa.BigInteger(), primary_key=True),
        sa.Column('tenant_id', sa.BigInteger(), sa.ForeignKey('tenants.id', ondelete='RESTRICT'), nullable=False),
        sa.Column('clave_idempotencia', sa.String(64), nullable=False),
        sa.Column('hash_operacion', sa.String(64), nullable=False),
        sa.Column('modo_documental', sa.String(16), nullable=False),
        sa.Column('guia_id', sa.Integer(), sa.ForeignKey('guias_remision.id', ondelete='RESTRICT')),
        sa.Column('excepcion_codigo', sa.String(40)),
        sa.Column('excepcion_motivo', sa.String(500)),
        sa.Column('movimiento_id', sa.Integer(), sa.ForeignKey('movimientos.id', ondelete='RESTRICT')),
        sa.Column('operacion_pendiente_id', sa.BigInteger()),
        sa.Column('respuesta', postgresql.JSONB(), nullable=False),
        sa.Column('usuario_id', sa.Integer(), sa.ForeignKey('usuarios.id', ondelete='RESTRICT'), nullable=False),
        sa.Column('creado_en', sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint('tenant_id', 'clave_idempotencia', name='uq_entrega_operaciones_clave'),
        sa.UniqueConstraint('movimiento_id', name='uq_entrega_operaciones_movimiento'),
        sa.CheckConstraint("modo_documental IN ('GRE','GRE_ENSAYO','EXCEPCION','EXCEPCION_ENSAYO')", name='ck_entrega_operaciones_modo'),
        sa.CheckConstraint("(modo_documental LIKE 'EXCEPCION%') = (excepcion_codigo IS NOT NULL) AND (modo_documental LIKE 'EXCEPCION%') = (guia_id IS NULL)", name='ck_entrega_operaciones_documento'),
    )
    op.create_index('ix_entrega_operaciones_tenant_id', 'entrega_operaciones', ['tenant_id'])
    op.create_index('ix_entrega_operaciones_guia_id', 'entrega_operaciones', ['guia_id'])
    op.create_index('ix_entrega_operaciones_operacion_pendiente_id', 'entrega_operaciones', ['operacion_pendiente_id'])
    op.execute(f'''CREATE FUNCTION v7_vinculo_entrega_misma_empresa() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF NEW.movimiento_id IS NOT NULL AND {TENANT_MOVIMIENTO.format('NEW.movimiento_id')} IS DISTINCT FROM NEW.tenant_id THEN
    RAISE EXCEPTION 'V7: el movimiento pertenece a otra empresa' USING ERRCODE = '23514';
  END IF;
  IF TG_TABLE_NAME = 'entrega_operaciones' THEN
    IF NEW.guia_id IS NOT NULL AND (SELECT g.tenant_id FROM guias_remision g WHERE g.id = NEW.guia_id) IS DISTINCT FROM NEW.tenant_id THEN
      RAISE EXCEPTION 'V7: la guía pertenece a otra empresa' USING ERRCODE = '23514';
    END IF;
  END IF;
  RETURN NEW;
END $$''')
    op.execute('CREATE TRIGGER v7_entrega_operaciones_empresa BEFORE INSERT OR UPDATE ON entrega_operaciones FOR EACH ROW EXECUTE FUNCTION v7_vinculo_entrega_misma_empresa()')
    op.execute('CREATE TRIGGER v7_guias_movimiento_empresa BEFORE INSERT OR UPDATE OF movimiento_id ON guias_remision FOR EACH ROW EXECUTE FUNCTION v7_vinculo_entrega_misma_empresa()')
    op.execute("""GRANT SELECT, INSERT, UPDATE ON entrega_operaciones TO kardex_app""")
    op.execute("""GRANT USAGE, SELECT ON SEQUENCE entrega_operaciones_id_seq TO kardex_app""")
    # Vínculo histórico: solo si la observación exacta señala una única entrega de la misma empresa, confirmada o ya revertida.
    op.execute(r"""WITH candidatos AS (
        SELECT g.id AS guia_id, min(m.id) AS movimiento_id, count(*) AS n
        FROM guias_remision g
        JOIN movimientos m ON m.tipo = 'ENTREGA' AND m.estado IN ('CONFIRMADO', 'ANULADO') AND m.observacion ~ ('Guía preparada #' || g.id || '([^0-9]|$)')
        JOIN almacenes a ON a.id = m.almacen_id AND a.tenant_id = g.tenant_id
        WHERE g.movimiento_id IS NULL AND g.operacion_pendiente_id IS NULL
        GROUP BY g.id)
      UPDATE guias_remision g SET movimiento_id = c.movimiento_id FROM candidatos c
      WHERE g.id = c.guia_id AND c.n = 1 AND NOT EXISTS (SELECT 1 FROM guias_remision o WHERE o.movimiento_id = c.movimiento_id)""")
    # Lo que no se pudo enlazar no se adivina: queda con su procedencia, inmutable y fuera de toda operación automática.
    op.create_table(
        'gre_revision_historica',
        sa.Column('guia_id', sa.Integer(), sa.ForeignKey('guias_remision.id', ondelete='RESTRICT'), primary_key=True),
        sa.Column('tenant_id', sa.BigInteger(), sa.ForeignKey('tenants.id', ondelete='RESTRICT'), nullable=False),
        sa.Column('motivo', sa.String(60), nullable=False),
        sa.Column('procedencia', JSONB(), nullable=False),
        sa.Column('registrado_en', sa.DateTime(timezone=True), nullable=False, server_default=sa.text('clock_timestamp()')),
    )
    op.execute("""INSERT INTO gre_revision_historica(guia_id, tenant_id, motivo, procedencia)
      SELECT g.id, g.tenant_id, 'SIN_EVIDENCIA_DETERMINISTA',
        jsonb_build_object('origen', 'migracion_v7', 'estado_guia', g.estado, 'correlativo', g.correlativo, 'creada_en', g.creado_en,
          'coincidencias_por_observacion', (SELECT count(*) FROM movimientos m JOIN almacenes a ON a.id = m.almacen_id AND a.tenant_id = g.tenant_id
            WHERE m.tipo = 'ENTREGA' AND m.observacion ~ ('Guía preparada #' || g.id || '([^0-9]|$)')))
      FROM guias_remision g
      WHERE g.movimiento_id IS NULL AND g.operacion_pendiente_id IS NULL AND g.estado NOT IN ('ANULADA', 'RECHAZADA')""")
    op.execute('GRANT SELECT ON gre_revision_historica TO kardex_app')
    op.execute("""CREATE FUNCTION v7_guia_en_revision() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF (NEW.movimiento_id IS NOT NULL OR NEW.operacion_pendiente_id IS NOT NULL) AND EXISTS (SELECT 1 FROM gre_revision_historica r WHERE r.guia_id = NEW.id) THEN
    RAISE EXCEPTION 'V7: esta GRE histórica requiere revisión y no admite una salida' USING ERRCODE = '23514';
  END IF;
  RETURN NEW;
END $$""")
    op.execute('CREATE TRIGGER v7_guias_revision BEFORE UPDATE OF movimiento_id, operacion_pendiente_id ON guias_remision FOR EACH ROW EXECUTE FUNCTION v7_guia_en_revision()')
    # El worker no ve guías ni movimientos: la regla vive en la BD y se serializa con FOR SHARE contra el FOR UPDATE de cancelar y anular.
    op.execute("""CREATE FUNCTION v7_reclamo_envio() RETURNS trigger LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, public AS $$
DECLARE g_estado text; g_mov integer;
BEGIN
  SELECT g.estado, g.movimiento_id INTO g_estado, g_mov FROM public.guias_remision g WHERE g.id = NEW.guia_id FOR SHARE;
  IF g_estado IS NULL OR g_estado = 'ANULADA'
     OR (g_mov IS NOT NULL AND (SELECT m.estado FROM public.movimientos m WHERE m.id = g_mov) IS DISTINCT FROM 'CONFIRMADO')
     OR EXISTS (SELECT 1 FROM public.gre_revision_historica r WHERE r.guia_id = NEW.guia_id) THEN
    RAISE EXCEPTION 'V7_ENVIO_RETENIDO';
  END IF;
  RETURN NEW;
END $$""")
    op.execute('ALTER FUNCTION v7_reclamo_envio() OWNER TO kardex_app')
    op.execute('REVOKE ALL ON FUNCTION v7_reclamo_envio() FROM PUBLIC')
    op.execute("""CREATE TRIGGER v7_reclamo_envio BEFORE UPDATE ON gre_outbox_5e FOR EACH ROW
      WHEN (OLD.lease_id IS NULL AND NEW.lease_id IS NOT NULL AND NEW.lease_tipo = 'ENVIO') EXECUTE FUNCTION v7_reclamo_envio()""")


def downgrade():
    # Los vínculos escritos en guias_remision.movimiento_id se conservan: la columna ya existía y protegen contra una segunda salida.
    op.execute('DROP TRIGGER IF EXISTS v7_reclamo_envio ON gre_outbox_5e')
    op.execute('DROP FUNCTION IF EXISTS v7_reclamo_envio()')
    op.execute('DROP TRIGGER IF EXISTS v7_guias_revision ON guias_remision')
    op.execute('DROP FUNCTION IF EXISTS v7_guia_en_revision()')
    op.drop_table('gre_revision_historica')
    op.execute('DROP TRIGGER IF EXISTS v7_guias_movimiento_empresa ON guias_remision')
    op.execute('DROP TRIGGER IF EXISTS v7_entrega_operaciones_empresa ON entrega_operaciones')
    op.execute('DROP FUNCTION IF EXISTS v7_vinculo_entrega_misma_empresa()')
    op.drop_table('entrega_operaciones')
