"""Organizaciones autónomas: control de sesiones y contraseñas por usuario. Aditiva; nadie gana ni pierde acceso al aplicarla.

usuarios.sesion_version (NOT NULL, 0): va en el token; cambiarla invalida las sesiones abiertas (cambio o restablecimiento de
  contraseña, cambio de rol). Los tokens ya emitidos no llevan versión y se tratan como versión 0: siguen válidos hasta el cambio.
usuarios.debe_cambiar_clave (NOT NULL, false): contraseña temporal; mientras esté activo la API solo admite el cambio de contraseña.
usuarios.intentos_fallidos (NOT NULL, 0) y usuarios.bloqueado_hasta (NULL): bloqueo temporal tras intentos repetidos.
Sin permisos nuevos: el catálogo no cambia."""
from alembic import op
import sqlalchemy as sa

revision = 'e2f3a4b5c6d7'
down_revision = 'd1e2f3a4b5c6'
branch_labels = depends_on = None


def upgrade():
    op.add_column('usuarios', sa.Column('sesion_version', sa.Integer(), nullable=False, server_default=sa.text('0')))
    op.add_column('usuarios', sa.Column('debe_cambiar_clave', sa.Boolean(), nullable=False, server_default=sa.text('false')))
    op.add_column('usuarios', sa.Column('intentos_fallidos', sa.Integer(), nullable=False, server_default=sa.text('0')))
    op.add_column('usuarios', sa.Column('bloqueado_hasta', sa.DateTime(timezone=True), nullable=True))
    op.create_check_constraint('ck_usuarios_sesion_version', 'usuarios', 'sesion_version >= 0')
    op.create_check_constraint('ck_usuarios_intentos_fallidos', 'usuarios', 'intentos_fallidos >= 0')


def downgrade():
    op.drop_constraint('ck_usuarios_intentos_fallidos', 'usuarios', type_='check')
    op.drop_constraint('ck_usuarios_sesion_version', 'usuarios', type_='check')
    for columna in ('bloqueado_hasta', 'intentos_fallidos', 'debe_cambiar_clave', 'sesion_version'):
        op.drop_column('usuarios', columna)
