from datetime import date
from decimal import Decimal
from sqlalchemy import cast, String

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Query,
    Response,
)
from sqlalchemy import (
    func,
    or_,
    select,
)
from sqlalchemy.orm import Session

from app.core.dependencies import (
    requerir_permiso,
    requerir_roles,
)
from app.database.connection import get_db
from app.models.almacen import Almacen
from app.models.movimiento import (
    Movimiento,
    MovimientoDetalle,
)
from app.models.producto import Producto
from app.models.proveedor import Proveedor
from app.models.usuario import Usuario
from app.schemas.inventario_fisico import (
    OperacionPendienteInventarioRespuesta,
)
from app.schemas.compra import (
    CompraAlmacenCatalogoItem,
    CompraCrear,
    CompraDesdePagoCrear,
    CompraProductoCatalogoItem,
    CatalogoProductosPagina,
    CompraProductoCrear,
    CompraProveedorCatalogoItem,
    CompraProveedorCrear,
    CompraRespuesta,
    CompraHistorialListado,
    CompraHistorialItem,
    CompraHistorialDetalle,
    CompraHistorialLinea,
)
from app.services.catalogos_compra import (
    proveedores_catalogo,
    crear_producto_compra,
    crear_proveedor_compra,
)
from app.services.cola_inventario import (
    intentar_encolar_compra,
)
from app.services.compra import (
    registrar_compra,
)
from app.services.compra_requerimiento import (
    registrar_compra_desde_cotizacion_legacy,
    registrar_compra_desde_pago,
)


from app.services.almacen_operativo import codigos_habilitados
router = APIRouter(
    prefix="/api/compras",
    tags=["Compras"],
)


# =========================================================
# HISTORIAL DE COMPRAS
# =========================================================


@router.get(
    "/historial",
    response_model=CompraHistorialListado,
)
def listar_historial_compras(
    pagina: int = Query(
        default=1,
        ge=1,
    ),
    limite: int = Query(
        default=25,
        ge=1,
        le=100,
    ),
    buscar: str | None = Query(default=None, max_length=100),
    fecha_desde: date | None = Query(default=None),
    fecha_hasta: date | None = Query(default=None),
    proveedor_id: int | None = Query(default=None),
    estado: str | None = Query(default=None, max_length=30),
    db: Session = Depends(get_db),
    usuario_actual: Usuario = Depends(
        requerir_permiso('historial.ver')
    ),
):

    if fecha_desde and fecha_hasta and fecha_desde > fecha_hasta:
        raise HTTPException(status_code=422, detail="La fecha desde no puede ser posterior a la fecha hasta.")
    # Keep the established session/project criteria and add an explicit company
    # boundary through the warehouse (movimientos has no tenant_id column).
    condiciones = [Movimiento.tipo == "COMPRA", Movimiento.almacen_id.in_(
        select(Almacen.id).where(Almacen.tenant_id == usuario_actual.tenant_id))]
    universo = select(Movimiento.id).where(*condiciones)
    estados = list(db.scalars(select(Movimiento.estado).where(Movimiento.id.in_(universo)).distinct().order_by(Movimiento.estado)))
    proveedores = db.execute(select(Proveedor.id, Proveedor.razon_social).join(Movimiento, Movimiento.proveedor_id == Proveedor.id)
        .where(Movimiento.id.in_(universo)).distinct().order_by(Proveedor.razon_social)).all()
    if buscar and buscar.strip():
        # Literal search: wildcard characters do not broaden the result set.
        termino = "%" + buscar.strip().replace("!", "!!").replace("%", "!%").replace("_", "!_") + "%"
        condiciones.append(or_(cast(Movimiento.id, String).ilike(termino, escape="!"),
            Movimiento.numero_documento.ilike(termino, escape="!"),
            Movimiento.proveedor_id.in_(select(Proveedor.id).where(Proveedor.razon_social.ilike(termino, escape="!")))))
    if fecha_desde: condiciones.append(Movimiento.fecha >= fecha_desde)
    if fecha_hasta: condiciones.append(Movimiento.fecha <= fecha_hasta)
    if proveedor_id is not None: condiciones.append(Movimiento.proveedor_id == proveedor_id)
    if estado: condiciones.append(Movimiento.estado == estado)

    base = (
        select(
            Movimiento.id
        )
        .select_from(
            Movimiento
        )
        .where(
            *condiciones
        )
    )


    total = (
        db.scalar(
            select(
                func.count()
            )
            .select_from(
                base.subquery()
            )
        )
        or 0
    )


    total_paginas = (
        (total + limite - 1)
        // limite
        if total
        else 1
    )


    stmt = (
        select(
            Movimiento.id,
            Movimiento.fecha,

            Movimiento.proveedor_id,

            Proveedor.razon_social.label(
                "proveedor"
            ),

            Movimiento.tipo_documento,
            Movimiento.numero_documento,

            Movimiento.estado,

            func.count(
                MovimientoDetalle.id
            ).label(
                "total_productos"
            ),

            func.coalesce(
                func.sum(
                    MovimientoDetalle.cantidad
                ),
                0,
            ).label(
                "cantidad_total"
            ),

            func.coalesce(
                func.sum(
                    MovimientoDetalle.costo_total
                ),
                0,
            ).label(
                "costo_total"
            ),
        )
        .select_from(
            Movimiento
        )
        .join(
            MovimientoDetalle,
            MovimientoDetalle.movimiento_id
            == Movimiento.id,
        )
        .outerjoin(
            Proveedor,
            Proveedor.id
            == Movimiento.proveedor_id,
        )
        .where(
            *condiciones
        )
        .group_by(
            Movimiento.id,
            Movimiento.fecha,
            Movimiento.proveedor_id,
            Proveedor.razon_social,
            Movimiento.tipo_documento,
            Movimiento.numero_documento,
            Movimiento.estado,
        )
        .order_by(
            Movimiento.fecha.desc(),
            Movimiento.id.desc(),
        )
        .offset(
            (pagina - 1)
            * limite
        )
        .limit(
            limite
        )
    )


    filas = db.execute(
        stmt
    ).all()


    return CompraHistorialListado(
        estados_disponibles=estados,
        proveedores_disponibles=[dict(id=p.id, razon_social=p.razon_social) for p in proveedores],
        total=total,
        pagina=pagina,
        limite=limite,
        total_paginas=total_paginas,
        items=[
            CompraHistorialItem(
                id=fila.id,
                fecha=fila.fecha,
                proveedor_id=fila.proveedor_id,
                proveedor=fila.proveedor,
                tipo_documento=fila.tipo_documento,
                numero_documento=fila.numero_documento,
                estado=fila.estado,
                total_productos=fila.total_productos,
                cantidad_total=fila.cantidad_total,
                costo_total=fila.costo_total,
            )
            for fila in filas
        ],
    )



