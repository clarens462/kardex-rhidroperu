"""M03 managed companies within the existing tenant boundary.

Revision ID: 748e51230ba3
Revises: 637d4012fa92
"""
from alembic import op
import sqlalchemy as sa

revision = '748e51230ba3'
down_revision = '637d4012fa92'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table('empresas_gestionadas',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('tenant_id', sa.BigInteger(), sa.ForeignKey('tenants.id', ondelete='RESTRICT'), nullable=False),
        sa.Column('nombre', sa.String(200), nullable=False),
        sa.Column('codigo', sa.String(50), nullable=True),
        sa.Column('tipo', sa.String(20), nullable=False, server_default='VINCULADA'),
        sa.Column('activo', sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column('creado_en', sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column('actualizado_en', sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint('id', 'tenant_id', name='uq_empresas_gestionadas_id_tenant'),
        sa.UniqueConstraint('tenant_id', 'codigo', name='uq_empresas_gestionadas_tenant_codigo'),
        sa.CheckConstraint("tipo IN ('PRINCIPAL', 'VINCULADA')", name='ck_empresas_gestionadas_tipo'),
        sa.CheckConstraint('length(trim(nombre)) >= 2', name='ck_empresas_gestionadas_nombre'))
    op.create_index('uq_empresas_gestionadas_tenant_nombre', 'empresas_gestionadas', ['tenant_id', sa.text('lower(nombre)')], unique=True)
    op.create_index('uq_empresas_gestionadas_principal', 'empresas_gestionadas', ['tenant_id'], unique=True, postgresql_where=sa.text("tipo = 'PRINCIPAL'"))
    op.add_column('proyectos', sa.Column('empresa_id', sa.Integer(), nullable=True))
    op.create_foreign_key('fk_proyectos_empresa_tenant', 'proyectos', 'empresas_gestionadas', ['empresa_id', 'tenant_id'], ['id', 'tenant_id'], ondelete='RESTRICT')
    op.create_index('ix_proyectos_tenant_empresa', 'proyectos', ['tenant_id', 'empresa_id'])
    # Catalogue only. No customer names, roles, users, module grants or scopes.
    for code in ('empresas.crear', 'empresas.editar', 'empresas.estado.editar'):
        op.get_bind().execute(sa.text("INSERT INTO permisos(codigo,descripcion,origen,activo) VALUES(:code,'Maestros: empresas gestionadas','SYSTEM_DEFINED',TRUE)"), {'code': code})


def downgrade():
    # Deliberately refuse destructive rollback after operational adoption.
    conn = op.get_bind()
    if conn.exec_driver_sql('SELECT EXISTS(SELECT 1 FROM empresas_gestionadas)').scalar_one():
        raise RuntimeError('M03 rollback requires an empty managed-company catalogue')
    if conn.exec_driver_sql("SELECT EXISTS(SELECT 1 FROM asignaciones_permiso a JOIN permisos p ON p.id=a.permiso_id WHERE p.codigo IN ('empresas.crear','empresas.editar','empresas.estado.editar'))").scalar_one():
        raise RuntimeError('M03 rollback requires explicit removal of company permission grants')
    op.drop_index('ix_proyectos_tenant_empresa', table_name='proyectos')
    op.drop_constraint('fk_proyectos_empresa_tenant', 'proyectos', type_='foreignkey')
    op.drop_column('proyectos', 'empresa_id')
    op.drop_table('empresas_gestionadas')
    conn.exec_driver_sql("DELETE FROM permisos WHERE codigo IN ('empresas.crear','empresas.editar','empresas.estado.editar')")
