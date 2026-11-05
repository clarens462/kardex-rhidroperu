"""Official E2-C1 definition capabilities only; data-only, no automatic grants."""
from alembic import op
import sqlalchemy as sa

revision = 'a0c6fd54e738'
down_revision = '9ba5ec43d627'
branch_labels = depends_on = None
CODES = {
    'roles.ver': 'Consultar definiciones de roles del tenant autorizado.',
    'roles.crear': 'Crear definiciones personalizadas vacías, sin capacidades ni usuarios.',
    'roles.editar': 'Editar campos autorizados de definiciones personalizadas no protegidas; sin grants ni asignaciones.',
}


def upgrade():
    conn = op.get_bind()
    for code, description in CODES.items():
        row = conn.execute(sa.text('SELECT id,descripcion,origen,activo FROM permisos WHERE codigo=:c'), {'c': code}).one_or_none()
        if row is None:
            permission = conn.execute(sa.text("INSERT INTO permisos(codigo,descripcion,origen,activo) VALUES(:c,:d,'SYSTEM_DEFINED',true) RETURNING id"), {'c': code, 'd': description}).scalar_one()
        else:
            if tuple(row[1:]) != (description, 'SYSTEM_DEFINED', True):
                raise RuntimeError('Existing E2-C1 capability contract mismatch: ' + code)
            permission = row[0]
        kinds = conn.execute(sa.text('SELECT tipo_recurso FROM permiso_tipos_alcance WHERE permiso_id=:p'), {'p': permission}).scalars().all()
        if kinds and kinds != ['tenant']:
            raise RuntimeError('Unexpected E2-C1 resource scope: ' + code)
        conn.execute(sa.text("INSERT INTO permiso_tipos_alcance(permiso_id,tipo_recurso) VALUES(:p,'tenant') ON CONFLICT DO NOTHING"), {'p': permission})


def downgrade():
    raise RuntimeError('E2-C1 catalog recovery requires explicit review; grants/history must never be removed automatically.')