@router.get("/historial/{compra_id}", response_model=CompraHistorialDetalle)
def consultar_detalle_historial_compra(
    compra_id: int, db: Session = Depends(get_db),
    usuario_actual: Usuario = Depends(requerir_permiso('historial.ver')),
):
    fila = db.execute(select(Movimiento, Proveedor.razon_social, Almacen.codigo, Almacen.nombre)
        .join(Almacen, Almacen.id == Movimiento.almacen_id)
        .outerjoin(Proveedor, Proveedor.id == Movimiento.proveedor_id)
        .where(Movimiento.id == compra_id, Movimiento.tipo == 'COMPRA',
               Almacen.tenant_id == usuario_actual.tenant_id)).first()
    if fila is None:
        raise HTTPException(status_code=404, detail='Compra no encontrada.')
    movimiento, proveedor, codigo, almacen = fila
    lineas = db.execute(select(MovimientoDetalle, Producto.codigo)
        .join(Producto, Producto.id == MovimientoDetalle.producto_id)
        .where(MovimientoDetalle.movimiento_id == movimiento.id)
        .order_by(MovimientoDetalle.id)).all()
    return CompraHistorialDetalle(id=movimiento.id, fecha=movimiento.fecha, proveedor=proveedor,
        tipo_documento=movimiento.tipo_documento, numero_documento=movimiento.numero_documento,
        estado=movimiento.estado, almacen_codigo=codigo, almacen=almacen,
        observacion=movimiento.observacion,
        costo_total=sum((linea.costo_total or Decimal('0') for linea, _ in lineas), Decimal('0')),
        detalles=[CompraHistorialLinea(id=linea.id, codigo=producto_codigo,
            descripcion=linea.descripcion_snapshot, unidad=linea.unidad_snapshot,
            cantidad=linea.cantidad, costo_unitario=linea.costo_unitario,
            subtotal=linea.costo_total) for linea, producto_codigo in lineas])


def almacenes_permitidos(
    db: Session,
    rol: str,
) -> set[str]:
    return codigos_habilitados(db, rol)


@router.get(
    "/catalogos/almacenes",
    response_model=list[
        CompraAlmacenCatalogoItem
    ],
)
def listar_almacenes_compra(
    db: Session = Depends(get_db),
    usuario: Usuario = Depends(
        requerir_permiso('catalogos.almacenes.ver')
    ),
):
    codigos = almacenes_permitidos(
        db,
        usuario.rol
    )

    stmt = (
        select(Almacen)
        .where(
            Almacen.activo.is_(True),
            Almacen.codigo.in_(codigos),
        )
        .order_by(
            Almacen.codigo
        )
    )

    almacenes = (
        db.scalars(stmt)
        .all()
    )

    return [
        CompraAlmacenCatalogoItem(
            id=item.id,
            codigo=item.codigo,
            nombre=item.nombre,
        )
        for item in almacenes
    ]


