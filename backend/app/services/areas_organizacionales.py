"""UAT-010: Áreas de la empresa sobre el maestro existente areas_organizacionales. Sin motor de permisos nuevo.

- Ver exige areas.ver (o areas.gestionar) con alcance de la organización; gestionar exige rol ADMIN y areas.gestionar.
- Pertenecer a un área no otorga permisos: el motor (evaluar_permiso) no lee el área salvo para bloquear sesiones de áreas inactivas.
- Nada se asigna por coincidencia de texto: trabajadores, usuarios y configuraciones se vinculan solo por elección expresa.
- Desactivar se bloquea con usuarios activos, trabajadores activos, subáreas o subunidades activas y requerimientos pendientes; se
  comprueba con el área bloqueada (FOR UPDATE) en la misma transacción que el cambio. El historial no se toca.
- La organización sale siempre de la sesión verificada; cada consulta filtra además por tenant_id.
"""
import re

from fastapi import HTTPException
from sqlalchemy import func, or_, select, text
from sqlalchemy.exc import IntegrityError

from app.models.almacen import Almacen
from app.models.authorization import AreaOrganizacional
from app.models.cargo import Cargo
from app.models.organizacion import SubunidadOrganizacional, UsuarioSubunidad
from app.models.proyecto import Proyecto
from app.models.requerimiento import AreaRequerimiento, AreaRequerimientoAlmacen, CatalogoRequerimientoProducto, Requerimiento
from app.models.trabajador import Trabajador
from app.models.usuario import Usuario
from app.models.usuario_proyecto import UsuarioProyecto
from app.services import areas_requerimiento
from app.services.auditoria import registrar_auditoria
from app.services.onboarding_autorizacion import resolver_tenant
from app.services.permission import evaluar_permiso, resolver_rol_efectivo
from app.services.proyecto_scope import contexto_operativo_verificado, modulo_empresarial_habilitado

INICIAL, TECNICA = 'INICIAL', 'TECNICA'
# Áreas que crea la instalación: sus códigos son fijos y no se pueden volver a usar.
SISTEMA = {'ADMINISTRACION': INICIAL, 'PROVEEDORES_EXTERNOS': TECNICA}
CODIGO = re.compile(r'[A-Z0-9][A-Z0-9_-]{1,49}')
# Estados que todavía no cierran el requerimiento: impiden desactivar el área dueña de su configuración.
PENDIENTES = ('BORRADOR', 'ENVIADO', 'EN_COTIZACION', 'PENDIENTE_APROBACION', 'APROBADO_PAGO', 'PAGADO', 'COMPRA_REGISTRADA', 'OBSERVADO')
MAX_NIVELES = 5


# ---------------------------------------------------------------- autorización
def _permitido(db, actor, codigo):
    return evaluar_permiso(db, actor, codigo, recurso_tipo='tenant', recurso_clave=actor.tenant_id,
                           resolver_tenant_recurso=resolver_tenant).permitido


def capacidades_de(db, actor):
    rol = resolver_rol_efectivo(db, actor)
    if rol == 'PROVEEDOR' or not modulo_empresarial_habilitado(db, actor.tenant_id):
        return dict(ver=False, gestionar=False, configurar_requerimientos=False)
    gestionar = rol == 'ADMIN' and _permitido(db, actor, 'areas.gestionar')
    return dict(ver=gestionar or _permitido(db, actor, 'areas.ver'), gestionar=gestionar,
                configurar_requerimientos=areas_requerimiento.puede_gestionar(db, actor))


def _autorizar(db, usuario_id, *, gestionar=False):
    actor = contexto_operativo_verificado(db, usuario_id)
    caps = capacidades_de(db, actor)
    if not caps['gestionar' if gestionar else 'ver']:
        raise HTTPException(403, 'No tienes permiso para administrar las áreas de la empresa.' if gestionar
                            else 'No tienes permiso para consultar las áreas de la empresa.')
    return actor, caps


def capacidades(db, usuario_id):
    return capacidades_de(db, contexto_operativo_verificado(db, usuario_id))


# ---------------------------------------------------------------- utilidades
def _area(db, actor, area_id, bloqueo=None):
    q = select(AreaOrganizacional).where(AreaOrganizacional.id == area_id, AreaOrganizacional.tenant_id == actor.tenant_id)
    if bloqueo == 'update':
        q = q.with_for_update()
    elif bloqueo == 'share':
        q = q.with_for_update(read=True)
    fila = db.scalar(q)
    if fila is None:
        raise HTTPException(404, 'Área no encontrada.')
    return fila


def _auditar(db, actor, accion, entidad_id, detalle, entidad='AREA_ORGANIZACIONAL'):
    registrar_auditoria(db=db, usuario_id=actor.id, accion=accion, entidad=entidad, entidad_id=entidad_id, detalle=detalle)


def _texto(valor, maximo):
    limpio = ' '.join((valor or '').split())
    return limpio[:maximo] or None


def _ocultar(documento):
    d = (documento or '').strip()
    return None if not d else d if len(d) <= 3 else d[0] + '•' * (len(d) - 3) + d[-2:]


def _bloquear_jerarquia(db, actor):
    db.execute(text("SELECT pg_advisory_xact_lock(hashtextextended('AREA_JERARQUIA:' || :t, 0))"), {'t': str(actor.tenant_id)})


