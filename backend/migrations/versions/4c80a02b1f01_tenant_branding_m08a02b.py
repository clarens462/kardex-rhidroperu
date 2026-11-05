"""Branding metadata for authenticated tenant; no automatic grants."""
from alembic import op
import sqlalchemy as sa

revision = '4c80a02b1f01'
down_revision = 'f1c6bd84ea59'
branch_labels = None
depends_on = None
CODE = 'tenant.perfil.editar'


def upgrade():
    db = op.get_bind()
    exists = db.execute(
        sa.text('SELECT EXISTS(SELECT 1 FROM permisos WHERE codigo=:code)'),
        {'code': CODE},
    ).scalar_one()
    if exists:
        raise RuntimeError('Permission already exists: review manually.')

    op.create_table(
        'tenant_branding',
        sa.Column('tenant_id', sa.BigInteger(), sa.ForeignKey('tenants.id', ondelete='RESTRICT'), primary_key=True),
        sa.Column('version', sa.Integer(), nullable=False, server_default='1'),
        sa.Column('logo_storage_key', sa.String(120)),
        sa.Column('logo_sha256', sa.String(64)),
        sa.Column('logo_mime_type', sa.String(32)),
        sa.Column('logo_size_bytes', sa.Integer()),
        sa.Column('creado_en', sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column('actualizado_en', sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint('version >= 1', name='ck_tenant_branding_version'),
        sa.CheckConstraint(
            '(logo_storage_key IS NULL AND logo_sha256 IS NULL AND logo_mime_type IS NULL AND logo_size_bytes IS NULL) OR '
            '(logo_storage_key IS NOT NULL AND logo_sha256 IS NOT NULL AND logo_mime_type IS NOT NULL AND logo_size_bytes IS NOT NULL)',
            name='ck_tenant_branding_logo_complete',
        ),
        sa.CheckConstraint(
            'logo_size_bytes IS NULL OR (logo_size_bytes > 0 AND logo_size_bytes <= 2097152)',
            name='ck_tenant_branding_logo_size',
        ),
        sa.CheckConstraint(
            "logo_mime_type IS NULL OR logo_mime_type IN ('image/png','image/jpeg','image/webp')",
            name='ck_tenant_branding_logo_type',
        ),
    )

    db.execute(sa.text(
        "INSERT INTO permisos(codigo,descripcion,origen,activo) VALUES (:code,'Editar identidad del tenant','SYSTEM_DEFINED',TRUE)"
    ), {'code': CODE})

    db.execute(sa.text(
        "INSERT INTO permiso_tipos_alcance(permiso_id,tipo_recurso) SELECT id,'tenant' FROM permisos WHERE codigo=:code"
    ), {'code': CODE})
    # No automatic permission assignments.


def downgrade():
    db = op.get_bind()
    if db.execute(
        sa.text('SELECT EXISTS(SELECT 1 FROM tenant_branding)')
    ).scalar_one():
        raise RuntimeError('Branding records exist; do not destroy them.')

    if db.execute(sa.text(
        'SELECT EXISTS(SELECT 1 FROM asignaciones_permiso a JOIN permisos p ON p.id=a.permiso_id WHERE p.codigo=:code)'
    ), {'code': CODE}).scalar_one():
        raise RuntimeError('Permission assignments exist; review retention.')

    db.execute(sa.text(
        "DELETE FROM permiso_tipos_alcance WHERE permiso_id=(SELECT id FROM permisos WHERE codigo=:code) AND tipo_recurso='tenant'"
    ), {'code': CODE})

    db.execute(
        sa.text('DELETE FROM permisos WHERE codigo=:code'),
        {'code': CODE},
    )
    op.drop_table('tenant_branding')