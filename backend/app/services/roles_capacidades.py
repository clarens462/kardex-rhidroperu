"""E2-C2A: existing role grants, exact tenant envelope, no user grants/assignments."""
from datetime import datetime, timedelta
import json
import os
from types import MappingProxyType

from fastapi import HTTPException
from sqlalchemy import exists, func, select, text

from app.models.authorization import AlcancePermiso, AsignacionPermiso, Permiso, PermisoTipoAlcance
from app.models.usuario import Usuario
from app.models.roles_asignaciones import AsignacionRol
from app.services import permission as pdp
from app.services.auditoria import registrar_auditoria
from app.services.proyecto_scope import contexto_operativo_verificado
from app.services.roles_definiciones import _rol, _texto, LEGACY_CODES
from app.services.roles_asignaciones import _cubre

# Consultar las responsabilidades de un rol de la propia organización exige el mismo permiso personal que ver sus roles (roles.ver,
# parte del paquete del administrador). roles.capacidades.ver nunca existió en el catálogo: con él nadie podía consultarlas.
# Configurarlas sigue exigiendo roles.capacidades.gestionar (no existe en el catálogo: solo lectura hasta que el propietario lo apruebe).
READ = 'roles.ver'
WRITE = 'roles.capacidades.gestionar'
# Product-owned metadata, not a second capability catalog. No global PDP activation.
POLICY = MappingProxyType({
    READ: pdp.PoliticaPermisoV2(contextos=frozenset({'tenant'}), requiere_personal=True),
    WRITE: pdp.PoliticaPermisoV2(contextos=frozenset({'tenant'}), requiere_personal=True),
    'onboarding.ver': pdp.PoliticaPermisoV2(contextos=frozenset({'tenant'}), delegable=True),
    'catalogos.unidades.gestionar': pdp.PoliticaPermisoV2(contextos=frozenset({'tenant'}), delegable=True),
})
# D1a (owner decision, local/isolated only): personnel master data. Off unless explicitly enabled, so a
# restart of a shared environment never activates it implicitly. Business endpoints keep their own guards.
D1A = ('cargos.ver', 'cargos.crear', 'cargos.editar', 'trabajadores.ver', 'trabajadores.dotacion.ver',
       'trabajadores.historial.ver', 'trabajadores.crear', 'trabajadores.editar', 'catalogos.unidades.ver')
if os.environ.get('KARDEX_DELEGATION_D1A') == '1':
    POLICY = MappingProxyType({**POLICY, **{code: pdp.PoliticaPermisoV2(contextos=frozenset({'tenant'}), delegable=True) for code in D1A}})


def _proof(db, actor, code):
    return pdp._detalle_permiso_v2(db, usuario_id=actor.id, tenant_id=actor.tenant_id,
        permiso_codigo=code, recurso_tipo='tenant', recurso_clave=actor.tenant_id, politicas=POLICY)


def _admin(db, actor_id, code):
    actor = contexto_operativo_verificado(db, actor_id)
    db.execute(text("SELECT pg_advisory_xact_lock(hashtextextended('kardex-e2-b:' || CAST(:t AS text),0))"), {'t': actor.tenant_id})
    decision, proofs = _proof(db, actor, code)
    if not decision.permitido:
        raise HTTPException(403, 'No tienes autorización para consultar o gestionar capacidades de roles.')
    return actor, proofs


def _grants(db, role):
    return list(db.scalars(select(AsignacionPermiso).where(AsignacionPermiso.rol_id == role.id)
        .order_by(AsignacionPermiso.id).execution_options(populate_existing=True)))


def _protected(db, role):
    return (role.es_sistema or role.codigo in LEGACY_CODES or not role.activo
        or db.scalar(select(exists().where(Usuario.rol_id == role.id)))
        or db.scalar(select(exists().where(AsignacionRol.rol_id == role.id))))


def _delegable(db, actor, permission):
    policy = POLICY.get(permission.codigo)
    if not permission.activo or policy is None or not policy.delegable:
        return False
    if not db.scalar(select(PermisoTipoAlcance.permiso_id).where(PermisoTipoAlcance.permiso_id == permission.id,
            PermisoTipoAlcance.tipo_recurso == 'tenant')):
        return False
    decision, proofs = _proof(db, actor, permission.codigo)
    return decision.permitido and _cubre(proofs, pdp._ahora_v2(db), None)


def _safe_grant(db, actor, grant):
    scopes = set(db.execute(select(AlcancePermiso.tipo_recurso, AlcancePermiso.recurso_clave)
        .where(AlcancePermiso.asignacion_permiso_id == grant.id)).all())
    return grant.scope_mode == 'RESTRICTED' and scopes == {('tenant', str(actor.tenant_id))}