def _superiores(db, actor):
    return dict(db.execute(select(AreaOrganizacional.id, AreaOrganizacional.area_superior_id)
                           .where(AreaOrganizacional.tenant_id == actor.tenant_id)).all())


def _nivel(padres, area_id):
    nivel, actual = 0, padres.get(area_id)
    while actual is not None and nivel <= MAX_NIVELES:
        nivel, actual = nivel + 1, padres.get(actual)
    return nivel


def _validar_superior(db, actor, superior_id, area_id=None):
    if superior_id is None:
        return None
    _bloquear_jerarquia(db, actor)
    superior = _area(db, actor, superior_id, 'share')
    if SISTEMA.get(superior.codigo) == TECNICA:
        raise HTTPException(409, 'El área técnica de proveedores no puede tener subáreas.')
    if not superior.activo:
        raise HTTPException(409, 'El área superior está inactiva. Elige un área activa.')
    padres = _superiores(db, actor); actual = superior.id
    while actual is not None:
        if actual == area_id:
            raise HTTPException(409, 'Esa área superior depende de esta misma área: se formaría un ciclo.')
        actual = padres.get(actual)
    if _nivel(padres, superior.id) + 1 >= MAX_NIVELES:
        raise HTTPException(409, f'La jerarquía admite como máximo {MAX_NIVELES} niveles.')
    return superior


def _validar_responsable(db, actor, trabajador_id):
    if trabajador_id is None:
        return None
    t = db.scalar(select(Trabajador).where(Trabajador.id == trabajador_id, Trabajador.tenant_id == actor.tenant_id))
    if t is None or not t.activo:
        raise HTTPException(409, 'El responsable debe ser un trabajador activo de la empresa.')
    return t


def _configuraciones(db, actor):
    """Resumen de cada configuración de requerimientos: almacenes activos, requerimientos y pendientes."""
    almacenes = dict(db.execute(select(AreaRequerimientoAlmacen.area_requerimiento_id, func.count())
                                .join(AreaRequerimiento, AreaRequerimiento.id == AreaRequerimientoAlmacen.area_requerimiento_id)
                                .where(AreaRequerimiento.tenant_id == actor.tenant_id, AreaRequerimientoAlmacen.activo.is_(True))
                                .group_by(AreaRequerimientoAlmacen.area_requerimiento_id)).all())
    totales = {k: (int(t), int(p or 0)) for k, t, p in db.execute(
        select(Requerimiento.area_requerimiento_id, func.count(), func.count().filter(Requerimiento.estado_actual.in_(PENDIENTES)))
        .where(Requerimiento.tenant_id == actor.tenant_id).group_by(Requerimiento.area_requerimiento_id)).all()}
    salida = {}
    for c in db.scalars(select(AreaRequerimiento).where(AreaRequerimiento.tenant_id == actor.tenant_id).order_by(AreaRequerimiento.codigo)).all():
        total, pend = totales.get(c.id, (0, 0))
        salida[c.id] = dict(id=c.id, codigo=c.codigo, nombre=c.nombre, habilitada=c.habilitada, area_organizacional_id=c.area_organizacional_id,
                            almacenes=int(almacenes.get(c.id, 0)), total=total, pendientes=pend, solo_usuarios_area=c.solo_usuarios_area)
    return salida


def _conteos(db, actor, modelo, columna):
    return dict(db.execute(select(columna, func.count()).where(modelo.tenant_id == actor.tenant_id, modelo.activo.is_(True), columna.is_not(None))
                           .group_by(columna)).all())


def _orden_jerarquico(areas):
    hijos = {}
    for a in areas:
        hijos.setdefault(a.area_superior_id, []).append(a)
    ids = {a.id for a in areas}; salida = []
    def visitar(padre, nivel):
        for a in sorted(hijos.get(padre, []), key=lambda x: (x.nombre.lower(), x.id)):
            salida.append((a, nivel)); visitar(a.id, nivel + 1)
    visitar(None, 0)
    # Defensa: un superior fuera del conjunto (no debería ocurrir) no oculta el área.
    for a in areas:
        if a.area_superior_id is not None and a.area_superior_id not in ids:
            salida.append((a, 0))
    return salida


def _item(a, nivel, nombres, responsables, trab, usu, subareas, config):
    return dict(id=a.id, codigo=a.codigo, nombre=a.nombre, descripcion=a.descripcion, activo=a.activo, sistema=SISTEMA.get(a.codigo),
                nivel=nivel, area_superior=None if a.area_superior_id is None else dict(id=a.area_superior_id, nombre=nombres.get(a.area_superior_id)),
                responsable=None if a.responsable_trabajador_id is None else dict(id=a.responsable_trabajador_id, nombre=responsables.get(a.responsable_trabajador_id)),
                trabajadores=int(trab.get(a.id, 0)), usuarios=int(usu.get(a.id, 0)), subareas_activas=int(subareas.get(a.id, 0)), configuracion=config)


