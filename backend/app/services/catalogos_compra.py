from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.producto import Producto
from app.models.proveedor import Proveedor
from app.schemas.compra import (
    CompraProductoCrear,
    CompraProveedorCrear,
)
from app.services.auditoria import registrar_auditoria


def _texto_limpio(
    valor: str,
) -> str:
    return " ".join(
        valor.strip().split()
    )


def crear_proveedor_compra(
    db: Session,
    datos: CompraProveedorCrear,
    usuario_id: int,
) -> Proveedor:
    razon_social = _texto_limpio(
        datos.razon_social
    )

    ruc = (
        datos.ruc.strip()
        if datos.ruc
        else None
    )

    existente_nombre = db.scalar(
        select(Proveedor)
        .where(
            func.lower(
                Proveedor.razon_social
            )
            == razon_social.lower()
        )
        .limit(1)
    )

    if existente_nombre is not None:
        raise HTTPException(
            status_code=409,
            detail=(
                "Ya existe un proveedor con "
                "esa razon social."
            ),
        )

    if ruc:
        existente_ruc = db.scalar(
            select(Proveedor)
            .where(
                Proveedor.ruc == ruc
            )
            .limit(1)
        )

        if existente_ruc is not None:
            raise HTTPException(
                status_code=409,
                detail=(
                    "Ya existe un proveedor "
                    "con ese RUC."
                ),
            )

    proveedor = Proveedor(
        razon_social=razon_social,
        ruc=ruc,
        estado="ACTIVO",
    )

    db.add(proveedor)
    db.flush()

    registrar_auditoria(
        db=db,
        usuario_id=usuario_id,
        accion="CREAR_PROVEEDOR",
        entidad="PROVEEDOR",
        entidad_id=proveedor.id,
        detalle=(
            f"Proveedor {proveedor.razon_social} "
            f"creado desde Compras."
        ),
    )

    db.flush()

    return proveedor


def crear_producto_compra(
    db: Session,
    datos: CompraProductoCrear,
    usuario_id: int,
) -> Producto:
    codigo = _texto_limpio(
        datos.codigo
    ).upper()

    descripcion = _texto_limpio(
        datos.descripcion
    )

    marca = (
        _texto_limpio(datos.marca)
        if datos.marca
        and datos.marca.strip()
        else None
    )

    unidad = _texto_limpio(
        datos.unidad
    ).upper()

    existente = db.scalar(
        select(Producto)
        .where(
            func.lower(
                Producto.codigo
            )
            == codigo.lower()
        )
        .limit(1)
    )

    if existente is not None:
        raise HTTPException(
            status_code=409,
            detail=(
                "Ya existe un producto "
                "con ese codigo."
            ),
        )

    producto = Producto(
        codigo=codigo,
        descripcion=descripcion,
        marca=marca,
        unidad=unidad,
        activo=True,
    )

    db.add(producto)
    db.flush()

    registrar_auditoria(
        db=db,
        usuario_id=usuario_id,
        accion="CREAR_PRODUCTO",
        entidad="PRODUCTO",
        entidad_id=producto.id,
        detalle=(
            f"Producto {producto.codigo} "
            f"creado desde Compras."
        ),
    )

    db.flush()

    return producto
