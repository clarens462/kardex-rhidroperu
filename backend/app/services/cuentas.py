"""Cuentas de una organización cliente: administradores coherentes, cambio de rol, capacidades delegables y contraseñas.

Reglas (servidor; la interfaz solo las refleja):
- Todo cambio ocurre dentro de la organización del actor (tenant_id de su sesión); un id de otra organización responde 404.
- Un ADMIN es siempre «completo»: el rol ADMIN más las mismas capacidades personales del administrador inicial
  (ADMIN_PERSONALES_*). Solo un ADMIN completo crea o promueve otro ADMIN, nunca con más autoridad que la suya, y la
  organización nunca se queda sin un ADMIN completo activo. No existen permisos de plataforma dentro de la aplicación.
- Capacidades delegables a otros usuarios (DELEGABLES): solo las que el actor tiene; con alcance de su organización.
- Contraseñas: cambio propio con la actual, restablecimiento con clave temporal de cambio obligatorio, bloqueo temporal tras
  intentos fallidos y versión de sesión que cierra las sesiones abiertas. La auditoría nunca guarda contraseñas.
- Contraseña temporal: vence a las HORAS_CLAVE_TEMPORAL de emitirse y abre UNA sola sesión (el primer ingreso la consume y cierra
  cualquier otra); esa sesión solo puede cambiarla. Si se pierde antes del cambio, un administrador la restablece de nuevo.
"""
from datetime import datetime, timedelta, timezone
import os, secrets

from fastapi import HTTPException
from sqlalchemy import func, select, text

from app.core.security import generar_hash_password, verificar_password
from app.models.proveedor import Proveedor
from app.models.usuario import Usuario
from app.services.auditoria import registrar_auditoria

# Capacidades personales del administrador de una organización (las mismas que el instalador da al primero).
ADMIN_PERSONALES_TENANT = ('almacenes.crear', 'almacenes.editar', 'almacenes.estado.editar', 'almacenes.ver', 'gre.preparar', 'gre.ver',
                           'transporte.gestionar', 'transporte.ver', 'roles.ver', 'roles.crear', 'roles.editar',
                           'catalogos.unidades.gestionar', 'onboarding.ver', 'tenant.perfil.editar', 'areas.gestionar')
ADMIN_PERSONALES_GLOBAL = ('empresas.crear', 'empresas.editar', 'empresas.estado.editar')
# Lo que un administrador puede conceder o retirar a otros usuarios de su organización, una por una.
DELEGABLES = {
    'gre.ver': 'GRE: consultar guías y su estado',
    'gre.preparar': 'GRE: preparar, numerar y simular guías (operación)',
    'transporte.ver': 'Transporte: consultar conductores y vehículos',
    'transporte.gestionar': 'Transporte: registrar conductores y vehículos',
    'almacenes.ver': 'Almacenes: consultar el maestro de almacenes',
    'catalogos.unidades.gestionar': 'Unidades de medida: aprobar unidades nuevas',
}
ROLES_SIN_DELEGABLES = ('ADMIN', 'PROVEEDOR')   # ADMIN ya las tiene todas; un proveedor nunca opera la GRE de la organización
MAX_INTENTOS, MINUTOS_BLOQUEO = 5, 15
HORAS_CLAVE_TEMPORAL = int(os.environ.get('KARDEX_CLAVE_TEMPORAL_HORAS', '24'))
POLITICA_CLAVE = 'La contraseña debe tener entre 8 y 128 caracteres, no repetir la anterior ni contener el nombre de usuario.'


def _ahora():
    return datetime.now(timezone.utc)


# ------------------------------------------------------------------ capacidades personales
def _permiso_id(db, codigo):
    pid = db.scalar(text('SELECT id FROM permisos WHERE codigo=:c AND activo'), {'c': codigo})
    if pid is None:
        raise HTTPException(500, 'Catálogo de permisos incompleto.')
    return pid


