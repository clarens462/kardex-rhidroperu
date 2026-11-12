"""UAT-010B: quién puede pedir a nombre de un área, sobre el motor de permisos existente. Sin tablas ni motores nuevos.

- Política por configuración (areas_requerimiento.solo_usuarios_area), apagada por defecto: comportamiento histórico, cualquier usuario
  con requerimientos.crear pide a nombre de cualquier área habilitada.
- Encendida: pide a nombre del área quien pertenece a ella (usuarios.area_organizacional_id) o quien tiene la excepción explícita
  requerimientos.crear_otras_areas con alcance de esa área o de toda la organización. requerimientos.crear se sigue exigiendo antes:
  pertenecer a un área nunca otorga permisos, solo cuenta dentro de un área que ya se restringió.
- Las excepciones son concesiones personales RESTRICTED del catálogo existente (asignaciones_permiso + alcances_permiso), nunca de un
  rol. Las otorga y revoca un ADMIN con areas.gestionar y almacenes.editar, nunca sobre su propia cuenta; cada cambio va a auditoría.
- crear_requerimiento la evalúa con la pertenencia del solicitante y la configuración bloqueadas (FOR SHARE, en ese orden): un cambio
  simultáneo de política, de área, de excepción o una desactivación se aplica entero antes o después, nunca a medias.
- La organización sale siempre de la sesión verificada; cada consulta filtra además por tenant_id.
"""
import json

from fastapi import HTTPException
from sqlalchemy import and_, func, or_, select

from app.models.authorization import AlcancePermiso, AreaOrganizacional, AsignacionPermiso, Permiso
from app.models.requerimiento import AreaRequerimiento, AreaRequerimientoAlmacen
from app.models.usuario import Usuario
from app.services import areas_organizacionales as areas
from app.services.auditoria import registrar_auditoria
from app.services.onboarding_autorizacion import resolver_tenant
from app.services.permission import evaluar_permiso
from app.services.proyecto_scope import contexto_operativo_verificado

PERMISO = 'requerimientos.crear_otras_areas'
NEGADO = 'Esta área solo admite requerimientos de sus propios usuarios. Pide a un administrador una excepción para registrarlo.'
NO_HABILITADA = 'El area y almacen indicados no forman parte del catalogo habilitado para requerimientos.'


# ---------------------------------------------------------------- decisión
def _resolver(db, tipo, clave):
    """Dueño del recurso de la excepción: la organización o un área activa que no sea la técnica de proveedores."""
    if tipo == 'area':
        return db.scalar(select(AreaOrganizacional.tenant_id).where(AreaOrganizacional.id == int(clave), AreaOrganizacional.activo.is_(True),
                                                                   AreaOrganizacional.codigo != 'PROVEEDORES_EXTERNOS'))
    return resolver_tenant(db, tipo, clave)


def tiene_excepcion(db, usuario, area_id):
    return any(evaluar_permiso(db, usuario, PERMISO, recurso_tipo=tipo, recurso_clave=clave, resolver_tenant_recurso=_resolver).permitido
               for tipo, clave in (('area', area_id), ('tenant', usuario.tenant_id)))


def permite(db, usuario, solo_usuarios_area, area_id, area_del_usuario):
    if not solo_usuarios_area:
        return True
    if area_id is None:
        return False  # La base no lo admite (ck_areas_req_solo_area_vinculada); si ocurriera, se niega.
    return area_del_usuario == area_id or tiene_excepcion(db, usuario, area_id)


