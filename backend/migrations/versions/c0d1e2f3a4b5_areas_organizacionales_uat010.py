"""UAT-010: áreas de la empresa sobre el maestro existente (areas_organizacionales). Aditiva y trazable.

Esquema (solo columnas nulas, sin rellenar datos de negocio):
- areas_organizacionales: descripcion, area_superior_id (misma organización, sin ciclos) y responsable_trabajador_id (misma organización).
- trabajadores.area_organizacional_id: pertenencia del trabajador. El texto libre trabajadores.area se conserva y NO se convierte en área.
- areas_requerimiento.area_organizacional_id: vínculo manual 1:1 con la configuración de requerimientos. Los requerimientos no cambian.

Permisos (aprobados por el propietario, sin escalada): areas.ver y areas.gestionar con alcance de organización.
- areas.ver se concede al rol de sistema ADMIN de cada organización: hoy el rol ADMIN ya ve las áreas (usuarios.crear).
- areas.gestionar se concede SOLO a las cuentas que hoy gestionan la configuración de áreas (rol ADMIN activo con almacenes.editar
  efectivo para su organización), como concesión personal RESTRICTED a su organización. No se concede a ningún rol.
Nadie recibe permisos por pertenecer a un área. Cada concesión inicial queda en auditoría."""
import json

from alembic import op
import sqlalchemy as sa

revision = 'c0d1e2f3a4b5'
down_revision = 'b9d0e1f2a3b4'
branch_labels = depends_on = None

PERMISOS = {
    'areas.ver': 'Consultar las áreas de la empresa, sus personas y su configuración de requerimientos. Pertenecer a un área no otorga permisos.',
    'areas.gestionar': 'Crear, editar, activar o desactivar áreas de la empresa y asignarles trabajadores y usuarios. Exige además el rol ADMIN.',
}

# Jerarquía sin ciclos y sin mezclar organizaciones. El servicio toma el mismo candado: dos cambios simultáneos no pueden cerrar un ciclo.
GUARDA_JERARQUIA = """CREATE FUNCTION public.kardex_area_jerarquia_guard() RETURNS trigger LANGUAGE plpgsql SET search_path=pg_catalog,public AS $$
DECLARE v_actual bigint; v_nivel integer := 0;
BEGIN
  IF NEW.area_superior_id IS NULL THEN RETURN NEW; END IF;
  PERFORM pg_advisory_xact_lock(hashtextextended('AREA_JERARQUIA:' || NEW.tenant_id::text, 0));
  v_actual := NEW.area_superior_id;
  WHILE v_actual IS NOT NULL LOOP
    IF v_actual = NEW.id THEN RAISE EXCEPTION 'AREA_JERARQUIA_CICLICA' USING ERRCODE='23514'; END IF;
    v_nivel := v_nivel + 1;
    IF v_nivel > 5 THEN RAISE EXCEPTION 'AREA_JERARQUIA_DEMASIADO_PROFUNDA' USING ERRCODE='23514'; END IF;
    SELECT area_superior_id INTO v_actual FROM areas_organizacionales WHERE id = v_actual AND tenant_id = NEW.tenant_id;
  END LOOP;
  RETURN NEW;
END $$"""

# Un trabajador solo se asigna a un área activa de su organización que no sea la técnica de proveedores (la FK compuesta ya impide
# otra organización). Quitar el área (NULL) o conservar la actual siempre se permite: los inactivos y el historial no se tocan.
GUARDA_TRABAJADOR = """CREATE FUNCTION public.kardex_trabajador_area_guard() RETURNS trigger LANGUAGE plpgsql SET search_path=pg_catalog,public AS $$
BEGIN
  IF NEW.area_organizacional_id IS NULL OR NEW.area_organizacional_id IS NOT DISTINCT FROM OLD.area_organizacional_id THEN RETURN NEW; END IF;
  IF NOT EXISTS (SELECT 1 FROM areas_organizacionales a WHERE a.id = NEW.area_organizacional_id AND a.tenant_id = NEW.tenant_id
                 AND a.activo AND a.codigo <> 'PROVEEDORES_EXTERNOS') THEN
    RAISE EXCEPTION 'TRABAJADOR_AREA_NO_ASIGNABLE' USING ERRCODE='23514';
  END IF;
  RETURN NEW;
END $$"""


