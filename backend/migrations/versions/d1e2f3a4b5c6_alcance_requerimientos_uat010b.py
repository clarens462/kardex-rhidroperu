"""UAT-010B: alcance de requerimientos por área. Aditiva; no cambia el comportamiento hasta que la empresa lo configure.

Esquema:
- areas_requerimiento.solo_usuarios_area (NOT NULL, false): todas las configuraciones existentes siguen como hoy, cualquier usuario con
  requerimientos.crear pide a nombre de cualquier área habilitada. Solo se enciende desde la aplicación, con motivo y auditoría.
  Encendida exige el vínculo con un área de la empresa (CHECK): sin área no hay a quién restringir.

Permiso (sin concesiones): requerimientos.crear_otras_areas, alcances 'area' (una área concreta) y 'tenant' (toda la organización).
- Es la excepción explícita a «Solo usuarios de esta área». No sustituye a requerimientos.crear, que se sigue exigiendo antes.
- Esta migración no lo concede a ningún rol ni usuario: nadie gana ni pierde acceso al aplicarla. Pertenecer a un área no lo otorga."""
from alembic import op
import sqlalchemy as sa

revision = 'd1e2f3a4b5c6'
down_revision = 'c0d1e2f3a4b5'
branch_labels = depends_on = None

PERMISO = 'requerimientos.crear_otras_areas'
DESCRIPCION = ('Excepción: registrar requerimientos a nombre de áreas restringidas a sus usuarios a las que no pertenece. '
               'Exige además requerimientos.crear. Pertenecer a un área no lo otorga.')


def upgrade():
    conn = op.get_bind()
    op.add_column('areas_requerimiento', sa.Column('solo_usuarios_area', sa.Boolean(), nullable=False, server_default=sa.text('false')))
    op.create_check_constraint('ck_areas_req_solo_area_vinculada', 'areas_requerimiento',
                               'NOT solo_usuarios_area OR area_organizacional_id IS NOT NULL')
    fila = conn.execute(sa.text('SELECT id, descripcion, origen, activo FROM permisos WHERE codigo=:c'), {'c': PERMISO}).one_or_none()
    if fila is None:
        permiso_id = conn.execute(sa.text("INSERT INTO permisos(codigo,descripcion,origen,activo) VALUES(:c,:d,'SYSTEM_DEFINED',true) RETURNING id"),
                                  {'c': PERMISO, 'd': DESCRIPCION}).scalar_one()
    elif tuple(fila[1:]) != (DESCRIPCION, 'SYSTEM_DEFINED', True):
        raise RuntimeError('UAT-010B: el permiso existente no coincide con el contrato: ' + PERMISO)
    else:
        permiso_id = fila[0]
    for tipo in ('area', 'tenant'):
        conn.execute(sa.text('INSERT INTO permiso_tipos_alcance(permiso_id,tipo_recurso) VALUES(:p,:t) ON CONFLICT DO NOTHING'), {'p': permiso_id, 't': tipo})


def downgrade():
    """Se detiene si la política está encendida en alguna configuración o si queda alguna excepción activa: revertir en ese estado
    ampliaría el acceso en silencio. Primero se apagan las políticas y se revocan las excepciones desde la aplicación (quedan auditadas).
    Las concesiones ya revocadas (inactivas, sin alcances) se eliminan con el permiso; su historia queda en auditoría."""
    conn = op.get_bind()
    encendidas = conn.execute(sa.text('SELECT count(*) FROM areas_requerimiento WHERE solo_usuarios_area')).scalar_one()
    activas = conn.execute(sa.text("""SELECT count(*) FROM asignaciones_permiso a JOIN permisos p ON p.id = a.permiso_id
        WHERE p.codigo = :c AND a.activo"""), {'c': PERMISO}).scalar_one()
    if encendidas or activas:
        raise RuntimeError(f'UAT-010B: reversión detenida. Políticas encendidas={encendidas}, excepciones activas={activas}. '
                           'Apágalas y revócalas desde la aplicación antes de revertir.')
    conn.execute(sa.text('DELETE FROM alcances_permiso WHERE permiso_id IN (SELECT id FROM permisos WHERE codigo=:c)'), {'c': PERMISO})
    conn.execute(sa.text('DELETE FROM asignaciones_permiso WHERE permiso_id IN (SELECT id FROM permisos WHERE codigo=:c)'), {'c': PERMISO})
    conn.execute(sa.text('DELETE FROM permiso_tipos_alcance WHERE permiso_id IN (SELECT id FROM permisos WHERE codigo=:c)'), {'c': PERMISO})
    conn.execute(sa.text('DELETE FROM permisos WHERE codigo=:c'), {'c': PERMISO})
    op.drop_constraint('ck_areas_req_solo_area_vinculada', 'areas_requerimiento', type_='check')
    op.drop_column('areas_requerimiento', 'solo_usuarios_area')