def bloquear_y_exigir(db, actor, config_id, almacen_id):
    """Desde crear_requerimiento, antes de insertar. Relee las filas con bloqueo compartido (no usa objetos ya cargados):
    - una desactivación del área o un cambio de política en curso (FOR UPDATE) termina antes y esta lectura ve su resultado;
    - mientras este requerimiento no confirme, ninguna desactivación puede contar los pendientes ni cambiar la política o la pertenencia;
    - la asociación almacén–área se relee bajo el mismo bloqueo: quien la cambia (areas_requerimiento.asociar) bloquea antes la
      configuración (FOR UPDATE), así que una desactivación simultánea de la asociación también se ve aquí."""
    area_del_usuario = db.scalar(select(Usuario.area_organizacional_id).where(Usuario.id == actor.id, Usuario.tenant_id == actor.tenant_id)
                                 .with_for_update(read=True))
    fila = db.execute(select(AreaRequerimiento.habilitada, AreaRequerimiento.solo_usuarios_area, AreaRequerimiento.area_organizacional_id)
                      .where(AreaRequerimiento.id == config_id, AreaRequerimiento.tenant_id == actor.tenant_id).with_for_update(read=True)).one_or_none()
    if fila is None or not fila.habilitada:
        raise HTTPException(422, NO_HABILITADA)
    if db.scalar(select(AreaRequerimientoAlmacen.activo).where(AreaRequerimientoAlmacen.area_requerimiento_id == config_id,
                                                              AreaRequerimientoAlmacen.almacen_id == almacen_id)) is not True:
        raise HTTPException(422, NO_HABILITADA)
    if not permite(db, actor, fila.solo_usuarios_area, fila.area_organizacional_id, area_del_usuario):
        raise HTTPException(403, NEGADO)


def exigir_seleccion(db, actor, config):
    """Catálogo de selección de productos de un área (no el general): mismo criterio que crear, sin bloquear filas porque no escribe."""
    if not permite(db, actor, config.solo_usuarios_area, config.area_organizacional_id, actor.area_organizacional_id):
        raise HTTPException(403, NEGADO)


def puede_pedir_por_config(db, actor, configs):
    """Para los catálogos de Nuevo requerimiento: solo informa. La decisión vinculante es bloquear_y_exigir al crear."""
    return {c.id: permite(db, actor, c.solo_usuarios_area, c.area_organizacional_id, actor.area_organizacional_id) for c in configs}


# ---------------------------------------------------------------- consultas
def excepciones(db, actor, area_id):
    """Cuentas con la excepción vigente para esta área o para toda la organización."""
    filas = db.execute(select(Usuario.id, Usuario.username, Usuario.nombre, Usuario.activo, AlcancePermiso.tipo_recurso)
                       .join(AsignacionPermiso, AsignacionPermiso.usuario_id == Usuario.id)
                       .join(Permiso, Permiso.id == AsignacionPermiso.permiso_id)
                       .join(AlcancePermiso, AlcancePermiso.asignacion_permiso_id == AsignacionPermiso.id)
                       .where(Usuario.tenant_id == actor.tenant_id, Permiso.codigo == PERMISO, AsignacionPermiso.activo.is_(True),
                              or_(and_(AlcancePermiso.tipo_recurso == 'area', AlcancePermiso.recurso_clave == str(area_id)),
                                  and_(AlcancePermiso.tipo_recurso == 'tenant', AlcancePermiso.recurso_clave == str(actor.tenant_id))))
                       .order_by(Usuario.nombre, Usuario.id)).all()
    return [dict(usuario_id=i, username=u, nombre=n, activo=a, alcance='EMPRESA' if t == 'tenant' else 'AREA') for i, u, n, a, t in filas]


def candidatos(db, usuario_id, area_id):
    """Cuentas que podrían recibir la excepción: activas, no de proveedor, de otra área y distintas de la propia."""
    actor = _autorizar(db, usuario_id); a = _area(db, actor, area_id)
    con = {e['usuario_id']: e['alcance'] for e in excepciones(db, actor, a.id)}
    filas = db.execute(select(Usuario.id, Usuario.username, Usuario.nombre, Usuario.rol, AreaOrganizacional.nombre)
                       .outerjoin(AreaOrganizacional, and_(AreaOrganizacional.id == Usuario.area_organizacional_id,
                                                           AreaOrganizacional.tenant_id == actor.tenant_id))
                       .where(Usuario.tenant_id == actor.tenant_id, Usuario.activo.is_(True), Usuario.id != actor.id, Usuario.proveedor_id.is_(None),
                              func.upper(Usuario.rol) != 'PROVEEDOR', Usuario.area_organizacional_id.is_distinct_from(a.id))
                       .order_by(Usuario.nombre, Usuario.id).limit(200)).all()
    return [dict(id=i, username=u, nombre=n, rol=r, area=an, excepcion=con.get(i)) for i, u, n, r, an in filas]


