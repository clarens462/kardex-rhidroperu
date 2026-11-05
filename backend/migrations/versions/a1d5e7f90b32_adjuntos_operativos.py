"""Operational attachments: product photos and purchase/delivery/return evidence. Additive table, no permission changes.

Revision ID: a1d5e7f90b32
Revises: d4a8e2f6b019
"""
from alembic import op
import sqlalchemy as sa

revision = 'a1d5e7f90b32'
down_revision = 'd4a8e2f6b019'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        'adjuntos_operativos',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('tenant_id', sa.BigInteger(), sa.ForeignKey('tenants.id', ondelete='RESTRICT'), nullable=False),
        sa.Column('entidad', sa.String(20), nullable=False),
        sa.Column('entidad_id', sa.Integer(), nullable=False),
        sa.Column('categoria', sa.String(20), nullable=False),
        sa.Column('descripcion', sa.String(200)),
        sa.Column('nombre_original', sa.String(255), nullable=False),
        sa.Column('nombre_guardado', sa.String(120), nullable=False),
        sa.Column('ruta_relativa', sa.String(500), nullable=False),
        sa.Column('mime_type', sa.String(80), nullable=False),
        sa.Column('tamano_bytes', sa.Integer(), nullable=False),
        sa.Column('sha256', sa.String(64), nullable=False),
        sa.Column('activo', sa.Boolean(), nullable=False, server_default=sa.text('true')),
        sa.Column('reemplaza_id', sa.Integer(), sa.ForeignKey('adjuntos_operativos.id', ondelete='RESTRICT')),
        sa.Column('subido_por_id', sa.Integer(), sa.ForeignKey('usuarios.id', ondelete='RESTRICT'), nullable=False),
        sa.Column('creado_en', sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("entidad IN ('PRODUCTO','COMPRA','ENTREGA','DEVOLUCION')", name='ck_adjuntos_operativos_entidad'),
        sa.CheckConstraint("categoria IN ('FOTO','EVIDENCIA')", name='ck_adjuntos_operativos_categoria'),
        sa.CheckConstraint('tamano_bytes > 0', name='ck_adjuntos_operativos_tamano'),
        sa.CheckConstraint("sha256 ~ '^[a-f0-9]{64}$'", name='ck_adjuntos_operativos_sha256'),
    )
    op.create_index('ix_adjuntos_operativos_entidad', 'adjuntos_operativos', ['tenant_id', 'entidad', 'entidad_id', 'activo'])


def downgrade():
    # Attachments are evidence: never drop a populated table silently.
    if op.get_bind().exec_driver_sql('SELECT count(*) FROM adjuntos_operativos').scalar_one():
        raise RuntimeError('NONEMPTY_ATTACHMENTS_REQUIRE_EXPLICIT_RECOVERY')
    op.drop_index('ix_adjuntos_operativos_entidad', table_name='adjuntos_operativos')
    op.drop_table('adjuntos_operativos')
