"""Add exact legacy GET read capabilities without changing existing grants.

Revision ID: c2d7a9e41180
Revises: f9c3d7b216e0
"""
from alembic import op
import sqlalchemy as sa
from migrations.installation_mode import generic_empty_installation
revision = 'c2d7a9e41180'
down_revision = 'f9c3d7b216e0'
PERMISSION_ROLES = {'auditoria.ver': ('ADMIN',), 'compras.catalogos.productos.ver': ('ADMIN', 'ALMACEN', 'HSE'), 'usuarios.ver': ('ADMIN',)}
branch_labels = None
depends_on = None
PERMISSION_CODES = ('auditoria.ver', 'compras.catalogos.productos.ver', 'usuarios.ver')

def _roles(conn):
    rows = conn.execute(sa.text("SELECT r.codigo,r.id FROM public.roles r JOIN public.tenants t ON t.id=r.tenant_id WHERE t.codigo='RHIDROPERU' AND t.activo AND r.activo AND r.es_sistema ORDER BY r.codigo")).all()
    roles = dict(rows)
    if len(rows) != len(roles) or not set((r for rr in PERMISSION_ROLES.values() for r in rr)).issubset(roles):
        raise RuntimeError('Missing or duplicate tenant roles')
    return roles

def _validate(conn, roles, catalog_only=False):
    ids = []
    for code in PERMISSION_CODES:
        row = conn.execute(sa.text('\n            SELECT id, descripcion, origen, activo FROM public.permisos\n            WHERE codigo = :code\n        '), {'code': code}).one()
        if tuple(row[1:]) != (None, 'LEGACY_DERIVED', True):
            raise RuntimeError('Permission contract mismatch: ' + code)
        grants = conn.execute(sa.text('\n            SELECT rol_id, usuario_id, scope_mode, activo,\n                   otorgado_por_usuario_id FROM public.asignaciones_permiso\n            WHERE permiso_id = :permission\n        '), {'permission': row[0]}).all()
        expected = set() if catalog_only else {(rid, None, 'GLOBAL', True, None) for rid in (roles[r] for r in PERMISSION_ROLES[code])}
        if len(grants) != (0 if catalog_only else len(PERMISSION_ROLES[code])) or {tuple(g) for g in grants} != expected:
            raise RuntimeError('Grant contract mismatch: ' + code)
        for table in ('alcances_permiso', 'permiso_tipos_alcance'):
            count = conn.execute(sa.text('SELECT count(*) FROM public.' + table + ' WHERE permiso_id = :permission'), {'permission': row[0]}).scalar_one()
            if count:
                raise RuntimeError('Unexpected resource scopes: ' + code)
        ids.append(row[0])
    return ids

def upgrade():
    conn = op.get_bind()
    catalog_only = generic_empty_installation(conn)
    roles = {} if catalog_only else _roles(conn)
    for code in PERMISSION_CODES:
        conn.execute(sa.text("\n            INSERT INTO public.permisos (codigo, descripcion, origen, activo)\n            VALUES (:code, NULL, 'LEGACY_DERIVED', TRUE)\n            ON CONFLICT (codigo) DO NOTHING\n        "), {'code': code})
        permission = conn.execute(sa.text('SELECT id FROM public.permisos WHERE codigo = :code'), {'code': code}).scalar_one()
        for role in (() if catalog_only else (roles[r] for r in PERMISSION_ROLES[code])):
            conn.execute(sa.text("\n                INSERT INTO public.asignaciones_permiso\n                    (permiso_id, rol_id, activo, scope_mode)\n                VALUES (:permission, :role, TRUE, 'GLOBAL')\n                ON CONFLICT (rol_id, permiso_id) WHERE rol_id IS NOT NULL\n                DO NOTHING\n            "), {'permission': permission, 'role': role})
    _validate(conn, roles, catalog_only=catalog_only)

def downgrade():
    conn = op.get_bind()
    roles = _roles(conn)
    ids = _validate(conn, roles)
    for code, permission in zip(PERMISSION_CODES, ids):
        for role in (roles[r] for r in PERMISSION_ROLES[code]):
            result = conn.execute(sa.text("\n                DELETE FROM public.asignaciones_permiso\n                WHERE permiso_id = :permission AND rol_id = :role\n                  AND usuario_id IS NULL AND scope_mode = 'GLOBAL' AND activo\n                  AND otorgado_por_usuario_id IS NULL\n            "), {'permission': permission, 'role': role})
            if result.rowcount != 1:
                raise RuntimeError('Expected one exact grant deletion')
    for code, permission in zip(PERMISSION_CODES, ids):
        result = conn.execute(sa.text("\n            DELETE FROM public.permisos\n            WHERE id = :permission AND codigo = :code\n              AND descripcion IS NULL AND origen = 'LEGACY_DERIVED' AND activo\n        "), {'permission': permission, 'code': code})
        if result.rowcount != 1:
            raise RuntimeError('Expected one exact permission deletion')
