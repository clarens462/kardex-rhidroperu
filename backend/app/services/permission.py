from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.models.usuario import Usuario


ResourceTenantResolver = Callable[
    [Session, str, str],
    int | None,
]


PERMISOS_CATALOGO_TENANT = frozenset({
    'catalogos.productos.crear', 'compras.catalogos.productos.ver',
    'catalogos.unidades.ver', 'catalogos.almacenes.ver',
    'cotizaciones.catalogos.proveedores.ver', 'catalogos.proveedores.crear',
    'trabajadores.ver', 'trabajadores.crear', 'trabajadores.editar',
    'cargos.ver', 'cargos.crear', 'cargos.editar',
    'entregas.crear', 'trabajadores.historial.ver', 'trabajadores.dotacion.ver',
})


def contexto_permiso_catalogo(db: Session, usuario: Usuario, codigo: str) -> dict:
    """The shared catalogue belongs to the authenticated tenant."""
    if codigo not in PERMISOS_CATALOGO_TENANT:
        return {}

    def resolver_tenant(session, tipo, clave):
        if tipo != 'tenant':
            return None
        return session.scalar(text('SELECT id FROM public.tenants WHERE id=:id AND activo=true'),
                              {'id': int(clave)})

    return dict(recurso_tipo='tenant', recurso_clave=usuario.tenant_id,
                resolver_tenant_recurso=resolver_tenant)


def almacenes_lectura_stock(db: Session, usuario: Usuario) -> tuple[int, ...]:
    """Resolve each warehouse through the existing PDP, without a role shortcut."""
    def resolver(session, tipo, clave):
        if tipo != 'almacen':
            return None
        return session.scalar(text('SELECT tenant_id FROM public.almacenes WHERE id=:id'),
                              {'id': int(clave)})

    warehouses = db.execute(text('SELECT id FROM public.almacenes WHERE tenant_id=:tenant ORDER BY id'),
                            {'tenant': usuario.tenant_id}).scalars()
    return tuple(w for w in warehouses if evaluar_permiso(db, usuario, 'stock.ver',
        recurso_tipo='almacen', recurso_clave=w, resolver_tenant_recurso=resolver).permitido)


@dataclass(frozen=True)
class DecisionPermiso:
    permitido: bool
    permiso_codigo: str
    fuente: str
    asignacion_id: int | None
    scope_mode: str | None
    razon: str


def _decision(
    *,
    permitido: bool,
    permiso_codigo: str,
    razon: str,
    fuente: str = "NONE",
    asignacion_id: int | None = None,
    scope_mode: str | None = None,
) -> DecisionPermiso:
    return DecisionPermiso(
        permitido=permitido,
        permiso_codigo=permiso_codigo,
        fuente=fuente,
        asignacion_id=asignacion_id,
        scope_mode=scope_mode,
        razon=razon,
    )


def _normalizar_permiso_codigo(
    permiso_codigo: str,
) -> str:
    if not isinstance(
        permiso_codigo,
        str,
    ):
        return ""

    return permiso_codigo.strip().lower()


def _normalizar_recurso_tipo(
    recurso_tipo: str | None,
) -> str | None:
    if recurso_tipo is None:
        return None

    normalized = recurso_tipo.strip().lower()

    return normalized or None


def _normalizar_recurso_clave(
    recurso_clave: str | int | None,
) -> str | None:
    if recurso_clave is None:
        return None

    normalized = str(
        recurso_clave
    ).strip()

    return normalized or None


