from fastapi import HTTPException
from functools import wraps
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError, OperationalError
from sqlalchemy.orm import Session

from app.models.proyecto import Proyecto
from app.models.empresa_gestionada import EmpresaGestionada
from app.services.empresa_gestionada import empresa_para_proyecto
from app.models.usuario import Usuario
from app.services.permission import resolver_rol_efectivo
from app.services.proyecto_scope import obtener_proyecto_autorizado, contexto_operativo_verificado
from app.schemas.proyecto import ProyectoCrear
from app.services.auditoria import registrar_auditoria
from app.database.base import Base


def conflictos_jerarquia(funcion):
    @wraps(funcion)
    def ejecutar(*args, **kwargs):
        try:
            return funcion(*args, **kwargs)
        except IntegrityError as exc:
            if getattr(getattr(exc.orig, 'diag', None), 'constraint_name', '') in ('ck_proyectos_jerarquia', 'fk_proyectos_padre_tenant_empresa'):
                raise HTTPException(409, 'La relación cambió o no es válida. Actualiza el catálogo y revisa el proyecto principal, su empresa y estado.') from exc
            raise
        except OperationalError as exc:
            if getattr(exc.orig, 'sqlstate', None) in ('40001', '40P01'):
                raise HTTPException(409, 'Otro usuario está reorganizando estos proyectos. Actualiza y vuelve a intentar; no se guardaron cambios.') from exc
            raise
    return ejecutar


def validar_jerarquia(db, usuario, *, proyecto_id, tipo, padre_id, empresa_id, estado, validar_acceso_padre=True):
    """V1: principals and one level of independently authorized subprojects."""
    if tipo == 'PROYECTO':
        if padre_id is not None:
            raise HTTPException(422, 'Un proyecto principal no puede tener padre.')
    else:
        if padre_id is None or padre_id == proyecto_id:
            raise HTTPException(422, 'Selecciona un proyecto principal válido, distinto del propio proyecto.')
        if validar_acceso_padre:
            padre = obtener_proyecto_autorizado(db, usuario, resolver_rol_efectivo(db, usuario), padre_id, bloquear=True)
        else:
            # An unchanged historical parent does not confer or require access
            # to its resource. Lock and validate without exposing its metadata.
            padre = db.execute(select(Proyecto.__table__).where(Proyecto.__table__.c.id == padre_id, Proyecto.__table__.c.tenant_id == usuario.tenant_id).with_for_update()).first()
        if padre is None:
            raise HTTPException(404, 'Proyecto principal no disponible para tu acceso.')
        if padre.tipo != 'PROYECTO' or padre.padre_id is not None:
            raise HTTPException(422, 'Solo un proyecto principal puede tener torres, frentes o etapas. No se admiten ciclos.')
        if empresa_id is None or padre.empresa_id != empresa_id:
            raise HTTPException(422, 'El subproyecto debe pertenecer a la misma empresa responsable que su principal.')
        if estado == 'ACTIVO' and padre.estado != 'ACTIVO':
            raise HTTPException(409, 'Activa el proyecto principal antes de agregar o activar subproyectos.')
    if proyecto_id is not None:
        p = Proyecto.__table__.c
        hijos = db.scalar(select(p.id).where(p.tenant_id == usuario.tenant_id, p.padre_id == proyecto_id).limit(1))
        if hijos is not None and tipo != 'PROYECTO':
            raise HTTPException(409, 'Reorganiza los subproyectos antes de cambiar la clasificación del principal.')
        if estado != 'ACTIVO' and db.scalar(select(p.id).where(p.tenant_id == usuario.tenant_id, p.padre_id == proyecto_id, p.estado == 'ACTIVO').limit(1)) is not None:
            raise HTTPException(409, 'No puedes inactivar un principal con subproyectos activos. Inactívalos individualmente o reorganízalos primero.')


def validar_cambio_empresa(db, proyecto):
    """No transfer of a hierarchy or operational history. Assignments stay intact."""
    p = Proyecto.__table__.c
    if proyecto.padre_id is not None or db.scalar(select(p.id).where(p.padre_id == proyecto.id).limit(1)) is not None:
        raise HTTPException(409, 'No puedes cambiar la empresa de un proyecto vinculado a una jerarquía. Reorganiza primero sus relaciones.')
    for table in Base.metadata.tables.values():
        if table.name in ('proyectos', 'usuarios_proyectos'):
            continue
        for fk in table.foreign_keys:
            if fk.target_fullname == 'proyectos.id' and db.scalar(select(fk.parent).where(fk.parent == proyecto.id).limit(1)) is not None:
                raise HTTPException(409, 'No puedes cambiar la empresa: el proyecto tiene referencias operativas o históricas.')


