"""UAT-004: GRE simulada de ensayo. Aditiva: dos tablas propias y una columna nula en entrega_operaciones. No toca filas existentes,
guias_remision ni gre_externas. La base impide que una GRE simulada cambie de origen, tome un estado tributario, vuelva atrás desde una
respuesta final, pierda su aprobación o se borre; sus respuestas solo se agregan."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

revision = 'b5c6d7e8f9a0'
down_revision = 'a0b1c2d3e4f5'
branch_labels = depends_on = None

MODOS_A0 = "('GRE','GRE_ENSAYO','EXCEPCION','EXCEPCION_ENSAYO','GRE_EXTERNA','GRE_EXTERNA_ENSAYO')"
MODOS = "('GRE','GRE_ENSAYO','EXCEPCION','EXCEPCION_ENSAYO','GRE_EXTERNA','GRE_EXTERNA_ENSAYO','GRE_SIMULADA_ENSAYO')"
DOCUMENTO_A0 = "(modo_documental LIKE 'EXCEPCION%') = (excepcion_codigo IS NOT NULL) AND (modo_documental IN ('GRE','GRE_ENSAYO')) = (guia_id IS NOT NULL) AND (modo_documental LIKE 'GRE_EXTERNA%') = (gre_externa_id IS NOT NULL)"
# Una GRE simulada solo sustenta una salida rotulada de ensayo: no existe un modo GRE_SIMULADA sin ensayo.
DOCUMENTO = DOCUMENTO_A0 + " AND (modo_documental = 'GRE_SIMULADA_ENSAYO') = (gre_simulada_id IS NOT NULL)"
INMUTABLES = ('tenant_id', 'empresa_id', 'proyecto_id', 'almacen_id', 'numero_ensayo', 'clave_idempotencia', 'hash_contenido', 'origen',
              'fecha_emision', 'fecha_traslado', 'materiales', 'traslado', 'remitente', 'observacion', 'emitida_por_id', 'creado_en')

GUARDA = f"""CREATE FUNCTION public.kardex_gre_simulada_guard() RETURNS trigger LANGUAGE plpgsql SET search_path=pg_catalog,public AS $$
BEGIN
  IF TG_OP = 'DELETE' THEN RAISE EXCEPTION 'GRE_SIMULADA_HISTORIAL_INMUTABLE' USING ERRCODE='23514'; END IF;
  IF ({' OR '.join(f'NEW.{c} IS DISTINCT FROM OLD.{c}' for c in INMUTABLES)}) THEN
    RAISE EXCEPTION 'GRE_SIMULADA_REGISTRO_INMUTABLE' USING ERRCODE='23514';
  END IF;
  IF OLD.estado IN ('SIMULADA_ACEPTADA','SIMULADA_RECHAZADA') AND NEW.estado IS DISTINCT FROM OLD.estado THEN
    RAISE EXCEPTION 'GRE_SIMULADA_RESPUESTA_FINAL' USING ERRCODE='23514';
  END IF;
  IF OLD.aprobada_por_id IS NOT NULL AND (NEW.aprobada_por_id IS DISTINCT FROM OLD.aprobada_por_id OR NEW.aprobada_en IS DISTINCT FROM OLD.aprobada_en) THEN
    RAISE EXCEPTION 'GRE_SIMULADA_APROBACION_INMUTABLE' USING ERRCODE='23514';
  END IF;
  IF OLD.movimiento_id IS NOT NULL AND NEW.movimiento_id IS DISTINCT FROM OLD.movimiento_id THEN
    RAISE EXCEPTION 'GRE_SIMULADA_SALIDA_INMUTABLE' USING ERRCODE='23514';
  END IF;
  RETURN NEW;
