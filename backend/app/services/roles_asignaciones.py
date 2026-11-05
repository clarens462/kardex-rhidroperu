"""E2-B internal administration; no grant writes, login or public endpoints."""
from datetime import datetime
import json

from fastapi import HTTPException
from sqlalchemy import select, text

from app.models.authorization import AsignacionPermiso, AlcancePermiso, AreaOrganizacional, Permiso, Rol
from app.models.identidad import IdentidadAcceso
from app.models.roles_asignaciones import AsignacionRol, AlcanceAsignacionRol, DenegacionPermiso
from app.models.usuario import Usuario
from app.services import permission as pdp
from app.services.auditoria import registrar_auditoria
from app.services.proyecto_scope import contexto_operativo_verificado
from app.services.roles_definiciones import _texto


def _denegar():
    raise HTTPException(403, 'No tienes autorización para esta asignación o delegación.')


def _id(value):
    value = pdp._id_v2(value)
    if value is None:
        raise HTTPException(422, 'Identificador inválido.')
    return value


def _intervalo(desde, hasta):
    if (not isinstance(desde, datetime) or desde.utcoffset() is None
            or (hasta is not None and (not isinstance(hasta, datetime) or hasta.utcoffset() is None or hasta <= desde))):
        raise HTTPException(422, 'Vigencia inválida.')


def _cubre(pruebas, desde, hasta):
    return any((p.desde is None or p.desde <= desde)
               and (p.hasta is None or (hasta is not None and hasta <= p.hasta)) for p in pruebas)


def _admin(db, actor_id, capacidad):
    actor_id = _id(actor_id)
    actor = contexto_operativo_verificado(db, actor_id)
    db.execute(text("SELECT pg_advisory_xact_lock(hashtextextended('kardex-e2-b:' || CAST(:t AS text),0))"), {'t': actor.tenant_id})
    decision, proofs = pdp._detalle_permiso_v2(db, usuario_id=actor.id, tenant_id=actor.tenant_id,
        permiso_codigo=capacidad, recurso_tipo='tenant', recurso_clave=actor.tenant_id)
    if not decision.permitido:
        _denegar()
    return actor, proofs


def _usuario(db, actor, usuario_id):
    usuario_id = _id(usuario_id)
    user = db.scalar(select(Usuario).where(Usuario.id == usuario_id, Usuario.tenant_id == actor.tenant_id,
        Usuario.activo.is_(True)).with_for_update().execution_options(populate_existing=True))
    if user is None:
        raise HTTPException(404, 'Pertenencia no encontrada.')
    if user.proveedor_id is not None or not db.scalar(select(AreaOrganizacional.id).where(
            AreaOrganizacional.id == user.area_organizacional_id, AreaOrganizacional.tenant_id == actor.tenant_id,
            AreaOrganizacional.activo.is_(True))):
        _denegar()
    if user.identidad_id is not None and (not user.identidad_vinculo_activo or not db.scalar(
            select(IdentidadAcceso.id).where(IdentidadAcceso.id == user.identidad_id, IdentidadAcceso.activo.is_(True)))):
        _denegar()
    return user


def _rol(db, actor, rol_id):
    rol_id = _id(rol_id)
    role = db.scalar(select(Rol).where(Rol.id == rol_id, Rol.tenant_id == actor.tenant_id,
        Rol.activo.is_(True)).with_for_update().execution_options(populate_existing=True))
    if role is None:
        raise HTTPException(404, 'Rol activo no encontrado.')
    return role


def _alcances(alcances):
    try:
        primero, *resto = alcances
        result = pdp._pares_v2(*primero, resto)
    except (ValueError, TypeError):
        result = None
    if not result:
        raise HTTPException(422, 'Alcances explícitos obligatorios.')
    return result


def _concesion_delegable(db, actor, codigo, pares, desde, hasta):
    policy = pdp.POLITICAS_ROLES_V2.get(codigo)
    if policy is None or not policy.delegable:
        _denegar()
    decision, proofs = pdp._detalle_permiso_v2(db, usuario_id=actor.id, tenant_id=actor.tenant_id,
        permiso_codigo=codigo, recurso_tipo=pares[0][0], recurso_clave=pares[0][1], recursos_adicionales=pares[1:])
    if not decision.permitido or not _cubre(proofs, desde, hasta):
        _denegar()


