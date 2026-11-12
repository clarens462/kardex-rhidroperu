from datetime import date

from fastapi import HTTPException
from sqlalchemy import func, or_, select, text
from sqlalchemy.orm import Session

from app.models.almacen import Almacen
from app.models.producto import Producto
from app.models.proyecto import Proyecto
from app.models.requerimiento import (
    AreaRequerimiento,
    AreaRequerimientoAlmacen,
    CatalogoRequerimientoProducto,
    Requerimiento,
    RequerimientoDetalle,
    RequerimientoEvento,
)
from app.models.usuario import Usuario
from app.schemas.compra import CatalogoProductosPagina
from app.schemas.requerimiento import (
    RequerimientoAlmacenCatalogoItem,
    RequerimientoAreaCatalogoItem,
    RequerimientoCatalogosRespuesta,
    RequerimientoCrear,
    RequerimientoDetalleRespuesta,
    RequerimientoEnviarCrear,
    RequerimientoEventoRespuesta,
    RequerimientoProductoCatalogoItem,
    RequerimientoRespuesta,
    RequerimientoResumen,
    RequerimientosListadoRespuesta,
)
from app.services import alcance_requerimientos
from app.services.auditoria import registrar_auditoria
from app.services.cantidades import validar_cantidad_por_unidad
from app.services.proyecto_scope import contexto_sesion_verificado,contexto_operativo_verificado
from app.services.almacen_operativo import ROLES_HSE, almacen_por_rol, codigo_rol, filtro_roles, rol_almacen, rol_de_codigo


ROLES_REQUERIMIENTOS = {
    "ADMIN",
    "ALMACEN",
    "HSE",
    "CONTABILIDAD",
    "CONSULTA",
}

ROLES_HSE_REQUERIMIENTO = {"EPP", "BOTIQUIN", "KIT"}


def _texto_opcional(valor: str | None) -> str | None:
    if valor is None:
        return None

    limpio = " ".join(valor.strip().split())
    return limpio or None


def _normalizar_codigo(valor: str) -> str:
    return valor.strip().upper()


def _validar_rol(usuario_rol: str) -> str:
    rol = _normalizar_codigo(usuario_rol)

    if rol not in ROLES_REQUERIMIENTOS:
        raise HTTPException(
            status_code=403,
            detail=(
                "No tiene permisos para acceder "
                "a requerimientos."
            ),
        )

    return rol


def _aplicar_visibilidad(
    stmt,
    *,
    usuario_id: int,
    usuario_rol: str,
):
    rol = _validar_rol(usuario_rol)

    if rol in {"ADMIN", "CONTABILIDAD"}:
        return stmt

    if rol == "ALMACEN":
        return stmt.where(
            filtro_roles("PRINCIPAL")
        )

    if rol == "HSE":
        return stmt.where(
            filtro_roles(ROLES_HSE_REQUERIMIENTO)
        )

    return stmt.where(
        Requerimiento.solicitante_usuario_id
        == usuario_id
    )


def _obtener_area_almacen(
    db: Session,
    *,
    area_codigo: str,
    almacen_codigo: str,
) -> tuple[AreaRequerimiento, Almacen]:
    area_codigo = _normalizar_codigo(area_codigo)
    almacen_codigo = _normalizar_codigo(almacen_codigo)

    resultado = db.execute(
        select(
            AreaRequerimiento,
            Almacen,
        )
        .join(
            AreaRequerimientoAlmacen,
            AreaRequerimientoAlmacen
            .area_requerimiento_id
            == AreaRequerimiento.id,
        )
        .join(
            Almacen,
            Almacen.id
            == AreaRequerimientoAlmacen.almacen_id,
        )
        .where(
            AreaRequerimiento.codigo
            == area_codigo,
            AreaRequerimiento.habilitada.is_(True),
            AreaRequerimientoAlmacen.activo.is_(True),
            Almacen.codigo == almacen_codigo,
            Almacen.activo.is_(True),
        )
    ).first()

    if resultado is None:
        raise HTTPException(
            status_code=422,
            detail=(
                "El area y almacen indicados no forman "
                "parte del catalogo habilitado para "
                "requerimientos."
            ),
        )

    return resultado