# ---------------------------------------------------------------- consultas
def listar(db, usuario_id):
    actor, caps = _autorizar(db, usuario_id)
    areas = db.scalars(select(AreaOrganizacional).where(AreaOrganizacional.tenant_id == actor.tenant_id)).all()
    nombres = {a.id: a.nombre for a in areas}
    responsables = dict(db.execute(select(Trabajador.id, Trabajador.nombre_completo).where(
        Trabajador.tenant_id == actor.tenant_id, Trabajador.id.in_([a.responsable_trabajador_id for a in areas if a.responsable_trabajador_id]))).all())
    trab = _conteos(db, actor, Trabajador, Trabajador.area_organizacional_id)
    usu = _conteos(db, actor, Usuario, Usuario.area_organizacional_id)
    subareas = _conteos(db, actor, AreaOrganizacional, AreaOrganizacional.area_superior_id)
    configs = _configuraciones(db, actor); por_area = {c['area_organizacional_id']: c for c in configs.values() if c['area_organizacional_id']}
    filas = [_item(a, n, nombres, responsables, trab, usu, subareas, por_area.get(a.id)) for a, n in _orden_jerarquico(areas)]
    visibles = [f for f in filas if f['sistema'] != TECNICA]
    piden = [f for f in visibles if f['activo'] and f['configuracion'] and f['configuracion']['habilitada']]
    sin_area = [c for c in configs.values() if c['area_organizacional_id'] is None]
    indicadores = dict(
        areas_activas=sum(f['activo'] for f in visibles), areas_total=len(visibles),
        trabajadores_sin_area=int(db.scalar(select(func.count()).select_from(Trabajador).where(
            Trabajador.tenant_id == actor.tenant_id, Trabajador.activo.is_(True), Trabajador.area_organizacional_id.is_(None))) or 0),
        areas_con_requerimientos=len(piden), almacenes_asociados=sum(f['configuracion']['almacenes'] for f in piden),
        requerimientos_pendientes=sum(f['configuracion']['pendientes'] for f in piden),
        configuraciones_sin_area=len(sin_area), codigos_sin_area=[c['codigo'] for c in sin_area])
    return dict(areas=filas, indicadores=indicadores, capacidades=caps)


def detalle(db, usuario_id, area_id):
    actor, caps = _autorizar(db, usuario_id)
    a = _area(db, actor, area_id)
    listado = {f['id']: f for f in listar(db, usuario_id)['areas']}
    salida = dict(listado[a.id])
    trabajadores = db.execute(select(Trabajador, Cargo.nombre).outerjoin(Cargo, Cargo.id == Trabajador.cargo_id)
                              .where(Trabajador.tenant_id == actor.tenant_id, Trabajador.area_organizacional_id == a.id)
                              .order_by(Trabajador.activo.desc(), Trabajador.nombre_completo)).all()
    salida['personas_trabajadores'] = [dict(id=t.id, nombre=t.nombre_completo, documento=_ocultar(t.documento), cargo=cargo, activo=t.activo,
                                            responsable=t.id == a.responsable_trabajador_id) for t, cargo in trabajadores]
    proyectos = dict(db.execute(select(UsuarioProyecto.usuario_id, func.count()).where(UsuarioProyecto.tenant_id == actor.tenant_id,
                                UsuarioProyecto.activo.is_(True)).group_by(UsuarioProyecto.usuario_id)).all())
    usuarios = db.scalars(select(Usuario).where(Usuario.tenant_id == actor.tenant_id, Usuario.area_organizacional_id == a.id)
                          .order_by(Usuario.activo.desc(), Usuario.nombre)).all()
    salida['personas_usuarios'] = [dict(id=u.id, username=u.username, nombre=u.nombre, rol=u.rol, activo=u.activo, propio=u.id == actor.id,
                                        proyectos=int(proyectos.get(u.id, 0))) for u in usuarios]
    config = salida['configuracion']
    if config:
        filas = db.execute(select(AreaRequerimientoAlmacen, Almacen).join(Almacen, Almacen.id == AreaRequerimientoAlmacen.almacen_id)
                           .where(AreaRequerimientoAlmacen.area_requerimiento_id == config['id'], Almacen.tenant_id == actor.tenant_id)
                           .order_by(AreaRequerimientoAlmacen.activo.desc(), Almacen.codigo)).all()
        conteo = dict(db.execute(select(CatalogoRequerimientoProducto.almacen_id, func.count()).where(
            CatalogoRequerimientoProducto.area_requerimiento_id == config['id'], CatalogoRequerimientoProducto.activo.is_(True))
            .group_by(CatalogoRequerimientoProducto.almacen_id)).all())
        config['detalle_almacenes'] = [dict(almacen_id=alm.id, codigo=alm.codigo, nombre=alm.nombre, activo=x.activo, almacen_activo=alm.activo,
                                            catalogo_abierto=x.catalogo_abierto, productos=int(conteo.get(alm.id, 0))) for x, alm in filas]
        # UAT-010B: por defecto, cualquier usuario con requerimientos.crear (comportamiento histórico). «Solo usuarios de esta área» lo
        # decide y lo aplica alcance_requerimientos; este módulo solo lo muestra y nunca escribe concesiones.
        from app.services import alcance_requerimientos
        config['quien_puede_pedir'] = 'SOLO_USUARIOS_AREA' if config['solo_usuarios_area'] else 'TODOS_CON_PERMISO'
        config['excepciones'] = alcance_requerimientos.excepciones(db, actor, a.id)
    salida['comprobacion'] = comprobar(db, actor, a) if a.activo else None
    salida['capacidades'] = caps
    return salida


