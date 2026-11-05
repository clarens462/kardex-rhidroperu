"""E2-B dormant role assignments/scopes/DENY; no seeds or account conversion."""
from alembic import op
import sqlalchemy as sa

revision='9ba5ec43d627'
down_revision='8a94db32c516'
branch_labels=None
depends_on=None


def vigencia():
    return [sa.Column('activo',sa.Boolean(),nullable=False,server_default=sa.true()),
        sa.Column('vigente_desde',sa.DateTime(timezone=True),nullable=False),
        sa.Column('vigente_hasta',sa.DateTime(timezone=True),nullable=True),
        sa.Column('creado_en',sa.DateTime(timezone=True),nullable=False,server_default=sa.func.now()),
        sa.Column('actualizado_en',sa.DateTime(timezone=True),nullable=False,server_default=sa.func.now())]


def upgrade():
    op.create_table('asignaciones_rol',
        sa.Column('id',sa.Integer(),primary_key=True),sa.Column('tenant_id',sa.BigInteger(),nullable=False),
        sa.Column('usuario_id',sa.Integer(),nullable=False),sa.Column('rol_id',sa.BigInteger(),nullable=False),
        sa.Column('otorgado_por_usuario_id',sa.Integer(),nullable=False),*vigencia(),
        sa.UniqueConstraint('id','tenant_id',name='uq_asignacion_rol_id_tenant'),
        sa.ForeignKeyConstraint(['usuario_id','tenant_id'],['usuarios.id','usuarios.tenant_id'],name='fk_asignacion_rol_usuario_tenant',ondelete='RESTRICT',onupdate='RESTRICT'),
        sa.ForeignKeyConstraint(['rol_id','tenant_id'],['roles.id','roles.tenant_id'],name='fk_asignacion_rol_rol_tenant',ondelete='RESTRICT',onupdate='RESTRICT'),
        sa.ForeignKeyConstraint(['otorgado_por_usuario_id','tenant_id'],['usuarios.id','usuarios.tenant_id'],name='fk_asignacion_rol_actor_tenant',ondelete='RESTRICT',onupdate='RESTRICT'),
        sa.CheckConstraint('vigente_hasta IS NULL OR vigente_hasta > vigente_desde',name='ck_asignacion_rol_vigencia'))
    op.create_index('ix_asignacion_rol_usuario_activo','asignaciones_rol',['tenant_id','usuario_id','activo'])
    types="tipo_recurso IN ('tenant','empresa','area','subunidad','proyecto','almacen','usuario')"
    op.create_table('alcances_asignacion_rol',
        sa.Column('asignacion_rol_id',sa.Integer(),primary_key=True),sa.Column('tenant_id',sa.BigInteger(),nullable=False),
        sa.Column('tipo_recurso',sa.String(50),primary_key=True),sa.Column('recurso_clave',sa.String(128),primary_key=True),
        sa.ForeignKeyConstraint(['asignacion_rol_id','tenant_id'],['asignaciones_rol.id','asignaciones_rol.tenant_id'],name='fk_alcance_asignacion_rol_tenant',ondelete='RESTRICT',onupdate='RESTRICT'),
        sa.CheckConstraint(types,name='ck_alcance_asignacion_rol_tipo'),
        sa.CheckConstraint('length(trim(recurso_clave)) > 0',name='ck_alcance_asignacion_rol_clave'))
    op.create_table('denegaciones_permiso',
        sa.Column('id',sa.Integer(),primary_key=True),sa.Column('tenant_id',sa.BigInteger(),nullable=False),
        sa.Column('usuario_id',sa.Integer(),nullable=True),sa.Column('rol_id',sa.BigInteger(),nullable=True),
        sa.Column('permiso_id',sa.BigInteger(),sa.ForeignKey('permisos.id',ondelete='RESTRICT'),nullable=False),
        sa.Column('tipo_recurso',sa.String(50),nullable=False),sa.Column('recurso_clave',sa.String(128),nullable=False),
        sa.Column('otorgado_por_usuario_id',sa.Integer(),nullable=False),*vigencia(),
        sa.ForeignKeyConstraint(['usuario_id','tenant_id'],['usuarios.id','usuarios.tenant_id'],name='fk_denegacion_usuario_tenant',ondelete='RESTRICT',onupdate='RESTRICT'),
        sa.ForeignKeyConstraint(['rol_id','tenant_id'],['roles.id','roles.tenant_id'],name='fk_denegacion_rol_tenant',ondelete='RESTRICT',onupdate='RESTRICT'),
        sa.ForeignKeyConstraint(['otorgado_por_usuario_id','tenant_id'],['usuarios.id','usuarios.tenant_id'],name='fk_denegacion_actor_tenant',ondelete='RESTRICT',onupdate='RESTRICT'),
        sa.CheckConstraint('(usuario_id IS NOT NULL AND rol_id IS NULL) OR (usuario_id IS NULL AND rol_id IS NOT NULL)',name='ck_denegacion_principal'),
        sa.CheckConstraint('vigente_hasta IS NULL OR vigente_hasta > vigente_desde',name='ck_denegacion_vigencia'),
        sa.CheckConstraint(types,name='ck_denegacion_tipo'),
        sa.CheckConstraint('length(trim(recurso_clave)) > 0',name='ck_denegacion_clave'))
    op.create_index('ix_denegacion_tenant_permiso_activo','denegaciones_permiso',['tenant_id','permiso_id','activo'])


def downgrade():
    raise RuntimeError('E2-B assignments/DENY require reviewed recovery; destructive downgrade disabled.')