def _otorgar(db, *, usuario_id, tenant_id, codigo, modo, otorgante_id=None):
    """Concesión personal activa (idempotente). RESTRICTED siempre con alcance de la organización."""
    pid = _permiso_id(db, codigo)
    fila = db.execute(text('SELECT id, scope_mode, activo FROM asignaciones_permiso WHERE usuario_id=:u AND permiso_id=:p ORDER BY id DESC LIMIT 1'),
                      {'u': usuario_id, 'p': pid}).one_or_none()
    if fila is not None and fila.scope_mode != modo:
        raise HTTPException(409, f'La concesión existente de {codigo} tiene otro alcance; requiere revisión del operador.')
    if fila is None:
        aid = db.scalar(text('''INSERT INTO asignaciones_permiso(usuario_id,permiso_id,scope_mode,activo,otorgado_por_usuario_id)
            VALUES(:u,:p,:m,TRUE,:o) RETURNING id'''), {'u': usuario_id, 'p': pid, 'm': modo, 'o': otorgante_id})
    else:
        aid = fila.id
        if not fila.activo:
            db.execute(text('UPDATE asignaciones_permiso SET activo=TRUE, otorgado_por_usuario_id=:o WHERE id=:a'), {'a': aid, 'o': otorgante_id})
    if modo == 'RESTRICTED' and not db.scalar(text('''SELECT count(*) FROM alcances_permiso WHERE asignacion_permiso_id=:a
            AND tipo_recurso='tenant' AND recurso_clave=:k'''), {'a': aid, 'k': str(tenant_id)}):
        db.execute(text('''INSERT INTO alcances_permiso(asignacion_permiso_id,permiso_id,tipo_recurso,recurso_clave)
            VALUES(:a,:p,'tenant',:k)'''), {'a': aid, 'p': pid, 'k': str(tenant_id)})


def _retirar(db, *, usuario_id, codigos):
    if codigos:
        db.execute(text('''UPDATE asignaciones_permiso a SET activo=FALSE FROM permisos p
            WHERE a.permiso_id=p.id AND a.usuario_id=:u AND a.activo AND p.codigo = ANY(:c)'''), {'u': usuario_id, 'c': list(codigos)})


def personales_activas(db, usuario_id):
    return set(db.scalars(text('''SELECT p.codigo FROM asignaciones_permiso a JOIN permisos p ON p.id=a.permiso_id
        WHERE a.usuario_id=:u AND a.activo'''), {'u': usuario_id}))


def otorgar_personales_admin(db, *, usuario_id, tenant_id, otorgante_id=None):
    """Mismo paquete que el instalador concede al primer administrador (install_clean.grant_initial_admin)."""
    antes = personales_activas(db, usuario_id)
    for codigo in ADMIN_PERSONALES_TENANT:
        _otorgar(db, usuario_id=usuario_id, tenant_id=tenant_id, codigo=codigo, modo='RESTRICTED', otorgante_id=otorgante_id)
    for codigo in ADMIN_PERSONALES_GLOBAL:
        _otorgar(db, usuario_id=usuario_id, tenant_id=tenant_id, codigo=codigo, modo='GLOBAL', otorgante_id=otorgante_id)
    return sorted(set(ADMIN_PERSONALES_TENANT + ADMIN_PERSONALES_GLOBAL) - antes)


def es_admin_completo(db, usuario):
    return (usuario.activo and usuario.rol == 'ADMIN'
            and set(ADMIN_PERSONALES_TENANT + ADMIN_PERSONALES_GLOBAL) <= personales_activas(db, usuario.id))


def exigir_admin_completo(db, actor, motivo):
    if not es_admin_completo(db, actor):
        raise HTTPException(403, f'Solo un administrador completo de la organización puede {motivo}.')


def _otros_admins_completos(db, tenant_id, excluido_id):
    ids = db.scalars(select(Usuario.id).where(Usuario.tenant_id == tenant_id, Usuario.rol == 'ADMIN', Usuario.activo.is_(True),
                                              Usuario.id != excluido_id)).all()
    return [i for i in ids if es_admin_completo(db, db.get(Usuario, i))]


