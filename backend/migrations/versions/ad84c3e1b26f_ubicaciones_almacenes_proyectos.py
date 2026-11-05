"""Optional physical location for warehouses and projects; additive, nullable, no data backfill or grants."""
from alembic import op
import sqlalchemy as sa

revision = 'ad84c3e1b26f'
down_revision = 'a0c6fd54e738'
branch_labels = depends_on = None


def upgrade():
    for table in ('almacenes', 'proyectos'):
        op.add_column(table, sa.Column('direccion', sa.String(250), nullable=True))
        op.add_column(table, sa.Column('ubigeo', sa.String(6), nullable=True))
        op.create_check_constraint(f'ck_{table}_ubigeo_formato', table, "ubigeo IS NULL OR ubigeo ~ '^[0-9]{6}$'")
        op.create_check_constraint(f'ck_{table}_ubicacion_completa', table, '(direccion IS NULL) = (ubigeo IS NULL)')
    op.add_column('almacenes', sa.Column('codigo_establecimiento_sunat', sa.String(4), nullable=True))
    op.create_check_constraint('ck_almacenes_establecimiento_sunat', 'almacenes',
                               "codigo_establecimiento_sunat IS NULL OR codigo_establecimiento_sunat ~ '^[0-9]{4}$'")


def downgrade():
    op.drop_constraint('ck_almacenes_establecimiento_sunat', 'almacenes', type_='check')
    op.drop_column('almacenes', 'codigo_establecimiento_sunat')
    for table in ('proyectos', 'almacenes'):
        op.drop_constraint(f'ck_{table}_ubicacion_completa', table, type_='check')
        op.drop_constraint(f'ck_{table}_ubigeo_formato', table, type_='check')
        op.drop_column(table, 'ubigeo')
        op.drop_column(table, 'direccion')
