from app.services.proyecto_scope import contexto_operativo_verificado,contexto_sesion_verificado
from decimal import Decimal

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.almacen import Almacen
from app.models.producto import Producto
from app.models.producto_epp import ProductoEPP
from app.models.stock import StockAlmacen
from app.models.tipo_epp import TipoEPP

from app.schemas.maestros_epp import (
    ProductoEPPActualizar,
    ProductoEPPCrear,
    ProductoEPPRespuesta,
    TipoEPPActualizar,
    TipoEPPCrear,
    TipoEPPRespuesta,
)

from app.services.auditoria import registrar_auditoria
from app.services.vida_util_epp import validar_vida_util
from app.services.almacen_operativo import ROLES_HSE, almacen_por_rol, codigo_rol, filtro_roles, rol_almacen, rol_de_codigo


# =========================================================
# UTILIDADES
# =========================================================


def _texto(
    valor: str | None,
) -> str | None:
    if valor is None:
        return None

    valor = valor.strip()

    return valor or None


def _obtener_tipo_epp(
    db: Session,
    tipo_epp_id: int,
    bloquear: bool = False,
) -> TipoEPP:
    stmt = select(TipoEPP).where(
        TipoEPP.id == tipo_epp_id
    )

    if bloquear:
        stmt = stmt.with_for_update()

    tipo = db.scalar(stmt)

    if tipo is None:
        raise HTTPException(
            status_code=404,
            detail="Tipo de EPP no encontrado.",
        )

    return tipo


def _respuesta_producto(
    db: Session,
    producto_epp: ProductoEPP,
    producto: Producto,
    tipo: TipoEPP,
) -> ProductoEPPRespuesta:

    almacen_hse = db.scalar(
        select(Almacen).where(
            filtro_roles("EPP")
        )
    )

    stock_actual = Decimal("0")

    if almacen_hse is not None:
        stock = db.scalar(
            select(StockAlmacen).where(
                StockAlmacen.almacen_id
                == almacen_hse.id,
                StockAlmacen.producto_id
                == producto.id,
            )
        )

        if stock is not None:
            stock_actual = Decimal(
                stock.cantidad
            )

    return ProductoEPPRespuesta(
        producto_epp_id=producto_epp.id,
        producto_id=producto.id,
        codigo=producto.codigo,
        descripcion=producto.descripcion,
        marca=producto.marca,
        unidad=producto.unidad,
        tipo_epp_id=tipo.id,
        tipo_epp_codigo=tipo.codigo,
        tipo_epp=tipo.nombre,
        talla=producto_epp.talla,
        stock_minimo=(
            producto_epp.stock_minimo
        ),
        stock_actual=stock_actual,
        activo=(
            producto_epp.activo
            and producto.activo
        ),
    )


# =========================================================
# TIPOS EPP
# =========================================================


def crear_tipo_epp(
    db: Session,
    datos: TipoEPPCrear,
    usuario_id: int,
) -> TipoEPPRespuesta:

    contexto_operativo_verificado(db,usuario_id,permiso_codigo='tipos.crear')
    codigo = datos.codigo.strip().upper()
    nombre = datos.nombre.strip()

    existente = db.scalar(
        select(TipoEPP.id).where(
            func.upper(TipoEPP.codigo)
            == codigo
        )
    )

    if existente is not None:
        raise HTTPException(
            status_code=409,
            detail=(
                "Ya existe un tipo EPP "
                "con ese codigo."
            ),
        )

    existente_nombre = db.scalar(
        select(TipoEPP.id).where(
            func.lower(TipoEPP.nombre)
            == nombre.lower()
        )
    )

    if existente_nombre is not None:
        raise HTTPException(
            status_code=409,
            detail=(
                "Ya existe un tipo EPP "
                "con ese nombre."
            ),
        )

    try:
        (
            vida_util_valor,
            vida_util_unidad,
        ) = validar_vida_util(
            datos.vida_util_valor,
            datos.vida_util_unidad,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=400,
            detail=str(exc),
        ) from exc

    tipo = TipoEPP(
        codigo=codigo,
        nombre=nombre,
        categoria=_texto(
            datos.categoria
        ),
        vida_util_valor=(
            vida_util_valor
        ),
        vida_util_unidad=(
            vida_util_unidad
        ),
        factor_riesgo=_texto(
            datos.factor_riesgo
        ),
        descripcion_riesgo=_texto(
            datos.descripcion_riesgo
        ),
        uso=_texto(datos.uso),
        especificaciones=_texto(
            datos.especificaciones
        ),
        norma=_texto(datos.norma),
        activo=True,
    )

    db.add(tipo)
    db.flush()

    registrar_auditoria(
        db=db,
        usuario_id=usuario_id,
        accion="CREAR_TIPO_EPP",
        entidad="TIPO_EPP",
        entidad_id=tipo.id,
        detalle=(
            f"Creado tipo EPP "
            f"{tipo.codigo} - {tipo.nombre}"
        ),
    )

    db.flush()

    return TipoEPPRespuesta.model_validate(
        tipo
    )


