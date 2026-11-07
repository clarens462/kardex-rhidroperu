"""GRE externa (Gate 2B): datos del traslado, documentos y eventos de solo inserción, situación fiscal y habilitación firmada por organización.
Aditiva: columnas nulas en gre_externas (las filas históricas conservan sus valores y quedan con datos_traslado_version NULL); las evidencias
históricas se copian a gre_externa_documentos sin alterar sus columnas de origen. Ningún dato se infiere ni se completa."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB
revision = 'f9a0b1c2d3e4'
down_revision = 'e8f9a0b1c2d3'
branch_labels = depends_on = None

TRASLADO = (('motivo_traslado', sa.String(2)), ('motivo_descripcion', sa.String(100)), ('modalidad_traslado', sa.String(2)),
            ('destinatario_tipo_documento', sa.String(1)), ('destinatario_documento', sa.String(15)), ('destinatario_nombre', sa.String(250)),
            ('partida_ubigeo', sa.String(6)), ('partida_direccion', sa.String(500)), ('llegada_ubigeo', sa.String(6)), ('llegada_direccion', sa.String(500)),
            ('transportista_ruc', sa.String(11)), ('transportista_razon_social', sa.String(250)), ('vehiculo_placa', sa.String(8)),
            ('conductor_tipo_documento', sa.String(1)), ('conductor_documento', sa.String(15)), ('conductor_nombre', sa.String(250)),
            ('conductor_licencia', sa.String(10)), ('peso_bruto', sa.Numeric(16, 3)), ('unidad_peso', sa.String(3)))
REGISTRO = ('tenant_id', 'empresa_id', 'proyecto_id', 'ruc_emisor', 'serie', 'correlativo', 'fecha_emision', 'fecha_traslado', 'materiales',
            'registrado_por_id', 'datos_traslado_version', 'vehiculo_m1_l', 'documentos_relacionados') + tuple(c for c, _ in TRASLADO)


def upgrade():
    for nombre, tipo in TRASLADO:
        op.add_column('gre_externas', sa.Column(nombre, tipo, nullable=True))
    op.add_column('gre_externas', sa.Column('vehiculo_m1_l', sa.Boolean(), nullable=False, server_default='false'))
    op.add_column('gre_externas', sa.Column('documentos_relacionados', JSONB(), nullable=False, server_default='[]'))
    op.add_column('gre_externas', sa.Column('datos_traslado_version', sa.SmallInteger(), nullable=True))
    op.add_column('gre_externas', sa.Column('situacion_fiscal', sa.String(20), nullable=False, server_default='VIGENTE'))
    op.add_column('gre_externas', sa.Column('pendiente_regularizacion', sa.Boolean(), nullable=False, server_default='false'))
    op.add_column('gre_externas', sa.Column('salida_aprobada_por_id', sa.Integer(), sa.ForeignKey('usuarios.id', ondelete='RESTRICT'), nullable=True))
    op.add_column('gre_externas', sa.Column('salida_aprobada_en', sa.DateTime(timezone=True), nullable=True))
    op.add_column('gre_externas', sa.Column('salida_habilitacion_id', sa.BigInteger(), nullable=True))
    op.create_check_constraint('ck_gre_externas_situacion_fiscal', 'gre_externas', "situacion_fiscal IN ('VIGENTE','DADA_DE_BAJA')")
    op.create_check_constraint('ck_gre_externas_aprobacion_segregada', 'gre_externas',
        'salida_aprobada_por_id IS NULL OR (salida_aprobada_por_id <> registrado_por_id AND salida_aprobada_en IS NOT NULL AND salida_habilitacion_id IS NOT NULL)')
    op.create_check_constraint('ck_gre_externas_traslado_v1', 'gre_externas', """datos_traslado_version IS NULL OR (datos_traslado_version = 1
        AND motivo_traslado IN ('01','04','13') AND (motivo_traslado <> '13' OR length(trim(coalesce(motivo_descripcion,''))) > 0)
        AND modalidad_traslado IN ('01','02') AND destinatario_documento IS NOT NULL AND destinatario_nombre IS NOT NULL
        AND partida_ubigeo ~ '^[0-9]{6}$' AND llegada_ubigeo ~ '^[0-9]{6}$' AND partida_direccion IS NOT NULL AND llegada_direccion IS NOT NULL
        AND peso_bruto > 0 AND unidad_peso IN ('KGM','TNE')
        AND (vehiculo_m1_l OR modalidad_traslado <> '01' OR (transportista_ruc IS NOT NULL AND transportista_razon_social IS NOT NULL))
        AND (vehiculo_m1_l OR modalidad_traslado <> '02' OR (vehiculo_placa IS NOT NULL AND conductor_documento IS NOT NULL AND conductor_licencia IS NOT NULL)))""")

    op.create_table('gre_externa_habilitaciones',
        sa.Column('id', sa.BigInteger(), primary_key=True),
        sa.Column('tenant_id', sa.BigInteger(), sa.ForeignKey('tenants.id', ondelete='RESTRICT'), nullable=False),
        sa.Column('empresa_id', sa.BigInteger(), sa.ForeignKey('empresas_gestionadas.id', ondelete='RESTRICT'), nullable=False),
        sa.Column('ruc', sa.String(11), nullable=False), sa.Column('modo', sa.String(10), nullable=False),
        sa.Column('representante_nombre', sa.String(250), nullable=False), sa.Column('representante_documento', sa.String(15), nullable=False),
        sa.Column('representante_cargo', sa.String(150), nullable=False),
        sa.Column('facultad_ruta', sa.String(300), nullable=False), sa.Column('facultad_sha256', sa.String(64), nullable=False), sa.Column('facultad_mime', sa.String(100), nullable=False),
        sa.Column('responsables', JSONB(), nullable=False), sa.Column('vigente_desde', sa.Date(), nullable=False), sa.Column('vigente_hasta', sa.Date(), nullable=False),
        sa.Column('operador', sa.String(150), nullable=False), sa.Column('identidad_entorno', JSONB(), nullable=False), sa.Column('firma', sa.String(64), nullable=False),
        sa.Column('creado_en', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column('revocada_en', sa.DateTime(timezone=True)), sa.Column('revocada_por', sa.String(150)), sa.Column('revocacion_motivo', sa.Text()),
        sa.CheckConstraint("modo IN ('ENSAYO','REAL')", name='ck_gre_ext_habilitacion_modo'),
        sa.CheckConstraint('vigente_hasta >= vigente_desde', name='ck_gre_ext_habilitacion_vigencia'),
        sa.CheckConstraint("(revocada_en IS NULL) = (revocada_por IS NULL) AND (revocada_en IS NULL) = (revocacion_motivo IS NULL)", name='ck_gre_ext_habilitacion_revocacion'))
    op.create_index('ix_gre_ext_habilitaciones_tenant', 'gre_externa_habilitaciones', ['tenant_id', 'empresa_id'])
    op.create_foreign_key('fk_gre_externas_habilitacion', 'gre_externas', 'gre_externa_habilitaciones', ['salida_habilitacion_id'], ['id'], ondelete='RESTRICT')

    op.create_table('gre_externa_documentos',
        sa.Column('id', sa.BigInteger(), primary_key=True),
        sa.Column('tenant_id', sa.BigInteger(), sa.ForeignKey('tenants.id', ondelete='RESTRICT'), nullable=False),
        sa.Column('gre_externa_id', sa.BigInteger(), sa.ForeignKey('gre_externas.id', ondelete='RESTRICT'), nullable=False),
        sa.Column('tipo', sa.String(30), nullable=False), sa.Column('formato', sa.String(10), nullable=False),
        sa.Column('ruta', sa.String(300), nullable=False), sa.Column('sha256', sa.String(64), nullable=False), sa.Column('mime', sa.String(100), nullable=False),
        sa.Column('tamano_bytes', sa.BigInteger(), nullable=True), sa.Column('cotejo', JSONB()), sa.Column('origen', sa.String(20), nullable=False, server_default='CARGA'),
        sa.Column('registrado_por_id', sa.Integer(), sa.ForeignKey('usuarios.id', ondelete='RESTRICT'), nullable=False),
        sa.Column('creado_en', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("tipo IN ('GUIA','CONSTANCIA_CONSULTA','BAJA','NO_CONFORMIDAD','REGULARIZACION')", name='ck_gre_ext_doc_tipo'),
        sa.CheckConstraint("formato IN ('XML','PDF','IMAGEN')", name='ck_gre_ext_doc_formato'),
        sa.CheckConstraint("origen IN ('CARGA','HISTORICO')", name='ck_gre_ext_doc_origen'),
        sa.CheckConstraint("sha256 ~ '^[0-9a-f]{64}$' AND (origen = 'HISTORICO' OR tamano_bytes > 0)", name='ck_gre_ext_doc_integridad'))
    op.create_index('ix_gre_ext_documentos_gre', 'gre_externa_documentos', ['gre_externa_id'])

    op.create_table('gre_externa_eventos',
        sa.Column('id', sa.BigInteger(), primary_key=True),
        sa.Column('tenant_id', sa.BigInteger(), sa.ForeignKey('tenants.id', ondelete='RESTRICT'), nullable=False),
        sa.Column('gre_externa_id', sa.BigInteger(), sa.ForeignKey('gre_externas.id', ondelete='RESTRICT'), nullable=False),
        sa.Column('tipo', sa.String(20), nullable=False), sa.Column('fecha_evento', sa.Date(), nullable=False),
        sa.Column('motivo_codigo', sa.String(40), nullable=False), sa.Column('motivo', sa.Text(), nullable=False),
        sa.Column('responsable_externo', sa.String(250), nullable=False), sa.Column('alcance', sa.String(10)), sa.Column('campos', JSONB()),
        sa.Column('estado_traslado', sa.String(20), nullable=False), sa.Column('situacion_stock', sa.String(30), nullable=False),
        sa.Column('movimiento_id', sa.Integer(), sa.ForeignKey('movimientos.id', ondelete='RESTRICT')), sa.Column('operacion_pendiente_id', sa.BigInteger()),
        sa.Column('referencia_tipo', sa.String(20)), sa.Column('referencia_id', sa.BigInteger()),
        sa.Column('documento_id', sa.BigInteger(), sa.ForeignKey('gre_externa_documentos.id', ondelete='RESTRICT'), nullable=False),
        sa.Column('registrado_por_id', sa.Integer(), sa.ForeignKey('usuarios.id', ondelete='RESTRICT'), nullable=False),
        sa.Column('creado_en', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("tipo IN ('BAJA','NO_CONFORMIDAD','REGULARIZACION')", name='ck_gre_ext_evento_tipo'),
        sa.CheckConstraint("estado_traslado IN ('NO_INICIADO','EN_CURSO','CULMINADO')", name='ck_gre_ext_evento_traslado'),
        sa.CheckConstraint("situacion_stock IN ('SIN_SALIDA','SALIDA_EN_COLA_CANCELADA','SALIDA_REGISTRADA')", name='ck_gre_ext_evento_stock'),
        sa.CheckConstraint("tipo <> 'NO_CONFORMIDAD' OR (alcance IN ('TOTAL','PARCIAL') AND campos IS NOT NULL)", name='ck_gre_ext_evento_nc'),
        sa.CheckConstraint("tipo <> 'REGULARIZACION' OR referencia_tipo IN ('DEVOLUCION','NUEVA_GRE','DOCUMENTADA')", name='ck_gre_ext_evento_regularizacion'),
        sa.CheckConstraint('length(trim(motivo)) >= 10 AND length(trim(responsable_externo)) >= 3', name='ck_gre_ext_evento_textos'))
    for tipo in ('BAJA', 'NO_CONFORMIDAD', 'REGULARIZACION'):
        op.create_index(f'uq_gre_ext_evento_{tipo.lower()}', 'gre_externa_eventos', ['gre_externa_id'], unique=True, postgresql_where=sa.text(f"tipo = '{tipo}'"))

    for tabla in ('gre_externa_habilitaciones', 'gre_externa_documentos', 'gre_externa_eventos'):
        op.execute(f'ALTER TABLE {tabla} OWNER TO kardex_app')
    # Evidencias históricas: se copian como documentos de origen HISTORICO, sin cotejo y sin tocar sus columnas originales.
    op.execute("""INSERT INTO gre_externa_documentos(tenant_id,gre_externa_id,tipo,formato,ruta,sha256,mime,tamano_bytes,cotejo,origen,registrado_por_id,creado_en)
        SELECT tenant_id,id,'GUIA',CASE WHEN evidencia_mime='application/pdf' THEN 'PDF' ELSE 'IMAGEN' END,evidencia_ruta,evidencia_sha256,evidencia_mime,NULL,NULL,'HISTORICO',registrado_por_id,creado_en
        FROM gre_externas WHERE evidencia_ruta IS NOT NULL""")
    op.execute("""INSERT INTO gre_externa_documentos(tenant_id,gre_externa_id,tipo,formato,ruta,sha256,mime,tamano_bytes,cotejo,origen,registrado_por_id,creado_en)
        SELECT tenant_id,id,'CONSTANCIA_CONSULTA',CASE WHEN consulta_mime='application/pdf' THEN 'PDF' ELSE 'IMAGEN' END,consulta_ruta,consulta_sha256,consulta_mime,NULL,NULL,'HISTORICO',verificado_por_id,coalesce(verificado_en,creado_en)
        FROM gre_externas WHERE consulta_ruta IS NOT NULL AND verificado_por_id IS NOT NULL""")

    op.execute(f"""CREATE FUNCTION public.kardex_gre_externa_registro_guard() RETURNS trigger LANGUAGE plpgsql SET search_path=pg_catalog,public AS $$
