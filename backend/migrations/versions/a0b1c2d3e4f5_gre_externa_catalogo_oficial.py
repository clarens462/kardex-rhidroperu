"""GRE externa: catálogo 20 oficial completo (GRE_EXT_CATALOGO_V1). Aditiva: columnas nulas para proveedor, comprador, establecimientos y
versión de catálogo; la regla de BD admite la versión 2 de los datos del traslado sin cambiar la versión 1. Las filas existentes no se tocan:
sus ubigeos y motivos se vuelven a comprobar contra el catálogo al aprobar una salida, nunca se corrigen."""
from alembic import op
import sqlalchemy as sa
revision = 'a0b1c2d3e4f5'
down_revision = 'f9a0b1c2d3e4'
branch_labels = depends_on = None

NUEVAS = (('proveedor_tipo_documento', sa.String(1)), ('proveedor_documento', sa.String(15)), ('proveedor_nombre', sa.String(250)),
          ('comprador_tipo_documento', sa.String(1)), ('comprador_documento', sa.String(15)), ('comprador_nombre', sa.String(250)),
          ('partida_establecimiento', sa.String(4)), ('llegada_establecimiento', sa.String(4)), ('catalogo_version', sa.String(40)))
REGISTRO_F9 = ('tenant_id', 'empresa_id', 'proyecto_id', 'ruc_emisor', 'serie', 'correlativo', 'fecha_emision', 'fecha_traslado', 'materiales',
               'registrado_por_id', 'datos_traslado_version', 'vehiculo_m1_l', 'documentos_relacionados', 'motivo_traslado', 'motivo_descripcion',
               'modalidad_traslado', 'destinatario_tipo_documento', 'destinatario_documento', 'destinatario_nombre', 'partida_ubigeo', 'partida_direccion',
               'llegada_ubigeo', 'llegada_direccion', 'transportista_ruc', 'transportista_razon_social', 'vehiculo_placa', 'conductor_tipo_documento',
               'conductor_documento', 'conductor_nombre', 'conductor_licencia', 'peso_bruto', 'unidad_peso')
TRANSPORTE = """(vehiculo_m1_l OR modalidad_traslado <> '01' OR (transportista_ruc IS NOT NULL AND transportista_razon_social IS NOT NULL))
        AND (vehiculo_m1_l OR modalidad_traslado <> '02' OR (vehiculo_placa IS NOT NULL AND conductor_documento IS NOT NULL AND conductor_licencia IS NOT NULL))"""
V1 = f"""datos_traslado_version = 1
        AND motivo_traslado IN ('01','04','13') AND (motivo_traslado <> '13' OR length(trim(coalesce(motivo_descripcion,''))) > 0)
        AND modalidad_traslado IN ('01','02') AND destinatario_documento IS NOT NULL AND destinatario_nombre IS NOT NULL
        AND partida_ubigeo ~ '^[0-9]{{6}}$' AND llegada_ubigeo ~ '^[0-9]{{6}}$' AND partida_direccion IS NOT NULL AND llegada_direccion IS NOT NULL
        AND peso_bruto > 0 AND unidad_peso IN ('KGM','TNE')
        AND {TRANSPORTE}"""
# Motivos con registro habilitado en GRE_EXT_CATALOGO_V1 (08, 09 y 19 bloqueados: comercio exterior no integrado). Defensa en BD del catálogo.
V2 = f"""datos_traslado_version = 2 AND catalogo_version IS NOT NULL
        AND motivo_traslado IN ('01','02','03','04','05','06','07','13','14','17','18') AND (motivo_traslado <> '13' OR length(trim(coalesce(motivo_descripcion,''))) > 0)
        AND modalidad_traslado IN ('01','02') AND destinatario_documento IS NOT NULL AND destinatario_nombre IS NOT NULL
        AND partida_ubigeo ~ '^[0-9]{{6}}$' AND partida_direccion IS NOT NULL
        AND (llegada_ubigeo IS NULL) = (llegada_direccion IS NULL) AND (llegada_ubigeo IS NULL OR llegada_ubigeo ~ '^[0-9]{{6}}$')
        AND (motivo_traslado = '18' OR llegada_ubigeo IS NOT NULL)
        AND (motivo_traslado <> '04' OR (partida_establecimiento IS NOT NULL AND llegada_establecimiento IS NOT NULL))
        AND (motivo_traslado <> '18' OR llegada_establecimiento IS NULL)
        AND (partida_establecimiento IS NULL OR partida_establecimiento ~ '^[0-9]{{4}}$') AND (llegada_establecimiento IS NULL OR llegada_establecimiento ~ '^[0-9]{{4}}$')
        AND (proveedor_documento IS NULL) = (proveedor_tipo_documento IS NULL) AND (proveedor_documento IS NULL) = (proveedor_nombre IS NULL)
        AND (comprador_documento IS NULL) = (comprador_tipo_documento IS NULL) AND (comprador_documento IS NULL) = (comprador_nombre IS NULL)
        AND peso_bruto > 0 AND unidad_peso IN ('KGM','TNE')
        AND {TRANSPORTE}"""


def _guard(columnas):
    return f"""CREATE OR REPLACE FUNCTION public.kardex_gre_externa_registro_guard() RETURNS trigger LANGUAGE plpgsql SET search_path=pg_catalog,public AS $$
BEGIN
  IF TG_OP = 'DELETE' THEN RAISE EXCEPTION 'GRE_EXTERNA_HISTORIAL_INMUTABLE' USING ERRCODE='23514'; END IF;
  IF ({' OR '.join(f'NEW.{c} IS DISTINCT FROM OLD.{c}' for c in columnas)}) THEN
    RAISE EXCEPTION 'GRE_EXTERNA_REGISTRO_INMUTABLE' USING ERRCODE='23514';
  END IF;
  IF OLD.situacion_fiscal = 'DADA_DE_BAJA' AND NEW.situacion_fiscal <> 'DADA_DE_BAJA' THEN RAISE EXCEPTION 'GRE_EXTERNA_BAJA_IRREVERSIBLE' USING ERRCODE='23514'; END IF;
  IF OLD.salida_aprobada_por_id IS NOT NULL AND (NEW.salida_aprobada_por_id IS DISTINCT FROM OLD.salida_aprobada_por_id OR NEW.salida_habilitacion_id IS DISTINCT FROM OLD.salida_habilitacion_id) THEN
    RAISE EXCEPTION 'GRE_EXTERNA_APROBACION_INMUTABLE' USING ERRCODE='23514';
  END IF;
  RETURN NEW;
END $$"""


def upgrade():
    for nombre, tipo in NUEVAS:
        op.add_column('gre_externas', sa.Column(nombre, tipo, nullable=True))
    op.drop_constraint('ck_gre_externas_traslado_v1', 'gre_externas', type_='check')
    op.create_check_constraint('ck_gre_externas_traslado', 'gre_externas', f'datos_traslado_version IS NULL OR ({V1}) OR ({V2})')
    op.execute(_guard(REGISTRO_F9 + tuple(c for c, _ in NUEVAS)))


def downgrade():
    # Por completitud de la cadena: falla si existen filas de la versión 2 (no se borran ni se degradan datos documentales).
    op.execute(_guard(REGISTRO_F9))
    op.drop_constraint('ck_gre_externas_traslado', 'gre_externas', type_='check')
    op.create_check_constraint('ck_gre_externas_traslado_v1', 'gre_externas', f'datos_traslado_version IS NULL OR ({V1})')
    for nombre, _ in NUEVAS:
        op.drop_column('gre_externas', nombre)