END $$"""

RESPUESTAS = """CREATE FUNCTION public.kardex_gre_simulada_respuesta_guard() RETURNS trigger LANGUAGE plpgsql SET search_path=pg_catalog,public AS $$
BEGIN
  IF TG_OP <> 'INSERT' THEN RAISE EXCEPTION 'GRE_SIMULADA_RESPUESTA_INMUTABLE' USING ERRCODE='23514'; END IF;
  IF NOT EXISTS (SELECT 1 FROM gre_simuladas g WHERE g.id = NEW.gre_simulada_id AND g.tenant_id = NEW.tenant_id) THEN
    RAISE EXCEPTION 'GRE_SIMULADA_RESPUESTA_CRUZADA' USING ERRCODE='23514';
  END IF;
  RETURN NEW;
END $$"""


def upgrade():
    op.create_table('gre_simuladas',
        sa.Column('id', sa.BigInteger(), primary_key=True),
        sa.Column('tenant_id', sa.BigInteger(), sa.ForeignKey('tenants.id', ondelete='RESTRICT'), nullable=False, index=True),
        sa.Column('empresa_id', sa.BigInteger(), sa.ForeignKey('empresas_gestionadas.id', ondelete='RESTRICT'), nullable=False),
        sa.Column('proyecto_id', sa.Integer(), sa.ForeignKey('proyectos.id', ondelete='RESTRICT'), nullable=False, index=True),
        sa.Column('almacen_id', sa.Integer(), sa.ForeignKey('almacenes.id', ondelete='RESTRICT'), nullable=False),
        sa.Column('numero_ensayo', sa.Integer(), nullable=False), sa.Column('clave_idempotencia', sa.String(64), nullable=False), sa.Column('hash_contenido', sa.String(64), nullable=False),
        sa.Column('origen', sa.String(20), nullable=False, server_default='SIMULADOR_LOCAL'), sa.Column('estado', sa.String(30), nullable=False, server_default='SIMULADA_PREPARADA'),
        sa.Column('fecha_emision', sa.Date(), nullable=False), sa.Column('fecha_traslado', sa.Date(), nullable=False),
        sa.Column('materiales', JSONB(), nullable=False), sa.Column('traslado', JSONB(), nullable=False), sa.Column('remitente', JSONB(), nullable=False), sa.Column('observacion', sa.String(500)),
        sa.Column('emitida_por_id', sa.Integer(), sa.ForeignKey('usuarios.id', ondelete='RESTRICT'), nullable=False),
        sa.Column('aprobada_por_id', sa.Integer(), sa.ForeignKey('usuarios.id', ondelete='RESTRICT')), sa.Column('aprobada_en', sa.DateTime(timezone=True)),
        sa.Column('movimiento_id', sa.Integer(), sa.ForeignKey('movimientos.id', ondelete='RESTRICT')),
        sa.Column('creado_en', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint('tenant_id', 'numero_ensayo', name='uq_gre_simuladas_numero'), sa.UniqueConstraint('tenant_id', 'clave_idempotencia', name='uq_gre_simuladas_clave'),
        sa.UniqueConstraint('movimiento_id', name='uq_gre_simuladas_movimiento'),
        sa.CheckConstraint("estado IN ('SIMULADA_PREPARADA','SIMULADA_ACEPTADA','SIMULADA_RECHAZADA','SIMULADA_ERROR_TECNICO')", name='ck_gre_simuladas_estado'),
        sa.CheckConstraint("origen = 'SIMULADOR_LOCAL'", name='ck_gre_simuladas_origen'), sa.CheckConstraint('numero_ensayo > 0', name='ck_gre_simuladas_numero'),
        sa.CheckConstraint("aprobada_por_id IS NULL OR (estado = 'SIMULADA_ACEPTADA' AND aprobada_por_id <> emitida_por_id AND aprobada_en IS NOT NULL)", name='ck_gre_simuladas_aprobacion'))
    op.create_table('gre_simulada_respuestas',
        sa.Column('id', sa.BigInteger(), primary_key=True),
        sa.Column('tenant_id', sa.BigInteger(), sa.ForeignKey('tenants.id', ondelete='RESTRICT'), nullable=False, index=True),
        sa.Column('gre_simulada_id', sa.BigInteger(), sa.ForeignKey('gre_simuladas.id', ondelete='RESTRICT'), nullable=False, index=True),
        sa.Column('clave_idempotencia', sa.String(64), nullable=False), sa.Column('escenario', sa.String(20), nullable=False),
        sa.Column('estado_resultante', sa.String(30), nullable=False), sa.Column('codigo', sa.String(20), nullable=False), sa.Column('mensaje', sa.Text(), nullable=False),
        sa.Column('origen', sa.String(20), nullable=False, server_default='SIMULADOR_LOCAL'),
        sa.Column('usuario_id', sa.Integer(), sa.ForeignKey('usuarios.id', ondelete='RESTRICT'), nullable=False),
        sa.Column('creado_en', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint('gre_simulada_id', 'clave_idempotencia', name='uq_gre_simulada_respuestas_clave'),
        sa.CheckConstraint("escenario IN ('ACEPTACION','RECHAZO','ERROR_TECNICO')", name='ck_gre_simulada_respuestas_escenario'),
        sa.CheckConstraint("origen = 'SIMULADOR_LOCAL'", name='ck_gre_simulada_respuestas_origen'))
    op.execute(GUARDA)
    op.execute('CREATE TRIGGER trg_gre_simulada_guard BEFORE UPDATE OR DELETE ON gre_simuladas FOR EACH ROW EXECUTE FUNCTION public.kardex_gre_simulada_guard()')
    op.execute(RESPUESTAS)
    op.execute('CREATE TRIGGER trg_gre_simulada_respuesta_guard BEFORE INSERT OR UPDATE OR DELETE ON gre_simulada_respuestas FOR EACH ROW EXECUTE FUNCTION public.kardex_gre_simulada_respuesta_guard()')

    op.add_column('entrega_operaciones', sa.Column('gre_simulada_id', sa.BigInteger(), sa.ForeignKey('gre_simuladas.id', ondelete='RESTRICT'), nullable=True))
    op.create_unique_constraint('uq_entrega_operaciones_gre_simulada', 'entrega_operaciones', ['gre_simulada_id'])
    op.drop_constraint('ck_entrega_operaciones_modo', 'entrega_operaciones'); op.drop_constraint('ck_entrega_operaciones_documento', 'entrega_operaciones')
    op.create_check_constraint('ck_entrega_operaciones_modo', 'entrega_operaciones', f'modo_documental IN {MODOS}')
    op.create_check_constraint('ck_entrega_operaciones_documento', 'entrega_operaciones', DOCUMENTO)
    # Mismo dueño que el resto del esquema operativo cuando la instalación lo usa (como en f9a0b1c2d3e4).
    op.execute("""DO $$ BEGIN IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'kardex_app') THEN
        ALTER TABLE gre_simuladas OWNER TO kardex_app; ALTER TABLE gre_simulada_respuestas OWNER TO kardex_app; END IF; END $$""")


def downgrade():
    # Solo antes de usar el simulador: con salidas de ensayo vinculadas, la restricción del modo impide volver atrás. Revertir es restaurar copia.
    op.drop_constraint('ck_entrega_operaciones_documento', 'entrega_operaciones'); op.drop_constraint('ck_entrega_operaciones_modo', 'entrega_operaciones')
    op.create_check_constraint('ck_entrega_operaciones_modo', 'entrega_operaciones', f'modo_documental IN {MODOS_A0}')
    op.create_check_constraint('ck_entrega_operaciones_documento', 'entrega_operaciones', DOCUMENTO_A0)
    op.drop_constraint('uq_entrega_operaciones_gre_simulada', 'entrega_operaciones'); op.drop_column('entrega_operaciones', 'gre_simulada_id')
    op.execute('DROP TABLE gre_simulada_respuestas'); op.execute('DROP TABLE gre_simuladas')
    op.execute('DROP FUNCTION public.kardex_gre_simulada_respuesta_guard()'); op.execute('DROP FUNCTION public.kardex_gre_simulada_guard()')
