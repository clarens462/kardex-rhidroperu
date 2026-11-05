"""M06 warehouse administration capabilities; no automatic grants or data edits."""
from alembic import op
import sqlalchemy as sa

revision = 'd9a4fb62c837'
down_revision = 'c8f3ea51b726'
branch_labels = depends_on = None
CODES = {'almacenes.ver': ('tenant',), 'almacenes.crear': ('tenant',),
         'almacenes.editar': ('tenant', 'almacen'), 'almacenes.estado.editar': ('tenant', 'almacen')}


def upgrade():
    conn = op.get_bind()
    for code, kinds in CODES.items():
        conn.execute(sa.text("INSERT INTO permisos(codigo,descripcion,origen,activo) VALUES(:code,'Gestión manual de almacenes','SYSTEM_DEFINED',TRUE)"), {'code': code})
        for kind in kinds:
            conn.execute(sa.text('INSERT INTO permiso_tipos_alcance(permiso_id,tipo_recurso) SELECT id,:kind FROM permisos WHERE codigo=:code'), {'code': code, 'kind': kind})


def downgrade():
    conn = op.get_bind()
    for code in CODES:
        # FK refuses removal if assignments exist; never delete grants/history.
        conn.execute(sa.text('DELETE FROM permiso_tipos_alcance WHERE permiso_id=(SELECT id FROM permisos WHERE codigo=:code)'), {'code': code})
        conn.execute(sa.text('DELETE FROM permisos WHERE codigo=:code'), {'code': code})