@router.get(
    "/catalogos/proveedores",
    response_model=list[
        CompraProveedorCatalogoItem
    ],
)
def listar_proveedores_compra(
    response: Response,
    buscar: str | None = Query(
        default=None,
        max_length=100,
    ),
    db: Session = Depends(get_db),
    usuario: Usuario = Depends(
        requerir_permiso(
            "cotizaciones.catalogos.proveedores.ver",
        )
    ),
):
    stmt = (
        select(Proveedor)
        .where(
            Proveedor.estado.ilike(
                "ACTIVO"
            )
        )
    )

    if buscar:
        buscar = buscar.strip()

        if buscar:
            from app.models.proveedor import ProveedorCategoriaOferta
            from app.schemas.proveedor_oferta import CATEGORIAS_OFERTA
            terms = [Proveedor.razon_social.ilike(f"%{buscar}%"), Proveedor.detalle_oferta.ilike(f"%{buscar}%")]
            codes = [code for code,label in CATEGORIAS_OFERTA.items() if buscar.casefold() in label.casefold() or buscar.casefold() in code.casefold()]
            if codes:
                terms.append(select(ProveedorCategoriaOferta.proveedor_id).where(
                    ProveedorCategoriaOferta.proveedor_id == Proveedor.id,
                    ProveedorCategoriaOferta.tenant_id == Proveedor.tenant_id,
                    ProveedorCategoriaOferta.categoria.in_(codes)).exists())
            stmt = stmt.where(or_(*terms))

    stmt = stmt.order_by(
        Proveedor.razon_social
    )

    proveedores = (
        db.scalars(stmt)
        .all()
    )

    response.headers['X-Proveedores-Oferta'] = '1'
    return proveedores_catalogo(db, proveedores)


@router.post(
    "/catalogos/proveedores",
    response_model=CompraProveedorCatalogoItem,
    status_code=201,
)
def crear_proveedor_catalogo_compra(
    datos: CompraProveedorCrear,
    db: Session = Depends(get_db),
    usuario: Usuario = Depends(
        requerir_permiso("catalogos.proveedores.crear")
    ),
):
    try:
        proveedor = crear_proveedor_compra(
            db=db,
            datos=datos,
            usuario_id=usuario.id,
        )

        db.commit()

        return proveedores_catalogo(db, [proveedor])[0]

    except HTTPException:
        db.rollback()
        raise

    except Exception:
        db.rollback()
        raise


@router.get(
    "/catalogos/unidades",
    response_model=list[str],
)
def listar_unidades_compra(
    db: Session = Depends(get_db),
    usuario: Usuario = Depends(
        requerir_permiso('catalogos.unidades.ver')
    ),
):
    valores = db.scalars(
        select(Producto.unidad)
        .where(
            Producto.activo.is_(True)
        )
        .order_by(
            Producto.unidad
        )
    ).all()

    unidades: list[str] = []
    vistos: set[str] = set()

    for valor in valores:
        unidad = valor.strip()

        if not unidad:
            continue

        clave = unidad.upper()

        if clave in vistos:
            continue

        vistos.add(clave)
        unidades.append(unidad)

    return unidades


@router.get(
    "/catalogos/productos",
    response_model=list[CompraProductoCatalogoItem] | CatalogoProductosPagina,
)
def listar_productos_compra(
    pagina: int = Query(default=1, ge=1),
    paginado: bool = Query(default=False),
    unidad: str | None = Query(default=None, max_length=30),
    buscar: str | None = Query(
        default=None,
        max_length=100,
    ),
    limite: int = Query(
        default=50,
        ge=1,
        le=100,
    ),
    db: Session = Depends(get_db),
    usuario: Usuario = Depends(
        requerir_permiso('compras.catalogos.productos.ver')
    ),
):
    stmt = (
        select(Producto)
        .where(
            Producto.activo.is_(True),
            Producto.tenant_id == usuario.tenant_id,
        )
    )

    if buscar:
        buscar = buscar.strip()

        if buscar:
            patron = f"%{buscar}%"

            stmt = stmt.where(
                or_(
                    Producto.codigo.ilike(
                        patron
                    ),
                    Producto.descripcion.ilike(
                        patron
                    ),
                    Producto.marca.ilike(
                        patron
                    ),
                )
            )

    if unidad:
        stmt = stmt.where(Producto.unidad == unidad.strip())
    total = int(db.scalar(select(func.count()).select_from(stmt.subquery())) or 0) if paginado else 0
    stmt = (
        stmt
        .order_by(
            Producto.codigo, Producto.id
        )
        .offset((pagina - 1) * limite)
        .limit(limite)
    )

    productos = (
        db.scalars(stmt)
        .all()
    )

    items = [
        CompraProductoCatalogoItem(
            id=item.id,
            codigo=item.codigo,
            descripcion=item.descripcion,
            marca=item.marca,
            unidad=item.unidad,
        )
        for item in productos
    ]
    return CatalogoProductosPagina(items=items, total=total, pagina=pagina, limite=limite) if paginado else items