def _catalog(db, actor):
    return [dict(codigo=p.codigo, nombre=p.descripcion or p.codigo, modulo=p.codigo.split('.')[0],
                 delegable=_delegable(db, actor, p), activo=p.activo,
                 motivo_no_delegable='Requiere política delegable y autoridad efectiva sobre este tenant.')
            for p in db.scalars(select(Permiso).order_by(Permiso.codigo))]


def catalogo(db, *, actor_id):
    actor, _ = _admin(db, actor_id, READ)
    return _catalog(db, actor)


def consultar(db, *, actor_id, rol_id):
    actor, _ = _admin(db, actor_id, READ)
    role = _rol(db, actor, rol_id)
    grants = _grants(db, role)
    can_write, proofs = _proof(db, actor, WRITE)
    readonly = _protected(db, role) or any(not _safe_grant(db, actor, g) for g in grants)
    return dict(rol_id=role.id, actualizado_en=role.actualizado_en.isoformat(),
        solo_lectura=bool(readonly or not can_write.permitido or not _cubre(proofs, pdp._ahora_v2(db), None)),
        motivo_solo_lectura='Rol protegido, asignado o sin autorización administrativa suficiente.',
        asignadas=list(db.scalars(select(Permiso.codigo).join(AsignacionPermiso)
            .where(AsignacionPermiso.rol_id == role.id, AsignacionPermiso.activo.is_(True)).order_by(Permiso.codigo))),
        capacidades=_catalog(db, actor), alcance=dict(tipo='tenant', clave=str(actor.tenant_id)))


def actualizar(db, *, actor_id, rol_id, codigos, esperado_actualizado_en, motivo):
    actor, proofs = _admin(db, actor_id, WRITE)
    _admin(db, actor_id, READ)
    role = _rol(db, actor, rol_id, bloquear=True)
    if _protected(db, role) or not _cubre(proofs, pdp._ahora_v2(db), None):
        raise HTTPException(403, 'El rol está protegido o asignado, o tu autorización tiene vigencia limitada.')
    if not isinstance(esperado_actualizado_en, datetime) or esperado_actualizado_en.utcoffset() is None:
        raise HTTPException(422, 'Versión inválida.')
    if esperado_actualizado_en != role.actualizado_en:
        raise HTTPException(409, 'Los permisos del rol cambiaron. Recarga antes de guardar.')
    motivo = _texto(motivo, 500, 'Motivo')
    if not isinstance(codigos, list) or any(not isinstance(c, str) for c in codigos) or len(codigos) != len(set(codigos)):
        raise HTTPException(422, 'Lista de capacidades inválida o duplicada.')
    grants = _grants(db, role)
    if any(not _safe_grant(db, actor, g) for g in grants):
        raise HTTPException(403, 'Las concesiones existentes requieren revisión de compatibilidad.')
    permissions = {p.codigo: p for p in db.scalars(select(Permiso))}
    if any(code not in permissions for code in codigos):
        raise HTTPException(422, 'Capacidad inexistente. Recarga el catálogo.')
    by_id = {p.id: code for code, p in permissions.items()}
    before = {by_id[g.permiso_id] for g in grants if g.activo}
    after = set(codigos)
    # Validate full desired set, including unchanged entries; recheck removals too.
    for code in after | (before - after):
        if not _delegable(db, actor, permissions[code]):
            raise HTTPException(403, 'La capacidad no es delegable o excede tu autoridad efectiva: ' + code)
    if before == after:
        return consultar(db, actor_id=actor_id, rol_id=rol_id)
    with db.begin_nested():
        indexed = {g.permiso_id: g for g in grants}
        for code in sorted(before ^ after):
            permission = permissions[code]
            grant = indexed.get(permission.id)
            if grant is None:
                grant = AsignacionPermiso(rol_id=role.id, permiso_id=permission.id, scope_mode='RESTRICTED',
                    activo=True, otorgado_por_usuario_id=actor.id)
                db.add(grant); db.flush()
                db.add(AlcancePermiso(asignacion_permiso_id=grant.id, permiso_id=permission.id,
                    tipo_recurso='tenant', recurso_clave=str(actor.tenant_id)))
            else:
                grant.activo = code in after
            registrar_auditoria(db=db, usuario_id=actor.id,
                accion='AGREGAR_CAPACIDAD_ROL' if code in after else 'RETIRAR_CAPACIDAD_ROL',
                entidad='ROL', entidad_id=role.id, detalle=json.dumps(dict(tenant_id=actor.tenant_id,
                    capacidad=code, antes=sorted(before), despues=sorted(after), motivo=motivo,
                    alcance=dict(tipo='tenant', clave=str(actor.tenant_id))), ensure_ascii=False))
        role.actualizado_en = func.greatest(func.clock_timestamp(), role.actualizado_en + timedelta(microseconds=1))
        db.flush()
    return consultar(db, actor_id=actor_id, rol_id=rol_id)