def resolver_rol_efectivo(db: Session, usuario: Usuario) -> str:
    """Canonical tenant-scoped rol_id authority; legacy rol is checked compatibility, never a fallback."""
    if usuario is None:
        raise ValueError('USER_MISSING')
    if not usuario.activo:
        raise ValueError('USER_INACTIVE')
    if usuario.tenant_id is None or usuario.area_organizacional_id is None or usuario.rol_id is None:
        raise ValueError('MEMBERSHIP_INCOMPLETE')
    principal = db.execute(text('\n            SELECT\n                (\n                    SELECT t.activo\n                    FROM public.tenants t\n                    WHERE t.id = :tenant_id\n                ) AS tenant_active,\n                (\n                    SELECT a.activo\n                    FROM public.areas_organizacionales a\n                    WHERE a.id = :area_id\n                      AND a.tenant_id = :tenant_id\n                ) AS area_active,\n                (\n                    SELECT r.activo\n                    FROM public.roles r\n                    WHERE r.id = :rol_id\n                      AND r.tenant_id = :tenant_id\n                ) AS role_active,\n                (\n                    SELECT r.codigo\n                    FROM public.roles r\n                    WHERE r.id = :rol_id\n                      AND r.tenant_id = :tenant_id\n                ) AS role_code\n            '), {'tenant_id': usuario.tenant_id, 'area_id': usuario.area_organizacional_id, 'rol_id': usuario.rol_id}).mappings().one()
    if principal['tenant_active'] is not True:
        raise ValueError('TENANT_INACTIVE_OR_MISSING')
    if principal['area_active'] is not True:
        raise ValueError('AREA_INACTIVE_OR_MISSING')
    if principal['role_active'] is not True:
        raise ValueError('ROLE_INACTIVE_OR_MISSING')
    current_role_code = str(principal['role_code'] or '').strip().upper()
    legacy_role_code = str(usuario.rol or '').strip().upper()
    if current_role_code != legacy_role_code:
        raise ValueError('LEGACY_ROLE_MISMATCH')
    return current_role_code


def _validar_principal(db: Session, usuario: Usuario, permiso_codigo: str) -> DecisionPermiso | None:
    try:
        resolver_rol_efectivo(db, usuario)
    except ValueError as exc:
        return _decision(permitido=False, permiso_codigo=permiso_codigo, razon=str(exc))
    return None


def _scope_rows_count(
    db: Session,
    asignacion_id: int,
) -> int:
    return int(
        db.execute(
            text(
                """
                SELECT COUNT(*)
                FROM public.alcances_permiso
                WHERE asignacion_permiso_id = :assignment_id
                """
            ),
            {
                "assignment_id":
                    asignacion_id,
            },
        ).scalar_one()
    )


