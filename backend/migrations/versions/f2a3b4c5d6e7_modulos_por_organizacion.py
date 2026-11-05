"""GRE_MULTICLIENTE_SUCCESSOR_V8, solo para clones hasta su autorización.

Reutiliza modulos y tenant_modulos. Registra los módulos contratables sin habilitarlos a nadie y, una sola vez, da a la
organización RHIDROPERU lo que hasta ahora obtenía por su código: el comportamiento existente no cambia.
"""
from alembic import op

revision = 'f2a3b4c5d6e7'
down_revision = 'e1f2a3b4c5d6'
branch_labels = None
depends_on = None

MODULOS = (('operacion_historica', 'Operación anterior a los módulos por organización'), ('gre', 'Guía de remisión electrónica'), ('adjuntos', 'Adjuntos operativos'), ('inventario_fisico', 'Capacidades de inventario físico'))


def upgrade():
    for codigo, nombre in MODULOS:
        op.execute(f"INSERT INTO modulos(codigo,nombre,activo) VALUES('{codigo}','{nombre}',TRUE)")
    op.execute("""INSERT INTO tenant_modulos(tenant_id,modulo_id,habilitado)
        SELECT t.id,m.id,TRUE FROM tenants t CROSS JOIN modulos m WHERE t.codigo='RHIDROPERU' AND m.codigo='operacion_historica'""")


def downgrade():
    op.execute("DELETE FROM tenant_modulos WHERE modulo_id IN (SELECT id FROM modulos WHERE codigo IN ('operacion_historica','gre','adjuntos','inventario_fisico'))")
    op.execute("DELETE FROM modulos WHERE codigo IN ('operacion_historica','gre','adjuntos','inventario_fisico')")