def upgrade():
    conn = op.get_bind()
    op.add_column('areas_organizacionales', sa.Column('descripcion', sa.String(500), nullable=True))
    op.add_column('areas_organizacionales', sa.Column('area_superior_id', sa.BigInteger(), nullable=True))
    op.add_column('areas_organizacionales', sa.Column('responsable_trabajador_id', sa.Integer(), nullable=True))
    op.create_unique_constraint('uq_trabajadores_id_tenant', 'trabajadores', ['id', 'tenant_id'])
    op.create_foreign_key('fk_areas_org_superior_tenant', 'areas_organizacionales', 'areas_organizacionales',
                          ['area_superior_id', 'tenant_id'], ['id', 'tenant_id'], ondelete='RESTRICT')
    op.create_foreign_key('fk_areas_org_responsable_tenant', 'areas_organizacionales', 'trabajadores',
                          ['responsable_trabajador_id', 'tenant_id'], ['id', 'tenant_id'], ondelete='RESTRICT')
    op.create_check_constraint('ck_areas_org_superior_distinta', 'areas_organizacionales', 'area_superior_id IS NULL OR area_superior_id <> id')
    op.create_index('ix_areas_org_area_superior_id', 'areas_organizacionales', ['area_superior_id'])
    op.execute(GUARDA_JERARQUIA)
    op.execute('CREATE TRIGGER kardex_area_jerarquia_guard BEFORE INSERT OR UPDATE OF area_superior_id ON areas_organizacionales '
               'FOR EACH ROW EXECUTE FUNCTION public.kardex_area_jerarquia_guard()')

    op.add_column('trabajadores', sa.Column('area_organizacional_id', sa.BigInteger(), nullable=True))
    op.create_foreign_key('fk_trabajadores_area_org_tenant', 'trabajadores', 'areas_organizacionales',
                          ['area_organizacional_id', 'tenant_id'], ['id', 'tenant_id'], ondelete='RESTRICT')
    op.create_index('ix_trabajadores_area_organizacional_id', 'trabajadores', ['area_organizacional_id'])
    op.execute(GUARDA_TRABAJADOR)
    op.execute('CREATE TRIGGER kardex_trabajador_area_guard BEFORE INSERT OR UPDATE OF area_organizacional_id ON trabajadores '
               'FOR EACH ROW EXECUTE FUNCTION public.kardex_trabajador_area_guard()')

    op.add_column('areas_requerimiento', sa.Column('area_organizacional_id', sa.BigInteger(), nullable=True))
    op.create_foreign_key('fk_areas_req_area_org_tenant', 'areas_requerimiento', 'areas_organizacionales',
                          ['area_organizacional_id', 'tenant_id'], ['id', 'tenant_id'], ondelete='RESTRICT')
    op.create_index('uq_areas_req_area_organizacional', 'areas_requerimiento', ['area_organizacional_id'], unique=True,
                    postgresql_where=sa.text('area_organizacional_id IS NOT NULL'))

    ids = {}
    for codigo, descripcion in PERMISOS.items():
        fila = conn.execute(sa.text('SELECT id, descripcion, origen, activo FROM permisos WHERE codigo=:c'), {'c': codigo}).one_or_none()
        if fila is None:
            ids[codigo] = conn.execute(sa.text("INSERT INTO permisos(codigo,descripcion,origen,activo) VALUES(:c,:d,'SYSTEM_DEFINED',true) RETURNING id"),
                                       {'c': codigo, 'd': descripcion}).scalar_one()
        elif tuple(fila[1:]) != (descripcion, 'SYSTEM_DEFINED', True):
            raise RuntimeError('UAT-010: el permiso existente no coincide con el contrato: ' + codigo)
        else:
            ids[codigo] = fila[0]
        conn.execute(sa.text("INSERT INTO permiso_tipos_alcance(permiso_id,tipo_recurso) VALUES(:p,'tenant') ON CONFLICT DO NOTHING"), {'p': ids[codigo]})

    roles = conn.execute(sa.text("""INSERT INTO asignaciones_permiso(permiso_id,rol_id,scope_mode,activo)
        SELECT :p, r.id, 'GLOBAL', true FROM roles r WHERE r.codigo = 'ADMIN' AND r.es_sistema
        ON CONFLICT (rol_id,permiso_id) WHERE rol_id IS NOT NULL DO NOTHING RETURNING rol_id"""), {'p': ids['areas.ver']}).scalars().all()
    # Quien hoy cumple areas_requerimiento.puede_gestionar: cuenta activa, rol ADMIN y almacenes.editar efectivo para su organización
    # (concesión del rol, concesión personal GLOBAL o concesión personal RESTRICTED con alcance de su organización).
    gestores = conn.execute(sa.text("""
        SELECT u.id, u.tenant_id FROM usuarios u JOIN roles r ON r.id = u.rol_id AND r.tenant_id = u.tenant_id
        WHERE u.activo AND r.activo AND r.codigo = 'ADMIN' AND u.rol = 'ADMIN' AND EXISTS (
          SELECT 1 FROM asignaciones_permiso a JOIN permisos p ON p.id = a.permiso_id AND p.codigo = 'almacenes.editar' AND p.activo
          WHERE a.activo AND (a.rol_id = u.rol_id OR a.usuario_id = u.id) AND (a.scope_mode = 'GLOBAL' OR EXISTS (
            SELECT 1 FROM alcances_permiso s WHERE s.asignacion_permiso_id = a.id AND s.tipo_recurso = 'tenant' AND s.recurso_clave = u.tenant_id::text)))
        AND NOT EXISTS (SELECT 1 FROM asignaciones_permiso x WHERE x.usuario_id = u.id AND x.permiso_id = :p)
        ORDER BY u.tenant_id, u.id"""), {'p': ids['areas.gestionar']}).all()
    for usuario_id, tenant_id in gestores:
        asignacion = conn.execute(sa.text("""INSERT INTO asignaciones_permiso(permiso_id,usuario_id,scope_mode,activo)
            VALUES(:p,:u,'RESTRICTED',true) RETURNING id"""), {'p': ids['areas.gestionar'], 'u': usuario_id}).scalar_one()
        conn.execute(sa.text("""INSERT INTO alcances_permiso(asignacion_permiso_id,permiso_id,tipo_recurso,recurso_clave)
            VALUES(:a,:p,'tenant',:k)"""), {'a': asignacion, 'p': ids['areas.gestionar'], 'k': str(tenant_id)})
    for tenant_id, in conn.execute(sa.text('SELECT id FROM tenants ORDER BY id')).all():
        rol = conn.execute(sa.text("SELECT id FROM roles WHERE tenant_id=:t AND codigo='ADMIN' AND es_sistema"), {'t': tenant_id}).scalar()
        detalle = dict(migracion=revision, areas_ver_rol_admin=rol in roles, areas_gestionar_usuarios=[u for u, t in gestores if t == tenant_id])
        conn.execute(sa.text("""INSERT INTO auditoria(tenant_id,usuario_id,accion,entidad,entidad_id,detalle)
            VALUES(:t,NULL,'CONCESION_INICIAL_AREAS','PERMISO',NULL,:d)"""), {'t': tenant_id, 'd': json.dumps(detalle, ensure_ascii=False)})


