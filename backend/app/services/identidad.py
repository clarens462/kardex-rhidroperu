"""Internal E1 administration. No routes, login, tenant switching or implicit grants."""
from types import SimpleNamespace

from fastapi import HTTPException
from sqlalchemy import select, text

from app.core.security import verificar_password
from app.models.identidad import IdentidadAcceso
from app.models.usuario import Usuario
from app.services.auditoria import registrar_auditoria
from app.services.permission import evaluar_permiso, resolver_rol_efectivo
from app.services.proyecto_scope import contexto_operativo_verificado


def _denegar():
    raise HTTPException(403, 'No tienes autorización para este vínculo de identidad.')


def _gestor(db, actor_id):
    actor = contexto_operativo_verificado(db, actor_id)
    if resolver_rol_efectivo(db, actor) == 'PROVEEDOR':
        _denegar()
    def resolver(session, tipo, clave):
        return session.scalar(text('SELECT id FROM tenants WHERE id=:id AND activo'),
                              {'id': int(clave)}) if tipo == 'tenant' else None
    decision = evaluar_permiso(db, actor, 'identidades.gestionar', recurso_tipo='tenant',
        recurso_clave=actor.tenant_id, resolver_tenant_recurso=resolver)
    if not decision.permitido or decision.scope_mode != 'RESTRICTED' or decision.fuente != 'USER':
        _denegar()
    return actor


def _destino(db, actor, usuario_id):
    user = db.scalar(select(Usuario).where(Usuario.id == usuario_id,
        Usuario.tenant_id == actor.tenant_id).with_for_update().execution_options(populate_existing=True))
    if user is None:
        _denegar()
    try:
        resolver_rol_efectivo(db, user)
    except ValueError:
        _denegar()
    return user


def _prueba_control(db, identidad, password):
    # Deliberately narrow cross-tenant credential proof, never a tenant session.
    # No email lookup, no returned secrets, and no operational context rebinding.
    row = db.execute(text('SELECT id,tenant_id,area_organizacional_id,rol_id,rol,activo,'
        'password_hash,identidad_id,identidad_vinculo_activo FROM usuarios '
        'WHERE identidad_id=:id AND identidad_control FOR UPDATE'), {'id': identidad.id}).mappings().one_or_none()
    if row is None:
        _denegar()
    try:
        resolver_rol_efectivo(db, SimpleNamespace(**row))
    except ValueError:
        _denegar()
    if (row['identidad_id'] != identidad.id or not row['identidad_vinculo_activo']
            or not verificar_password(password, row['password_hash'])):
        _denegar()


def _auditar(db, actor, user, identidad, activo):
    registrar_auditoria(db=db, usuario_id=actor.id,
        accion='VINCULAR_IDENTIDAD' if activo else 'REVOCAR_VINCULO_IDENTIDAD',
        entidad='USUARIO', entidad_id=user.id,
        detalle=f'Identidad {identidad.id}; usuario {user.id}; tenant {actor.tenant_id}; activo={activo}.')


def crear_identidad(db, *, actor_id, password_actual):
    """Anchor an explicitly authorized existing account, without copying credentials."""
    actor = _gestor(db, actor_id)
    user = _destino(db, actor, actor.id)
    if user.identidad_id is not None or not verificar_password(password_actual, user.password_hash):
        _denegar()
    identidad = IdentidadAcceso()
    db.add(identidad)
    db.flush()
    user.identidad_id, user.identidad_vinculo_activo = identidad.id, True
    user.identidad_control = True
    _auditar(db, actor, user, identidad, True)
    return identidad


def vincular_identidad(db, *, actor_id, usuario_id, identidad_id, password_control, password_destino):
    actor = _gestor(db, actor_id)
    identidad = db.scalar(select(IdentidadAcceso).where(IdentidadAcceso.id == identidad_id,
        IdentidadAcceso.activo.is_(True)).with_for_update().execution_options(populate_existing=True))
    if identidad is None:
        _denegar()
    _prueba_control(db, identidad, password_control)
    user = _destino(db, actor, usuario_id)
    if (user.identidad_id not in {None, identidad.id}
            or not verificar_password(password_destino, user.password_hash)):
        _denegar()
    user.identidad_id, user.identidad_vinculo_activo = identidad.id, True
    _auditar(db, actor, user, identidad, True)
    return user


def revocar_vinculo(db, *, actor_id, usuario_id):
    actor = _gestor(db, actor_id)
    user = _destino(db, actor, usuario_id)
    if user.identidad_id is None:
        _denegar()
    identidad = db.get(IdentidadAcceso, user.identidad_id)
    user.identidad_vinculo_activo = False
    _auditar(db, actor, user, identidad, False)


def verificar_vinculo(db, *, usuario_id, identidad_id, tenant_id):
    """Validate only the already authenticated principal; not a login/switch API."""
    actor = contexto_operativo_verificado(db, usuario_id)
    user = _destino(db, actor, usuario_id)
    identidad = db.scalar(select(IdentidadAcceso).where(IdentidadAcceso.id == identidad_id,
        IdentidadAcceso.activo.is_(True)).execution_options(populate_existing=True))
    if (actor.tenant_id != tenant_id or identidad is None
            or user.identidad_id != identidad.id or not user.identidad_vinculo_activo):
        _denegar()
    return user
