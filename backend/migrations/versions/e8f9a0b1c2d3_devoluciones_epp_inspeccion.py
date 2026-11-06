"""Trace worker returns and inspections separately from available inventory; no backfill."""
from alembic import op
import sqlalchemy as sa
revision = 'e8f9a0b1c2d3'
down_revision = 'd7e8f9a0b1c2'
branch_labels = depends_on = None


def upgrade():
    op.create_table('epp_politicas_reuso',
        sa.Column('producto_epp_id', sa.Integer(), sa.ForeignKey('productos_epp.id'), primary_key=True),
        sa.Column('tenant_id', sa.BigInteger(), sa.ForeignKey('tenants.id'), nullable=False),
        sa.Column('permitido', sa.Boolean(), nullable=False, server_default='false'),
        sa.Column('condiciones_categoria', sa.Text(), nullable=False),
        sa.Column('condiciones_fabricante', sa.Text(), nullable=False),
        sa.Column('catalogo', sa.JSON(), nullable=False),
        sa.Column('usuario_id', sa.Integer(), sa.ForeignKey('usuarios.id'), nullable=False),
        sa.Column('actualizado_en', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint('length(trim(condiciones_categoria))>=3 AND length(trim(condiciones_fabricante))>=3', name='ck_epp_reuso_referencias'))
    op.create_table('epp_devoluciones',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('tenant_id', sa.BigInteger(), sa.ForeignKey('tenants.id'), nullable=False),
        sa.Column('trabajador_id', sa.Integer(), sa.ForeignKey('trabajadores.id'), nullable=False),
        sa.Column('entrega_detalle_id', sa.Integer(), sa.ForeignKey('entregas_epp_detalles.id'), nullable=False),
        sa.Column('consumo_fifo_id', sa.Integer(), sa.ForeignKey('consumos_fifo.id'), nullable=False),
        sa.Column('cantidad', sa.Numeric(18, 4), nullable=False),
        sa.Column('fecha', sa.Date(), nullable=False), sa.Column('motivo', sa.Text(), nullable=False),
        sa.Column('condicion', sa.String(20), nullable=False),
        sa.Column('receptor_id', sa.Integer(), sa.ForeignKey('usuarios.id'), nullable=False),
        sa.Column('clave', sa.String(36), nullable=False), sa.Column('huella', sa.String(64), nullable=False),
        sa.Column('origen', sa.JSON(), nullable=False), sa.Column('estado', sa.String(30), nullable=False, server_default='PENDIENTE_INSPECCION'),
        sa.Column('motivo_anulacion', sa.Text()), sa.Column('anulado_por', sa.Integer(), sa.ForeignKey('usuarios.id')),
        sa.Column('creado_en', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint('tenant_id','clave',name='uq_epp_devolucion_clave'),
        sa.CheckConstraint('cantidad>0',name='ck_epp_devolucion_cantidad'),
        sa.CheckConstraint("condicion IN ('BUENO','USADO','DANADO','INUTILIZABLE')",name='ck_epp_devolucion_condicion'),
        sa.CheckConstraint("estado IN ('PENDIENTE_INSPECCION','APTO','NO_APTO','ANULADO')",name='ck_epp_devolucion_estado'))
    for col in ('entrega_detalle_id','consumo_fifo_id'):
        op.create_index('ix_epp_devoluciones_'+col,'epp_devoluciones',[col])
    op.create_table('epp_inspecciones_devolucion',
        sa.Column('id',sa.Integer(),primary_key=True),
        sa.Column('devolucion_id',sa.Integer(),sa.ForeignKey('epp_devoluciones.id'),unique=True,nullable=False),
        sa.Column('inspector_id',sa.Integer(),sa.ForeignKey('usuarios.id'),nullable=False),
        sa.Column('fecha',sa.Date(),nullable=False),sa.Column('resultado',sa.String(10),nullable=False),
        sa.Column('observaciones',sa.Text(),nullable=False),sa.Column('destino',sa.Text(),nullable=False),
        sa.Column('politica',sa.JSON(),nullable=False),sa.Column('huella',sa.String(64),nullable=False),
        sa.Column('creado_en',sa.DateTime(timezone=True),server_default=sa.func.now(),nullable=False),
        sa.CheckConstraint("resultado IN ('APTO','NO_APTO')",name='ck_epp_inspeccion_resultado'))
    op.create_table('epp_reincorporaciones',
        sa.Column('id',sa.Integer(),primary_key=True),
        sa.Column('tenant_id',sa.BigInteger(),sa.ForeignKey('tenants.id'),nullable=False),
        sa.Column('devolucion_id',sa.Integer(),sa.ForeignKey('epp_devoluciones.id'),nullable=False),
        sa.Column('movimiento_id',sa.Integer(),sa.ForeignKey('movimientos.id'),unique=True,nullable=False),
        sa.Column('aprobado_por',sa.Integer(),sa.ForeignKey('usuarios.id'),nullable=False),
        sa.Column('fecha',sa.Date(),nullable=False),sa.Column('clave',sa.String(36),nullable=False),
        sa.Column('huella',sa.String(64),nullable=False),sa.Column('valoracion',sa.JSON(),nullable=False),
        sa.Column('creado_en',sa.DateTime(timezone=True),server_default=sa.func.now(),nullable=False),
        sa.UniqueConstraint('tenant_id','clave',name='uq_epp_reincorporacion_clave'))
    op.create_index('ix_epp_reincorporaciones_devolucion_id','epp_reincorporaciones',['devolucion_id'])
    for table in ('epp_politicas_reuso','epp_devoluciones','epp_inspecciones_devolucion','epp_reincorporaciones'):
        op.execute(f'ALTER TABLE {table} OWNER TO kardex_app')
    op.execute("""CREATE FUNCTION public.kardex_epp_retorno_guard() RETURNS trigger LANGUAGE plpgsql SET search_path=pg_catalog,public AS $$
    DECLARE t bigint; w integer; md integer; q numeric; previous numeric;
    BEGIN
      IF TG_OP='DELETE' THEN RAISE EXCEPTION 'El retorno conserva su historial' USING ERRCODE='23514'; END IF;
      IF TG_OP='UPDATE' THEN
        IF (to_jsonb(NEW)-ARRAY['estado','motivo_anulacion','anulado_por']) IS DISTINCT FROM (to_jsonb(OLD)-ARRAY['estado','motivo_anulacion','anulado_por'])
          OR OLD.estado='ANULADO' OR (NEW.estado<>'ANULADO' AND OLD.estado<>'PENDIENTE_INSPECCION')
        THEN RAISE EXCEPTION 'Origen de retorno inmutable' USING ERRCODE='23514'; END IF;
        IF NEW.estado IN ('APTO','NO_APTO') AND NOT EXISTS(SELECT 1 FROM public.epp_inspecciones_devolucion WHERE devolucion_id=NEW.id AND resultado=NEW.estado)
        THEN RAISE EXCEPTION 'Resultado sin inspección' USING ERRCODE='23514'; END IF;
        IF NEW.estado='ANULADO' AND (length(trim(coalesce(NEW.motivo_anulacion,'')))<3 OR NOT EXISTS(SELECT 1 FROM public.usuarios WHERE id=NEW.anulado_por AND tenant_id=NEW.tenant_id))
        THEN RAISE EXCEPTION 'Anulación sin responsable o motivo' USING ERRCODE='23514'; END IF;
        RETURN NEW;
      END IF;
      SELECT p.tenant_id,e.trabajador_id,d.movimiento_detalle_id,c.cantidad_consumida INTO t,w,md,q
        FROM public.entregas_epp_detalles d JOIN public.entregas_epp e ON e.id=d.entrega_epp_id
        JOIN public.movimiento_detalles m ON m.id=d.movimiento_detalle_id JOIN public.productos p ON p.id=m.producto_id
        JOIN public.consumos_fifo c ON c.movimiento_detalle_id=m.id WHERE d.id=NEW.entrega_detalle_id AND c.id=NEW.consumo_fifo_id FOR UPDATE OF d;
      IF t IS NULL OR t<>NEW.tenant_id OR w<>NEW.trabajador_id OR NOT EXISTS(SELECT 1 FROM public.usuarios WHERE id=NEW.receptor_id AND tenant_id=t)
      THEN RAISE EXCEPTION 'Referencia empresarial de retorno inválida' USING ERRCODE='23514'; END IF;
      SELECT coalesce(sum(cantidad),0) INTO previous FROM public.epp_devoluciones WHERE consumo_fifo_id=NEW.consumo_fifo_id AND estado<>'ANULADO';
      IF previous+NEW.cantidad>q THEN RAISE EXCEPTION 'Retorno superior a cantidad entregada' USING ERRCODE='23514'; END IF;
      IF (SELECT coalesce(sum(cantidad),0) FROM public.epp_devoluciones WHERE entrega_detalle_id=NEW.entrega_detalle_id AND estado<>'ANULADO')+NEW.cantidad>(SELECT cantidad FROM public.movimiento_detalles WHERE id=md)
      THEN RAISE EXCEPTION 'Retorno superior al detalle entregado' USING ERRCODE='23514'; END IF;
      IF NEW.estado<>'PENDIENTE_INSPECCION' THEN RAISE EXCEPTION 'El retorno requiere inspección' USING ERRCODE='23514'; END IF;
      RETURN NEW;
    END $$""")
    op.execute('CREATE TRIGGER trg_epp_retorno_guard BEFORE INSERT OR UPDATE OR DELETE ON epp_devoluciones FOR EACH ROW EXECUTE FUNCTION public.kardex_epp_retorno_guard()')
    op.execute("""CREATE FUNCTION public.kardex_epp_inspeccion_guard() RETURNS trigger LANGUAGE plpgsql SET search_path=pg_catalog,public AS $$
    BEGIN
      IF TG_OP<>'INSERT' THEN RAISE EXCEPTION 'La inspección conserva su historial' USING ERRCODE='23514'; END IF;
      IF NOT EXISTS(SELECT 1 FROM public.epp_devoluciones d JOIN public.usuarios u ON u.tenant_id=d.tenant_id WHERE d.id=NEW.devolucion_id AND u.id=NEW.inspector_id AND d.estado='PENDIENTE_INSPECCION')
      THEN RAISE EXCEPTION 'Inspección empresarial inválida' USING ERRCODE='23514'; END IF;
      RETURN NEW;
    END $$""")
    op.execute('CREATE TRIGGER trg_epp_inspeccion_guard BEFORE INSERT OR UPDATE OR DELETE ON epp_inspecciones_devolucion FOR EACH ROW EXECUTE FUNCTION public.kardex_epp_inspeccion_guard()')
    op.execute("""CREATE FUNCTION public.kardex_epp_politica_guard() RETURNS trigger LANGUAGE plpgsql SET search_path=pg_catalog,public AS $$
    BEGIN
      IF NOT EXISTS(SELECT 1 FROM public.productos_epp pe JOIN public.productos p ON p.id=pe.producto_id JOIN public.tipos_epp t ON t.id=pe.tipo_epp_id JOIN public.usuarios u ON u.tenant_id=p.tenant_id WHERE pe.id=NEW.producto_epp_id AND p.tenant_id=NEW.tenant_id AND t.tenant_id=p.tenant_id AND u.id=NEW.usuario_id)
      THEN RAISE EXCEPTION 'Política empresarial inválida' USING ERRCODE='23514'; END IF;
      RETURN NEW;
    END $$""")
    op.execute('CREATE TRIGGER trg_epp_politica_guard BEFORE INSERT OR UPDATE ON epp_politicas_reuso FOR EACH ROW EXECUTE FUNCTION public.kardex_epp_politica_guard()')
    op.execute("""CREATE FUNCTION public.kardex_epp_reintegro_guard() RETURNS trigger LANGUAGE plpgsql SET search_path=pg_catalog,public AS $$
    DECLARE d public.epp_devoluciones%ROWTYPE; costo numeric;
    BEGIN
      IF TG_OP<>'INSERT' THEN RAISE EXCEPTION 'La reincorporación conserva su historial' USING ERRCODE='23514'; END IF;
      SELECT * INTO d FROM public.epp_devoluciones WHERE id=NEW.devolucion_id FOR UPDATE;
      SELECT costo_unitario_real INTO costo FROM public.consumos_fifo WHERE id=d.consumo_fifo_id;
      IF d.id IS NULL OR d.tenant_id<>NEW.tenant_id OR d.estado<>'APTO' OR NOT EXISTS(SELECT 1 FROM public.epp_inspecciones_devolucion WHERE devolucion_id=d.id AND resultado='APTO')
      THEN RAISE EXCEPTION 'Reincorporación sin inspección apta' USING ERRCODE='23514'; END IF;
      IF EXISTS(SELECT 1 FROM public.epp_reincorporaciones r JOIN public.movimientos m ON m.id=r.movimiento_id WHERE r.devolucion_id=d.id AND m.estado<>'ANULADO')
      THEN RAISE EXCEPTION 'La devolución ya tiene un ingreso vigente' USING ERRCODE='23514'; END IF;
      IF NOT EXISTS(SELECT 1 FROM public.movimientos m JOIN public.almacenes a ON a.id=m.almacen_id JOIN public.usuarios u ON u.id=m.usuario_id
        JOIN public.movimiento_detalles md ON md.movimiento_id=m.id JOIN public.lotes l ON l.movimiento_detalle_origen_id=md.id
        JOIN public.entregas_epp_detalles ed ON ed.id=d.entrega_detalle_id JOIN public.productos_epp pe ON pe.id=ed.producto_epp_id
        JOIN public.epp_politicas_reuso p ON p.producto_epp_id=pe.id AND p.tenant_id=d.tenant_id
        WHERE m.id=NEW.movimiento_id AND m.tipo='DEVOLUCION' AND m.estado='CONFIRMADO' AND m.usuario_id=NEW.aprobado_por AND m.fecha=NEW.fecha
        AND a.tenant_id=d.tenant_id AND u.tenant_id=d.tenant_id AND p.permitido AND d.condicion IN ('BUENO','USADO')
        AND md.producto_id=pe.producto_id AND md.cantidad=d.cantidad AND md.costo_unitario=costo
        AND l.producto_id=md.producto_id AND l.almacen_id=m.almacen_id AND l.cantidad_inicial=d.cantidad AND l.cantidad_disponible=d.cantidad AND l.costo_unitario=costo)
      THEN RAISE EXCEPTION 'Ingreso incompatible con lote y costo FIFO original' USING ERRCODE='23514'; END IF;
      RETURN NEW;
    END $$""")
    op.execute('CREATE TRIGGER trg_epp_reintegro_guard BEFORE INSERT OR UPDATE OR DELETE ON epp_reincorporaciones FOR EACH ROW EXECUTE FUNCTION public.kardex_epp_reintegro_guard()')


def downgrade():
    op.drop_table('epp_reincorporaciones');op.drop_table('epp_inspecciones_devolucion');op.drop_table('epp_devoluciones');op.drop_table('epp_politicas_reuso')
    op.execute('DROP FUNCTION public.kardex_epp_inspeccion_guard()');op.execute('DROP FUNCTION public.kardex_epp_retorno_guard()');op.execute('DROP FUNCTION public.kardex_epp_politica_guard()')
    op.execute('DROP FUNCTION public.kardex_epp_reintegro_guard()')