@conflictos_jerarquia
def crear_proyecto(
    db: Session,
    *,
    datos: ProyectoCrear,
    usuario_id: int,
) -> Proyecto:
    usuario = contexto_operativo_verificado(db, usuario_id, permiso_codigo='proyectos.crear')
    resolver_rol_efectivo(db, usuario)
    nombre = " ".join(
        datos.nombre.strip().split()
    )

    existente = db.scalar(
        # Company-local duplicate check; a foreign name is not an oracle.
        select(Proyecto.__table__.c.id)
        .where(
            Proyecto.__table__.c.tenant_id == usuario.tenant_id,
            func.lower(
                Proyecto.__table__.c.nombre
            )
            == nombre.lower()
        )
        .limit(1)
    )

    if existente is not None:
        raise HTTPException(
            status_code=409,
            detail=(
                "Ya existe un proyecto "
                "con ese nombre."
            ),
        )

    # Legacy tenants may prepare the catalogue later; once present, new works
    # require an explicit active company. Never guess from supplier or tenant.
    if datos.empresa_id is not None:
        empresa_para_proyecto(db, usuario.tenant_id, datos.empresa_id)
    elif db.scalar(select(EmpresaGestionada.id).where(EmpresaGestionada.tenant_id == usuario.tenant_id).limit(1)) is not None:
        raise HTTPException(422, 'Selecciona la empresa responsable del proyecto.')
    validar_jerarquia(db, usuario, proyecto_id=None, tipo=datos.tipo, padre_id=datos.padre_id, empresa_id=datos.empresa_id, estado='ACTIVO')
    proyecto = Proyecto(
        tipo=datos.tipo,
        padre_id=datos.padre_id,
        empresa_id=datos.empresa_id,
        tenant_id=usuario.tenant_id,
        nombre=nombre,
        estado="ACTIVO",
        direccion=datos.direccion,
        ubigeo=datos.ubigeo,
    )

    db.add(proyecto)
    db.flush()

    registrar_auditoria(
        db=db,
        usuario_id=usuario_id,
        accion="CREAR_PROYECTO",
        entidad="PROYECTO",
        entidad_id=proyecto.id,
        detalle=(
            f"Proyecto {proyecto.nombre} creado; tipo={proyecto.tipo}; padre={proyecto.padre_id}; empresa={proyecto.empresa_id}."
        ),
    )

    db.flush()

    return proyecto


@conflictos_jerarquia
def cambiar_estado_proyecto(
    db: Session,
    *,
    proyecto_id: int,
    activo: bool,
    usuario_id: int,
) -> Proyecto:
    usuario = contexto_operativo_verificado(db, usuario_id, permiso_codigo='proyectos.estado.editar')
    proyecto = obtener_proyecto_autorizado(db, usuario, resolver_rol_efectivo(db, usuario), proyecto_id, bloquear=True)

    if proyecto is None:
        raise HTTPException(
            status_code=404,
            detail="Proyecto no encontrado.",
        )

    estado_nuevo = (
        "ACTIVO"
        if activo
        else "INACTIVO"
    )

    estado_anterior = (
        proyecto.estado.strip().upper()
    )

    if estado_anterior == estado_nuevo:
        return proyecto

    validar_jerarquia(db, usuario, proyecto_id=proyecto.id, tipo=proyecto.tipo, padre_id=proyecto.padre_id, empresa_id=proyecto.empresa_id, estado=estado_nuevo, validar_acceso_padre=False)
    proyecto.estado = estado_nuevo

    registrar_auditoria(
        db=db,
        usuario_id=usuario_id,
        accion=(
            "ACTIVAR_PROYECTO"
            if activo
            else "DESACTIVAR_PROYECTO"
        ),
        entidad="PROYECTO",
        entidad_id=proyecto.id,
        detalle=(
            f"Proyecto {proyecto.nombre}: "
            f"{estado_anterior} -> {estado_nuevo}"
        ),
    )

    db.flush()

    return proyecto



