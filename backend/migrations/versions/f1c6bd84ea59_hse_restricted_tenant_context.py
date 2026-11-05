"""Declare existing EPP operation tenant scopes; no grants or business edits."""
from alembic import op
import sqlalchemy as sa
revision='f1c6bd84ea59'
down_revision='e0b5ac73d948'
branch_labels=depends_on=None
CODES=('entregas.crear','trabajadores.historial.ver','trabajadores.dotacion.ver')
def upgrade():
    for code in CODES:
        op.get_bind().execute(sa.text("INSERT INTO permiso_tipos_alcance(permiso_id,tipo_recurso) SELECT id,'tenant' FROM permisos WHERE codigo=:code ON CONFLICT DO NOTHING"),{'code':code})
def downgrade():
    for code in CODES:
        op.get_bind().execute(sa.text("DELETE FROM permiso_tipos_alcance WHERE tipo_recurso='tenant' AND permiso_id=(SELECT id FROM permisos WHERE codigo=:code)"),{'code':code})
