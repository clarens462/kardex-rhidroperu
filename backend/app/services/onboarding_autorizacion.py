from fastapi import HTTPException
from sqlalchemy import select
from app.models.almacen import Almacen
from app.models.authorization import Tenant
from app.services.permission import evaluar_permiso, resolver_rol_efectivo
from app.services.proyecto_scope import contexto_operativo_verificado, modulo_empresarial_habilitado


def resolver_tenant(db, tipo, clave):
    # Used before scope binding too: explicit predicates always bind ownership.
    if tipo == 'tenant':
        return db.scalar(select(Tenant.__table__.c.id).where(Tenant.__table__.c.id == int(clave), Tenant.__table__.c.activo.is_(True)))
    if tipo == 'almacen':
        return db.scalar(select(Almacen.__table__.c.tenant_id).where(Almacen.__table__.c.id == int(clave)))
    return None


def contexto_producto(actor):
    return dict(recurso_tipo='tenant', recurso_clave=actor.tenant_id, resolver_tenant_recurso=resolver_tenant)


def permitido(db, actor, codigo, almacen_id=None):
    if resolver_rol_efectivo(db, actor) not in {'ADMIN','ALMACEN'}:
        return False
    decision = evaluar_permiso(db, actor, codigo,
        recurso_tipo='almacen' if almacen_id is not None else 'tenant',
        recurso_clave=almacen_id if almacen_id is not None else actor.tenant_id,
        resolver_tenant_recurso=resolver_tenant)
    # New capabilities deliberately require resource-restricted assignments.
    return decision.permitido and (codigo == 'catalogos.productos.crear' or decision.scope_mode == 'RESTRICTED')


def autorizar(db, usuario_id, codigo='onboarding.ver', almacen_id=None):
    actor = contexto_operativo_verificado(db, usuario_id)
    if not modulo_empresarial_habilitado(db, actor.tenant_id) or not permitido(db, actor, codigo, almacen_id):
        raise HTTPException(403, 'No tienes autorización para esta operación de configuración inicial.')
    return actor
