"""UAT-007: política de aprobación interna de las salidas, configurable por organización. Aditiva: una tabla nueva y dos columnas nulas en
gre_simuladas y en entrega_operaciones. No inserta políticas ni toca filas existentes: sin fila, la organización usa APROBACION_OBLIGATORIA,
que es el comportamiento de UAT-004/005. Las GRE simuladas y las salidas anteriores quedan con la columna nula (= obligatoria).

La base impide editar o borrar una versión de la política, saltarse el orden de versiones, registrar una política anterior que no sea la
vigente, mezclar usuarios de otra organización, y cambiar la instantánea de política de una GRE simulada o de una salida ya registrada."""
from alembic import op
import sqlalchemy as sa

revision = 'b8c9d0e1f2a3'
down_revision = 'b6c7d8e9f0a1'
branch_labels = depends_on = None

POLITICAS = "('APROBACION_OBLIGATORIA','SIN_APROBACION_ADICIONAL')"

GUARDA_POLITICA = """CREATE FUNCTION public.kardex_politica_aprobacion_guard() RETURNS trigger LANGUAGE plpgsql SET search_path=pg_catalog,public AS $$
DECLARE v_version integer; v_politica text;
BEGIN
  IF TG_OP <> 'INSERT' THEN RAISE EXCEPTION 'POLITICA_APROBACION_HISTORIAL_INMUTABLE' USING ERRCODE='23514'; END IF;
  PERFORM pg_advisory_xact_lock(hashtextextended('POLITICA_APROBACION:' || NEW.tenant_id::text, 0));
  SELECT version, politica INTO v_version, v_politica FROM politicas_aprobacion_entrega WHERE tenant_id = NEW.tenant_id ORDER BY version DESC LIMIT 1;
  IF NEW.version <> COALESCE(v_version, 0) + 1 THEN RAISE EXCEPTION 'POLITICA_APROBACION_VERSION_FUERA_DE_ORDEN' USING ERRCODE='23514'; END IF;
  IF NEW.politica_anterior <> COALESCE(v_politica, 'APROBACION_OBLIGATORIA') THEN
    RAISE EXCEPTION 'POLITICA_APROBACION_ANTERIOR_NO_ES_LA_VIGENTE' USING ERRCODE='23514';
  END IF;
  IF NOT EXISTS (SELECT 1 FROM usuarios u WHERE u.id = NEW.establecida_por_id AND u.tenant_id = NEW.tenant_id)
     OR NOT EXISTS (SELECT 1 FROM usuarios u WHERE u.id = NEW.responsable_id AND u.tenant_id = NEW.tenant_id) THEN
    RAISE EXCEPTION 'POLITICA_APROBACION_USUARIO_CRUZADO' USING ERRCODE='23514';
  END IF;
  RETURN NEW;
END $$"""

# La instantánea se fija al crear la fila y no cambia después (la GRE simulada ya es inmutable en lo demás desde UAT-004).
GUARDA_INSTANTANEA = """CREATE FUNCTION public.kardex_politica_instantanea_guard() RETURNS trigger LANGUAGE plpgsql SET search_path=pg_catalog,public AS $$
BEGIN
  IF NEW.politica_aprobacion IS DISTINCT FROM OLD.politica_aprobacion OR NEW.politica_version IS DISTINCT FROM OLD.politica_version THEN
    RAISE EXCEPTION 'POLITICA_APROBACION_INSTANTANEA_INMUTABLE' USING ERRCODE='23514';
  END IF;
  RETURN NEW;
END $$"""