def comprobar(db, actor, a):
    """Relaciones que impiden desactivar (BLOQUEA) y lo que se conserva (OK). Se vuelve a evaluar bajo bloqueo al desactivar."""
    usuarios = int(db.scalar(select(func.count()).select_from(Usuario).where(Usuario.tenant_id == actor.tenant_id,
                             Usuario.area_organizacional_id == a.id, Usuario.activo.is_(True))) or 0)
    trabajadores = int(db.scalar(select(func.count()).select_from(Trabajador).where(Trabajador.tenant_id == actor.tenant_id,
                                 Trabajador.area_organizacional_id == a.id, Trabajador.activo.is_(True))) or 0)
    inactivos = int(db.scalar(select(func.count()).select_from(Trabajador).where(Trabajador.tenant_id == actor.tenant_id,
                              Trabajador.area_organizacional_id == a.id, Trabajador.activo.is_(False))) or 0)
    subareas = db.scalars(select(AreaOrganizacional.nombre).where(AreaOrganizacional.tenant_id == actor.tenant_id,
                          AreaOrganizacional.area_superior_id == a.id, AreaOrganizacional.activo.is_(True)).order_by(AreaOrganizacional.nombre)).all()
    subunidades = int(db.scalar(select(func.count()).select_from(SubunidadOrganizacional).where(SubunidadOrganizacional.tenant_id == actor.tenant_id,
                                SubunidadOrganizacional.area_organizacional_id == a.id, SubunidadOrganizacional.activo.is_(True))) or 0)
    config = db.scalar(select(AreaRequerimiento).where(AreaRequerimiento.tenant_id == actor.tenant_id, AreaRequerimiento.area_organizacional_id == a.id))
    total = pendientes = almacenes = 0
    if config is not None:
        total = int(db.scalar(select(func.count()).select_from(Requerimiento).where(Requerimiento.area_requerimiento_id == config.id)) or 0)
        pendientes = int(db.scalar(select(func.count()).select_from(Requerimiento).where(Requerimiento.area_requerimiento_id == config.id,
                                   Requerimiento.estado_actual.in_(PENDIENTES))) or 0)
        almacenes = int(db.scalar(select(func.count()).select_from(AreaRequerimientoAlmacen).where(AreaRequerimientoAlmacen.area_requerimiento_id == config.id)) or 0)
    items = []
    def item(clave, bloquea, cantidad, texto):
        items.append(dict(clave=clave, estado='BLOQUEA' if bloquea else 'OK', cantidad=cantidad, texto=texto))
    if SISTEMA.get(a.codigo) == TECNICA:
        item('area_tecnica', True, 1, 'Área técnica de las cuentas de proveedor: no se puede desactivar.')
    item('usuarios', usuarios > 0, usuarios, 'Cámbialos de área desde Personas: si no, perderían el acceso al sistema.' if usuarios else 'Ningún usuario activo.')
    item('trabajadores', trabajadores > 0, trabajadores, 'Reasígnalos a otra área antes de desactivar.' if trabajadores else
         'Ningún trabajador activo.' + (f' {inactivos} inactivos conservan el área en su historial.' if inactivos else ''))
    item('subareas', bool(subareas), len(subareas), ('Desactiva o mueve primero: ' + ', '.join(subareas[:3]) + ('…' if len(subareas) > 3 else '') + '.') if subareas else 'Ninguna subárea activa.')
    if subunidades:
        item('subunidades', True, subunidades, 'Tiene subunidades organizacionales activas.')
    item('pendientes', pendientes > 0, pendientes, 'Atiéndelos, ciérralos o anúlalos antes.' if pendientes else 'Ningún requerimiento pendiente.')
    items.append(dict(clave='historial', estado='OK', cantidad=total,
                      texto=f'Se conservan sin cambios: {total} requerimientos y {almacenes} almacenes asociados. El área deja de ofrecerse para nuevos registros.'))
    return dict(puede=not any(i['estado'] == 'BLOQUEA' for i in items), comprobaciones=items)


def comprobacion(db, usuario_id, area_id):
    actor, _ = _autorizar(db, usuario_id, gestionar=True)
    return comprobar(db, actor, _area(db, actor, area_id))