BEGIN
  IF TG_OP = 'DELETE' THEN RAISE EXCEPTION 'GRE_EXTERNA_HISTORIAL_INMUTABLE' USING ERRCODE='23514'; END IF;
  IF ({' OR '.join(f'NEW.{c} IS DISTINCT FROM OLD.{c}' for c in REGISTRO)}) THEN
    RAISE EXCEPTION 'GRE_EXTERNA_REGISTRO_INMUTABLE' USING ERRCODE='23514';
  END IF;
  IF OLD.situacion_fiscal = 'DADA_DE_BAJA' AND NEW.situacion_fiscal <> 'DADA_DE_BAJA' THEN RAISE EXCEPTION 'GRE_EXTERNA_BAJA_IRREVERSIBLE' USING ERRCODE='23514'; END IF;
  IF OLD.salida_aprobada_por_id IS NOT NULL AND (NEW.salida_aprobada_por_id IS DISTINCT FROM OLD.salida_aprobada_por_id OR NEW.salida_habilitacion_id IS DISTINCT FROM OLD.salida_habilitacion_id) THEN
    RAISE EXCEPTION 'GRE_EXTERNA_APROBACION_INMUTABLE' USING ERRCODE='23514';
  END IF;
  RETURN NEW;
END $$""")
    op.execute('CREATE TRIGGER trg_gre_externa_registro_guard BEFORE UPDATE OR DELETE ON gre_externas FOR EACH ROW EXECUTE FUNCTION public.kardex_gre_externa_registro_guard()')
    op.execute("""CREATE FUNCTION public.kardex_gre_externa_solo_insercion() RETURNS trigger LANGUAGE plpgsql SET search_path=pg_catalog,public AS $$