def upgrade():
    op.create_table('politicas_aprobacion_entrega',
        sa.Column('id', sa.BigInteger(), primary_key=True),
        sa.Column('tenant_id', sa.BigInteger(), sa.ForeignKey('tenants.id', ondelete='RESTRICT'), nullable=False, index=True),
        sa.Column('version', sa.Integer(), nullable=False), sa.Column('politica', sa.String(30), nullable=False),
        sa.Column('politica_anterior', sa.String(30), nullable=False), sa.Column('ambito', sa.String(20), nullable=False),
        sa.Column('motivo', sa.String(500), nullable=False),
        sa.Column('establecida_por_id', sa.Integer(), sa.ForeignKey('usuarios.id', ondelete='RESTRICT'), nullable=False),
        sa.Column('responsable_id', sa.Integer(), sa.ForeignKey('usuarios.id', ondelete='RESTRICT'), nullable=False),
        sa.Column('clave_idempotencia', sa.String(64), nullable=False),
        sa.Column('vigente_desde', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint('tenant_id', 'version', name='uq_politicas_aprobacion_version'),
        sa.UniqueConstraint('tenant_id', 'clave_idempotencia', name='uq_politicas_aprobacion_clave'),
        sa.CheckConstraint(f'politica IN {POLITICAS}', name='ck_politicas_aprobacion_politica'),
        sa.CheckConstraint(f'politica_anterior IN {POLITICAS} AND politica_anterior <> politica', name='ck_politicas_aprobacion_anterior'),
        sa.CheckConstraint("ambito IN ('GENERAL','ENSAYO_SINTETICO') AND (politica = 'APROBACION_OBLIGATORIA' OR ambito = 'ENSAYO_SINTETICO')", name='ck_politicas_aprobacion_ambito'),
        sa.CheckConstraint('version > 0', name='ck_politicas_aprobacion_version'),
        sa.CheckConstraint('char_length(btrim(motivo)) >= 10', name='ck_politicas_aprobacion_motivo'))
    op.execute(GUARDA_POLITICA)
    op.execute('CREATE TRIGGER trg_politica_aprobacion_guard BEFORE INSERT OR UPDATE OR DELETE ON politicas_aprobacion_entrega FOR EACH ROW EXECUTE FUNCTION public.kardex_politica_aprobacion_guard()')

    for tabla in ('gre_simuladas', 'entrega_operaciones'):
        op.add_column(tabla, sa.Column('politica_aprobacion', sa.String(30), nullable=True))
        op.add_column(tabla, sa.Column('politica_version', sa.Integer(), nullable=True))
    op.create_check_constraint('ck_gre_simuladas_politica', 'gre_simuladas',
                               f'(politica_aprobacion IS NULL) = (politica_version IS NULL) AND (politica_aprobacion IS NULL OR politica_aprobacion IN {POLITICAS})')
    # Solo una salida con GRE simulada lleva política; una salida sin aprobación adicional nunca es de otro modo documental.
    op.create_check_constraint('ck_entrega_operaciones_politica', 'entrega_operaciones',
                               f"(politica_aprobacion IS NULL) = (politica_version IS NULL) AND (politica_aprobacion IS NULL OR (politica_aprobacion IN {POLITICAS} AND modo_documental = 'GRE_SIMULADA_ENSAYO'))")
    op.execute(GUARDA_INSTANTANEA)
    op.execute('CREATE TRIGGER trg_gre_simulada_politica_guard BEFORE UPDATE ON gre_simuladas FOR EACH ROW EXECUTE FUNCTION public.kardex_politica_instantanea_guard()')
    op.execute('CREATE TRIGGER trg_entrega_operacion_politica_guard BEFORE UPDATE ON entrega_operaciones FOR EACH ROW EXECUTE FUNCTION public.kardex_politica_instantanea_guard()')
    # Mismo dueño que el resto del esquema operativo cuando la instalación lo usa (como en b5c6d7e8f9a0).
    op.execute("""DO $$ BEGIN IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'kardex_app') THEN
        ALTER TABLE politicas_aprobacion_entrega OWNER TO kardex_app; END IF; END $$""")


def downgrade():
    # Volver atrás borra el historial de políticas: solo antes de usarlo. Con datos, revertir es restaurar copia.
    op.execute('DROP TRIGGER trg_entrega_operacion_politica_guard ON entrega_operaciones'); op.execute('DROP TRIGGER trg_gre_simulada_politica_guard ON gre_simuladas')
    op.execute('DROP FUNCTION public.kardex_politica_instantanea_guard()')
    op.drop_constraint('ck_entrega_operaciones_politica', 'entrega_operaciones'); op.drop_constraint('ck_gre_simuladas_politica', 'gre_simuladas')
    for tabla in ('entrega_operaciones', 'gre_simuladas'):
        op.drop_column(tabla, 'politica_version'); op.drop_column(tabla, 'politica_aprobacion')
    op.execute('DROP TABLE politicas_aprobacion_entrega'); op.execute('DROP FUNCTION public.kardex_politica_aprobacion_guard()')
