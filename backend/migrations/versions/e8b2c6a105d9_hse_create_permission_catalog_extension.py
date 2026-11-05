"""Add the three approved HSE create permissions and RHIDROPERU grants.

Revision ID: e8b2c6a105d9
Revises: d3f7a1c9e6b2
"""
from alembic import op
import sqlalchemy as sa
from migrations.installation_mode import generic_empty_installation

revision = 'e8b2c6a105d9'
down_revision = 'd3f7a1c9e6b2'
branch_labels = None
depends_on = None

PERMISSION_CODES = ('activos.crear', 'checklists.crear', 'maar.crear')


def _roles(conn):
    rows = conn.execute(sa.text("""
        SELECT r.codigo, r.id FROM public.roles r
        JOIN public.tenants t ON t.id = r.tenant_id
        WHERE t.codigo = 'RHIDROPERU' AND t.activo
          AND r.codigo IN ('ADMIN', 'HSE') AND r.activo AND r.es_sistema
        ORDER BY r.codigo
    """)).all()
    if len(rows) != 2 or {r[0] for r in rows} != {'ADMIN', 'HSE'}:
        raise RuntimeError('Expected exactly the active RHIDROPERU ADMIN/HSE roles')
    return dict(rows)


def _validate(conn, roles, catalog_only=False):
    ids = []
    for code in PERMISSION_CODES:
        row = conn.execute(sa.text("""
            SELECT id, descripcion, origen, activo FROM public.permisos
            WHERE codigo = :code
        """), {'code': code}).one()
        if tuple(row[1:]) != (None, 'LEGACY_DERIVED', True):
            raise RuntimeError('Permission contract mismatch: ' + code)
        grants = conn.execute(sa.text("""
            SELECT rol_id, usuario_id, scope_mode, activo,
                   otorgado_por_usuario_id FROM public.asignaciones_permiso
            WHERE permiso_id = :permission
        """), {'permission': row[0]}).all()
        expected = set() if catalog_only else {(rid, None, 'GLOBAL', True, None) for rid in roles.values()}
        if len(grants) != (0 if catalog_only else 2) or {tuple(g) for g in grants} != expected:
            raise RuntimeError('Grant contract mismatch: ' + code)
        for table in ('alcances_permiso', 'permiso_tipos_alcance'):
            count = conn.execute(sa.text(
                'SELECT count(*) FROM public.' + table + ' WHERE permiso_id = :permission'
            ), {'permission': row[0]}).scalar_one()
            if count:
                raise RuntimeError('Unexpected resource scopes: ' + code)
        ids.append(row[0])
    return ids


def upgrade():
    conn = op.get_bind()
    catalog_only = generic_empty_installation(conn)
    roles = {} if catalog_only else _roles(conn)
    for code in PERMISSION_CODES:
        conn.execute(sa.text("""
            INSERT INTO public.permisos (codigo, descripcion, origen, activo)
            VALUES (:code, NULL, 'LEGACY_DERIVED', TRUE)
            ON CONFLICT (codigo) DO NOTHING
        """), {'code': code})
        permission = conn.execute(sa.text(
            'SELECT id FROM public.permisos WHERE codigo = :code'
        ), {'code': code}).scalar_one()
        for role in roles.values():
            conn.execute(sa.text("""
                INSERT INTO public.asignaciones_permiso
                    (permiso_id, rol_id, activo, scope_mode)
                VALUES (:permission, :role, TRUE, 'GLOBAL')
                ON CONFLICT (rol_id, permiso_id) WHERE rol_id IS NOT NULL
                DO NOTHING
            """), {'permission': permission, 'role': role})
    _validate(conn, roles, catalog_only=catalog_only)


def downgrade():
    conn = op.get_bind()
    roles = _roles(conn)
    # Reject any changed contract or later consumers before deleting anything.
    ids = _validate(conn, roles)
    for permission in ids:
        for role in roles.values():
            result = conn.execute(sa.text("""
                DELETE FROM public.asignaciones_permiso
                WHERE permiso_id = :permission AND rol_id = :role
                  AND usuario_id IS NULL AND scope_mode = 'GLOBAL' AND activo
                  AND otorgado_por_usuario_id IS NULL
            """), {'permission': permission, 'role': role})
            if result.rowcount != 1:
                raise RuntimeError('Expected one exact grant deletion')
    for code, permission in zip(PERMISSION_CODES, ids):
        result = conn.execute(sa.text("""
            DELETE FROM public.permisos
            WHERE id = :permission AND codigo = :code
              AND descripcion IS NULL AND origen = 'LEGACY_DERIVED' AND activo
        """), {'permission': permission, 'code': code})
        if result.rowcount != 1:
            raise RuntimeError('Expected one exact permission deletion')