def exigir_no_ultimo_admin(db, objetivo):
    if objetivo.rol == 'ADMIN' and objetivo.activo and not _otros_admins_completos(db, objetivo.tenant_id, objetivo.id):
        raise HTTPException(409, 'La organización debe conservar al menos un administrador activo.')


def usuario_de_mi_organizacion(db, actor, usuario_id, bloquear=False):
    q = select(Usuario).where(Usuario.id == usuario_id, Usuario.tenant_id == actor.tenant_id)
    objetivo = db.scalar(q.with_for_update() if bloquear else q)
    if objetivo is None:
        raise HTTPException(404, 'Usuario no encontrado.')
    return objetivo


def proveedor_de_mi_organizacion(db, tenant_id, proveedor_id):
    """Un usuario PROVEEDOR solo se vincula a un proveedor activo de la misma organización."""
    proveedor = db.scalar(select(Proveedor).where(Proveedor.id == proveedor_id, Proveedor.tenant_id == tenant_id))
    if proveedor is None:
        raise HTTPException(404, 'Proveedor no encontrado.')
    if proveedor.estado.strip().upper() != 'ACTIVO':
        raise HTTPException(409, 'El proveedor se encuentra inactivo.')
    return proveedor


def cerrar_sesiones(usuario):
    usuario.sesion_version = (usuario.sesion_version or 0) + 1


def emitir_clave_temporal(usuario, horas=None):
    """La contraseña recién asignada es temporal: cambio obligatorio, una sola sesión y vencimiento."""
    usuario.debe_cambiar_clave = True
    usuario.clave_temporal_vence = _ahora() + timedelta(hours=horas or HORAS_CLAVE_TEMPORAL)


def consumir_clave_temporal(usuario):
    """Ingreso correcto con contraseña temporal: rechaza la vencida o ya usada; si no, la consume y cierra cualquier otra sesión."""
    if not usuario.debe_cambiar_clave:
        return
    if usuario.clave_temporal_vence is not None and usuario.clave_temporal_vence <= _ahora():
        raise HTTPException(401, 'Tu contraseña temporal venció o ya fue usada. Pide a tu administrador que la restablezca.',
                            headers={'WWW-Authenticate': 'Bearer'})
    usuario.clave_temporal_vence = _ahora()
    cerrar_sesiones(usuario)


# ------------------------------------------------------------------ alta de administradores
def al_crear_usuario(db, actor, usuario):
    """Tras crear_usuario: un ADMIN nuevo exige un administrador completo y recibe el paquete completo."""
    if usuario.rol == 'ADMIN':
        exigir_admin_completo(db, actor, 'crear otro administrador')
        otorgar_personales_admin(db, usuario_id=usuario.id, tenant_id=usuario.tenant_id, otorgante_id=actor.id)