def _evaluar_asignacion(
    *,
    db: Session,
    usuario: Usuario,
    permiso_id: int,
    permiso_codigo: str,
    asignacion: dict,
    recurso_tipo: str | None,
    recurso_clave: str | None,
    resolver_tenant_recurso: ResourceTenantResolver | None,
) -> DecisionPermiso:
    assignment_id = int(
        asignacion["id"]
    )

    source = str(
        asignacion["fuente"]
    )

    scope_mode = (
        str(
            asignacion["scope_mode"]
            or ""
        )
        .strip()
        .upper()
    )

    if scope_mode == "GLOBAL":

        scope_rows = _scope_rows_count(
            db,
            assignment_id,
        )

        if scope_rows != 0:
            return _decision(
                permitido=False,
                permiso_codigo=permiso_codigo,
                fuente=source,
                asignacion_id=assignment_id,
                scope_mode=scope_mode,
                razon="GLOBAL_SCOPE_ROWS_INCONSISTENT",
            )

        return _decision(
            permitido=True,
            permiso_codigo=permiso_codigo,
            fuente=source,
            asignacion_id=assignment_id,
            scope_mode=scope_mode,
            razon="ALLOW_GLOBAL",
        )

    if scope_mode != "RESTRICTED":
        return _decision(
            permitido=False,
            permiso_codigo=permiso_codigo,
            fuente=source,
            asignacion_id=assignment_id,
            scope_mode=scope_mode,
            razon="INVALID_SCOPE_MODE",
        )

    if (
        recurso_tipo is None
        or recurso_clave is None
    ):
        return _decision(
            permitido=False,
            permiso_codigo=permiso_codigo,
            fuente=source,
            asignacion_id=assignment_id,
            scope_mode=scope_mode,
            razon="RESOURCE_CONTEXT_REQUIRED",
        )

    declared_type = db.execute(
        text(
            """
            SELECT EXISTS(
                SELECT 1
                FROM public.permiso_tipos_alcance
                WHERE permiso_id = :permission_id
                  AND tipo_recurso = :resource_type
            )
            """
        ),
        {
            "permission_id":
                permiso_id,
            "resource_type":
                recurso_tipo,
        },
    ).scalar_one()

    if declared_type is not True:
        return _decision(
            permitido=False,
            permiso_codigo=permiso_codigo,
            fuente=source,
            asignacion_id=assignment_id,
            scope_mode=scope_mode,
            razon="RESOURCE_TYPE_UNDECLARED",
        )

    scope_rows = _scope_rows_count(
        db,
        assignment_id,
    )

    if scope_rows == 0:
        return _decision(
            permitido=False,
            permiso_codigo=permiso_codigo,
            fuente=source,
            asignacion_id=assignment_id,
            scope_mode=scope_mode,
            razon="RESTRICTED_SCOPE_MISSING",
        )

    exact_scope = db.execute(
        text(
            """
            SELECT EXISTS(
                SELECT 1
                FROM public.alcances_permiso
                WHERE asignacion_permiso_id = :assignment_id
                  AND permiso_id = :permission_id
                  AND tipo_recurso = :resource_type
                  AND recurso_clave = :resource_key
            )
            """
        ),
        {
            "assignment_id":
                assignment_id,
            "permission_id":
                permiso_id,
            "resource_type":
                recurso_tipo,
            "resource_key":
                recurso_clave,
        },
    ).scalar_one()

    if exact_scope is not True:
        return _decision(
            permitido=False,
            permiso_codigo=permiso_codigo,
            fuente=source,
            asignacion_id=assignment_id,
            scope_mode=scope_mode,
            razon="RESOURCE_SCOPE_MISMATCH",
        )

    if resolver_tenant_recurso is None:
        return _decision(
            permitido=False,
            permiso_codigo=permiso_codigo,
            fuente=source,
            asignacion_id=assignment_id,
            scope_mode=scope_mode,
            razon="RESOURCE_RESOLVER_MISSING",
        )

    try:
        resource_tenant_id = resolver_tenant_recurso(
            db,
            recurso_tipo,
            recurso_clave,
        )

    except Exception:
        return _decision(
            permitido=False,
            permiso_codigo=permiso_codigo,
            fuente=source,
            asignacion_id=assignment_id,
            scope_mode=scope_mode,
            razon="RESOURCE_RESOLUTION_FAILED",
        )

    if resource_tenant_id is None:
        return _decision(
            permitido=False,
            permiso_codigo=permiso_codigo,
            fuente=source,
            asignacion_id=assignment_id,
            scope_mode=scope_mode,
            razon="RESOURCE_UNRESOLVED",
        )

    if int(
        resource_tenant_id
    ) != int(
        usuario.tenant_id
    ):
        return _decision(
            permitido=False,
            permiso_codigo=permiso_codigo,
            fuente=source,
            asignacion_id=assignment_id,
            scope_mode=scope_mode,
            razon="RESOURCE_TENANT_MISMATCH",
        )

    return _decision(
        permitido=True,
        permiso_codigo=permiso_codigo,
        fuente=source,
        asignacion_id=assignment_id,
        scope_mode=scope_mode,
        razon="ALLOW_RESTRICTED",
    )