def trabajadores_candidatos(db, usuario_id, buscar=None, alcance='sin_area', limite=100):
    actor, _ = _autorizar(db, usuario_id, gestionar=True)
    q = (select(Trabajador, Cargo.nombre, AreaOrganizacional.nombre).outerjoin(Cargo, Cargo.id == Trabajador.cargo_id)
         .outerjoin(AreaOrganizacional, (AreaOrganizacional.id == Trabajador.area_organizacional_id) & (AreaOrganizacional.tenant_id == actor.tenant_id))
         .where(Trabajador.tenant_id == actor.tenant_id, Trabajador.activo.is_(True)))
    if alcance == 'sin_area':
        q = q.where(Trabajador.area_organizacional_id.is_(None))
    termino = _texto(buscar, 100)
    if termino:
        patron = f'%{termino}%'
        q = q.where(or_(Trabajador.nombre_completo.ilike(patron), Trabajador.documento.ilike(patron), Cargo.nombre.ilike(patron)))
    filas = db.execute(q.order_by(Trabajador.nombre_completo, Trabajador.id).limit(limite)).all()
    conteo = lambda c: int(db.scalar(select(func.count()).select_from(Trabajador).where(Trabajador.tenant_id == actor.tenant_id, Trabajador.activo.is_(True), *c)) or 0)
    # «texto_anterior» es el campo libre histórico: solo referencia visual, nunca criterio de asignación.
    return dict(items=[dict(id=t.id, nombre=t.nombre_completo, documento=_ocultar(t.documento), cargo=cargo,
                            area=None if t.area_organizacional_id is None else dict(id=t.area_organizacional_id, nombre=area),
                            texto_anterior=_texto(t.area, 100)) for t, cargo, area in filas],
                sin_area=conteo([Trabajador.area_organizacional_id.is_(None)]), todos=conteo([]))


def configuraciones_sin_area(db, usuario_id):
    actor, _ = _autorizar(db, usuario_id)
    nombres = {}
    for area_id, codigo in db.execute(select(AreaRequerimientoAlmacen.area_requerimiento_id, Almacen.codigo).join(
            Almacen, Almacen.id == AreaRequerimientoAlmacen.almacen_id).where(Almacen.tenant_id == actor.tenant_id, AreaRequerimientoAlmacen.activo.is_(True))
            .order_by(Almacen.codigo)).all():
        nombres.setdefault(area_id, []).append(codigo)
    return [dict(c, almacenes_codigos=nombres.get(c['id'], [])) for c in _configuraciones(db, actor).values() if c['area_organizacional_id'] is None]


# ---------------------------------------------------------------- escritura
def crear(db, usuario_id, datos):
    actor, _ = _autorizar(db, usuario_id, gestionar=True)
    codigo = (datos.codigo or '').strip().upper(); nombre = _texto(datos.nombre, 150)
    if not CODIGO.fullmatch(codigo):
        raise HTTPException(422, 'El código admite de 2 a 50 letras mayúsculas, números, guion y guion bajo.')
    if codigo in SISTEMA:
        raise HTTPException(409, 'Ese código está reservado para un área del sistema.')
    if not nombre or len(nombre) < 2:
        raise HTTPException(422, 'El nombre debe tener al menos 2 caracteres.')
    existente = db.scalar(select(AreaOrganizacional.nombre).where(AreaOrganizacional.tenant_id == actor.tenant_id, AreaOrganizacional.codigo == codigo))
    if existente is not None:
        raise HTTPException(409, f'El código {codigo} ya pertenece a «{existente}». Usa otro código.')
    superior = _validar_superior(db, actor, datos.area_superior_id)
    responsable = _validar_responsable(db, actor, datos.responsable_trabajador_id)
    fila = AreaOrganizacional(tenant_id=actor.tenant_id, codigo=codigo, nombre=nombre, activo=True, descripcion=_texto(datos.descripcion, 500),
                              area_superior_id=superior.id if superior else None, responsable_trabajador_id=responsable.id if responsable else None)
    db.add(fila)
    try:
        db.flush()
    except IntegrityError:
        # Dos altas simultáneas con el mismo código: la restricción única decide y la segunda recibe un conflicto claro.
        raise HTTPException(409, f'El código {codigo} ya existe en tu empresa. Usa otro código.') from None
    _auditar(db, actor, 'CREAR_AREA', fila.id, f'{codigo}: {nombre}; superior={superior.codigo if superior else "-"}; '
             f'responsable={responsable.id if responsable else "-"}')
    return dict(id=fila.id)


def editar(db, usuario_id, area_id, datos):
    actor, _ = _autorizar(db, usuario_id, gestionar=True)
    a = _area(db, actor, area_id, 'update'); sistema = SISTEMA.get(a.codigo)
    if sistema == TECNICA:
        raise HTTPException(409, 'El área técnica de proveedores no se puede editar.')
    nombre = _texto(datos.nombre, 150)
    if not nombre or len(nombre) < 2:
        raise HTTPException(422, 'El nombre debe tener al menos 2 caracteres.')
    cambios = []
    if sistema == INICIAL and (datos.area_superior_id is not None or datos.responsable_trabajador_id != a.responsable_trabajador_id):
        raise HTTPException(409, 'En el área inicial del sistema solo se cambian el nombre y la descripción.')
    if datos.area_superior_id != a.area_superior_id:
        superior = _validar_superior(db, actor, datos.area_superior_id, a.id)
        cambios.append(f'superior {a.area_superior_id or "-"}→{superior.id if superior else "-"}'); a.area_superior_id = superior.id if superior else None
    if datos.responsable_trabajador_id != a.responsable_trabajador_id:
        responsable = _validar_responsable(db, actor, datos.responsable_trabajador_id)
        cambios.append(f'responsable {a.responsable_trabajador_id or "-"}→{responsable.id if responsable else "-"}')
        a.responsable_trabajador_id = responsable.id if responsable else None
    descripcion = _texto(datos.descripcion, 500)
    if nombre != a.nombre:
        cambios.append(f'nombre «{a.nombre}»→«{nombre}»'); a.nombre = nombre
    if descripcion != a.descripcion:
        cambios.append('descripción'); a.descripcion = descripcion
    if cambios:
        db.flush(); _auditar(db, actor, 'EDITAR_AREA', a.id, f'{a.codigo}: ' + '; '.join(cambios))
    return dict(id=a.id, cambios=len(cambios))