def listar_tipos_epp(
    db: Session,
    solo_activos: bool = True,
) -> list[TipoEPPRespuesta]:

    contexto_sesion_verificado(db,permiso_codigo='tipos.ver')
    stmt = select(TipoEPP)

    if solo_activos:
        stmt = stmt.where(
            TipoEPP.activo.is_(True)
        )

    stmt = stmt.order_by(
        TipoEPP.nombre,
        TipoEPP.id,
    )

    tipos = db.scalars(stmt).all()

    return [
        TipoEPPRespuesta.model_validate(
            tipo
        )
        for tipo in tipos
    ]


def actualizar_tipo_epp(
    db: Session,
    tipo_epp_id: int,
    datos: TipoEPPActualizar,
    usuario_id: int,
) -> TipoEPPRespuesta:

    contexto_operativo_verificado(db,usuario_id,permiso_codigo='tipos.editar')
    tipo = _obtener_tipo_epp(
        db=db,
        tipo_epp_id=tipo_epp_id,
        bloquear=True,
    )

    cambios = datos.model_dump(
        exclude_unset=True
    )

    if "nombre" in cambios:
        nombre = cambios["nombre"].strip()

        duplicado = db.scalar(
            select(TipoEPP.id).where(
                func.lower(TipoEPP.nombre)
                == nombre.lower(),
                TipoEPP.id != tipo.id,
            )
        )

        if duplicado is not None:
            raise HTTPException(
                status_code=409,
                detail=(
                    "Ya existe otro tipo EPP "
                    "con ese nombre."
                ),
            )

        tipo.nombre = nombre

    if "categoria" in cambios:
        tipo.categoria = _texto(
            cambios["categoria"]
        )

    if (
        "vida_util_valor" in cambios
        or "vida_util_unidad" in cambios
    ):
        nuevo_valor = cambios.get(
            "vida_util_valor",
            tipo.vida_util_valor,
        )

        nueva_unidad = cambios.get(
            "vida_util_unidad",
            tipo.vida_util_unidad,
        )

        try:
            (
                nuevo_valor,
                nueva_unidad,
            ) = validar_vida_util(
                nuevo_valor,
                nueva_unidad,
            )
        except ValueError as exc:
            raise HTTPException(
                status_code=400,
                detail=str(exc),
            ) from exc

        tipo.vida_util_valor = (
            nuevo_valor
        )

        tipo.vida_util_unidad = (
            nueva_unidad
        )

    if "factor_riesgo" in cambios:
        tipo.factor_riesgo = _texto(
            cambios["factor_riesgo"]
        )

    if "descripcion_riesgo" in cambios:
        tipo.descripcion_riesgo = _texto(
            cambios["descripcion_riesgo"]
        )

    if "uso" in cambios:
        tipo.uso = _texto(
            cambios["uso"]
        )

    if "especificaciones" in cambios:
        tipo.especificaciones = _texto(
            cambios["especificaciones"]
        )

    if "norma" in cambios:
        tipo.norma = _texto(
            cambios["norma"]
        )

    if "activo" in cambios:
        nuevo_estado = cambios["activo"]

        if (
            nuevo_estado is False
            and tipo.activo is True
        ):
            producto_activo = db.scalar(
                select(ProductoEPP.id)
                .where(
                    ProductoEPP.tipo_epp_id
                    == tipo.id,
                    ProductoEPP.activo.is_(True),
                )
                .limit(1)
            )

            if producto_activo is not None:
                raise HTTPException(
                    status_code=409,
                    detail=(
                        "No puede desactivar el "
                        "tipo EPP mientras tenga "
                        "productos EPP activos."
                    ),
                )

        tipo.activo = nuevo_estado

    db.flush()

    registrar_auditoria(
        db=db,
        usuario_id=usuario_id,
        accion="ACTUALIZAR_TIPO_EPP",
        entidad="TIPO_EPP",
        entidad_id=tipo.id,
        detalle=(
            f"Actualizado tipo EPP "
            f"{tipo.codigo}"
        ),
    )

    db.flush()

    return TipoEPPRespuesta.model_validate(
        tipo
    )


# =========================================================
# PRODUCTOS EPP
# =========================================================