def _datos(row):
    keys = ('id','tenant_id','usuario_id','rol_id','otorgado_por_usuario_id','activo','vigente_desde','vigente_hasta')
    result = {key: getattr(row, key) for key in keys}
    if isinstance(row, DenegacionPermiso):
        result.update(permiso_id=row.permiso_id,tipo_recurso=row.tipo_recurso,recurso_clave=row.recurso_clave)
    return result


def _auditar(db, actor, row, accion, antes, motivo, alcances=()):
    registrar_auditoria(db=db, usuario_id=actor.id, accion=accion,
        entidad='ASIGNACION_ROL' if isinstance(row, AsignacionRol) else 'DENEGACION_PERMISO', entidad_id=row.id,
        detalle=json.dumps(dict(antes=antes,despues=_datos(row),alcances=alcances,motivo=motivo),default=str,ensure_ascii=False))


def asignar_rol(db, *, actor_id, usuario_id, rol_id, alcances, vigente_desde, vigente_hasta, motivo):
    actor, admin_proofs = _admin(db, actor_id, 'roles.asignar')
    _intervalo(vigente_desde, vigente_hasta)
    motivo = _texto(motivo, 500, 'Motivo')
    if not _cubre(admin_proofs, vigente_desde, vigente_hasta):
        _denegar()
    user = _usuario(db, actor, usuario_id)
    if user.id == actor.id:
        _denegar()
    role = _rol(db, actor, rol_id)
    pairs = _alcances(alcances)
    if any(pdp._recurso_v2(db, user, t, k) is None for t, k in pairs):
        _denegar()
    grants = db.execute(select(AsignacionPermiso, Permiso).join(Permiso, Permiso.id == AsignacionPermiso.permiso_id)
        .where(AsignacionPermiso.rol_id == role.id, AsignacionPermiso.activo.is_(True))).all()
    for grant, capability in grants:
        policy = pdp.POLITICAS_ROLES_V2.get(capability.codigo)
        if not capability.activo or grant.scope_mode != 'RESTRICTED' or policy is None or not policy.delegable:
            _denegar()
        grant_scopes = set(db.execute(select(AlcancePermiso.tipo_recurso, AlcancePermiso.recurso_clave)
            .where(AlcancePermiso.asignacion_permiso_id == grant.id)).all())
        delegated = tuple(p for p in pairs if p in grant_scopes)
        if delegated:
            _concesion_delegable(db, actor, capability.codigo, delegated, vigente_desde, vigente_hasta)
    with db.begin_nested():
        row = AsignacionRol(tenant_id=actor.tenant_id, usuario_id=user.id, rol_id=role.id,
            otorgado_por_usuario_id=actor.id, vigente_desde=vigente_desde, vigente_hasta=vigente_hasta)
        db.add(row); db.flush()
        db.add_all([AlcanceAsignacionRol(asignacion_rol_id=row.id,tenant_id=actor.tenant_id,
            tipo_recurso=t,recurso_clave=k) for t, k in pairs])
        _auditar(db, actor, row, 'ASIGNAR_ROL', None, motivo, pairs)
    return row