def _generar_codigo(
    db: Session,
    fecha: date,
) -> str:
    actor=contexto_sesion_verificado(db)
    anio = fecha.year

    db.execute(
        text(
            "SELECT pg_advisory_xact_lock(:clave)"
        ),
        {"clave": 73100000 + anio},
    )

    prefijo = f"REQ-{anio}-"

    ultimo = db.scalar(
        select(Requerimiento.__table__.c.codigo)
        .where(
            Requerimiento.__table__.c.tenant_id == actor.tenant_id,
            Requerimiento.__table__.c.codigo.like(
                f"{prefijo}%"
            )
        )
        .order_by(
            Requerimiento.__table__.c.codigo.desc()
        )
        .limit(1)
    )

    correlativo = 1

    if ultimo:
        try:
            correlativo = (
                int(
                    ultimo.rsplit("-", 1)[1]
                )
                + 1
            )
        except (ValueError, IndexError):
            raise HTTPException(
                status_code=500,
                detail=(
                    "No se pudo determinar el "
                    "correlativo del requerimiento."
                ),
            )

    if correlativo > 999999:
        raise HTTPException(
            status_code=409,
            detail=(
                "Se alcanzo el limite anual de "
                "requerimientos."
            ),
        )

    return f"{prefijo}{correlativo:06d}"


def _crear_evento(
    db: Session,
    *,
    requerimiento_id: int,
    tipo_evento: str,
    usuario_id: int | None,
    estado_anterior: str | None,
    estado_nuevo: str | None,
    comentario: str | None = None,
    entidad_tipo: str | None = None,
    entidad_id: int | None = None,
) -> RequerimientoEvento:
    evento = RequerimientoEvento(
        requerimiento_id=requerimiento_id,
        tipo_evento=tipo_evento,
        estado_anterior=estado_anterior,
        estado_nuevo=estado_nuevo,
        usuario_id=usuario_id,
        comentario=_texto_opcional(comentario),
        entidad_tipo=(
            _normalizar_codigo(entidad_tipo)
            if entidad_tipo
            else None
        ),
        entidad_id=entidad_id,
    )

    db.add(evento)
    db.flush()
    return evento


def _catalogo_restringido(db, area_id, almacen_id):
    """Solo se abre a todos los productos activos por elección explícita de la organización. Una lista vacía no autoriza nada."""
    return db.scalar(
        select(AreaRequerimientoAlmacen.catalogo_abierto).where(
            AreaRequerimientoAlmacen.area_requerimiento_id == area_id,
            AreaRequerimientoAlmacen.almacen_id == almacen_id,
        )
    ) is not True


def listar_catalogos_requerimiento(
    db: Session,
) -> RequerimientoCatalogosRespuesta:
    actor = contexto_sesion_verificado(db,permiso_codigo='catalogos.ver')
    filas = db.execute(
        select(
            AreaRequerimiento,
            Almacen,
            func.count(
                CatalogoRequerimientoProducto.id
            ).label("total_productos"),
        )
        .join(
            AreaRequerimientoAlmacen,
            AreaRequerimientoAlmacen
            .area_requerimiento_id
            == AreaRequerimiento.id,
        )
        .join(
            Almacen,
            Almacen.id
            == AreaRequerimientoAlmacen.almacen_id,
        )
        .outerjoin(
            CatalogoRequerimientoProducto,
            (
                CatalogoRequerimientoProducto
                .area_requerimiento_id
                == AreaRequerimiento.id
            )
            & (
                CatalogoRequerimientoProducto
                .almacen_id
                == Almacen.id
            )
            & (
                CatalogoRequerimientoProducto
                .activo.is_(True)
            ),
        )
        .where(
            AreaRequerimiento.habilitada.is_(True),
            AreaRequerimientoAlmacen.activo.is_(True),
            Almacen.activo.is_(True),
        )
        .group_by(
            AreaRequerimiento.id,
            Almacen.id,
        )
        .order_by(
            AreaRequerimiento.nombre,
            Almacen.codigo,
        )
    ).all()

    por_area: dict[
        int,
        RequerimientoAreaCatalogoItem,
    ] = {}

    puede_pedir = alcance_requerimientos.puede_pedir_por_config(
        db,
        actor,
        {area.id: area for area, _almacen, _total in filas}.values(),
    )

    for area, almacen, total_productos in filas:
        if area.id not in por_area:
            por_area[area.id] = (
                RequerimientoAreaCatalogoItem(
                    id=area.id,
                    codigo=area.codigo,
                    nombre=area.nombre,
                    almacenes=[],
                    solo_usuarios_area=area.solo_usuarios_area,
                    puede_pedir=puede_pedir[area.id],
                )
            )

        por_area[area.id].almacenes.append(
            RequerimientoAlmacenCatalogoItem(
                id=almacen.id,
                codigo=almacen.codigo,
                nombre=almacen.nombre,
                total_productos=int(
                    total_productos or 0
                ) or (
                    0 if _catalogo_restringido(db, area.id, almacen.id)
                    else int(db.scalar(select(func.count(Producto.id)).where(Producto.activo.is_(True))) or 0)
                ),
            )
        )

    return RequerimientoCatalogosRespuesta(
        areas=list(por_area.values())
    )


