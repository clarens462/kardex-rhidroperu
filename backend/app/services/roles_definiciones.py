"""E2-A definitions only. No role assignments, grant writes, public API or V2 PDP."""
from datetime import datetime, timedelta
import json
import re

from fastapi import HTTPException
from sqlalchemy import exists, func, select, text
from sqlalchemy.exc import IntegrityError

from app.models.authorization import AsignacionPermiso, Permiso, Rol, Tenant
from app.models.usuario import Usuario
from app.services.auditoria import registrar_auditoria
from app.services.permission import evaluar_permiso, resolver_rol_efectivo
from app.services.proyecto_scope import contexto_operativo_verificado


LEGACY_CODES = frozenset({'ADMIN', 'ALMACEN', 'HSE', 'CONTABILIDAD', 'CONSULTA', 'PROVEEDOR'})


def _autorizar(db, actor_id, capacidad):
    actor = contexto_operativo_verificado(db, actor_id)
    if resolver_rol_efectivo(db, actor) == 'PROVEEDOR':
        raise HTTPException(403, 'No tienes autorización para gestionar definiciones de roles.')

    def tenant_recurso(session, tipo, clave):
        return session.scalar(select(Tenant.id).where(Tenant.id == int(clave), Tenant.activo.is_(True))) if tipo == 'tenant' else None

    decision = evaluar_permiso(db, actor, capacidad, recurso_tipo='tenant', recurso_clave=actor.tenant_id,
                              resolver_tenant_recurso=tenant_recurso)
    if not decision.permitido or decision.scope_mode != 'RESTRICTED':
        raise HTTPException(403, 'No tienes autorización para gestionar definiciones de roles.')
    return actor


def _rol(db, actor, rol_id, bloquear=False):
    stmt = select(Rol).where(Rol.id == rol_id, Rol.tenant_id == actor.tenant_id).execution_options(populate_existing=True)
    if bloquear:
        stmt = stmt.with_for_update()
    rol = db.scalar(stmt)
    if rol is None:
        raise HTTPException(404, 'Rol no encontrado.')
    return rol


def _texto(value, maximo, etiqueta):
    if not isinstance(value, str) or not value.strip() or len(value.strip()) > maximo:
        raise HTTPException(422, f'{etiqueta} inválido.')
    return value.strip()


def _codigo(value):
    codigo = _texto(value, 50, 'Código').upper()
    if re.fullmatch(r'[A-Z][A-Z0-9_-]{0,49}', codigo) is None:
        raise HTTPException(422, 'Código inválido.')
    return codigo


def _datos(rol):
    origen = ('LEGACY' if rol.codigo in LEGACY_CODES else 'SISTEMA') if rol.es_sistema else 'PERSONALIZADO'
    return dict(id=rol.id, tenant_id=rol.tenant_id, codigo=rol.codigo, nombre=rol.nombre,
                activo=rol.activo, origen=origen, actualizado_en=rol.actualizado_en.isoformat())


def _auditar(db, actor, rol, antes, motivo, plantilla=None):
    detalle = dict(antes=antes, despues=_datos(rol), motivo=motivo, plantilla_origen_id=plantilla)
    registrar_auditoria(db=db, usuario_id=actor.id, accion='DEFINIR_ROL' if antes is None else 'MODIFICAR_DEFINICION_ROL',
                        entidad='ROL', entidad_id=rol.id, detalle=json.dumps(detalle, ensure_ascii=False))


def listar_roles(db, *, actor_id, activo=None):
    actor = _autorizar(db, actor_id, 'roles.ver')
    if activo is not None and not isinstance(activo, bool):
        raise HTTPException(422, 'Estado inválido.')
    stmt = select(Rol).where(Rol.tenant_id == actor.tenant_id).order_by(Rol.codigo, Rol.id)
    if activo is not None:
        stmt = stmt.where(Rol.activo == activo)
    return [_datos(rol) for rol in db.scalars(stmt)]


def obtener_rol(db, *, actor_id, rol_id):
    actor = _autorizar(db, actor_id, 'roles.ver')
    return _datos(_rol(db, actor, rol_id))


