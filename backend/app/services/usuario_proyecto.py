"""ADMIN-only explicit participation management, with atomic audit trail."""
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.models.usuario import Usuario
from app.models.proyecto import Proyecto
from app.models.usuario_proyecto import UsuarioProyecto
from app.services.permission import resolver_rol_efectivo, tiene_permiso
from app.services.auditoria import registrar_auditoria


def _administrador(db: Session, actor: Usuario):
    try:
        rol = resolver_rol_efectivo(db, actor)
    except ValueError:
        raise HTTPException(status_code=403, detail='Identidad organizacional invalida.')
    if rol != 'ADMIN' or not tiene_permiso(db, actor, 'proyectos.asignaciones.gestionar'):
        raise HTTPException(status_code=403, detail='No tiene permisos para gestionar asignaciones.')


def inventario_asignaciones(db: Session, actor: Usuario):
    _administrador(db, actor)
    tenant = actor.tenant_id
    projects = db.scalars(select(Proyecto).where(Proyecto.tenant_id==tenant).order_by(Proyecto.nombre,Proyecto.id)).all()
    users = db.scalars(select(Usuario).where(Usuario.tenant_id==tenant).order_by(Usuario.nombre,Usuario.id)).all()
    assignments = db.scalars(select(UsuarioProyecto).where(UsuarioProyecto.tenant_id==tenant)).all()
    active_users = {a.usuario_id for a in assignments if a.activo}
    active_projects = {a.proyecto_id for a in assignments if a.activo}
    return dict(
        usuarios=[dict(id=u.id,nombre=u.nombre,username=u.username,rol=u.rol,activo=u.activo,sin_asignaciones=u.id not in active_users) for u in users],
        proyectos=[dict(id=p.id,nombre=p.nombre,estado=p.estado,sin_asignaciones=p.id not in active_projects) for p in projects],
        asignaciones=[dict(usuario_id=a.usuario_id,proyecto_id=a.proyecto_id,activo=a.activo) for a in assignments],
    )


def establecer_asignacion(db: Session, *, actor: Usuario, usuario_id: int, proyecto_id: int, activo: bool):
    _administrador(db, actor)
    # Lock the target membership and project. Ownership cannot be
    # supplied by input; composite FKs independently reject crossed tenants.
    user = db.scalar(select(Usuario).where(Usuario.id==usuario_id,Usuario.tenant_id==actor.tenant_id).with_for_update())
    project = db.scalar(select(Proyecto).where(Proyecto.id==proyecto_id,Proyecto.tenant_id==actor.tenant_id).with_for_update())
    if user is None or project is None:
        raise HTTPException(status_code=404, detail='Usuario o proyecto no encontrado.')
    from sqlalchemy import func
    stmt = insert(UsuarioProyecto).values(usuario_id=user.id,proyecto_id=project.id,tenant_id=actor.tenant_id,activo=activo)
    stmt = stmt.on_conflict_do_update(index_elements=['usuario_id','proyecto_id'],set_=dict(activo=activo,actualizado_en=func.now()))
    db.execute(stmt)
    registrar_auditoria(db=db,usuario_id=actor.id,accion='ACTIVAR_ASIGNACION_PROYECTO' if activo else 'REVOCAR_ASIGNACION_PROYECTO',entidad='USUARIO_PROYECTO',entidad_id=project.id,detalle=f'Usuario {user.id}; proyecto {project.id}; activo={activo}.')
    return dict(usuario_id=user.id,proyecto_id=project.id,activo=activo)
