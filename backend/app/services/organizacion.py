"""Internal FASE-A contracts. No public routes or approved OT capabilities yet."""
from fastapi import HTTPException
from sqlalchemy import select, func, event
from sqlalchemy.orm import with_loader_criteria
from sqlalchemy.dialects.postgresql import insert

from app.models.authorization import AreaOrganizacional
from app.models.organizacion import SubunidadOrganizacional, UsuarioSubunidad
from app.models.proyecto import Proyecto
from app.models.usuario import Usuario
from app.models.usuario_proyecto import UsuarioProyecto
from app.services.auditoria import registrar_auditoria
from app.services.permission import evaluar_permiso
from app.services.proyecto_scope import contexto_operativo_verificado

# D-10 approves structures, not D-05 capabilities. Closed until explicitly approved.
CAPACIDADES_OT_APROBADAS = frozenset()
CAPACIDADES_GESTION_APROBADAS = frozenset()


def _denegar():
    raise HTTPException(403, 'No tienes autorización organizativa para esta operación.')


def contexto_organizativo_verificado(db, usuario_id):
    """Extend only this session's organizational scope; preserve frozen CORE roots."""
    actor = contexto_operativo_verificado(db, usuario_id)
    tenant = actor.tenant_id
    bound = db.info.get('organizational_tenant')
    if bound is not None:
        if bound != tenant:
            _denegar()
        return actor
    def filtrar(execution):
        if execution.is_select:
            execution.statement = execution.statement.options(
                with_loader_criteria(SubunidadOrganizacional, SubunidadOrganizacional.tenant_id == tenant, include_aliases=True),
                with_loader_criteria(UsuarioSubunidad, UsuarioSubunidad.tenant_id == tenant, include_aliases=True))
        elif execution.is_update or execution.is_delete:
            table = getattr(execution.statement, 'table', None)
            if table is not None and table.name in {'subunidades_organizacionales','usuarios_subunidades'}:
                execution.statement = execution.statement.where(table.c.tenant_id == tenant)
                if execution.is_update:
                    values = getattr(execution.statement, '_values', {}) or {}
                    protected = {'tenant_id','area_organizacional_id','usuario_id','subunidad_id'}
                    if any(getattr(key, 'key', key) in protected for key in values):
                        _denegar()
    def validar(session, context, instances):
        for obj in session.new | session.dirty | session.deleted:
            if isinstance(obj, (SubunidadOrganizacional, UsuarioSubunidad)) and obj.tenant_id != tenant:
                _denegar()
    event.listen(db, 'do_orm_execute', filtrar)
    event.listen(db, 'before_flush', validar)
    db.info['organizational_tenant'] = tenant
    return actor


def _permiso(db, actor, codigo, aprobadas, tipo, clave, resolver):
    if codigo not in aprobadas:
        _denegar()
    decision = evaluar_permiso(db, actor, codigo, recurso_tipo=tipo, recurso_clave=clave,
                              resolver_tenant_recurso=resolver)
    if not decision.permitido or decision.scope_mode != 'RESTRICTED':
        _denegar()


def autorizar_contexto_ot(db, *, usuario_id, subunidad_id, proyecto_id, permiso_codigo):
    actor = contexto_organizativo_verificado(db, usuario_id)
    sub = db.scalar(select(SubunidadOrganizacional).where(
        SubunidadOrganizacional.id == subunidad_id, SubunidadOrganizacional.tenant_id == actor.tenant_id,
        SubunidadOrganizacional.area_organizacional_id == actor.area_organizacional_id,
        SubunidadOrganizacional.activo.is_(True)))
    area = db.scalar(select(AreaOrganizacional).where(AreaOrganizacional.id == actor.area_organizacional_id,
        AreaOrganizacional.tenant_id == actor.tenant_id, AreaOrganizacional.activo.is_(True)))
    member = db.scalar(select(UsuarioSubunidad).where(UsuarioSubunidad.usuario_id == actor.id,
        UsuarioSubunidad.subunidad_id == subunidad_id, UsuarioSubunidad.tenant_id == actor.tenant_id,
        UsuarioSubunidad.area_organizacional_id == actor.area_organizacional_id, UsuarioSubunidad.activo.is_(True)))
    project = db.scalar(select(Proyecto).where(Proyecto.id == proyecto_id,
        Proyecto.tenant_id == actor.tenant_id, Proyecto.estado == 'ACTIVO'))
    assignment = db.scalar(select(UsuarioProyecto).where(UsuarioProyecto.usuario_id == actor.id,
        UsuarioProyecto.proyecto_id == proyecto_id, UsuarioProyecto.tenant_id == actor.tenant_id,
        UsuarioProyecto.activo.is_(True)))
    if sub is None or area is None or member is None or project is None or assignment is None:
        _denegar()
    if sub.codigo != 'OFICINA_TECNICA' or area.codigo != 'CONSTRUCTORAS':
        _denegar()
    def resolver(session, tipo, clave):
        return session.scalar(select(Proyecto.tenant_id).where(Proyecto.id == int(clave))) if tipo == 'proyecto' else None
    _permiso(db, actor, permiso_codigo, CAPACIDADES_OT_APROBADAS, 'proyecto', project.id, resolver)
    return actor


def establecer_pertenencia(db, *, actor_id, usuario_id, subunidad_id, activo, permiso_codigo):
    actor = contexto_organizativo_verificado(db, actor_id)
    def resolver(session, tipo, clave):
        return session.scalar(select(SubunidadOrganizacional.tenant_id).where(SubunidadOrganizacional.id == int(clave))) if tipo == 'subunidad' else None
    _permiso(db, actor, permiso_codigo, CAPACIDADES_GESTION_APROBADAS, 'subunidad', subunidad_id, resolver)
    user = db.scalar(select(Usuario).where(Usuario.id == usuario_id, Usuario.tenant_id == actor.tenant_id).with_for_update())
    sub = db.scalar(select(SubunidadOrganizacional).where(SubunidadOrganizacional.id == subunidad_id,
        SubunidadOrganizacional.tenant_id == actor.tenant_id).with_for_update())
    if user is None or sub is None or user.area_organizacional_id != sub.area_organizacional_id:
        _denegar()
    if activo and (not user.activo or not sub.activo):
        _denegar()
    stmt = insert(UsuarioSubunidad).values(usuario_id=user.id, subunidad_id=sub.id,
        tenant_id=actor.tenant_id, area_organizacional_id=sub.area_organizacional_id, activo=activo)
    db.execute(stmt.on_conflict_do_update(index_elements=['usuario_id','subunidad_id'],
        set_=dict(activo=activo, actualizado_en=func.now())))
    registrar_auditoria(db=db, usuario_id=actor.id,
        accion='ACTIVAR_PERTENENCIA_SUBUNIDAD' if activo else 'REVOCAR_PERTENENCIA_SUBUNIDAD',
        entidad='USUARIO_SUBUNIDAD', entidad_id=sub.id, detalle=f'Usuario {user.id}; subunidad {sub.id}; activo={activo}.')
    return dict(usuario_id=user.id, subunidad_id=sub.id, activo=activo)