def cambiar_estado(db, usuario_id, area_id, activo, motivo):
    actor, _ = _autorizar(db, usuario_id, gestionar=True)
    a = _area(db, actor, area_id, 'update')
    if SISTEMA.get(a.codigo) == TECNICA:
        raise HTTPException(409, 'El área técnica de proveedores no se puede activar ni desactivar.')
    if activo == a.activo:
        return dict(id=a.id, activo=a.activo, sin_cambio=True)
    motivo = _texto(motivo, 300)
    if activo:
        if a.area_superior_id is not None and not _area(db, actor, a.area_superior_id, 'share').activo:
            raise HTTPException(409, 'Reactiva primero el área superior o quita la dependencia.')
        a.activo = True; db.flush()
        _auditar(db, actor, 'REACTIVAR_AREA', a.id, f'{a.codigo}; motivo={motivo or "-"}')
        return dict(id=a.id, activo=True)
    if not motivo or len(motivo) < 5:
        raise HTTPException(422, 'Indica el motivo de la desactivación (al menos 5 caracteres).')
    # La configuración vinculada se cierra primero (bloquea su fila) y después se cuentan los pendientes bajo el mismo bloqueo del área.
    config = db.scalar(select(AreaRequerimiento).where(AreaRequerimiento.tenant_id == actor.tenant_id,
                                                       AreaRequerimiento.area_organizacional_id == a.id).with_for_update())
    resultado = comprobar(db, actor, a)
    if not resultado['puede']:
        motivos = [f"{i['clave']} ({i['cantidad']})" for i in resultado['comprobaciones'] if i['estado'] == 'BLOQUEA']
        raise HTTPException(409, 'No se puede desactivar todavía. Bloquean: ' + ', '.join(motivos) + '.')
    a.activo = False
    if config is not None and config.habilitada:
        config.habilitada = False
        registrar_auditoria(db=db, usuario_id=actor.id, accion='EDITAR_AREA_REQUERIMIENTO', entidad='AREA_REQUERIMIENTO', entidad_id=config.id,
                            detalle=f'{config.nombre}; habilitada=False (área {a.codigo} desactivada)')
    db.flush()
    _auditar(db, actor, 'DESACTIVAR_AREA', a.id, f'{a.codigo}; motivo={motivo}')
    return dict(id=a.id, activo=False)


def asignar_trabajadores(db, usuario_id, area_id, trabajador_ids):
    actor, _ = _autorizar(db, usuario_id, gestionar=True)
    ids = list(dict.fromkeys(trabajador_ids))
    if not 1 <= len(ids) <= 200:
        raise HTTPException(422, 'Elige entre 1 y 200 trabajadores.')
    a = _area(db, actor, area_id, 'share')
    if SISTEMA.get(a.codigo) == TECNICA:
        raise HTTPException(409, 'El área técnica de proveedores no admite trabajadores.')
    if not a.activo:
        raise HTTPException(409, 'El área está inactiva: no admite nuevas personas.')
    filas = db.scalars(select(Trabajador).where(Trabajador.tenant_id == actor.tenant_id, Trabajador.id.in_(ids)).with_for_update()).all()
    if len(filas) != len(ids):
        raise HTTPException(404, 'Trabajador no encontrado.')
    if any(not t.activo for t in filas):
        raise HTTPException(409, 'Solo se asignan trabajadores activos. Los inactivos conservan su área para el historial.')
    anteriores = {x.id: x.codigo for x in db.scalars(select(AreaOrganizacional).where(AreaOrganizacional.tenant_id == actor.tenant_id,
                  AreaOrganizacional.id.in_({t.area_organizacional_id for t in filas if t.area_organizacional_id}))).all()}
    asignados = movidos = sin_cambio = 0
    for t in sorted(filas, key=lambda x: x.id):
        if t.area_organizacional_id == a.id:
            sin_cambio += 1; continue
        anterior = anteriores.get(t.area_organizacional_id)
        movidos += anterior is not None; asignados += anterior is None
        t.area_organizacional_id = a.id
        _auditar(db, actor, 'ASIGNAR_AREA_TRABAJADOR', t.id, f'{a.codigo}; anterior={anterior or "sin área"}', entidad='TRABAJADOR')
    db.flush()
    return dict(asignados=asignados, movidos=movidos, sin_cambio=sin_cambio)


def quitar_trabajador(db, usuario_id, area_id, trabajador_id):
    actor, _ = _autorizar(db, usuario_id, gestionar=True)
    a = _area(db, actor, area_id, 'share')
    t = db.scalar(select(Trabajador).where(Trabajador.tenant_id == actor.tenant_id, Trabajador.id == trabajador_id).with_for_update())
    if t is None or t.area_organizacional_id != a.id:
        raise HTTPException(404, 'El trabajador no pertenece a esta área.')
    if a.responsable_trabajador_id == t.id:
        raise HTTPException(409, 'Es el responsable del área: cambia primero el responsable.')
    t.area_organizacional_id = None; db.flush()
    _auditar(db, actor, 'QUITAR_AREA_TRABAJADOR', t.id, f'{a.codigo}', entidad='TRABAJADOR')
    return dict(id=t.id)


