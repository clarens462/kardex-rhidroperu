"""Optional company RUC, proposed only; preserves legacy NULL values.

Revision ID: d4a8e2f6b019
Revises: c3f1a7d9e2b4
"""
from alembic import op
import sqlalchemy as sa
revision='d4a8e2f6b019'
down_revision='c3f1a7d9e2b4'
branch_labels=None
depends_on=None

def upgrade():
    op.execute("""CREATE FUNCTION kardex_ruc_valido(v text) RETURNS boolean
    LANGUAGE sql IMMUTABLE STRICT PARALLEL SAFE AS $$
      SELECT CASE WHEN v ~ '^(10|15|16|17|20)[0-9]{9}$' THEN
        right(v,1)::int = (11 - (
          SELECT sum(substr(v,i::int,1)::int * w) % 11
          FROM unnest(ARRAY[5,4,3,2,7,6,5,4,3,2]) WITH ORDINALITY AS x(w,i)
        )) % 10 ELSE false END
    $$""")
    op.add_column('empresas_gestionadas',sa.Column('ruc',sa.String(11),nullable=True))
    op.create_check_constraint('ck_empresas_gestionadas_ruc','empresas_gestionadas','ruc IS NULL OR kardex_ruc_valido(ruc)')
    # Application identity invariant scoped to tenant; same legal entity may occur in different tenants.
    op.create_unique_constraint('uq_empresas_gestionadas_tenant_ruc','empresas_gestionadas',['tenant_id','ruc'])

def downgrade():
    # Refuse silent loss of tax identifiers; the owner must export/clear them explicitly first.
    bind=op.get_bind()
    if bind.execute(sa.text('SELECT EXISTS(SELECT 1 FROM empresas_gestionadas WHERE ruc IS NOT NULL)')).scalar_one():
        raise RuntimeError('Export and explicitly clear registered RUC values before downgrade')
    op.drop_constraint('uq_empresas_gestionadas_tenant_ruc','empresas_gestionadas',type_='unique')
    op.drop_constraint('ck_empresas_gestionadas_ruc','empresas_gestionadas',type_='check')
    op.drop_column('empresas_gestionadas','ruc')
    op.execute('DROP FUNCTION kardex_ruc_valido(text)')