@router.post(
    "/catalogos/productos",
    response_model=CompraProductoCatalogoItem,
    status_code=201,
)
def crear_producto_catalogo_compra(
    datos: CompraProductoCrear,
    db: Session = Depends(get_db),
    usuario: Usuario = Depends(
        requerir_permiso("catalogos.productos.crear")
    ),
):
    try:
        producto = crear_producto_compra(
            db=db,
            datos=datos,
            usuario_id=usuario.id,
        )

        db.commit()

        return CompraProductoCatalogoItem(
            id=producto.id,
            codigo=producto.codigo,
            descripcion=producto.descripcion,
            marca=producto.marca,
            unidad=producto.unidad,
        )

    except HTTPException:
        db.rollback()
        raise

    except Exception:
        db.rollback()
        raise


@router.post(
    "/desde-cotizacion/{cotizacion_id}",
    response_model=(
        CompraRespuesta
        | OperacionPendienteInventarioRespuesta
    ),
    status_code=201,
)
def crear_compra_desde_cotizacion_pagada(
    cotizacion_id: int,
    datos: CompraDesdePagoCrear,
    db: Session = Depends(get_db),
    usuario: Usuario = Depends(
        requerir_permiso('compras.crear')
    ),
):
    try:
        # 36C3_ENDPOINT_LEGACY_COTIZACION
        respuesta = registrar_compra_desde_cotizacion_legacy(
            db=db,
            cotizacion_id=cotizacion_id,
            datos=datos,
            usuario_id=usuario.id,
            usuario_rol=usuario.rol,
        )

        db.commit()

        return respuesta

    except HTTPException:
        db.rollback()
        raise

    except Exception:
        db.rollback()
        raise




# BLOQUE_36C3_ENDPOINT_DESDE_PAGO
@router.post(
    "/desde-pago/{movimiento_financiero_id}",
    response_model=(
        CompraRespuesta
        | OperacionPendienteInventarioRespuesta
    ),
    status_code=201,
)
def crear_compra_desde_pago_oc(
    movimiento_financiero_id: int,
    datos: CompraDesdePagoCrear,
    response: Response,
    db: Session = Depends(get_db),
    usuario: Usuario = Depends(
        requerir_permiso('compras.crear')
    ),
):
    try:
        respuesta = registrar_compra_desde_pago(
            db=db,
            movimiento_financiero_id=(
                movimiento_financiero_id
            ),
            datos=datos,
            usuario_id=usuario.id,
            usuario_rol=usuario.rol,
        )

        db.commit()
        if db.info.get('recepcion_pago_repetida'):
            response.status_code = 200
        return respuesta

    except HTTPException:
        db.rollback()
        raise

    except Exception:
        db.rollback()
        raise


@router.post(
    "/simular",
    response_model=CompraRespuesta,
)
def simular_compra(
    datos: CompraCrear,
    db: Session = Depends(get_db),
    usuario: Usuario = Depends(
        requerir_permiso("compras.simular")
    ),
):
    try:
        respuesta = registrar_compra(
            db=db,
            datos=datos,
            usuario_id=usuario.id,
            usuario_rol=usuario.rol,
        )

        db.rollback()

        return respuesta

    except HTTPException:
        db.rollback()
        raise

    except Exception:
        db.rollback()
        raise


@router.post(
    "",
    response_model=(
        CompraRespuesta
        | OperacionPendienteInventarioRespuesta
    ),
    status_code=201,
)
def crear_compra(
    datos: CompraCrear,
    db: Session = Depends(get_db),
    usuario: Usuario = Depends(
        requerir_permiso("compras.crear")
    ),
):
    try:
        pendiente = intentar_encolar_compra(
            db=db,
            datos=datos,
            usuario_id=usuario.id,
            usuario_rol=usuario.rol,
        )

        if pendiente is not None:
            db.commit()
            return pendiente

        respuesta = registrar_compra(
            db=db,
            datos=datos,
            usuario_id=usuario.id,
            usuario_rol=usuario.rol,
        )

        db.commit()

        return respuesta

    except HTTPException:
        db.rollback()
        raise

    except Exception:
        db.rollback()
        raise
