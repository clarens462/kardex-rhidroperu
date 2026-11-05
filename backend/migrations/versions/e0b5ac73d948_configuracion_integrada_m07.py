"""M07 independent personnel import receipts and existing personnel tenant scopes."""
from alembic import op
import sqlalchemy as sa
revision='e0b5ac73d948'
down_revision='d9a4fb62c837'
branch_labels=depends_on=None
CODES=('trabajadores.ver','trabajadores.crear','trabajadores.editar','cargos.ver','cargos.crear','cargos.editar')


def upgrade():
    op.create_table('importaciones_trabajadores',
        sa.Column('id',sa.String(36),primary_key=True),
        sa.Column('tenant_id',sa.BigInteger(),sa.ForeignKey('tenants.id',ondelete='RESTRICT'),nullable=False),
        sa.Column('usuario_id',sa.Integer(),nullable=False),
        sa.Column('contenido_hash',sa.String(64),nullable=False),
        sa.Column('contenido',sa.JSON(),nullable=False),sa.Column('resultado',sa.JSON(),nullable=False),
        sa.Column('estado',sa.String(20),nullable=False),
        sa.Column('vence_en',sa.DateTime(timezone=True),nullable=False),
        sa.Column('creado_en',sa.DateTime(timezone=True),server_default=sa.func.now(),nullable=False),
        sa.ForeignKeyConstraint(['usuario_id','tenant_id'],['usuarios.id','usuarios.tenant_id'],ondelete='RESTRICT'))
    op.create_index('ix_importaciones_trabajadores_tenant_id','importaciones_trabajadores',['tenant_id'])
    for code in CODES:
        op.get_bind().execute(sa.text("INSERT INTO permiso_tipos_alcance(permiso_id,tipo_recurso) SELECT id,'tenant' FROM permisos WHERE codigo=:code ON CONFLICT DO NOTHING"),{'code':code})


def downgrade():
    if op.get_bind().execute(sa.text('SELECT EXISTS(SELECT 1 FROM importaciones_trabajadores)')).scalar_one():
        raise RuntimeError('Preserve import/audit evidence; recovery requires an explicit retention decision.')
    for code in CODES:
        op.get_bind().execute(sa.text("DELETE FROM permiso_tipos_alcance WHERE tipo_recurso='tenant' AND permiso_id=(SELECT id FROM permisos WHERE codigo=:code)"),{'code':code})
    op.drop_table('importaciones_trabajadores')