def listar_productos_catalogo_requerimiento(
    db: Session,
    *,
    area_codigo: str,
    almacen_codigo: str,
    buscar: str | None,
    limite: int,
    pagina: int = 1,
    paginado: bool = False,
) -> list[RequerimientoProductoCatalogoItem] | CatalogoProductosPagina:
    actor = contexto_sesion_verificado(db,permiso_codigo='catalogos.productos.ver')
    area, almacen = _obtener_area_almacen(
        db,
        area_codigo=area_codigo,
        almacen_codigo=almacen_codigo,
    )

    # UAT-010B: este es el catalogo para SELECCIONAR productos de un requerimiento, no el catalogo general (que sigue con
    # catalogos.productos.ver). En un area restringida a sus usuarios solo lo ve quien puede pedir a su nombre.
    alcance_requerimientos.exigir_seleccion(
        db,
        actor,
        area,
    )

    stmt = select(Producto).where(Producto.activo.is_(True))
    if _catalogo_restringido(db, area.id, almacen.id):
        stmt = (
            select(Producto)
            .join(
                CatalogoRequerimientoProducto,
                CatalogoRequerimientoProducto
                .producto_id
                == Producto.id,
            )
            .where(
                CatalogoRequerimientoProducto
                .area_requerimiento_id
                == area.id,
                CatalogoRequerimientoProducto
                .almacen_id
                == almacen.id,
                CatalogoRequerimientoProducto
                .activo.is_(True),
                Producto.activo.is_(True),
            )
        )

    termino = _texto_opcional(buscar)

    if termino:
        patron = f"%{termino}%"

        stmt = stmt.where(
            or_(
                Producto.codigo.ilike(patron),
                Producto.descripcion.ilike(patron),
                Producto.marca.ilike(patron),
            )
        )

    stmt = stmt.where(Producto.tenant_id == actor.tenant_id)
    total = int(db.scalar(select(func.count()).select_from(stmt.subquery())) or 0) if paginado else 0
    productos = db.scalars(
        stmt
        .order_by(Producto.codigo, Producto.id)
        .offset((pagina - 1) * limite)
        .limit(limite)
    ).all()

    items = [
        RequerimientoProductoCatalogoItem(
            id=item.id,
            codigo=item.codigo,
            descripcion=item.descripcion,
            marca=item.marca,
            unidad=item.unidad,
        )
        for item in productos
    ]
    return CatalogoProductosPagina(items=[item.model_dump() for item in items], total=total, pagina=pagina, limite=limite) if paginado else items