def cambiar_area_usuario(db, usuario_id, objetivo_id, area_id):
    actor, _ = _autorizar(db, usuario_id, gestionar=True)
    if objetivo_id == actor.id:
        raise HTTPException(403, 'No puedes cambiar el área de tu propia cuenta.')
    u = db.scalar(select(Usuario).where(Usuario.tenant_id == actor.tenant_id, Usuario.id == objetivo_id).with_for_update())
    if u is None:
        raise HTTPException(404, 'Usuario no encontrado.')
    if (u.rol or '').upper() == 'PROVEEDOR':
        raise HTTPException(409, 'Las cuentas de proveedor permanecen en su área técnica.')
    destino = _area(db, actor, area_id, 'share')
    if SISTEMA.get(destino.codigo) == TECNICA:
        raise HTTPException(409, 'El área técnica es solo para cuentas de proveedor.')
    if not destino.activo:
        raise HTTPException(409, 'El área de destino está inactiva.')
    if u.area_organizacional_id == destino.id:
        return dict(id=u.id, sin_cambio=True)
    if db.scalar(select(func.count()).select_from(UsuarioSubunidad).where(UsuarioSubunidad.tenant_id == actor.tenant_id,
                 UsuarioSubunidad.usuario_id == u.id)):
        raise HTTPException(409, 'La cuenta tiene subunidades asignadas en su área actual: retíralas antes de cambiarla de área.')
    anterior = db.scalar(select(AreaOrganizacional.codigo).where(AreaOrganizacional.id == u.area_organizacional_id,
                                                                 AreaOrganizacional.tenant_id == actor.tenant_id))
    u.area_organizacional_id = destino.id; db.flush()
    # Solo cambia la pertenencia: rol, proyectos, concesiones y alcances quedan intactos.
    _auditar(db, actor, 'CAMBIAR_AREA_USUARIO', u.id, f'{u.username}; {anterior}→{destino.codigo}', entidad='USUARIO')
    return dict(id=u.id, anterior=anterior, nueva=destino.codigo)


def _exigir_configurador(db, actor):
    if not areas_requerimiento.puede_gestionar(db, actor):
        raise HTTPException(403, 'Configurar requerimientos exige además el permiso de administración de almacenes.')


def _area_para_configuracion(db, actor, area_id):
    a = _area(db, actor, area_id, 'share')
    if SISTEMA.get(a.codigo) == TECNICA:
        raise HTTPException(409, 'El área técnica de proveedores no registra requerimientos.')
    if not a.activo:
        raise HTTPException(409, 'El área está inactiva.')
    if db.scalar(select(AreaRequerimiento.id).where(AreaRequerimiento.tenant_id == actor.tenant_id, AreaRequerimiento.area_organizacional_id == a.id)):
        raise HTTPException(409, 'El área ya tiene una configuración de requerimientos.')
    return a


def crear_configuracion(db, usuario_id, area_id, codigo):
    actor, _ = _autorizar(db, usuario_id, gestionar=True); _exigir_configurador(db, actor)
    a = _area_para_configuracion(db, actor, area_id); codigo = (codigo or '').strip().upper()
    if not re.fullmatch(r'[A-Z0-9][A-Z0-9_-]{0,29}', codigo):
        raise HTTPException(422, 'El código de la configuración admite hasta 30 letras, números, guion y guion bajo.')
    if db.scalar(select(AreaRequerimiento.id).where(AreaRequerimiento.tenant_id == actor.tenant_id, AreaRequerimiento.codigo == codigo)):
        raise HTTPException(409, 'Ya existe una configuración de requerimientos con ese código.')
    fila = AreaRequerimiento(tenant_id=actor.tenant_id, codigo=codigo, nombre=a.nombre[:120], habilitada=True, area_organizacional_id=a.id)
    db.add(fila)
    try:
        db.flush()
    except IntegrityError:
        raise HTTPException(409, 'El área ya tiene una configuración o el código está en uso.') from None
    registrar_auditoria(db=db, usuario_id=actor.id, accion='CREAR_AREA_REQUERIMIENTO', entidad='AREA_REQUERIMIENTO', entidad_id=fila.id,
                        detalle=f'{codigo}: {fila.nombre}; área {a.codigo}')
    _auditar(db, actor, 'VINCULAR_CONFIGURACION_AREA', a.id, f'{a.codigo} ← {codigo} (nueva)')
    return dict(id=fila.id)


def vincular_configuracion(db, usuario_id, area_id, configuracion_id):
    actor, _ = _autorizar(db, usuario_id, gestionar=True); _exigir_configurador(db, actor)
    a = _area_para_configuracion(db, actor, area_id)
    c = db.scalar(select(AreaRequerimiento).where(AreaRequerimiento.tenant_id == actor.tenant_id, AreaRequerimiento.id == configuracion_id).with_for_update())
    if c is None:
        raise HTTPException(404, 'Configuración no encontrada.')
    if c.area_organizacional_id is not None:
        raise HTTPException(409, 'Esa configuración ya pertenece a otra área.')
    c.area_organizacional_id = a.id
    try:
        db.flush()
    except IntegrityError:
        raise HTTPException(409, 'El área ya tiene una configuración de requerimientos.') from None
    # Almacenes, catálogos, requerimientos históricos y quién puede pedir quedan exactamente como estaban.
    _auditar(db, actor, 'VINCULAR_CONFIGURACION_AREA', a.id, f'{a.codigo} ← {c.codigo} (existente)')
    return dict(id=c.id)