# ---------------------------------------------------------------- escritura
def _autorizar(db, usuario_id):
    actor = contexto_operativo_verificado(db, usuario_id)
    caps = areas.capacidades_de(db, actor)
    if not (caps['gestionar'] and caps['configurar_requerimientos']):
        raise HTTPException(403, 'Decidir quién pide a nombre de un área exige administrar áreas y almacenes.')
    return actor


def _motivo(motivo):
    limpio = ' '.join((motivo or '').split())[:300]
    if len(limpio) < 5:
        raise HTTPException(422, 'Indica el motivo (al menos 5 caracteres). Queda en auditoría.')
    return limpio


def _area(db, actor, area_id, bloqueo=False):
    q = select(AreaOrganizacional).where(AreaOrganizacional.id == area_id, AreaOrganizacional.tenant_id == actor.tenant_id)
    a = db.scalar((q.with_for_update(read=True) if bloqueo else q).execution_options(populate_existing=True))
    if a is None:
        raise HTTPException(404, 'Área no encontrada.')
    if areas.SISTEMA.get(a.codigo) == areas.TECNICA:
        raise HTTPException(409, 'El área técnica de proveedores no registra requerimientos.')
    return a


def _auditar(db, actor, accion, entidad, entidad_id, **detalle):
    registrar_auditoria(db=db, usuario_id=actor.id, accion=accion, entidad=entidad, entidad_id=entidad_id,
                        detalle=json.dumps(detalle, ensure_ascii=False, default=str))


def fijar_politica(db, usuario_id, area_id, solo_usuarios_area, motivo):
    """Mismo orden de bloqueo que la desactivación (área y después configuración). Apagarla se permite también con el área inactiva,
    para poder volver al comportamiento histórico en cualquier estado; encenderla exige el área activa."""
    actor = _autorizar(db, usuario_id); motivo = _motivo(motivo)
    a = _area(db, actor, area_id, bloqueo=True)
    if solo_usuarios_area and not a.activo:
        raise HTTPException(409, 'El área está inactiva.')
    c = db.scalar(select(AreaRequerimiento).where(AreaRequerimiento.tenant_id == actor.tenant_id, AreaRequerimiento.area_organizacional_id == a.id)
                  .with_for_update().execution_options(populate_existing=True))
    if c is None:
        raise HTTPException(409, 'El área todavía no tiene configuración de requerimientos.')
    if c.solo_usuarios_area == solo_usuarios_area:
        return dict(id=c.id, solo_usuarios_area=c.solo_usuarios_area, sin_cambio=True)
    c.solo_usuarios_area = solo_usuarios_area; db.flush()
    _auditar(db, actor, 'POLITICA_ALCANCE_REQUERIMIENTOS', 'AREA_REQUERIMIENTO', c.id, area=a.codigo, configuracion=c.codigo,
             antes='SOLO_USUARIOS_AREA' if not solo_usuarios_area else 'TODOS_CON_PERMISO',
             despues='SOLO_USUARIOS_AREA' if solo_usuarios_area else 'TODOS_CON_PERMISO', motivo=motivo)
    return dict(id=c.id, solo_usuarios_area=solo_usuarios_area)


def _objetivo(db, actor, objetivo_id, otorgar):
    if objetivo_id == actor.id:
        raise HTTPException(403, 'No puedes cambiar las excepciones de tu propia cuenta.')
    u = db.scalar(select(Usuario).where(Usuario.id == objetivo_id, Usuario.tenant_id == actor.tenant_id)
                  .with_for_update().execution_options(populate_existing=True))
    if u is None:
        raise HTTPException(404, 'Usuario no encontrado.')
    if otorgar and ((u.rol or '').upper() == 'PROVEEDOR' or u.proveedor_id is not None):
        raise HTTPException(409, 'Las cuentas de proveedor no registran requerimientos.')
    if otorgar and not u.activo:
        raise HTTPException(409, 'La cuenta está inactiva.')
    return u


