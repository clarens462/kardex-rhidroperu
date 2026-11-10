"""UAT-005: datos permanentes que la GRE toma de los maestros. Aditiva: tres columnas nulas, sin valores para registros existentes.

- productos.peso_bruto_unitario + unidad_peso_bruto: peso bruto por unidad de stock (KGM o TNE). Nulo = peso desconocido; nunca se
  deduce del nombre ni de la unidad comercial, y la GRE pide entonces el peso declarado y su confirmación.
- proyectos.codigo_establecimiento_sunat: solo si esa ubicación es un establecimiento anexo registrado en SUNAT. Nulo = la obra no se
  trata como establecimiento fiscal.
No toca documentos emitidos: cada GRE simulada guarda su propia instantánea (gre_simuladas.traslado, inmutable desde UAT-004)."""
from alembic import op
import sqlalchemy as sa

revision = 'b6c7d8e9f0a1'
down_revision = 'b5c6d7e8f9a0'
branch_labels = depends_on = None


def upgrade():
    op.add_column('productos', sa.Column('peso_bruto_unitario', sa.Numeric(14, 6), nullable=True))
    op.add_column('productos', sa.Column('unidad_peso_bruto', sa.String(3), nullable=True))
    op.create_check_constraint('ck_productos_peso_bruto_completo', 'productos', '(peso_bruto_unitario IS NULL) = (unidad_peso_bruto IS NULL)')
    op.create_check_constraint('ck_productos_peso_bruto_valor', 'productos',
                               "peso_bruto_unitario IS NULL OR (peso_bruto_unitario > 0 AND unidad_peso_bruto IN ('KGM','TNE'))")
    op.add_column('proyectos', sa.Column('codigo_establecimiento_sunat', sa.String(4), nullable=True))
    op.create_check_constraint('ck_proyectos_establecimiento_sunat', 'proyectos', "codigo_establecimiento_sunat IS NULL OR codigo_establecimiento_sunat ~ '^[0-9]{4}$'")


def downgrade():
    op.drop_constraint('ck_proyectos_establecimiento_sunat', 'proyectos'); op.drop_column('proyectos', 'codigo_establecimiento_sunat')
    op.drop_constraint('ck_productos_peso_bruto_valor', 'productos'); op.drop_constraint('ck_productos_peso_bruto_completo', 'productos')
    op.drop_column('productos', 'unidad_peso_bruto'); op.drop_column('productos', 'peso_bruto_unitario')
