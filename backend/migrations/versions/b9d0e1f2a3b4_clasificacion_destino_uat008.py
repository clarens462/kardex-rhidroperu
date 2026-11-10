"""UAT-008: condición fiscal del lugar de recepción de un proyecto u obra. Aditiva: dos columnas nulas en proyectos, sin valores para registros
existentes (NULL = sin clasificar: se conserva el comportamiento de UAT-005; no se asume que una obra sea establecimiento propio).

- proyectos.clasificacion_ubicacion: ESTABLECIMIENTO_PROPIO | OBRA_CLIENTE | PUNTO_OPERATIVO | OTRO.
- proyectos.punto_recepcion: punto de recepción interno (torre, frente, almacén de obra...). Dato operativo, no fiscal.
- Un código de establecimiento SUNAT solo puede convivir con ESTABLECIMIENTO_PROPIO o con una fila aún sin clasificar.
No toca documentos emitidos: cada GRE simulada guarda su propia instantánea."""
from alembic import op
import sqlalchemy as sa

revision = 'b9d0e1f2a3b4'
down_revision = 'b8c9d0e1f2a3'
branch_labels = depends_on = None


def upgrade():
    op.add_column('proyectos', sa.Column('clasificacion_ubicacion', sa.String(30), nullable=True))
    op.add_column('proyectos', sa.Column('punto_recepcion', sa.String(120), nullable=True))
    op.create_check_constraint('ck_proyectos_clasificacion_ubicacion', 'proyectos',
                               "clasificacion_ubicacion IS NULL OR clasificacion_ubicacion IN ('ESTABLECIMIENTO_PROPIO','OBRA_CLIENTE','PUNTO_OPERATIVO','OTRO')")
    op.create_check_constraint('ck_proyectos_establecimiento_solo_propio', 'proyectos',
                               "codigo_establecimiento_sunat IS NULL OR clasificacion_ubicacion IS NULL OR clasificacion_ubicacion = 'ESTABLECIMIENTO_PROPIO'")
    op.create_check_constraint('ck_proyectos_punto_recepcion', 'proyectos', "punto_recepcion IS NULL OR char_length(btrim(punto_recepcion)) > 0")


def downgrade():
    for c in ('ck_proyectos_punto_recepcion', 'ck_proyectos_establecimiento_solo_propio', 'ck_proyectos_clasificacion_ubicacion'):
        op.drop_constraint(c, 'proyectos')
    op.drop_column('proyectos', 'punto_recepcion'); op.drop_column('proyectos', 'clasificacion_ubicacion')