def evaluar_permiso(
    db: Session,
    usuario: Usuario,
    permiso_codigo: str,
    recurso_tipo: str | None = None,
    recurso_clave: str | int | None = None,
    resolver_tenant_recurso: ResourceTenantResolver | None = None,
) -> DecisionPermiso:
    codigo = _normalizar_permiso_codigo(
        permiso_codigo
    )

    resource_type = _normalizar_recurso_tipo(
        recurso_tipo
    )

    resource_key = _normalizar_recurso_clave(
        recurso_clave
    )

    if not codigo:
        return _decision(
            permitido=False,
            permiso_codigo=codigo,
            razon="INVALID_PERMISSION_CODE",
        )

    principal_denial = _validar_principal(
        db,
        usuario,
        codigo,
    )

    if principal_denial is not None:
        return principal_denial

    permiso = db.execute(
        text(
            """
            SELECT
                id,
                activo
            FROM public.permisos
            WHERE codigo = :code
            """
        ),
        {
            "code":
                codigo,
        },
    ).mappings().one_or_none()

    if permiso is None:
        return _decision(
            permitido=False,
            permiso_codigo=codigo,
            razon="PERMISSION_MISSING",
        )

    if permiso["activo"] is not True:
        return _decision(
            permitido=False,
            permiso_codigo=codigo,
            razon="PERMISSION_INACTIVE",
        )

    permiso_id = int(
        permiso["id"]
    )

    assignments = [
        dict(row)
        for row in db.execute(
            text(
                """
                SELECT
                    ap.id,
                    ap.rol_id,
                    ap.usuario_id,
                    ap.scope_mode,
                    CASE
                        WHEN ap.usuario_id IS NOT NULL
                        THEN 'USER'
                        ELSE 'ROLE'
                    END AS fuente
                FROM public.asignaciones_permiso ap
                WHERE ap.permiso_id = :permission_id
                  AND ap.activo = true
                  AND (
                    ap.rol_id = :role_id
                    OR ap.usuario_id = :user_id
                  )
                ORDER BY
                    CASE
                        WHEN ap.usuario_id IS NOT NULL
                        THEN 0
                        ELSE 1
                    END,
                    ap.id
                """
            ),
            {
                "permission_id":
                    permiso_id,
                "role_id":
                    usuario.rol_id,
                "user_id":
                    usuario.id,
            },
        ).mappings()
    ]

    if not assignments:
        return _decision(
            permitido=False,
            permiso_codigo=codigo,
            razon="NO_ASSIGNMENT",
        )

    denials: list[
        DecisionPermiso
    ] = []

    for assignment in assignments:

        decision = _evaluar_asignacion(
            db=db,
            usuario=usuario,
            permiso_id=permiso_id,
            permiso_codigo=codigo,
            asignacion=assignment,
            recurso_tipo=resource_type,
            recurso_clave=resource_key,
            resolver_tenant_recurso=resolver_tenant_recurso,
        )

        if decision.permitido:
            return decision

        denials.append(
            decision
        )

    if len(denials) == 1:
        return denials[0]

    return _decision(
        permitido=False,
        permiso_codigo=codigo,
        razon="NO_VALID_ASSIGNMENT",
    )


def tiene_permiso(
    db: Session,
    usuario: Usuario,
    permiso_codigo: str,
    recurso_tipo: str | None = None,
    recurso_clave: str | int | None = None,
    resolver_tenant_recurso: ResourceTenantResolver | None = None,
) -> bool:
    return evaluar_permiso(
        db=db,
        usuario=usuario,
        permiso_codigo=permiso_codigo,
        recurso_tipo=recurso_tipo,
        recurso_clave=recurso_clave,
        resolver_tenant_recurso=resolver_tenant_recurso,
    ).permitido


# Explicit internal E2-B path. No existing caller selects it; V1 above is unchanged.
from datetime import datetime
from types import MappingProxyType, SimpleNamespace


@dataclass(frozen=True)
class PoliticaPermisoV2:
    modulo: str | None = None
    delegable: bool = False
    requiere_personal: bool = False
    contextos: frozenset[str] = frozenset()


POLITICAS_ROLES_V2 = MappingProxyType({})  # Product activation requires separate approval.


@dataclass(frozen=True)
class PruebaPermisoV2:
    grant_id: int
    fuente: str
    asignacion_rol_id: int | None
    desde: datetime | None
    hasta: datetime | None


def _ahora_v2(db):
    return db.scalar(text('SELECT clock_timestamp()'))


def _id_v2(value):
    try:
        if type(value) not in (int, str):
            return None
        value = int(value)
        return value if value > 0 else None
    except (ValueError, TypeError):
        return None


def _principal_v2(db, usuario_id, tenant_id):
    existing = db.info.get('roles_v2_principal')
    legacy = db.info.get('project_principal')
    if ((existing is not None and existing != (usuario_id, tenant_id))
            or (legacy is not None and (legacy[0], legacy[1]) != (tenant_id, usuario_id))):
        return None
    row = db.execute(text('''SELECT u.id,u.tenant_id,u.area_organizacional_id,u.rol_id,u.rol,u.activo
        FROM usuarios u JOIN tenants t ON t.id=u.tenant_id
        JOIN areas_organizacionales a ON a.id=u.area_organizacional_id AND a.tenant_id=u.tenant_id
        LEFT JOIN identidades_acceso i ON i.id=u.identidad_id
        WHERE u.id=:u AND u.tenant_id=:t AND u.activo AND t.activo AND a.activo
          AND u.proveedor_id IS NULL
          AND (u.identidad_id IS NULL OR (u.identidad_vinculo_activo AND i.activo))'''),
        {'u': usuario_id, 't': tenant_id}).mappings().one_or_none()
    if row is None:
        return None
    db.info['roles_v2_principal'] = (usuario_id, tenant_id)
    return SimpleNamespace(**row)


