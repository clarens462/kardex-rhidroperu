"""CLIENTE_CONFIGURABLE_SUCCESSOR_V9, solo para clones hasta su autorización.

Rol operativo del almacén, datos de facturación en la empresa principal y módulos contratables. Solo añade columnas nulas:
los almacenes existentes siguen funcionando por su código. Los datos de facturación que estaban fijos en el código pasan
aquí a la organización RHIDROPERU, sin tocar su nombre ni un RUC ya registrado.
"""
from alembic import op
import sqlalchemy as sa

revision = 'a3b4c5d6e7f8'
down_revision = 'f2a3b4c5d6e7'
branch_labels = None
depends_on = None

MODULOS = (('hse', 'HSE y EPP'), ('portal_proveedores', 'Portal de proveedores'), ('modulos_separados', 'Secciones contratadas por separado'))


def upgrade():
    op.add_column('almacenes', sa.Column('rol_operativo', sa.String(20), nullable=True))
    op.create_check_constraint('ck_almacenes_rol_operativo', 'almacenes', "rol_operativo IS NULL OR rol_operativo IN ('PRINCIPAL','EPP','BOTIQUIN','KIT','HSE_GENERAL','SIN_FUNCION')")
    op.execute("CREATE UNIQUE INDEX uq_almacenes_tenant_rol ON almacenes(tenant_id, rol_operativo) WHERE rol_operativo IS NOT NULL AND rol_operativo <> 'SIN_FUNCION' AND activo")
    for columna, largo in (('razon_social', 250), ('domicilio_fiscal', 300), ('direccion_documentos', 300)):
        op.add_column('empresas_gestionadas', sa.Column(columna, sa.String(largo), nullable=True))
    # Por defecto, cerrado: las áreas existentes conservan su catálogo tal como está.
    op.add_column('areas_requerimiento_almacenes', sa.Column('catalogo_abierto', sa.Boolean(), nullable=False, server_default=sa.false()))
    for codigo, nombre in MODULOS:
        op.execute(f"INSERT INTO modulos(codigo,nombre,activo) VALUES('{codigo}','{nombre}',TRUE)")
    op.execute("""UPDATE empresas_gestionadas e SET razon_social='RHIDROPERU E.I.R.L.', ruc=COALESCE(e.ruc,'20609428407'),
        domicilio_fiscal='Av. Coronel Francisco N° 612 Urb. Los Ficus Bolognesi Santa Anita Lima Lima',
        direccion_documentos='Av. Coronel Francisco N° 610 Urb. Los Ficus Bolognesi Santa Anita Lima Lima'
        FROM tenants t WHERE t.id=e.tenant_id AND t.codigo='RHIDROPERU' AND e.tipo='PRINCIPAL' AND e.domicilio_fiscal IS NULL""")


def downgrade():
    op.execute("DELETE FROM tenant_modulos WHERE modulo_id IN (SELECT id FROM modulos WHERE codigo IN ('hse','portal_proveedores','modulos_separados'))")
    op.execute("DELETE FROM modulos WHERE codigo IN ('hse','portal_proveedores','modulos_separados')")
    op.drop_column('areas_requerimiento_almacenes', 'catalogo_abierto')
    for columna in ('razon_social', 'domicilio_fiscal', 'direccion_documentos'):
        op.drop_column('empresas_gestionadas', columna)
    op.execute('DROP INDEX IF EXISTS uq_almacenes_tenant_rol')
    op.drop_constraint('ck_almacenes_rol_operativo', 'almacenes')
    op.drop_column('almacenes', 'rol_operativo')
