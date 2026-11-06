"""Approved additive receipt allocation; no historical row is backfilled."""
from alembic import op
import sqlalchemy as sa
revision = 'd7e8f9a0b1c2'
down_revision = 'c6d7e8f9a0b1'
branch_labels = depends_on = None


def upgrade():
    op.create_table('recepciones_pago',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('tenant_id', sa.BigInteger(), sa.ForeignKey('tenants.id', ondelete='RESTRICT'), nullable=False),
        sa.Column('pago_id', sa.Integer(), sa.ForeignKey('movimientos_financieros.id', ondelete='RESTRICT'), nullable=False),
        sa.Column('usuario_id', sa.Integer(), sa.ForeignKey('usuarios.id', ondelete='RESTRICT'), nullable=False),
        sa.Column('clave_idempotencia', sa.String(36), nullable=False),
        sa.Column('solicitud_hash', sa.String(64), nullable=False),
        sa.Column('solicitud', sa.JSON(), nullable=False),
        sa.Column('respuesta', sa.JSON(), nullable=False),
        sa.Column('movimiento_id', sa.Integer(), sa.ForeignKey('movimientos.id', ondelete='RESTRICT'), unique=True),
        sa.Column('pendiente_id', sa.Integer(), sa.ForeignKey('operaciones_pendientes_inventario.id', ondelete='RESTRICT'), unique=True),
        sa.Column('creado_en', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint('tenant_id', 'clave_idempotencia', name='uq_recepcion_pago_clave'),
        sa.CheckConstraint('movimiento_id IS NOT NULL OR pendiente_id IS NOT NULL', name='ck_recepcion_pago_resultado'))
    op.create_index('ix_recepciones_pago_pago_id', 'recepciones_pago', ['pago_id'])
    op.create_table('recepcion_pago_detalles',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('recepcion_id', sa.Integer(), sa.ForeignKey('recepciones_pago.id', ondelete='RESTRICT'), nullable=False),
        sa.Column('pago_detalle_id', sa.Integer(), sa.ForeignKey('movimiento_financiero_detalles.id', ondelete='RESTRICT'), nullable=False),
        sa.Column('cantidad', sa.Numeric(18, 4), nullable=False),
        sa.UniqueConstraint('recepcion_id', 'pago_detalle_id', name='uq_recepcion_pago_detalle'),
        sa.CheckConstraint('cantidad > 0', name='ck_recepcion_pago_cantidad'))
    op.create_index('ix_recepcion_pago_detalles_recepcion_id', 'recepcion_pago_detalles', ['recepcion_id'])
    op.create_index('ix_recepcion_pago_detalles_pago_detalle_id', 'recepcion_pago_detalles', ['pago_detalle_id'])
    for table in ('recepciones_pago', 'recepcion_pago_detalles'):
        op.execute(f'ALTER TABLE {table} OWNER TO kardex_app')
    op.execute("""CREATE FUNCTION public.kardex_recepcion_pago_guard() RETURNS trigger LANGUAGE plpgsql SET search_path=pg_catalog,public AS $$
    DECLARE t bigint; w integer; p integer; u bigint;
    BEGIN
      IF TG_OP='DELETE' THEN RAISE EXCEPTION 'La recepción conserva su historial' USING ERRCODE='23514'; END IF;
      IF TG_OP='UPDATE' AND ((to_jsonb(NEW)-'movimiento_id') IS DISTINCT FROM (to_jsonb(OLD)-'movimiento_id')
         OR OLD.movimiento_id IS NOT NULL OR NEW.movimiento_id IS NULL OR OLD.pendiente_id IS NULL)
      THEN RAISE EXCEPTION 'La recepción emitida es inmutable' USING ERRCODE='23514'; END IF;
      SELECT mf.tenant_id,oc.almacen_destino_id,mf.proveedor_id,us.tenant_id INTO t,w,p,u
        FROM public.movimientos_financieros mf JOIN public.ordenes_compra oc ON oc.id=mf.orden_compra_id
        JOIN public.usuarios us ON us.id=NEW.usuario_id WHERE mf.id=NEW.pago_id;
      IF t IS NULL OR t<>NEW.tenant_id OR u<>t THEN RAISE EXCEPTION 'Referencia empresarial inválida' USING ERRCODE='23514'; END IF;
      IF NEW.movimiento_id IS NOT NULL AND NOT EXISTS(SELECT 1 FROM public.movimientos m
        WHERE m.id=NEW.movimiento_id AND m.tipo='COMPRA' AND m.estado='CONFIRMADO' AND m.almacen_id=w AND m.proveedor_id=p AND m.usuario_id=NEW.usuario_id)
      THEN RAISE EXCEPTION 'Movimiento de recepción incompatible' USING ERRCODE='23514'; END IF;
      IF NEW.pendiente_id IS NOT NULL AND NOT EXISTS(SELECT 1 FROM public.operaciones_pendientes_inventario q
        WHERE q.id=NEW.pendiente_id AND q.tipo='COMPRA' AND q.almacen_id=w AND q.usuario_id=NEW.usuario_id
        AND (q.payload::jsonb->'_recepcion_parcial_pago'->>'pago_id')::integer=NEW.pago_id)
      THEN RAISE EXCEPTION 'Cola de recepción incompatible' USING ERRCODE='23514'; END IF;
      RETURN NEW;
    END $$""")
    op.execute('CREATE TRIGGER trg_recepcion_pago_guard BEFORE INSERT OR UPDATE OR DELETE ON recepciones_pago FOR EACH ROW EXECUTE FUNCTION public.kardex_recepcion_pago_guard()')
    op.execute("""CREATE FUNCTION public.kardex_recepcion_cantidad_guard() RETURNS trigger LANGUAGE plpgsql SET search_path=pg_catalog,public AS $$
    DECLARE pago integer; origen integer; pagada numeric; reservada numeric;
    BEGIN
      IF TG_OP<>'INSERT' THEN RAISE EXCEPTION 'El detalle de recepción conserva su historial' USING ERRCODE='23514'; END IF;
      SELECT pago_id INTO pago FROM public.recepciones_pago WHERE id=NEW.recepcion_id;
      PERFORM 1 FROM public.movimientos_financieros WHERE id=pago FOR UPDATE;
      IF EXISTS(SELECT 1 FROM public.movimientos_financieros f JOIN public.movimientos m ON m.id=f.compra_movimiento_id WHERE f.id=pago AND m.estado<>'ANULADO')
      THEN RAISE EXCEPTION 'El pago conserva una recepción íntegra vinculada' USING ERRCODE='23514'; END IF;
      SELECT movimiento_financiero_id,cantidad INTO origen,pagada FROM public.movimiento_financiero_detalles WHERE id=NEW.pago_detalle_id;
      IF pago IS NULL OR origen IS DISTINCT FROM pago THEN RAISE EXCEPTION 'Detalle ajeno al pago' USING ERRCODE='23514'; END IF;
      SELECT coalesce(sum(d.cantidad),0) INTO reservada FROM public.recepcion_pago_detalles d
        JOIN public.recepciones_pago r ON r.id=d.recepcion_id LEFT JOIN public.movimientos m ON m.id=r.movimiento_id
        LEFT JOIN public.operaciones_pendientes_inventario q ON q.id=r.pendiente_id
        WHERE d.pago_detalle_id=NEW.pago_detalle_id AND ((r.movimiento_id IS NOT NULL AND m.estado<>'ANULADO')
          OR (r.movimiento_id IS NULL AND q.estado<>'CANCELADO'));
      IF reservada+NEW.cantidad>pagada THEN RAISE EXCEPTION 'La recepción supera las unidades pagadas disponibles' USING ERRCODE='23514'; END IF;
      RETURN NEW;
    END $$""")
    op.execute('CREATE TRIGGER trg_recepcion_cantidad_guard BEFORE INSERT OR UPDATE OR DELETE ON recepcion_pago_detalles FOR EACH ROW EXECUTE FUNCTION public.kardex_recepcion_cantidad_guard()')


def downgrade():
    op.drop_table('recepcion_pago_detalles')
    op.drop_table('recepciones_pago')
    op.execute('DROP FUNCTION public.kardex_recepcion_cantidad_guard()')
    op.execute('DROP FUNCTION public.kardex_recepcion_pago_guard()')