def _concesion(db, u):
    permiso_id = db.scalar(select(Permiso.id).where(Permiso.codigo == PERMISO, Permiso.activo.is_(True)))
    if permiso_id is None:
        raise HTTPException(409, 'El permiso de excepción no está instalado en esta organización.')
    g = db.scalar(select(AsignacionPermiso).where(AsignacionPermiso.usuario_id == u.id, AsignacionPermiso.permiso_id == permiso_id)
                  .with_for_update().execution_options(populate_existing=True))
    if g is not None and g.scope_mode != 'RESTRICTED':
        # Nunca la crea este servicio; si existiera, se revisa en Roles y permisos en lugar de mezclar alcances.
        raise HTTPException(409, 'La cuenta tiene este permiso sin restricción de alcance: revísalo en Roles y permisos.')
    return permiso_id, g


def _alcance_de(g, tipo, clave, db):
    return None if g is None else db.scalar(select(AlcancePermiso).where(AlcancePermiso.asignacion_permiso_id == g.id,
                                                                         AlcancePermiso.tipo_recurso == tipo, AlcancePermiso.recurso_clave == clave))


def otorgar_excepcion(db, usuario_id, area_id, objetivo_id, toda_la_empresa, motivo):
    actor = _autorizar(db, usuario_id); motivo = _motivo(motivo)
    u = _objetivo(db, actor, objetivo_id, otorgar=True)
    a = _area(db, actor, area_id, bloqueo=True)
    if not a.activo:
        raise HTTPException(409, 'El área está inactiva.')
    tipo, clave = ('tenant', str(actor.tenant_id)) if toda_la_empresa else ('area', str(a.id))
    permiso_id, g = _concesion(db, u)
    if g is not None and g.activo and _alcance_de(g, tipo, clave, db) is not None:
        return dict(usuario_id=u.id, sin_cambio=True)  # Reintento: ya concedida con ese alcance.
    if g is None:
        g = AsignacionPermiso(permiso_id=permiso_id, usuario_id=u.id, scope_mode='RESTRICTED', activo=True, otorgado_por_usuario_id=actor.id)
        db.add(g); db.flush()
    elif not g.activo:
        g.activo = True; g.otorgado_por_usuario_id = actor.id
    if _alcance_de(g, tipo, clave, db) is None:
        db.add(AlcancePermiso(asignacion_permiso_id=g.id, permiso_id=permiso_id, tipo_recurso=tipo, recurso_clave=clave))
    db.flush()
    _auditar(db, actor, 'OTORGAR_EXCEPCION_REQUERIMIENTOS', 'USUARIO', u.id, usuario=u.username, permiso=PERMISO,
             alcance='EMPRESA' if toda_la_empresa else a.codigo, desde_area=a.codigo, motivo=motivo)
    return dict(usuario_id=u.id, alcance='EMPRESA' if toda_la_empresa else 'AREA')


def revocar_excepcion(db, usuario_id, area_id, objetivo_id, toda_la_empresa, motivo):
    """Quita solo el alcance indicado; sin alcances, la concesión queda inactiva (no se borra) y su historia sigue en auditoría."""
    actor = _autorizar(db, usuario_id); motivo = _motivo(motivo)
    u = _objetivo(db, actor, objetivo_id, otorgar=False)
    a = _area(db, actor, area_id, bloqueo=True)
    tipo, clave = ('tenant', str(actor.tenant_id)) if toda_la_empresa else ('area', str(a.id))
    _, g = _concesion(db, u)
    s = _alcance_de(g, tipo, clave, db)
    if s is None:
        return dict(usuario_id=u.id, sin_cambio=True)  # Reintento: ya revocada.
    db.delete(s); db.flush()
    if not db.scalar(select(func.count()).select_from(AlcancePermiso).where(AlcancePermiso.asignacion_permiso_id == g.id)):
        g.activo = False; db.flush()
    _auditar(db, actor, 'REVOCAR_EXCEPCION_REQUERIMIENTOS', 'USUARIO', u.id, usuario=u.username, permiso=PERMISO,
             alcance='EMPRESA' if toda_la_empresa else a.codigo, desde_area=a.codigo, concesion_activa=g.activo, motivo=motivo)
    return dict(usuario_id=u.id, concesion_activa=g.activo)
