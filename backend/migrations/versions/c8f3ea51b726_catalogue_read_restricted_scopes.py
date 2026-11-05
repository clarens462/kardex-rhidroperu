"""Declare tenant scopes for the four existing purchase catalogue reads.

The composite FK from alcances_permiso requires these declarations before a
legitimate RESTRICTED assignment can be provisioned. No permissions or grants
are created, and existing GLOBAL assignments retain their contracts.
"""
from alembic import op
import sqlalchemy as sa

revision = 'c8f3ea51b726'
down_revision = 'b7e2d940a615'
branch_labels = depends_on = None

CODES = ('compras.catalogos.productos.ver', 'catalogos.unidades.ver',
         'catalogos.almacenes.ver', 'cotizaciones.catalogos.proveedores.ver')

def upgrade():
    conn = op.get_bind()
    for code in CODES:
        conn.execute(sa.text("INSERT INTO permiso_tipos_alcance(permiso_id,tipo_recurso) SELECT id,'tenant' FROM permisos WHERE codigo=:code ON CONFLICT DO NOTHING"), {'code': code})

def downgrade():
    raise RuntimeError('Retain declared scopes and audit history; reviewed recovery required.')