def revocar_asignacion(db, *, actor_id, asignacion_id, motivo):
    actor, _ = _admin(db, actor_id, 'roles.revocar')
    motivo = _texto(motivo, 500, 'Motivo')
    asignacion_id = _id(asignacion_id)
    row = db.scalar(select(AsignacionRol).where(AsignacionRol.id == asignacion_id,
        AsignacionRol.tenant_id == actor.tenant_id).with_for_update().execution_options(populate_existing=True))
    if row is None:
        raise HTTPException(404, 'Asignación no encontrada.')
    if row.activo:
        pairs = set(db.execute(select(AlcanceAsignacionRol.tipo_recurso, AlcanceAsignacionRol.recurso_clave)
            .where(AlcanceAsignacionRol.asignacion_rol_id == row.id, AlcanceAsignacionRol.tenant_id == actor.tenant_id)).all())
        now = pdp._ahora_v2(db)
        restrictions = db.execute(select(DenegacionPermiso, Permiso.codigo)
            .join(Permiso, Permiso.id == DenegacionPermiso.permiso_id)
            .where(DenegacionPermiso.tenant_id == actor.tenant_id, DenegacionPermiso.rol_id == row.rol_id,
                   DenegacionPermiso.activo.is_(True), DenegacionPermiso.vigente_desde <= now,
                   (DenegacionPermiso.vigente_hasta.is_(None) | (DenegacionPermiso.vigente_hasta > now)))).all()
        # Removing a restrictive role can restore access through a different role.
        for restriction, code in restrictions:
            pair = (restriction.tipo_recurso, restriction.recurso_clave)
            if pair in pairs:
                _concesion_delegable(db, actor, code, (pair,), now, row.vigente_hasta)
        with db.begin_nested():
            antes = _datos(row); row.activo = False
            _auditar(db, actor, row, 'REVOCAR_ASIGNACION_ROL', antes, motivo)


def denegar_permiso(db, *, actor_id, usuario_id, rol_id, permiso_codigo, recurso_tipo, recurso_clave,
                    vigente_desde, vigente_hasta, motivo):
    actor, proofs = _admin(db, actor_id, 'roles.denegar')
    _intervalo(vigente_desde, vigente_hasta)
    motivo = _texto(motivo, 500, 'Motivo')
    if (usuario_id is None) == (rol_id is None):
        raise HTTPException(422, 'Sujeto de denegación inválido.')
    if not _cubre(proofs, vigente_desde, vigente_hasta):
        _denegar()
    if usuario_id is not None:
        usuario_id = _usuario(db, actor, usuario_id).id
    else:
        rol_id = _rol(db, actor, rol_id).id
    pairs = _alcances([(recurso_tipo, recurso_clave)])
    t, k = pairs[0]
    if pdp._recurso_v2(db, actor, t, k) is None:
        _denegar()
    code = pdp._normalizar_permiso_codigo(permiso_codigo)
    permission = db.scalar(select(Permiso).where(Permiso.codigo == code, Permiso.activo.is_(True)))
    if permission is None or code not in pdp.POLITICAS_ROLES_V2:
        _denegar()
    with db.begin_nested():
        row = DenegacionPermiso(tenant_id=actor.tenant_id,usuario_id=usuario_id,rol_id=rol_id,
            permiso_id=permission.id,tipo_recurso=t,recurso_clave=k,otorgado_por_usuario_id=actor.id,
            vigente_desde=vigente_desde,vigente_hasta=vigente_hasta)
        db.add(row);db.flush()
        _auditar(db, actor, row, 'DENEGAR_PERMISO', None, motivo)
    return row


def revocar_denegacion(db, *, actor_id, denegacion_id, motivo):
    actor, _ = _admin(db, actor_id, 'roles.denegar')
    motivo = _texto(motivo, 500, 'Motivo')
    denegacion_id = _id(denegacion_id)
    row = db.scalar(select(DenegacionPermiso).where(DenegacionPermiso.id == denegacion_id,
        DenegacionPermiso.tenant_id == actor.tenant_id).with_for_update().execution_options(populate_existing=True))
    if row is None:
        raise HTTPException(404, 'Denegación no encontrada.')
    if row.activo:
        code = db.scalar(select(Permiso.codigo).where(Permiso.id == row.permiso_id))
        now = pdp._ahora_v2(db)
        # Restoring access is a delegation, not merely deleting a negative row.
        _concesion_delegable(db, actor, code, ((row.tipo_recurso,row.recurso_clave),), now, row.vigente_hasta)
        with db.begin_nested():
            antes = _datos(row); row.activo = False
            _auditar(db, actor, row, 'REVOCAR_DENEGACION_PERMISO', antes, motivo)