# ---------------------------------------------------------------- permisos efectivos (solo lectura)
def permisos_efectivos(db, usuario_id, objetivo_id):
    actor, _ = _autorizar(db, usuario_id)
    u = db.scalar(select(Usuario).where(Usuario.tenant_id == actor.tenant_id, Usuario.id == objetivo_id))
    if u is None:
        raise HTTPException(404, 'Usuario no encontrado.')
    try:
        rol = resolver_rol_efectivo(db, u); bloqueo = None
    except ValueError as exc:
        rol, bloqueo = (u.rol or '').upper(), str(exc)
    area = db.scalar(select(AreaOrganizacional).where(AreaOrganizacional.id == u.area_organizacional_id, AreaOrganizacional.tenant_id == actor.tenant_id))
    concesiones = db.execute(text("""
        SELECT p.codigo, p.descripcion, CASE WHEN a.rol_id IS NOT NULL THEN 'ROL' ELSE 'PERSONAL' END, a.scope_mode,
               coalesce(array_agg(s.tipo_recurso || ':' || s.recurso_clave ORDER BY s.tipo_recurso, s.recurso_clave)
                        FILTER (WHERE s.tipo_recurso IS NOT NULL), '{}'), og.username
        FROM asignaciones_permiso a JOIN permisos p ON p.id = a.permiso_id AND p.activo
        LEFT JOIN alcances_permiso s ON s.asignacion_permiso_id = a.id
        LEFT JOIN usuarios og ON og.id = a.otorgado_por_usuario_id AND og.tenant_id = :t
        WHERE a.activo AND (a.usuario_id = :u OR a.rol_id = :r)
        GROUP BY p.codigo, p.descripcion, a.rol_id, a.scope_mode, og.username ORDER BY p.codigo"""),
        {'u': u.id, 'r': u.rol_id, 't': actor.tenant_id}).all()
    almacenes = dict(db.execute(select(Almacen.id, Almacen.codigo).where(Almacen.tenant_id == actor.tenant_id)).all())
    def nombre_alcance(valor):
        tipo, clave = valor.split(':', 1)
        if tipo == 'tenant':
            return 'Toda la empresa' if clave == str(actor.tenant_id) else 'Otra organización (sin efecto)'
        if tipo == 'almacen' and clave.isdigit():
            return almacenes.get(int(clave), 'Almacén de otra organización (sin efecto)')
        return f'{tipo} {clave}'
    permisos = {}
    for codigo, descripcion, fuente, modo, alcances, otorgado in concesiones:
        p = permisos.setdefault(codigo, dict(codigo=codigo, descripcion=descripcion, fuentes=[], alcances=[], otorgado_por=None))
        p['fuentes'] = sorted(set(p['fuentes']) | {fuente})
        if modo == 'RESTRICTED':
            p['alcances'] += [nombre_alcance(x) for x in alcances]
        if fuente == 'PERSONAL' and otorgado:
            p['otorgado_por'] = otorgado
    # El resultado lo decide el motor actual (evaluar_permiso), no esta vista: con una cuenta o un área inactiva todo queda denegado.
    for codigo, p in permisos.items():
        decision = evaluar_permiso(db, u, codigo, recurso_tipo='tenant', recurso_clave=u.tenant_id, resolver_tenant_recurso=resolver_tenant)
        p['toda_la_empresa'] = decision.permitido
        p['efectivo'] = decision.permitido or (bloqueo is None and bool(p['alcances']))
    if rol == 'ADMIN':
        proyectos = ['Todos los proyectos (rol Administrador)']
    else:
        proyectos = db.scalars(select(Proyecto.nombre).join(UsuarioProyecto, UsuarioProyecto.proyecto_id == Proyecto.id).where(
            UsuarioProyecto.usuario_id == u.id, UsuarioProyecto.activo.is_(True), UsuarioProyecto.tenant_id == actor.tenant_id,
            Proyecto.tenant_id == actor.tenant_id).order_by(Proyecto.nombre)).all()
    lista = sorted(permisos.values(), key=lambda x: x['codigo'])
    return dict(usuario=dict(id=u.id, username=u.username, nombre=u.nombre, rol=rol, activo=u.activo,
                             area=None if area is None else dict(id=area.id, codigo=area.codigo, nombre=area.nombre, activo=area.activo)),
                bloqueo=bloqueo, permisos=lista, por_rol=sum('ROL' in p['fuentes'] for p in lista),
                personales=sum('PERSONAL' in p['fuentes'] for p in lista), permisos_por_area=0, proyectos=list(proyectos),
                aprobaciones=[p['codigo'] for p in lista if p['efectivo'] and 'aprobar' in p['codigo'].rsplit('.', 1)[-1]])
