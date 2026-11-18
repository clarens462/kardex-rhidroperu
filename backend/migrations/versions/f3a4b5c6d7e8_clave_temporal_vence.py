"""Release Cloud DEMO: vencimiento y uso único de la contraseña temporal. Aditiva; nadie gana ni pierde acceso al aplicarla.

usuarios.clave_temporal_vence (NULL): hasta cuándo sirve la contraseña temporal para abrir UNA sesión. Se fija al emitirla (alta con
  cambio obligatorio, restablecimiento, alta por el operador); el primer ingreso con ella la consume (vence en ese instante) y esa
  sesión solo puede cambiarla. Con debe_cambiar_clave=false no se usa. Las filas existentes quedan en NULL: una cuenta con clave
  temporal anterior a esta revisión puede ingresar una sola vez más para cambiarla.
Sin permisos nuevos: el catálogo no cambia."""
from alembic import op
import sqlalchemy as sa

revision = 'f3a4b5c6d7e8'
down_revision = 'e2f3a4b5c6d7'
branch_labels = depends_on = None


def upgrade():
    op.add_column('usuarios', sa.Column('clave_temporal_vence', sa.DateTime(timezone=True), nullable=True))


def downgrade():
    op.drop_column('usuarios', 'clave_temporal_vence')
