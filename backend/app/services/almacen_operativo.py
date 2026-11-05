"""Qué función cumple cada almacén de una organización, sin depender de su código.

El rol lo asigna la organización en Almacenes. Un almacén sin rol conserva el sentido de su código histórico,
así los registros anteriores no se alteran. No crea almacenes: si falta el rol, responde un error de configuración.
"""
from fastapi import HTTPException
from sqlalchemy import and_, or_, select
from app.models.almacen import Almacen

ROLES = {'PRINCIPAL': 'almacén principal', 'EPP': 'inventario de EPP', 'BOTIQUIN': 'inventario de botiquines', 'KIT': 'inventario de kits antiderrame', 'HSE_GENERAL': 'inventario HSE general'}
ROLES_HSE = frozenset({'EPP', 'BOTIQUIN', 'KIT', 'HSE_GENERAL'})
LEGADO = {'ALM-001': 'PRINCIPAL', 'HSE-EPP': 'EPP', 'HSE-BOT': 'BOTIQUIN', 'HSE-KIT': 'KIT', 'HSE-GEN': 'HSE_GENERAL'}
CODIGO_LEGADO = {v: k for k, v in LEGADO.items()}


SIN_FUNCION = 'SIN_FUNCION'


def rol_almacen(almacen):
    if almacen.rol_operativo == SIN_FUNCION:
        return None
    return almacen.rol_operativo or LEGADO.get((almacen.codigo or '').strip().upper())


def valor_sin_funcion(codigo):
    # NULL con código histórico significa "como siempre": quitar la función a ese almacén debe quedar explícito.
    return SIN_FUNCION if (codigo or '').strip().upper() in LEGADO else None


def filtro_roles(roles):
    """Condición para consultas ya acotadas a la organización por su sesión."""
    roles = {roles} if isinstance(roles, str) else set(roles)
    return or_(Almacen.rol_operativo.in_(roles), and_(Almacen.rol_operativo.is_(None), Almacen.codigo.in_([CODIGO_LEGADO[r] for r in roles])))


def error_configuracion(rol):
    return HTTPException(409, f'La empresa no tiene configurado el {ROLES[rol]}. Asígnalo en Maestros > Almacenes antes de continuar.')


def almacen_por_rol(db, rol, *, bloquear=False):
    """El rol explícito manda sobre el código histórico."""
    stmt = select(Almacen).where(filtro_roles(rol)).order_by(Almacen.rol_operativo.is_(None), Almacen.id)
    return db.scalars(stmt.with_for_update() if bloquear else stmt).first()


def codigo_rol(db, rol):
    almacen = almacen_por_rol(db, rol)
    if almacen is None:
        raise error_configuracion(rol)
    return almacen.codigo


def rol_de_codigo(db, codigo):
    almacen = db.scalar(select(Almacen).where(Almacen.codigo == (codigo or '').strip().upper()))
    return rol_almacen(almacen) if almacen is not None else LEGADO.get((codigo or '').strip().upper())


ROLES_POR_ROL_USUARIO = {'ALMACEN': {'PRINCIPAL'}, 'HSE': set(ROLES_HSE)}


def codigos_habilitados(db, rol_usuario, *, solo_lectura=False):
    """Códigos reales de esta organización que el rol puede operar. Sin función asignada, un almacén no opera."""
    rol = rol_usuario.strip().upper()
    filas = db.scalars(select(Almacen)).all()
    if rol == 'ADMIN' or (solo_lectura and rol == 'CONSULTA'):
        return {a.codigo for a in filas if rol_almacen(a)}
    return {a.codigo for a in filas if rol_almacen(a) in ROLES_POR_ROL_USUARIO.get(rol, set())}


def sincronizar_lectura_stock(ejecutor, tenant_id):
    """Solo organizaciones instaladas con módulos separados: stock.ver por almacén según rol y función, en las tablas de permisos de siempre.
    Sin commit e idempotente. Solo añade; CONSULTA y PROVEEDOR no reciben nada. Una organización anterior conserva sus concesiones tal como están."""
    from sqlalchemy import text
    x = lambda q, **k: ejecutor.execute(text(q), k)
    if not x("""SELECT EXISTS(SELECT 1 FROM tenant_modulos tm JOIN modulos m ON m.id=tm.modulo_id
        WHERE tm.tenant_id=:t AND tm.habilitado AND m.codigo='modulos_separados')""", t=tenant_id).scalar():
        return 0
    permiso = x("SELECT id FROM permisos WHERE codigo='stock.ver' AND activo").scalar_one()
    almacenes = x('SELECT id,codigo,rol_operativo FROM almacenes WHERE tenant_id=:t', t=tenant_id).all()
    nuevos = 0
    for usuario, rol in x("SELECT id,rol FROM usuarios WHERE tenant_id=:t AND activo AND rol IN ('ADMIN','ALMACEN','HSE')", t=tenant_id).all():
        for almacen, codigo, propio in almacenes:
            funcion = propio or LEGADO.get(codigo)
            if rol != 'ADMIN' and funcion not in ROLES_POR_ROL_USUARIO[rol]:
                continue
            asignacion = x('SELECT id FROM asignaciones_permiso WHERE usuario_id=:u AND permiso_id=:p', u=usuario, p=permiso).scalar()
            if asignacion is None:
                asignacion = x("INSERT INTO asignaciones_permiso(usuario_id,permiso_id,scope_mode,activo) VALUES(:u,:p,'RESTRICTED',TRUE) RETURNING id", u=usuario, p=permiso).scalar_one()
            if not x("SELECT EXISTS(SELECT 1 FROM alcances_permiso WHERE asignacion_permiso_id=:a AND tipo_recurso='almacen' AND recurso_clave=:k)", a=asignacion, k=str(almacen)).scalar():
                x("INSERT INTO alcances_permiso(asignacion_permiso_id,permiso_id,tipo_recurso,recurso_clave) VALUES(:a,:p,'almacen',:k)", a=asignacion, p=permiso, k=str(almacen))
                x("INSERT INTO auditoria(tenant_id,usuario_id,accion,entidad,entidad_id,detalle,fecha_hora) VALUES(:t,:u,'CONCEDER_LECTURA_STOCK_POR_ROL','ALMACEN',:al,:d,now())", t=tenant_id, u=usuario, al=almacen, d=f'Rol {rol}, almacén {codigo}')
                nuevos += 1
    return nuevos