def _pares_v2(tipo, clave, adicionales=()):
    try:
        pairs = set()
        for t, k in ((tipo, clave), *adicionales):
            t = _normalizar_recurso_tipo(t)
            k = str(int(_normalizar_recurso_clave(k)))
            if int(k) <= 0:
                return None
            pairs.add((t, k))
        return tuple(sorted(pairs))
    except (ValueError, TypeError, AttributeError):
        return None


def _recurso_v2(db, actor, tipo, clave):
    # Identifiers come only from this fixed server registry, never client SQL.
    sources = {
        'tenant': ('tenants', 'id', 'activo'),
        'empresa': ('empresas_gestionadas', 'tenant_id', 'activo'),
        'area': ('areas_organizacionales', 'tenant_id', 'activo'),
        'subunidad': ('subunidades_organizacionales', 'tenant_id', 'activo'),
        'proyecto': ('proyectos', 'tenant_id', "estado='ACTIVO'"),
        'almacen': ('almacenes', 'tenant_id', 'activo'),
        'usuario': ('usuarios', 'tenant_id', 'activo'),
    }
    if tipo not in sources:
        return None
    table, owner, active = sources[tipo]
    tenant = db.scalar(text(f'SELECT {owner} FROM {table} WHERE id=:id AND {active}'), {'id': int(clave)})
    if tenant != actor.tenant_id:
        return None
    if tipo == 'proyecto' and not db.scalar(text('''SELECT EXISTS(SELECT 1 FROM usuarios_proyectos
            WHERE usuario_id=:u AND proyecto_id=:p AND tenant_id=:t AND activo)'''),
            {'u': actor.id, 'p': int(clave), 't': actor.tenant_id}):
        return None
    if tipo == 'area' and actor.area_organizacional_id != int(clave):
        return None
    if tipo == 'subunidad' and not db.scalar(text('''SELECT EXISTS(SELECT 1 FROM usuarios_subunidades
            WHERE usuario_id=:u AND subunidad_id=:s AND tenant_id=:t
              AND area_organizacional_id=:a AND activo)'''),
            {'u': actor.id, 's': int(clave), 't': actor.tenant_id, 'a': actor.area_organizacional_id}):
        return None
    return tenant