# ------------------------------------------------------------------ cambio de rol
def cambiar_rol(db, actor, usuario_id, rol, proveedor_id=None):
    from app.services.usuario import _resolver_rol_tenant
    objetivo = usuario_de_mi_organizacion(db, actor, usuario_id, bloquear=True)
    if objetivo.id == actor.id:
        raise HTTPException(409, 'No puedes cambiar tu propio rol; pídeselo a otro administrador.')
    rol = (rol or '').strip().upper()
    rol_id = _resolver_rol_tenant(db, tenant_id=actor.tenant_id, codigo_rol=rol)
    if rol == objetivo.rol and (rol != 'PROVEEDOR' or proveedor_id == objetivo.proveedor_id):
        return objetivo
    if 'ADMIN' in (rol, objetivo.rol):
        exigir_admin_completo(db, actor, 'otorgar o retirar el rol de administrador')
    if objetivo.rol == 'ADMIN':
        exigir_no_ultimo_admin(db, objetivo)
    if rol == 'PROVEEDOR':
        if proveedor_id is None:
            raise HTTPException(422, 'Un usuario PROVEEDOR debe estar vinculado a un proveedor de la organización.')
        proveedor_de_mi_organizacion(db, actor.tenant_id, proveedor_id)
    elif proveedor_id is not None:
        raise HTTPException(422, 'Solo un usuario PROVEEDOR puede tener proveedor vinculado.')
    antes = objetivo.rol
    if antes == 'ADMIN':
        _retirar(db, usuario_id=objetivo.id, codigos=ADMIN_PERSONALES_TENANT + ADMIN_PERSONALES_GLOBAL)
    if rol in ROLES_SIN_DELEGABLES:
        _retirar(db, usuario_id=objetivo.id, codigos=tuple(DELEGABLES))
    objetivo.rol, objetivo.rol_id, objetivo.proveedor_id = rol, rol_id, proveedor_id if rol == 'PROVEEDOR' else None
    db.flush()
    if rol == 'ADMIN':
        otorgar_personales_admin(db, usuario_id=objetivo.id, tenant_id=objetivo.tenant_id, otorgante_id=actor.id)
    cerrar_sesiones(objetivo)
    db.flush()
    from app.services.almacen_operativo import sincronizar_lectura_stock
    sincronizar_lectura_stock(db, actor.tenant_id)
    registrar_auditoria(db=db, usuario_id=actor.id, accion='CAMBIAR_ROL_USUARIO', entidad='USUARIO', entidad_id=objetivo.id,
                        detalle=f'{objetivo.username}: {antes} -> {rol}; sesiones abiertas cerradas')
    return objetivo


# ------------------------------------------------------------------ capacidades delegables
def capacidades(db, actor, usuario_id):
    objetivo = usuario_de_mi_organizacion(db, actor, usuario_id)
    activas = personales_activas(db, objetivo.id)
    propias = personales_activas(db, actor.id)
    editable = objetivo.rol not in ROLES_SIN_DELEGABLES and objetivo.id != actor.id
    return dict(usuario_id=objetivo.id, rol=objetivo.rol, editable=editable,
                capacidades=[dict(codigo=c, descripcion=d, asignada=c in activas, puedes_delegar=editable and c in propias)
                             for c, d in DELEGABLES.items()])


def configurar_capacidades(db, actor, usuario_id, codigos):
    objetivo = usuario_de_mi_organizacion(db, actor, usuario_id, bloquear=True)
    if objetivo.id == actor.id:
        raise HTTPException(409, 'No puedes modificar tus propias capacidades.')
    if objetivo.rol in ROLES_SIN_DELEGABLES:
        raise HTTPException(409, f'El rol {objetivo.rol} no admite capacidades delegadas.')
    deseadas = set(codigos)
    if len(deseadas) != len(codigos) or not deseadas <= set(DELEGABLES):
        raise HTTPException(422, 'Capacidad no delegable o repetida.')
    activas = personales_activas(db, objetivo.id) & set(DELEGABLES)
    propias = personales_activas(db, actor.id)
    for codigo in deseadas ^ activas:
        if codigo not in propias:   # delegar o retirar exige tenerla: nunca más autoridad que la propia
            raise HTTPException(403, f'No puedes delegar ni retirar {codigo}: excede tu autoridad.')
    for codigo in sorted(deseadas - activas):
        _otorgar(db, usuario_id=objetivo.id, tenant_id=actor.tenant_id, codigo=codigo, modo='RESTRICTED', otorgante_id=actor.id)
    _retirar(db, usuario_id=objetivo.id, codigos=tuple(activas - deseadas))
    if deseadas != activas:
        registrar_auditoria(db=db, usuario_id=actor.id, accion='CAPACIDADES_USUARIO', entidad='USUARIO', entidad_id=objetivo.id,
                            detalle=f'{objetivo.username}: agregadas={sorted(deseadas - activas)} retiradas={sorted(activas - deseadas)}')
    db.flush()
    return capacidades(db, actor, usuario_id)


# ------------------------------------------------------------------ contraseñas y bloqueo
def validar_clave_nueva(usuario, nueva, actual_hash=None):
    if not isinstance(nueva, str) or not 8 <= len(nueva) <= 128 or usuario.username.lower() in nueva.lower():
        raise HTTPException(422, POLITICA_CLAVE)
    if actual_hash and verificar_password(nueva, actual_hash):
        raise HTTPException(422, POLITICA_CLAVE)


