from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Query,
)
from sqlalchemy import (
    func,
    or_,
    select,
)
from sqlalchemy.orm import Session

from app.core.dependencies import requerir_roles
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
    CompraProductoCrear,
    CompraProveedorCatalogoItem,
    CompraProveedorCrear,
    CompraRespuesta,
    CompraHistorialListado,
    CompraHistorialItem,
)
from app.services.catalogos_compra import (
    crear_producto_compra,
    crear_proveedor_compra,
)
from app.services.cola_inventario import (
    intentar_encolar_compra,
)
from app.services.compra import (
    ALMACENES_COMPRA_VALIDOS,
    ALMACENES_POR_ROL,
    registrar_compra,
)
from app.services.compra_requerimiento import (
    registrar_compra_desde_cotizacion_legacy,
    registrar_compra_desde_pago,
)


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
    db: Session = Depends(get_db),
    usuario_actual: Usuario = Depends(
        requerir_roles(
            "ADMIN",
            "ALMACEN",
            "CONSULTA",
        )
    ),
):

    base = (
        select(
            Movimiento.id
        )
        .select_from(
            Movimiento
        )
        .where(
            Movimiento.tipo == "COMPRA"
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
            Movimiento.tipo == "COMPRA"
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



def almacenes_permitidos(
    rol: str,
) -> set[str]:
    rol_normalizado = (
        rol.strip().upper()
    )

    if rol_normalizado == "ADMIN":
        return set(
            ALMACENES_COMPRA_VALIDOS
        )

    return set(
        ALMACENES_POR_ROL.get(
            rol_normalizado,
            set(),
        )
    )


@router.get(
    "/catalogos/almacenes",
    response_model=list[
        CompraAlmacenCatalogoItem
    ],
)
def listar_almacenes_compra(
    db: Session = Depends(get_db),
    usuario: Usuario = Depends(
        requerir_roles(
            "ADMIN",
            "ALMACEN",
            "HSE",
        )
    ),
):
    codigos = almacenes_permitidos(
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
    buscar: str | None = Query(
        default=None,
        max_length=100,
    ),
    db: Session = Depends(get_db),
    usuario: Usuario = Depends(
        requerir_roles(
            "ADMIN",
            "ALMACEN",
            "HSE",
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
            stmt = stmt.where(
                Proveedor.razon_social.ilike(
                    f"%{buscar}%"
                )
            )

    stmt = stmt.order_by(
        Proveedor.razon_social
    )

    proveedores = (
        db.scalars(stmt)
        .all()
    )

    return [
        CompraProveedorCatalogoItem(
            id=item.id,
            razon_social=(
                item.razon_social
            ),
        )
        for item in proveedores
    ]


@router.post(
    "/catalogos/proveedores",
    response_model=CompraProveedorCatalogoItem,
    status_code=201,
)
def crear_proveedor_catalogo_compra(
    datos: CompraProveedorCrear,
    db: Session = Depends(get_db),
    usuario: Usuario = Depends(
        requerir_roles(
            "ADMIN",
            "ALMACEN",
        )
    ),
):
    try:
        proveedor = crear_proveedor_compra(
            db=db,
            datos=datos,
            usuario_id=usuario.id,
        )

        db.commit()

        return CompraProveedorCatalogoItem(
            id=proveedor.id,
            razon_social=proveedor.razon_social,
        )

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
        requerir_roles(
            "ADMIN",
            "ALMACEN",
            "HSE",
        )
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
    response_model=list[
        CompraProductoCatalogoItem
    ],
)
def listar_productos_compra(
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
        requerir_roles(
            "ADMIN",
            "ALMACEN",
            "HSE",
        )
    ),
):
    stmt = (
        select(Producto)
        .where(
            Producto.activo.is_(True)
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

    stmt = (
        stmt
        .order_by(
            Producto.codigo
        )
        .limit(limite)
    )

    productos = (
        db.scalars(stmt)
        .all()
    )

    return [
        CompraProductoCatalogoItem(
            id=item.id,
            codigo=item.codigo,
            descripcion=item.descripcion,
            marca=item.marca,
            unidad=item.unidad,
        )
        for item in productos
    ]


@router.post(
    "/catalogos/productos",
    response_model=CompraProductoCatalogoItem,
    status_code=201,
)
def crear_producto_catalogo_compra(
    datos: CompraProductoCrear,
    db: Session = Depends(get_db),
    usuario: Usuario = Depends(
        requerir_roles(
            "ADMIN",
            "ALMACEN",
        )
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
        requerir_roles(
            "ADMIN",
            "ALMACEN",
            "HSE",
        )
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
    db: Session = Depends(get_db),
    usuario: Usuario = Depends(
        requerir_roles(
            "ADMIN",
            "ALMACEN",
            "HSE",
        )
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
        requerir_roles(
            "ADMIN",
            "ALMACEN",
            "HSE",
        )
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
        requerir_roles(
            "ADMIN",
            "ALMACEN",
            "HSE",
        )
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