def crear_producto_epp(
    db: Session,
    datos: ProductoEPPCrear,
    usuario_id: int,
) -> ProductoEPPRespuesta:

    contexto_operativo_verificado(db,usuario_id,permiso_codigo='productos.crear')
    codigo = datos.codigo.strip().upper()

    codigo_existente = db.scalar(
        select(Producto.id).where(
            func.upper(Producto.codigo)
            == codigo
        )
    )

    if codigo_existente is not None:
        raise HTTPException(
            status_code=409,
            detail=(
                "Ya existe un producto general "
                "con ese codigo."
            ),
        )

    tipo = _obtener_tipo_epp(
        db=db,
        tipo_epp_id=datos.tipo_epp_id,
        bloquear=True,
    )

    if not tipo.activo:
        raise HTTPException(
            status_code=400,
            detail=(
                "El tipo EPP seleccionado "
                "esta inactivo."
            ),
        )

    producto = Producto(
        codigo=codigo,
        descripcion=(
            datos.descripcion.strip()
        ),
        marca=_texto(datos.marca),
        unidad=(
            datos.unidad.strip().upper()
        ),
        activo=True,
    )

    db.add(producto)
    db.flush()

    ficha = ProductoEPP(
        producto_id=producto.id,
        tipo_epp_id=tipo.id,
        talla=_texto(datos.talla),
        stock_minimo=(
            datos.stock_minimo
        ),
        activo=True,
    )

    db.add(ficha)
    db.flush()

    registrar_auditoria(
        db=db,
        usuario_id=usuario_id,
        accion="CREAR_PRODUCTO_EPP",
        entidad="PRODUCTO_EPP",
        entidad_id=ficha.id,
        detalle=(
            f"Creado producto EPP "
            f"{producto.codigo} "
            f"({tipo.nombre})"
        ),
    )

    db.flush()

    return _respuesta_producto(
        db=db,
        producto_epp=ficha,
        producto=producto,
        tipo=tipo,
    )


def listar_productos_epp(
    db: Session,
    tipo_epp_id: int | None = None,
    solo_activos: bool = True,
) -> list[ProductoEPPRespuesta]:

    contexto_sesion_verificado(db,permiso_codigo='productos.ver')
    stmt = (
        select(
            ProductoEPP,
            Producto,
            TipoEPP,
        )
        .join(
            Producto,
            Producto.id
            == ProductoEPP.producto_id,
        )
        .join(
            TipoEPP,
            TipoEPP.id
            == ProductoEPP.tipo_epp_id,
        )
    )

    if tipo_epp_id is not None:
        stmt = stmt.where(
            ProductoEPP.tipo_epp_id
            == tipo_epp_id
        )

    if solo_activos:
        stmt = stmt.where(
            ProductoEPP.activo.is_(True),
            Producto.activo.is_(True),
        )

    stmt = stmt.order_by(
        TipoEPP.nombre,
        ProductoEPP.talla,
        Producto.descripcion,
        Producto.id,
    )

    filas = db.execute(stmt).all()

    return [
        _respuesta_producto(
            db=db,
            producto_epp=ficha,
            producto=producto,
            tipo=tipo,
        )
        for ficha, producto, tipo
        in filas
    ]


def actualizar_producto_epp(
    db: Session,
    producto_epp_id: int,
    datos: ProductoEPPActualizar,
    usuario_id: int,
) -> ProductoEPPRespuesta:

    contexto_operativo_verificado(db,usuario_id,permiso_codigo='productos.editar')
    resultado = db.execute(
        select(
            ProductoEPP,
            Producto,
            TipoEPP,
        )
        .join(
            Producto,
            Producto.id
            == ProductoEPP.producto_id,
        )
        .join(
            TipoEPP,
            TipoEPP.id
            == ProductoEPP.tipo_epp_id,
        )
        .where(
            ProductoEPP.id
            == producto_epp_id
        )
        .with_for_update()
    ).first()

    if resultado is None:
        raise HTTPException(
            status_code=404,
            detail=(
                "Producto EPP no encontrado."
            ),
        )

    ficha, producto, tipo = resultado

    cambios = datos.model_dump(
        exclude_unset=True
    )

    if "descripcion" in cambios:
        producto.descripcion = (
            cambios["descripcion"].strip()
        )

    if "marca" in cambios:
        producto.marca = _texto(
            cambios["marca"]
        )

    if "unidad" in cambios:
        producto.unidad = (
            cambios["unidad"]
            .strip()
            .upper()
        )

    if "tipo_epp_id" in cambios:
        nuevo_tipo = _obtener_tipo_epp(
            db=db,
            tipo_epp_id=(
                cambios["tipo_epp_id"]
            ),
            bloquear=True,
        )

        if not nuevo_tipo.activo:
            raise HTTPException(
                status_code=400,
                detail=(
                    "El nuevo tipo EPP "
                    "esta inactivo."
                ),
            )

        ficha.tipo_epp_id = (
            nuevo_tipo.id
        )

        tipo = nuevo_tipo

    if "talla" in cambios:
        ficha.talla = _texto(
            cambios["talla"]
        )

    if "stock_minimo" in cambios:
        ficha.stock_minimo = (
            cambios["stock_minimo"]
        )

    if "activo" in cambios:
        ficha.activo = cambios["activo"]
        producto.activo = cambios["activo"]

    db.flush()

    registrar_auditoria(
        db=db,
        usuario_id=usuario_id,
        accion="ACTUALIZAR_PRODUCTO_EPP",
        entidad="PRODUCTO_EPP",
        entidad_id=ficha.id,
        detalle=(
            f"Actualizado producto EPP "
            f"{producto.codigo}"
        ),
    )

    db.flush()

    return _respuesta_producto(
        db=db,
        producto_epp=ficha,
        producto=producto,
        tipo=tipo,
    )