def exigir_no_bloqueado(db, username):
    usuario = db.scalar(select(Usuario).where(Usuario.username == (username or '').strip().lower()))
    if usuario is not None and usuario.bloqueado_hasta is not None and usuario.bloqueado_hasta > _ahora():
        raise HTTPException(429, 'Demasiados intentos fallidos. Espera unos minutos o pide a tu administrador que restablezca tu contraseña.')


def registrar_fallo(db, usuario):
    usuario.intentos_fallidos = (usuario.intentos_fallidos or 0) + 1
    if usuario.intentos_fallidos >= MAX_INTENTOS:
        usuario.bloqueado_hasta, usuario.intentos_fallidos = _ahora() + timedelta(minutes=MINUTOS_BLOQUEO), 0
        # Un ingreso fallido no tiene sesión verificada: el registro va directo, con la organización de la cuenta.
        db.execute(text('''INSERT INTO auditoria(tenant_id,usuario_id,accion,entidad,entidad_id,detalle)
            VALUES(:t,:u,'BLOQUEO_POR_INTENTOS','USUARIO',:u,:d)'''),
                   {'t': usuario.tenant_id, 'u': usuario.id, 'd': f'{MAX_INTENTOS} intentos fallidos; bloqueo de {MINUTOS_BLOQUEO} minutos'})


def registrar_fallo_login(db, username):
    usuario = db.scalar(select(Usuario).where(Usuario.username == (username or '').strip().lower()).with_for_update())
    if usuario is not None:
        registrar_fallo(db, usuario)


def login_correcto(usuario):
    usuario.intentos_fallidos, usuario.bloqueado_hasta = 0, None


def cambiar_clave_propia(db, usuario, actual, nueva):
    usuario = db.scalar(select(Usuario).where(Usuario.id == usuario.id).with_for_update())
    if usuario.bloqueado_hasta is not None and usuario.bloqueado_hasta > _ahora():
        raise HTTPException(429, 'Demasiados intentos fallidos. Espera unos minutos.')
    if not verificar_password(actual or '', usuario.password_hash):
        registrar_fallo(db, usuario)
        return None
    validar_clave_nueva(usuario, nueva, usuario.password_hash)
    usuario.password_hash = generar_hash_password(nueva)
    usuario.debe_cambiar_clave, usuario.clave_temporal_vence = False, None
    login_correcto(usuario); cerrar_sesiones(usuario)
    # La auditoría recarga al actor (populate_existing): con autoflush=False, sin este flush se perderían los cambios de su fila.
    db.flush()
    registrar_auditoria(db=db, usuario_id=usuario.id, accion='CAMBIAR_CLAVE', entidad='USUARIO', entidad_id=usuario.id,
                        detalle='Contraseña cambiada por su titular; sesiones anteriores cerradas')
    return usuario


def restablecer_clave(db, actor, usuario_id):
    objetivo = usuario_de_mi_organizacion(db, actor, usuario_id, bloquear=True)
    if objetivo.id == actor.id:
        raise HTTPException(409, 'Para tu propia cuenta usa «Cambiar contraseña».')
    if objetivo.rol == 'ADMIN':
        exigir_admin_completo(db, actor, 'restablecer la contraseña de un administrador')
    temporal = secrets.token_urlsafe(12)
    objetivo.password_hash = generar_hash_password(temporal)
    emitir_clave_temporal(objetivo)
    login_correcto(objetivo); cerrar_sesiones(objetivo)
    db.flush()
    registrar_auditoria(db=db, usuario_id=actor.id, accion='RESTABLECER_CLAVE', entidad='USUARIO', entidad_id=objetivo.id,
                        detalle=f'{objetivo.username}: clave temporal emitida (no se registra), vence en {HORAS_CLAVE_TEMPORAL} h y abre una '
                                f'sola sesión; cambio obligatorio; sesiones cerradas')
    db.flush()
    return objetivo, temporal