@conflictos_jerarquia
def renombrar_proyecto(
    db: Session,
    *,
    proyecto_id: int,
    nombre: str,
    usuario_id: int,
    empresa_id: int | None = None,
    tipo: str | None = None,
    padre_id: int | None = None,
    actualizar_padre: bool = False,
    ubicacion: dict | None = None,
) -> Proyecto:
    usuario = contexto_operativo_verificado(db, usuario_id, permiso_codigo='proyectos.editar')
    proyecto = obtener_proyecto_autorizado(db, usuario, resolver_rol_efectivo(db, usuario), proyecto_id, bloquear=True)

    if proyecto is None:
        raise HTTPException(
            status_code=404,
            detail="Proyecto no encontrado.",
        )

    nombre_nuevo = " ".join(
        nombre.strip().split()
    )

    duplicado = db.scalar(
        select(Proyecto.__table__.c.id)
        .where(
            Proyecto.__table__.c.tenant_id == usuario.tenant_id,
            func.lower(
                Proyecto.__table__.c.nombre
            )
            == nombre_nuevo.lower(),
            Proyecto.__table__.c.id != proyecto.id,
        )
        .limit(1)
    )

    if duplicado is not None:
        raise HTTPException(
            status_code=409,
            detail=(
                "Ya existe otro proyecto "
                "con ese nombre."
            ),
        )

    empresa_anterior = proyecto.empresa_id
    if empresa_id is not None and empresa_id != empresa_anterior:
        validar_cambio_empresa(db, proyecto)
        empresa_para_proyecto(db, usuario.tenant_id, empresa_id)
    tipo_anterior, padre_anterior = proyecto.tipo, proyecto.padre_id
    tipo_nuevo = tipo if tipo is not None else tipo_anterior
    padre_nuevo = padre_id if actualizar_padre else padre_anterior
    validar_jerarquia(db, usuario, proyecto_id=proyecto.id, tipo=tipo_nuevo, padre_id=padre_nuevo, empresa_id=empresa_id if empresa_id is not None else empresa_anterior, estado=proyecto.estado, validar_acceso_padre=padre_nuevo != padre_anterior)
    if empresa_id is not None:
        proyecto.empresa_id = empresa_id
    nombre_anterior = proyecto.nombre

    ubicacion_anterior = (proyecto.direccion, proyecto.ubigeo)
    ubicacion_nueva = (ubicacion['direccion'], ubicacion['ubigeo']) if ubicacion is not None else ubicacion_anterior
    if (
        nombre_anterior.strip()
        == nombre_nuevo and empresa_anterior == proyecto.empresa_id and tipo_anterior == tipo_nuevo and padre_anterior == padre_nuevo
        and ubicacion_anterior == ubicacion_nueva
    ):
        return proyecto

    proyecto.nombre = nombre_nuevo
    proyecto.tipo, proyecto.padre_id = tipo_nuevo, padre_nuevo
    proyecto.direccion, proyecto.ubigeo = ubicacion_nueva

    registrar_auditoria(
        db=db,
        usuario_id=usuario_id,
        accion="EDITAR_PROYECTO",
        entidad="PROYECTO",
        entidad_id=proyecto.id,
        detalle=(
            f"Proyecto renombrado: "
            f"{nombre_anterior} -> "
            f"{nombre_nuevo}; empresa {empresa_anterior} -> {proyecto.empresa_id}; tipo {tipo_anterior} -> {tipo_nuevo}; padre {padre_anterior} -> {padre_nuevo}; ubigeo {ubicacion_anterior[1]} -> {ubicacion_nueva[1]}"
        ),
    )

    db.flush()

    return proyecto


def ubicacion_efectiva(db: Session, proyecto: Proyecto) -> dict | None:
    """Own location, else the nearest ancestor's through the confirmed padre_id chain (same tenant). None if absent."""
    from app.services.ubigeo import describir
    nodo, vistos = proyecto, set()
    while nodo is not None and nodo.id not in vistos:
        vistos.add(nodo.id)
        if nodo.ubigeo is not None:
            return dict(direccion=nodo.direccion, ubigeo=nodo.ubigeo, ubicacion=describir(nodo.ubigeo),
                        origen_proyecto_id=nodo.id, heredada=nodo.id != proyecto.id)
        nodo = db.scalar(select(Proyecto).where(Proyecto.id == nodo.padre_id, Proyecto.tenant_id == proyecto.tenant_id)) if nodo.padre_id else None
    return None