def downgrade():
    """Quita solo lo que agregó esta migración. Si un permiso nuevo ya se usa fuera de la concesión inicial (otras concesiones,
    definiciones de rol o denegaciones), la base lo impide por sus claves foráneas y la reversión se detiene: requiere revisión."""
    conn = op.get_bind()
    conn.execute(sa.text("""DELETE FROM alcances_permiso WHERE permiso_id IN (SELECT id FROM permisos WHERE codigo IN ('areas.ver','areas.gestionar'))"""))
    conn.execute(sa.text("""DELETE FROM asignaciones_permiso WHERE permiso_id IN (SELECT id FROM permisos WHERE codigo IN ('areas.ver','areas.gestionar'))"""))
    conn.execute(sa.text("""DELETE FROM permiso_tipos_alcance WHERE permiso_id IN (SELECT id FROM permisos WHERE codigo IN ('areas.ver','areas.gestionar'))"""))
    conn.execute(sa.text("DELETE FROM permisos WHERE codigo IN ('areas.ver','areas.gestionar')"))
    op.drop_index('uq_areas_req_area_organizacional', table_name='areas_requerimiento')
    op.drop_constraint('fk_areas_req_area_org_tenant', 'areas_requerimiento', type_='foreignkey')
    op.drop_column('areas_requerimiento', 'area_organizacional_id')
    op.execute('DROP TRIGGER kardex_trabajador_area_guard ON trabajadores')
    op.execute('DROP FUNCTION public.kardex_trabajador_area_guard()')
    op.drop_index('ix_trabajadores_area_organizacional_id', table_name='trabajadores')
    op.drop_constraint('fk_trabajadores_area_org_tenant', 'trabajadores', type_='foreignkey')
    op.drop_column('trabajadores', 'area_organizacional_id')
    op.execute('DROP TRIGGER kardex_area_jerarquia_guard ON areas_organizacionales')
    op.execute('DROP FUNCTION public.kardex_area_jerarquia_guard()')
    op.drop_index('ix_areas_org_area_superior_id', table_name='areas_organizacionales')
    op.drop_constraint('ck_areas_org_superior_distinta', 'areas_organizacionales', type_='check')
    op.drop_constraint('fk_areas_org_responsable_tenant', 'areas_organizacionales', type_='foreignkey')
    op.drop_constraint('fk_areas_org_superior_tenant', 'areas_organizacionales', type_='foreignkey')
    op.drop_constraint('uq_trabajadores_id_tenant', 'trabajadores', type_='unique')
    for columna in ('responsable_trabajador_id', 'area_superior_id', 'descripcion'):
        op.drop_column('areas_organizacionales', columna)