def crear_requerimiento(
    db: Session,
    *,
    datos: RequerimientoCrear,
    usuario_id: int,
    usuario_rol: str,
) -> RequerimientoRespuesta:
    actor = contexto_operativo_verificado(db,usuario_id,usuario_rol,permiso_codigo='requerimientos.crear')
    _validar_rol(usuario_rol)

    area, almacen = _obtener_area_almacen(
        db,
        area_codigo=datos.area_codigo,
        almacen_codigo=datos.almacen_codigo,
    )

    # UAT-010B: la configuracion queda bloqueada (FOR SHARE) hasta confirmar. Una desactivacion del area simultanea termina
    # antes y aqui se ve, o espera a este requerimiento y lo cuenta como pendiente. Tambien aplica «Solo usuarios de esta area».
    alcance_requerimientos.bloquear_y_exigir(
        db,
        actor,
        area.id,
        almacen.id,
    )

    proyecto = None

    if datos.proyecto_id is not None:
        proyecto = db.get(
            Proyecto,
            datos.proyecto_id,
        )

        if (
            proyecto is None
            or proyecto.estado.upper()
            != "ACTIVO"
        ):
            raise HTTPException(
                status_code=422,
                detail=(
                    "El proyecto indicado no existe "
                    "o no se encuentra activo."
                ),
            )

    ids = [
        item.producto_id
        for item in datos.detalles
    ]

    if len(ids) != len(set(ids)):
        raise HTTPException(
            status_code=422,
            detail=(
                "Un producto no puede repetirse dentro "
                "del mismo requerimiento."
            ),
        )

    if _catalogo_restringido(db, area.id, almacen.id):
        filas = db.execute(
            select(
                Producto,
                CatalogoRequerimientoProducto,
            )
            .join(
                CatalogoRequerimientoProducto,
                CatalogoRequerimientoProducto
                .producto_id
                == Producto.id,
            )
            .where(
                Producto.id.in_(ids),
                Producto.activo.is_(True),
                CatalogoRequerimientoProducto
                .area_requerimiento_id
                == area.id,
                CatalogoRequerimientoProducto
                .almacen_id
                == almacen.id,
                CatalogoRequerimientoProducto
                .activo.is_(True),
            )
        ).all()

        productos = {
            producto.id: producto
            for producto, _catalogo in filas
        }
    else:
        productos = {
            producto.id: producto
            for producto in db.scalars(select(Producto).where(Producto.id.in_(ids), Producto.activo.is_(True))).all()
        }

    faltantes = [
        producto_id
        for producto_id in ids
        if producto_id not in productos
    ]

    if faltantes:
        raise HTTPException(
            status_code=422,
            detail=(
                "Uno o mas productos no pertenecen al "
                "catalogo habilitado para el area y "
                "almacen seleccionados."
            ),
        )

    codigo = _generar_codigo(
        db,
        datos.fecha,
    )

    requerimiento = Requerimiento(
        codigo=codigo,
        area_requerimiento_id=area.id,
        almacen_destino_id=almacen.id,
        proyecto_id=(
            proyecto.id
            if proyecto is not None
            else None
        ),
        solicitante_usuario_id=usuario_id,
        fecha=datos.fecha,
        obra_frente=_texto_opcional(
            datos.obra_frente
        ),
        observacion=_texto_opcional(
            datos.observacion
        ),
        estado_actual="BORRADOR",
    )

    db.add(requerimiento)
    db.flush()

    for entrada in datos.detalles:
        producto = productos[
            entrada.producto_id
        ]

        cantidad = validar_cantidad_por_unidad(
            entrada.cantidad,
            producto.unidad,
            codigo=producto.codigo,
        )

        detalle = RequerimientoDetalle(
            requerimiento_id=requerimiento.id,
            producto_id=producto.id,
            cantidad=cantidad,
            descripcion_snapshot=(
                producto.descripcion
            ),
            marca_snapshot=producto.marca,
            unidad_snapshot=producto.unidad,
            observacion=_texto_opcional(
                entrada.observacion
            ),
        )

        db.add(detalle)

    db.flush()

    _crear_evento(
        db,
        requerimiento_id=requerimiento.id,
        tipo_evento="REQUERIMIENTO_CREADO",
        usuario_id=usuario_id,
        estado_anterior=None,
        estado_nuevo="BORRADOR",
        comentario="Requerimiento creado.",
    )

    registrar_auditoria(
        db=db,
        usuario_id=usuario_id,
        accion="CREAR_REQUERIMIENTO",
        entidad="REQUERIMIENTO",
        entidad_id=requerimiento.id,
        detalle=(
            f"{requerimiento.codigo} creado para "
            f"{area.codigo} / {almacen.codigo}."
        ),
    )

    db.flush()

    return _obtener_requerimiento_verificado(
        db,
        requerimiento_id=requerimiento.id,
        usuario_id=usuario_id,
        usuario_rol=usuario_rol,
    )


def _fila_resumen(
    fila,
) -> RequerimientoResumen:
    (
        requerimiento,
        area_codigo,
        area_nombre,
        almacen_id,
        almacen_codigo,
        almacen_nombre,
        proyecto_nombre,
        solicitante_nombre,
        total_items,
    ) = fila

    return RequerimientoResumen(
        id=requerimiento.id,
        codigo=requerimiento.codigo,
        fecha=requerimiento.fecha,
        area_codigo=area_codigo,
        area_nombre=area_nombre,
        almacen_id=almacen_id,
        almacen_codigo=almacen_codigo,
        almacen_nombre=almacen_nombre,
        proyecto_id=requerimiento.proyecto_id,
        proyecto_nombre=proyecto_nombre,
        solicitante_usuario_id=(
            requerimiento.solicitante_usuario_id
        ),
        solicitante_nombre=solicitante_nombre,
        obra_frente=requerimiento.obra_frente,
        observacion=requerimiento.observacion,
        estado_actual=requerimiento.estado_actual,
        total_items=int(total_items or 0),
        creado_en=requerimiento.creado_en,
        actualizado_en=requerimiento.actualizado_en,
    )


