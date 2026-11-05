"""Optional SaaS tenant contact/preferences. No defaults or grants."""
from alembic import op
import sqlalchemy as sa

revision = '5d91a04c2f12'
down_revision = '4c80a02b1f01'
branch_labels = None
depends_on = None
FIELDS = {'correo_corporativo': 254, 'telefono': 50, 'sitio_web': 2048, 'pais': 2, 'idioma': 16, 'zona_horaria': 64}

def upgrade():
    for name, length in FIELDS.items():
        op.add_column('tenant_branding', sa.Column(name, sa.String(length), nullable=True))
        op.create_check_constraint('ck_tenant_branding_' + name + '_nonblank', 'tenant_branding', f'{name} IS NULL OR length(trim({name})) > 0')
    op.create_check_constraint('ck_tenant_branding_pais_code', 'tenant_branding', "pais IS NULL OR pais ~ '^[A-Z]{2}$'")
    op.create_check_constraint('ck_tenant_branding_idioma_supported', 'tenant_branding', "idioma IS NULL OR idioma = 'es'")
    op.create_check_constraint('ck_tenant_branding_web_https', 'tenant_branding', "sitio_web IS NULL OR sitio_web LIKE 'https://%'")

def downgrade():
    db = op.get_bind()
    # Lock before inspecting data so a concurrent update cannot race the guard.
    db.execute(sa.text('LOCK TABLE public.tenant_branding IN ACCESS EXCLUSIVE MODE'))
    if db.execute(sa.text('SELECT EXISTS(SELECT 1 FROM tenant_branding WHERE ' + ' OR '.join(f'{name} IS NOT NULL' for name in FIELDS) + ')')).scalar_one():
        raise RuntimeError('Contact/preferences exist; refuse downgrade to avoid data loss.')
    for name in ('pais_code', 'idioma_supported', 'web_https'):
        op.drop_constraint('ck_tenant_branding_' + name, 'tenant_branding', type_='check')
    for name in reversed(FIELDS):
        op.drop_constraint('ck_tenant_branding_' + name + '_nonblank', 'tenant_branding', type_='check')
        op.drop_column('tenant_branding', name)
