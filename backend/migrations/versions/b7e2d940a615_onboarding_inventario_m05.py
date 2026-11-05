"""Tenant-owned units and expiring onboarding receipts; no business backfill.

Revision ID: b7e2d940a615
Revises: 952bf1e6a704
"""
from alembic import op
import sqlalchemy as sa

revision = 'b7e2d940a615'
down_revision = '952bf1e6a704'
branch_labels = depends_on = None


def upgrade():
    op.create_table('unidades_medida_tenant',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('tenant_id', sa.BigInteger(), sa.ForeignKey('tenants.id', ondelete='RESTRICT'), nullable=False),
        sa.Column('usuario_id', sa.Integer(), nullable=False),
        sa.Column('codigo', sa.String(30), nullable=False),
        sa.Column('activo', sa.Boolean(), nullable=False),
        sa.Column('creado_en', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(['usuario_id','tenant_id'], ['usuarios.id','usuarios.tenant_id'], ondelete='RESTRICT'),
        sa.UniqueConstraint('tenant_id','codigo', name='uq_unidad_medida_tenant_codigo'))
    op.create_index('ix_unidades_medida_tenant_tenant_id', 'unidades_medida_tenant', ['tenant_id'])
    op.create_table('onboarding_inventario',
        sa.Column('id', sa.String(36), primary_key=True),
        sa.Column('tenant_id', sa.BigInteger(), sa.ForeignKey('tenants.id', ondelete='RESTRICT'), nullable=False),
        sa.Column('usuario_id', sa.Integer(), nullable=False),
        sa.Column('estado', sa.String(20), nullable=False),
        sa.Column('sha256', sa.String(64), nullable=False),
        sa.Column('contenido_hash', sa.String(64), nullable=False),
        sa.Column('contenido', sa.JSON(), nullable=False),
        sa.Column('resultado_productos', sa.JSON(), nullable=False),
        sa.Column('resultado_apertura', sa.JSON(), nullable=False),
        sa.Column('creado_en', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column('vence_en', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['usuario_id','tenant_id'], ['usuarios.id','usuarios.tenant_id'], ondelete='RESTRICT'),
        sa.CheckConstraint("estado IN ('VALIDADO','PRODUCTOS','COMPLETADO')", name='ck_onboarding_estado'))
    op.create_index('ix_onboarding_inventario_tenant_id', 'onboarding_inventario', ['tenant_id'])
    op.create_index('ix_onboarding_inventario_vence_en', 'onboarding_inventario', ['vence_en'])
    conn = op.get_bind()
    for code, resource in [('onboarding.ver','tenant'), ('catalogos.unidades.gestionar','tenant'), ('stock.apertura.crear','almacen')]:
        conn.execute(sa.text("INSERT INTO permisos(codigo,descripcion,origen,activo) VALUES(:code,'Configuración inicial de inventario','SYSTEM_DEFINED',TRUE)"), {'code':code})
        conn.execute(sa.text('INSERT INTO permiso_tipos_alcance(permiso_id,tipo_recurso) SELECT id,:resource FROM permisos WHERE codigo=:code'), {'code':code,'resource':resource})
    # Existing creation capability can now be provisioned RESTRICTED per tenant.
    conn.execute(sa.text("INSERT INTO permiso_tipos_alcance(permiso_id,tipo_recurso) SELECT id,'tenant' FROM permisos WHERE codigo='catalogos.productos.crear' ON CONFLICT DO NOTHING"))
    # Deliberately no users, grants, warehouses, units, products or balances.


def downgrade():
    raise RuntimeError('M05 requires reviewed retention/recovery; automatic destructive downgrade is disabled.')