def _consulta_resumen():
    conteo_detalles = (
        select(
            RequerimientoDetalle.requerimiento_id,
            func.count(
                RequerimientoDetalle.id
            ).label("total_items"),
        )
        .group_by(
            RequerimientoDetalle.requerimiento_id
        )
        .subquery()
    )

    return (
        select(
            Requerimiento,
            AreaRequerimiento.codigo,
            AreaRequerimiento.nombre,
            Almacen.id,
            Almacen.codigo,
            Almacen.nombre,
            Proyecto.nombre,
            Usuario.nombre,
            func.coalesce(
                conteo_detalles.c.total_items,
                0,
            ),
        )
        .join(
            AreaRequerimiento,
            AreaRequerimiento.id
            == Requerimiento.area_requerimiento_id,
        )
        .join(
            Almacen,
            Almacen.id
            == Requerimiento.almacen_destino_id,
        )
        .outerjoin(
            Proyecto,
            Proyecto.id
            == Requerimiento.proyecto_id,
        )
        .outerjoin(
            Usuario,
            Usuario.id
            == Requerimiento.solicitante_usuario_id,
        )
        .outerjoin(
            conteo_detalles,
            conteo_detalles.c.requerimiento_id
            == Requerimiento.id,
        )
    )


def listar_requerimientos(
    db: Session,
    *,
    usuario_id: int,
    usuario_rol: str,
    estado: str | None,
    area_codigo: str | None,
    almacen_codigo: str | None,
    fecha_desde: date | None,
    fecha_hasta: date | None,
    buscar: str | None,
    limite: int,
    offset: int,
) -> RequerimientosListadoRespuesta:
    contexto_operativo_verificado(db,usuario_id,usuario_rol,permiso_codigo='requerimientos.ver')
    stmt = _consulta_resumen()

    stmt = _aplicar_visibilidad(
        stmt,
        usuario_id=usuario_id,
        usuario_rol=usuario_rol,
    )

    if estado:
        stmt = stmt.where(
            Requerimiento.estado_actual
            == _normalizar_codigo(estado)
        )

    if area_codigo:
        stmt = stmt.where(
            AreaRequerimiento.codigo
            == _normalizar_codigo(area_codigo)
        )

    if almacen_codigo:
        stmt = stmt.where(
            Almacen.codigo
            == _normalizar_codigo(almacen_codigo)
        )

    if fecha_desde:
        stmt = stmt.where(
            Requerimiento.fecha >= fecha_desde
        )

    if fecha_hasta:
        stmt = stmt.where(
            Requerimiento.fecha <= fecha_hasta
        )

    termino = _texto_opcional(buscar)

    if termino:
        patron = f"%{termino}%"

        stmt = stmt.where(
            or_(
                Requerimiento.codigo.ilike(patron),
                Requerimiento.obra_frente.ilike(
                    patron
                ),
                Proyecto.nombre.ilike(patron),
                Usuario.nombre.ilike(patron),
            )
        )

    total = db.scalar(
        select(func.count())
        .select_from(
            stmt.order_by(None).subquery()
        )
    ) or 0

    filas = db.execute(
        stmt
        .order_by(
            Requerimiento.fecha.desc(),
            Requerimiento.id.desc(),
        )
        .offset(offset)
        .limit(limite)
    ).all()

    return RequerimientosListadoRespuesta(
        total=int(total),
        items=[
            _fila_resumen(fila)
            for fila in filas
        ],
    )