def crear_rol(db, *, actor_id, codigo, nombre, motivo):
    actor = _autorizar(db, actor_id, 'roles.crear')
    return _crear(db, actor, codigo, nombre, _texto(motivo, 500, 'Motivo'))


def _crear(db, actor, codigo, nombre, motivo, plantilla=None):
    # Never take tenant/es_sistema/grants from caller input or a copied role.
    rol = Rol(tenant_id=actor.tenant_id, codigo=_codigo(codigo), nombre=_texto(nombre, 100, 'Nombre'),
              es_sistema=False, activo=True)
    try:
        with db.begin_nested():
            db.add(rol)
            db.flush()
    except IntegrityError as exc:
        if getattr(getattr(exc.orig, 'diag', None), 'constraint_name', None) == 'uq_roles_tenant_codigo':
            raise HTTPException(409, 'Ya existe un rol con ese código en tu empresa.') from None
        raise
    _auditar(db, actor, rol, None, motivo, plantilla)
    return _datos(rol)


def copiar_definicion(db, *, actor_id, origen_rol_id, codigo, motivo, nombre=None):
    actor = _autorizar(db, actor_id, 'roles.crear')
    _autorizar(db, actor_id, 'roles.ver')
    # A template is an authorized descriptor of a local definition, not a DB state.
    origen = _rol(db, actor, origen_rol_id, bloquear=True)
    return _crear(db, actor, codigo, origen.nombre if nombre is None else nombre,
                  _texto(motivo, 500, 'Motivo'), plantilla=origen.id)


def actualizar_rol(db, *, actor_id, rol_id, esperado_actualizado_en, motivo, nombre=None, activo=None):
    actor = _autorizar(db, actor_id, 'roles.editar')
    motivo = _texto(motivo, 500, 'Motivo')
    rol = _rol(db, actor, rol_id, bloquear=True)
    assigned_v2 = False
    if db.scalar(text("SELECT to_regclass('public.asignaciones_rol') IS NOT NULL")):
        assigned_v2 = db.scalar(text('SELECT EXISTS(SELECT 1 FROM asignaciones_rol WHERE rol_id=:r AND tenant_id=:t)'),
                                {'r': rol.id, 't': actor.tenant_id})
    if rol.es_sistema or assigned_v2 or db.scalar(select(exists().where(Usuario.rol_id == rol.id))):
        # E2-A may not change the effective authorization of any existing account.
        raise HTTPException(403, 'La definición está protegida por compatibilidad o asignaciones existentes.')
    if not isinstance(esperado_actualizado_en, datetime) or esperado_actualizado_en.tzinfo is None:
        raise HTTPException(422, 'Versión inválida.')
    if rol.actualizado_en != esperado_actualizado_en:
        raise HTTPException(409, 'El rol cambió; vuelve a consultar su definición.')
    if activo is not None and not isinstance(activo, bool):
        raise HTTPException(422, 'Estado inválido.')
    antes = _datos(rol)
    nuevo_nombre = rol.nombre if nombre is None else _texto(nombre, 100, 'Nombre')
    nuevo_activo = rol.activo if activo is None else activo
    if (nuevo_nombre, nuevo_activo) == (rol.nombre, rol.activo):
        return antes
    rol.nombre, rol.activo = nuevo_nombre, nuevo_activo
    rol.actualizado_en = func.greatest(func.clock_timestamp(), rol.actualizado_en + timedelta(microseconds=1))
    db.flush()
    _auditar(db, actor, rol, antes, motivo)
    return _datos(rol)


def consultar_capacidades_rol(db, *, actor_id, rol_id):
    """Definition metadata only. Does not calculate effective access or expose resources."""
    actor = _autorizar(db, actor_id, 'roles.ver')
    rol = _rol(db, actor, rol_id)
    rows = db.execute(select(Permiso.codigo, Permiso.activo, AsignacionPermiso.activo.label('concesion_activa'),
        AsignacionPermiso.scope_mode).join(AsignacionPermiso, AsignacionPermiso.permiso_id == Permiso.id)
        .where(AsignacionPermiso.rol_id == rol.id).order_by(Permiso.codigo)).mappings()
    return [dict(row) for row in rows]