def _detalle_permiso_v2(db, *, usuario_id, tenant_id, permiso_codigo, recurso_tipo,
                        recurso_clave, recursos_adicionales=(), politicas=None):
    from sqlalchemy import case, or_, select
    from app.models.authorization import AsignacionPermiso
    codigo = _normalizar_permiso_codigo(permiso_codigo)

    def deny(reason):
        return _decision(permitido=False, permiso_codigo=codigo, razon=reason), ()

    policy = (POLITICAS_ROLES_V2 if politicas is None else politicas).get(codigo)
    if policy is None:
        return deny('V2_POLICY_UNAPPROVED')
    # Canonical DB identifiers prevent text aliases from bypassing subject DENY.
    usuario_id, tenant_id = _id_v2(usuario_id), _id_v2(tenant_id)
    if usuario_id is None or tenant_id is None:
        return deny('V2_MEMBERSHIP_OR_CONTEXT_INVALID')
    actor = _principal_v2(db, usuario_id, tenant_id)
    if actor is None:
        return deny('V2_MEMBERSHIP_OR_CONTEXT_INVALID')
    pairs = _pares_v2(recurso_tipo, recurso_clave, recursos_adicionales)
    if not pairs or not policy.contextos <= {t for t, k in pairs}:
        return deny('V2_REQUIRED_CONTEXT_MISSING')
    owners = {(t, k): _recurso_v2(db, actor, t, k) for t, k in pairs}
    if any(v is None for v in owners.values()):
        return deny('V2_RESOURCE_BOUNDARY_DENIED')
    if policy.modulo and not db.scalar(text('''SELECT EXISTS(SELECT 1 FROM tenant_modulos tm
        JOIN modulos m ON m.id=tm.modulo_id WHERE tm.tenant_id=:t AND tm.habilitado AND m.activo AND m.codigo=:m)'''),
        {'t': tenant_id, 'm': policy.modulo}):
        return deny('V2_MODULE_DISABLED')
    permission = db.execute(text('SELECT id,activo FROM permisos WHERE codigo=:c'), {'c': codigo}).mappings().one_or_none()
    if permission is None or not permission['activo']:
        return deny('V2_PERMISSION_INACTIVE_OR_MISSING')
    now = _ahora_v2(db)
    # Tables are accessed only after explicit policy approval. No V1/schema probe.
    assignments = db.execute(text('''SELECT ar.id,ar.rol_id,ar.vigente_desde,ar.vigente_hasta
        FROM asignaciones_rol ar JOIN roles r ON r.id=ar.rol_id AND r.tenant_id=ar.tenant_id
        WHERE ar.usuario_id=:u AND ar.tenant_id=:t AND ar.activo AND r.activo
          AND ar.vigente_desde<=:now AND (ar.vigente_hasta IS NULL OR :now<ar.vigente_hasta) ORDER BY ar.id'''),
        {'u': usuario_id, 't': tenant_id, 'now': now}).mappings().all()
    scopes = {}
    for a in assignments:
        scopes[a['id']] = set(db.execute(text('''SELECT tipo_recurso,recurso_clave FROM alcances_asignacion_rol
            WHERE asignacion_rol_id=:id AND tenant_id=:t'''), {'id': a['id'], 't': tenant_id}).all())
    denials = db.execute(text('''SELECT usuario_id,rol_id,tipo_recurso,recurso_clave FROM denegaciones_permiso
        WHERE tenant_id=:t AND permiso_id=:p AND activo AND vigente_desde<=:now
          AND (vigente_hasta IS NULL OR :now<vigente_hasta) ORDER BY id'''),
        {'t': tenant_id, 'p': permission['id'], 'now': now}).mappings()
    for d in denials:
        pair = (d['tipo_recurso'], d['recurso_clave'])
        if pair in pairs and (d['usuario_id'] == usuario_id or any(
                a['rol_id'] == d['rol_id'] and pair in scopes[a['id']] for a in assignments)):
            return deny('V2_EXPLICIT_DENY')
    applicable = [a for a in assignments if set(pairs) <= scopes[a['id']]]
    roles = {a['rol_id'] for a in applicable}
    ap = AsignacionPermiso.__table__.c
    grants = db.execute(select(ap.id, ap.rol_id, ap.usuario_id, ap.scope_mode,
        case((ap.usuario_id.is_not(None), 'USER'), else_='ROLE').label('fuente'))
        .where(ap.permiso_id == permission['id'], ap.activo.is_(True),
               or_(ap.usuario_id == usuario_id, ap.rol_id.in_(roles)))
        .order_by(case((ap.usuario_id.is_not(None), 0), else_=1), ap.id)).mappings().all()
    proofs = []
    for grant in grants:
        if grant['scope_mode'] != 'RESTRICTED':
            continue
        if not all(_evaluar_asignacion(db=db, usuario=actor, permiso_id=permission['id'],
                permiso_codigo=codigo, asignacion=dict(grant), recurso_tipo=t, recurso_clave=k,
                resolver_tenant_recurso=lambda session, rt, rk: owners.get((rt, str(rk)))).permitido for t, k in pairs):
            continue
        if grant['fuente'] == 'USER':
            proofs.append(PruebaPermisoV2(grant['id'], 'USER', None, None, None))
        else:
            proofs.extend(PruebaPermisoV2(grant['id'], 'ROLE', a['id'], a['vigente_desde'], a['vigente_hasta'])
                          for a in applicable if a['rol_id'] == grant['rol_id'])
    if not proofs or (policy.requiere_personal and not any(p.fuente == 'USER' for p in proofs)):
        return deny('V2_NO_VALID_GRANT_OR_PERSONAL_CONCESSION')
    first = proofs[0]
    return _decision(permitido=True, permiso_codigo=codigo, razon='V2_ALLOW_RESTRICTED',
        fuente=first.fuente, asignacion_id=first.grant_id, scope_mode='RESTRICTED'), tuple(proofs)


def evaluar_permiso_v2(db, *, usuario_id, tenant_id, permiso_codigo, recurso_tipo,
                       recurso_clave, recursos_adicionales=()):
    """Explicit internal PDP version; never selected by V1 routes or JWT claims."""
    return _detalle_permiso_v2(db, usuario_id=usuario_id, tenant_id=tenant_id,
        permiso_codigo=permiso_codigo, recurso_tipo=recurso_tipo, recurso_clave=recurso_clave,
        recursos_adicionales=recursos_adicionales)[0]