def _obtener_requerimiento_verificado(
    db: Session,
    *,
    requerimiento_id: int,
    usuario_id: int,
    usuario_rol: str,
) -> RequerimientoRespuesta:
    stmt = (
        _consulta_resumen()
        .where(
            Requerimiento.id
            == requerimiento_id
        )
    )

    stmt = _aplicar_visibilidad(
        stmt,
        usuario_id=usuario_id,
        usuario_rol=usuario_rol,
    )

    fila = db.execute(stmt).first()

    if fila is None:
        raise HTTPException(
            status_code=404,
            detail="Requerimiento no encontrado.",
        )

    resumen = _fila_resumen(fila)

    detalles = db.execute(
        select(
            RequerimientoDetalle,
            Producto.codigo,
        )
        .join(
            Producto,
            Producto.id
            == RequerimientoDetalle.producto_id,
        )
        .where(
            RequerimientoDetalle.requerimiento_id
            == requerimiento_id
        )
        .order_by(
            RequerimientoDetalle.id
        )
    ).all()

    eventos = db.execute(
        select(
            RequerimientoEvento,
            Usuario.nombre,
        )
        .outerjoin(
            Usuario,
            Usuario.id
            == RequerimientoEvento.usuario_id,
        )
        .where(
            RequerimientoEvento.requerimiento_id
            == requerimiento_id
        )
        .order_by(
            RequerimientoEvento.creado_en,
            RequerimientoEvento.id,
        )
    ).all()

    return RequerimientoRespuesta(
        **resumen.model_dump(),
        detalles=[
            RequerimientoDetalleRespuesta(
                id=detalle.id,
                producto_id=detalle.producto_id,
                producto_codigo=codigo,
                cantidad=detalle.cantidad,
                descripcion_snapshot=(
                    detalle.descripcion_snapshot
                ),
                marca_snapshot=(
                    detalle.marca_snapshot
                ),
                unidad_snapshot=(
                    detalle.unidad_snapshot
                ),
                observacion=detalle.observacion,
            )
            for detalle, codigo in detalles
        ],
        tracker=[
            RequerimientoEventoRespuesta(
                id=evento.id,
                tipo_evento=evento.tipo_evento,
                estado_anterior=(
                    evento.estado_anterior
                ),
                estado_nuevo=evento.estado_nuevo,
                usuario_id=evento.usuario_id,
                usuario_nombre=usuario_nombre,
                comentario=evento.comentario,
                entidad_tipo=evento.entidad_tipo,
                entidad_id=evento.entidad_id,
                creado_en=evento.creado_en,
            )
            for evento, usuario_nombre
            in eventos
        ],
    )


def enviar_requerimiento(
    db: Session,
    *,
    requerimiento_id: int,
    datos: RequerimientoEnviarCrear,
    usuario_id: int,
    usuario_rol: str,
) -> RequerimientoRespuesta:
    contexto_operativo_verificado(db,usuario_id,usuario_rol,permiso_codigo='requerimientos.enviar')
    stmt = (
        select(
            Requerimiento,
            Almacen,
        )
        .join(
            Almacen,
            Almacen.id
            == Requerimiento.almacen_destino_id,
        )
        .where(
            Requerimiento.id
            == requerimiento_id
        )
        .with_for_update()
    )

    stmt = _aplicar_visibilidad(
        stmt,
        usuario_id=usuario_id,
        usuario_rol=usuario_rol,
    )

    resultado = db.execute(stmt).first()

    if resultado is None:
        raise HTTPException(
            status_code=404,
            detail="Requerimiento no encontrado.",
        )

    requerimiento, _almacen = resultado

    if requerimiento.estado_actual != "BORRADOR":
        raise HTTPException(
            status_code=409,
            detail=(
                "Solo un requerimiento en BORRADOR "
                "puede ser enviado."
            ),
        )

    if (
        requerimiento.solicitante_usuario_id
        != usuario_id
        and _normalizar_codigo(usuario_rol)
        not in {
            "ADMIN",
            "ALMACEN",
            "HSE",
        }
    ):
        raise HTTPException(
            status_code=403,
            detail=(
                "Solo el solicitante o el responsable "
                "operativo puede enviar este "
                "requerimiento."
            ),
        )

    anterior = requerimiento.estado_actual
    requerimiento.estado_actual = "ENVIADO"

    db.flush()

    _crear_evento(
        db,
        requerimiento_id=requerimiento.id,
        tipo_evento="REQUERIMIENTO_ENVIADO",
        usuario_id=usuario_id,
        estado_anterior=anterior,
        estado_nuevo="ENVIADO",
        comentario=datos.comentario,
    )

    registrar_auditoria(
        db=db,
        usuario_id=usuario_id,
        accion="ENVIAR_REQUERIMIENTO",
        entidad="REQUERIMIENTO",
        entidad_id=requerimiento.id,
        detalle=(
            f"{requerimiento.codigo}: "
            "BORRADOR -> ENVIADO."
        ),
    )

    db.flush()

    return _obtener_requerimiento_verificado(
        db,
        requerimiento_id=requerimiento.id,
        usuario_id=usuario_id,
        usuario_rol=usuario_rol,
    )


def obtener_requerimiento(db,*,requerimiento_id,usuario_id,usuario_rol):
    contexto_operativo_verificado(db,usuario_id,usuario_rol,permiso_codigo='requerimientos.ver')
    return _obtener_requerimiento_verificado(db,requerimiento_id=requerimiento_id,usuario_id=usuario_id,usuario_rol=usuario_rol)