BEGIN RAISE EXCEPTION 'GRE_EXTERNA_HISTORIAL_INMUTABLE' USING ERRCODE='23514'; END $$""")
    for tabla in ('gre_externa_documentos', 'gre_externa_eventos'):
        op.execute(f'CREATE TRIGGER trg_{tabla}_solo_insercion BEFORE UPDATE OR DELETE ON {tabla} FOR EACH ROW EXECUTE FUNCTION public.kardex_gre_externa_solo_insercion()')
    op.execute("""CREATE FUNCTION public.kardex_gre_externa_habilitacion_guard() RETURNS trigger LANGUAGE plpgsql SET search_path=pg_catalog,public AS $$
BEGIN
  IF TG_OP = 'DELETE' THEN RAISE EXCEPTION 'GRE_EXTERNA_HABILITACION_INMUTABLE' USING ERRCODE='23514'; END IF;
  IF OLD.revocada_en IS NOT NULL OR NEW.revocada_en IS NULL
     OR (to_jsonb(NEW) - 'revocada_en' - 'revocada_por' - 'revocacion_motivo') IS DISTINCT FROM (to_jsonb(OLD) - 'revocada_en' - 'revocada_por' - 'revocacion_motivo') THEN
    RAISE EXCEPTION 'GRE_EXTERNA_HABILITACION_INMUTABLE' USING ERRCODE='23514';
  END IF;
  RETURN NEW;
