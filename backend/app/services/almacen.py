"""Manual administration of the existing tenant-owned warehouse catalogue."""
from fastapi import HTTPException
from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError

from app.database.base import Base
from app.models.almacen import Almacen
from app.services.auditoria import registrar_auditoria
from app.services.onboarding_autorizacion import resolver_tenant
from app.services.permission import evaluar_permiso, resolver_rol_efectivo
from app.services.proyecto_scope import contexto_operativo_verificado, modulo_empresarial_habilitado


def permitido(db, actor, code, almacen_id=None):
    roles = {'ADMIN', 'ALMACEN', 'CONSULTA'} if code == 'almacenes.ver' else {'ADMIN', 'ALMACEN'}
    if resolver_rol_efectivo(db, actor) not in roles:
        return False
    if almacen_id is not None and resolver_tenant(db, 'almacen', almacen_id) != actor.tenant_id:
        return False
    decision = evaluar_permiso(db, actor, code,
        recurso_tipo='tenant' if almacen_id is None else 'almacen',
        recurso_clave=actor.tenant_id if almacen_id is None else almacen_id,
        resolver_tenant_recurso=resolver_tenant)
    if decision.permitido and decision.scope_mode == 'RESTRICTED':
        return True
    if almacen_id is not None:
        return permitido(db, actor, code)
    return False


def autorizar(db, usuario_id, code, almacen_id=None):
    actor = contexto_operativo_verificado(db, usuario_id)
    if not modulo_empresarial_habilitado(db, actor.tenant_id) or not permitido(db, actor, code, almacen_id):
        raise HTTPException(403, 'No tienes permiso para administrar estos almacenes.')
    return actor


def referencias(db, almacen_id):
    # Core tables deliberately bypass project filters: hidden references must
    # also prevent changing an operational code or retiring a warehouse.
    found = []
    for table in sorted(Base.metadata.tables.values(), key=lambda t: t.name):
        for fk in table.foreign_keys:
            if fk.column.table.name == 'almacenes' and fk.column.name == 'id':
                if db.scalar(select(fk.parent).where(fk.parent == almacen_id).limit(1)) is not None:
                    found.append(table.name)
    labels = {'stock_almacen': 'existencias o reservas', 'lotes': 'lotes', 'movimientos': 'movimientos o aperturas',
              'inventarios_fisicos': 'inventarios físicos', 'operaciones_pendientes_inventario': 'operaciones pendientes',
              'ordenes_compra': 'órdenes de compra', 'requerimientos': 'requerimientos',
              'areas_requerimiento_almacenes': 'áreas asignadas', 'circuitos_aprobacion': 'circuitos de aprobación'}
    return sorted({labels.get(name, 'referencias de operación') for name in found})


def guardar_almacen(db, usuario_id, datos, almacen_id=None, estado=False):
    code = 'almacenes.crear' if almacen_id is None else 'almacenes.estado.editar' if estado else 'almacenes.editar'
    actor = autorizar(db, usuario_id, code, almacen_id)
    values = datos.model_dump(exclude={'actualizado_en', 'generar_codigo'})
    # Location is only written when sent: older clients editing code/name never erase it.
    if 'rol_operativo' not in datos.model_fields_set and not estado:
        values.pop('rol_operativo', None)
    if not estado and 'rol_operativo' in values and values['rol_operativo'] is None:
        from app.services.almacen_operativo import valor_sin_funcion
        values['rol_operativo'] = valor_sin_funcion(values.get('codigo'))
    if not estado and values.get('rol_operativo') and values['rol_operativo'] != 'SIN_FUNCION':
        # Una función, un almacén activo: también cuenta el que la tiene por su código histórico.
        from app.services.almacen_operativo import filtro_roles
        otro = db.scalar(select(Almacen.id).where(Almacen.tenant_id == actor.tenant_id, Almacen.activo.is_(True), filtro_roles(values['rol_operativo']), Almacen.id != (almacen_id or 0)))
        if otro is not None:
            raise HTTPException(409, 'Ya hay otro almacén activo con esa función. Cámbiala allí primero.')
    for key in ('direccion', 'ubigeo', 'codigo_establecimiento_sunat'):
        if key not in datos.model_fields_set:
            values.pop(key, None)
    if almacen_id is None:
        db.execute(text('SELECT pg_advisory_xact_lock(hashtextextended(:key,0))'), {'key': f'ALMACEN-CODIGO:{actor.tenant_id}'})
        if datos.generar_codigo:
            existing = set(db.scalars(select(Almacen.codigo).where(Almacen.tenant_id == actor.tenant_id)))
            number = 1
            while f'ALM-{number:06d}' in existing:
                number += 1
            values['codigo'] = f'ALM-{number:06d}'
        row = Almacen(tenant_id=actor.tenant_id, **values)
        db.add(row)
    else:
        row = db.scalar(select(Almacen).where(Almacen.id == almacen_id,
            Almacen.tenant_id == actor.tenant_id).with_for_update().execution_options(populate_existing=True))
        if row is None:
            raise HTTPException(404, 'Almacén no encontrado.')
        if row.actualizado_en != datos.actualizado_en:
            raise HTTPException(409, 'El almacén cambió. Actualiza la lista antes de guardar.')
        if (estado and not datos.activo and row.activo) or (not estado and datos.codigo != row.codigo):
            refs = referencias(db, row.id)
            if refs:
                raise HTTPException(409, 'El almacén conserva referencias operativas (' + ', '.join(refs) + '). Se bloquea su inactivación o cambio de código para preservar el inventario y el historial.')
        for key, value in values.items():
            setattr(row, key, value)
        row.actualizado_en = func.clock_timestamp()
    try:
        db.flush()
    except IntegrityError as exc:
        raise HTTPException(409, 'El código o la función ya están registrados en esta organización.') from exc
    registrar_auditoria(db, usuario_id=actor.id, accion='GUARDAR_ALMACEN', entidad='ALMACEN',
        entidad_id=row.id, detalle=f'Código={row.codigo}; nombre={row.nombre}; activo={row.activo}; ubigeo={row.ubigeo}; establecimiento={row.codigo_establecimiento_sunat}')
    db.flush()
    from app.services.almacen_operativo import sincronizar_lectura_stock
    sincronizar_lectura_stock(db, actor.tenant_id)
    return row