END $$""")
    op.execute('CREATE TRIGGER trg_gre_externa_habilitacion_guard BEFORE UPDATE OR DELETE ON gre_externa_habilitaciones FOR EACH ROW EXECUTE FUNCTION public.kardex_gre_externa_habilitacion_guard()')


def downgrade():
    # Definida por completitud de la cadena; no se ejecuta sobre instalaciones con datos (borraría historial documental).
    op.execute('DROP TRIGGER trg_gre_externa_habilitacion_guard ON gre_externa_habilitaciones')
    op.execute('DROP TRIGGER trg_gre_externa_registro_guard ON gre_externas')
    for tabla in ('gre_externa_documentos', 'gre_externa_eventos'):
        op.execute(f'DROP TRIGGER trg_{tabla}_solo_insercion ON {tabla}')
    op.execute('DROP FUNCTION public.kardex_gre_externa_habilitacion_guard()'); op.execute('DROP FUNCTION public.kardex_gre_externa_solo_insercion()'); op.execute('DROP FUNCTION public.kardex_gre_externa_registro_guard()')
    op.drop_table('gre_externa_eventos'); op.drop_table('gre_externa_documentos')
    op.drop_constraint('fk_gre_externas_habilitacion', 'gre_externas', type_='foreignkey'); op.drop_table('gre_externa_habilitaciones')
    for nombre in ('ck_gre_externas_traslado_v1', 'ck_gre_externas_aprobacion_segregada', 'ck_gre_externas_situacion_fiscal'):
        op.drop_constraint(nombre, 'gre_externas', type_='check')
    for nombre in [c for c, _ in TRASLADO] + ['vehiculo_m1_l', 'documentos_relacionados', 'datos_traslado_version', 'situacion_fiscal', 'pendiente_regularizacion', 'salida_aprobada_por_id', 'salida_aprobada_en', 'salida_habilitacion_id']:
        op.drop_column('gre_externas', nombre)
