from collections import defaultdict
from datetime import date
from decimal import Decimal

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
from app.core.dependencies import requerir_permiso
from app.database.connection import get_db

from app.models.almacen import Almacen

from app.models.consumo_fifo import ConsumoFIFO
from app.models.lote import Lote
from app.models.movimiento import (
    Movimiento,
    MovimientoDetalle,
)
from app.models.producto import Producto
from app.models.proveedor import Proveedor
from app.models.proyecto import Proyecto
from app.models.usuario import Usuario

from app.schemas.movimiento import (
    FIFOAsignacion,
    LoteGenerado,
    MovimientoCompleto,
    MovimientoDetalleItem,
    MovimientoListado,
    MovimientoProveedorCatalogo,
    MovimientoResumen,
)


router = APIRouter(
    prefix="/api/movimientos",
    tags=["Movimientos"],
)


# =========================================================
# LISTAR MOVIMIENTOS
# =========================================================


@router.get(
    "",
    response_model=MovimientoListado,
)
def listar_movimientos(
    buscar: str | None = Query(
        default=None,
        max_length=100,
        description=(
            "Busca por documento, motivo, usuario, "
            "codigo, producto o marca."
        ),
    ),
    tipo: str | None = Query(
        default=None,
        description=(
            "COMPRA, ENTREGA, DEVOLUCION, "
            "AJUSTE_POSITIVO o AJUSTE_NEGATIVO."
        ),
    ),
    proyecto_id: int | None = Query(
        default=None,
        ge=1,
        description=(
            "ID del proyecto seleccionado "
            "desde el catalogo."
        ),
    ),
    proveedor_id: int | None = Query(
        default=None,
        ge=1,
        description=(
            "ID del proveedor seleccionado "
            "desde el catalogo."
        ),
    ),
    fecha_desde: date | None = Query(
        default=None,
    ),
    fecha_hasta: date | None = Query(
        default=None,
    ),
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
        requerir_permiso('movimientos.ver')
    ),
):
    filtros = []

    if buscar:
        buscar = buscar.strip()

        if buscar:
            patron = f"%{buscar}%"

            filtros.append(
                or_(
                    Movimiento.numero_documento.ilike(
                        patron
                    ),
                    # Sin documento propio, una entrega se busca por su número de movimiento.
                    Movimiento.id == (int(buscar.strip().lstrip('#')) if buscar.strip().lstrip('#').isdigit() and len(buscar.strip()) < 10 else -1),
                    Movimiento.motivo.ilike(
                        patron
                    ),
                    Movimiento.observacion.ilike(
                        patron
                    ),
                    Usuario.username.ilike(
                        patron
                    ),
                    Usuario.nombre.ilike(
                        patron
                    ),
                    Movimiento.usuario_legacy.ilike(
                        patron
                    ),
                    Producto.codigo.ilike(
                        patron
                    ),
                    MovimientoDetalle.descripcion_snapshot.ilike(
                        patron
                    ),
                    MovimientoDetalle.marca_snapshot.ilike(
                        patron
                    ),
                )
            )

    if proyecto_id:
        filtros.append(
            Movimiento.proyecto_id
            == proyecto_id
        )

    if proveedor_id:
        filtros.append(
            Movimiento.proveedor_id
            == proveedor_id
        )

    if tipo:
        tipo = tipo.strip().upper()

        if tipo:
            filtros.append(
                Movimiento.tipo == tipo
            )

    if fecha_desde:
        filtros.append(
            Movimiento.fecha
            >= fecha_desde
        )

    if fecha_hasta:
        filtros.append(
            Movimiento.fecha
            <= fecha_hasta
        )

    def aplicar_joins(stmt):
        return (
            stmt
            .select_from(
                MovimientoDetalle
            )
            .join(
                Movimiento,
                Movimiento.id
                == MovimientoDetalle.movimiento_id,
            )
            .join(
                Producto,
                Producto.id
                == MovimientoDetalle.producto_id,
            )
            .join(
                Almacen,
                Almacen.id
                == Movimiento.almacen_id,
            )
            .outerjoin(
                Proyecto,
                Proyecto.id
                == Movimiento.proyecto_id,
            )
            .outerjoin(
                Proveedor,
                Proveedor.id
                == Movimiento.proveedor_id,
            )
            .outerjoin(
                Usuario,
                Usuario.id
                == Movimiento.usuario_id,
            )
        )

    stmt_total = aplicar_joins(
        select(
            func.count(
                MovimientoDetalle.id
            )
        )
    )

    if filtros:
        stmt_total = (
            stmt_total.where(
                *filtros
            )
        )

    total = (
        db.scalar(
            stmt_total
        )
        or 0
    )

    stmt = aplicar_joins(
        select(
            Movimiento.id,
            MovimientoDetalle.id.label(
                "detalle_id"
            ),
            Movimiento.fecha,
            Movimiento.tipo,

            Almacen.codigo.label(
                "almacen_codigo"
            ),
            Almacen.nombre.label(
                "almacen_nombre"
            ),

            Proyecto.nombre.label(
                "proyecto"
            ),
            Proveedor.razon_social.label(
                "proveedor"
            ),

            Movimiento.tipo_documento,
            Movimiento.numero_documento,
            Movimiento.motivo,

            Movimiento.usuario_id,

            func.coalesce(
                Usuario.username,
                Movimiento.usuario_legacy,
            ).label(
                "usuario"
            ),

            func.coalesce(
                Usuario.nombre,
                Movimiento.usuario_legacy,
            ).label(
                "usuario_nombre"
            ),

            Usuario.rol.label(
                "usuario_rol"
            ),

            Movimiento.estado,
            Movimiento.origen,

            MovimientoDetalle.producto_id,

            Producto.codigo.label(
                "codigo"
            ),

            MovimientoDetalle.descripcion_snapshot.label(
                "descripcion"
            ),

            MovimientoDetalle.marca_snapshot.label(
                "marca"
            ),

            MovimientoDetalle.unidad_snapshot.label(
                "unidad"
            ),

            MovimientoDetalle.cantidad.label(
                "cantidad"
            ),

            MovimientoDetalle.costo_unitario.label(
                "costo_unitario"
            ),

            MovimientoDetalle.costo_total.label(
                "costo_total"
            ),

            MovimientoDetalle.metodo_valorizacion.label(
                "metodo_valorizacion"
            ),
        )
    )

    if filtros:
        stmt = stmt.where(
            *filtros
        )

    stmt = (
        stmt
        .order_by(
            Movimiento.fecha.desc(),
            Movimiento.id.desc(),
            MovimientoDetalle.id.asc(),
        )
        .offset(
            (pagina - 1)
            * limite
        )
        .limit(
            limite
        )
    )

    filas = db.execute(stmt).all()

    items = [
        MovimientoResumen(
            id=fila.id,
            detalle_id=fila.detalle_id,

            fecha=fila.fecha,
            tipo=fila.tipo,

            almacen_codigo=(
                fila.almacen_codigo
            ),
            almacen_nombre=(
                fila.almacen_nombre
            ),

            proyecto=fila.proyecto,
            proveedor=fila.proveedor,

            tipo_documento=(
                fila.tipo_documento
            ),
            numero_documento=(
                fila.numero_documento
            ),

            motivo=fila.motivo,

            usuario_id=fila.usuario_id,
            usuario=fila.usuario,
            usuario_nombre=(
                fila.usuario_nombre
            ),
            usuario_rol=fila.usuario_rol,

            estado=fila.estado,
            origen=fila.origen,

            producto_id=fila.producto_id,
            codigo=fila.codigo,
            descripcion=fila.descripcion,
            marca=fila.marca,
            unidad=fila.unidad,

            cantidad=fila.cantidad,
            costo_unitario=(
                fila.costo_unitario
            ),
            costo_total=fila.costo_total,
            metodo_valorizacion=(
                fila.metodo_valorizacion
            ),

            productos=1,
            cantidad_total=fila.cantidad,
        )
        for fila in filas
    ]

    total_paginas = (
        (
            total
            + limite
            - 1
        )
        // limite
        if total
        else 0
    )

    return MovimientoListado(
        total=total,
        pagina=pagina,
        limite=limite,
        total_paginas=total_paginas,
        items=items,
    )


# =========================================================
# CATALOGO DE PROVEEDORES PARA FILTROS
# =========================================================


@router.get(
    "/catalogos/proveedores",
    response_model=list[
        MovimientoProveedorCatalogo
    ],
)
def listar_proveedores_movimiento(
    db: Session = Depends(get_db),
    usuario_actual: Usuario = Depends(
        requerir_permiso(
            "inventario.catalogos.ver",
        )
    ),
):
    stmt = (
        select(
            Proveedor.id,
            Proveedor.razon_social,
            Proveedor.estado,
        )
        .order_by(
            Proveedor.razon_social
        )
    )

    filas = db.execute(stmt).all()

    return [
        MovimientoProveedorCatalogo(
            id=fila.id,
            razon_social=fila.razon_social,
            estado=fila.estado,
        )
        for fila in filas
    ]


# =========================================================
# OBTENER MOVIMIENTO COMPLETO
# =========================================================


@router.get(
    "/{movimiento_id}",
    response_model=MovimientoCompleto,
)
def obtener_movimiento(
    movimiento_id: int,
    db: Session = Depends(get_db),
    usuario_actual: Usuario = Depends(
        requerir_permiso(
            "movimientos.ver",
        )
    ),
):
    # =====================================================
    # 1. CABECERA
    # =====================================================

    stmt_movimiento = (
        select(
            Movimiento,

            Proyecto.nombre.label(
                "proyecto"
            ),

            Proveedor.razon_social.label(
                "proveedor"
            ),

            func.coalesce(
                Usuario.username,
                Movimiento.usuario_legacy,
            ).label(
                "usuario"
            ),

            func.coalesce(
                Usuario.nombre,
                Movimiento.usuario_legacy,
            ).label(
                "usuario_nombre"
            ),

            Usuario.rol.label(
                "usuario_rol"
            ),
        )
        .outerjoin(
            Proyecto,
            Proyecto.id
            == Movimiento.proyecto_id,
        )
        .outerjoin(
            Proveedor,
            Proveedor.id
            == Movimiento.proveedor_id,
        )
        .outerjoin(
            Usuario,
            Usuario.id
            == Movimiento.usuario_id,
        )
        .where(
            Movimiento.id
            == movimiento_id
        )
    )

    fila_movimiento = (
        db.execute(
            stmt_movimiento
        ).first()
    )

    if fila_movimiento is None:
        raise HTTPException(
            status_code=404,
            detail=(
                "Movimiento no encontrado."
            ),
        )

    movimiento = (
        fila_movimiento[0]
    )

    proyecto = (
        fila_movimiento.proyecto
    )

    proveedor = (
        fila_movimiento.proveedor
    )

    usuario = (
        fila_movimiento.usuario
    )

    usuario_nombre = (
        fila_movimiento.usuario_nombre
    )

    usuario_rol = (
        fila_movimiento.usuario_rol
    )

    # =====================================================
    # 2. DETALLES
    # =====================================================

    stmt_detalles = (
        select(
            MovimientoDetalle,
            Producto.codigo,
        )
        .join(
            Producto,
            Producto.id
            == MovimientoDetalle.producto_id,
        )
        .where(
            MovimientoDetalle.movimiento_id
            == movimiento_id
        )
        .order_by(
            MovimientoDetalle.id
        )
    )

    filas_detalles = (
        db.execute(
            stmt_detalles
        ).all()
    )

    ids_detalles = [
        fila[0].id
        for fila in filas_detalles
    ]

    # =====================================================
    # 3. CONSUMOS FIFO
    # =====================================================

    fifo_por_detalle = defaultdict(
        list
    )

    if ids_detalles:

        stmt_fifo = (
            select(
                ConsumoFIFO,
                Lote,
            )
            .join(
                Lote,
                Lote.id
                == ConsumoFIFO.lote_id,
            )
            .where(
                ConsumoFIFO.movimiento_detalle_id.in_(
                    ids_detalles
                )
            )
            .order_by(
                ConsumoFIFO.movimiento_detalle_id,
                Lote.fecha_entrada,
                Lote.id,
                ConsumoFIFO.id,
            )
        )

        filas_fifo = (
            db.execute(
                stmt_fifo
            ).all()
        )

        for consumo, lote in filas_fifo:

            fifo_por_detalle[
                consumo.movimiento_detalle_id
            ].append(
                FIFOAsignacion(
                    consumo_id=(
                        consumo.id
                    ),

                    legacy_id=(
                        consumo.legacy_id
                    ),

                    lote_id=(
                        lote.id
                    ),

                    lote_legacy_id=(
                        lote.legacy_id
                    ),

                    fecha_entrada=(
                        lote.fecha_entrada
                    ),

                    tipo_entrada=(
                        lote.tipo_entrada
                    ),

                    documento_lote=(
                        lote.documento_legacy
                    ),

                    cantidad_consumida=(
                        consumo.cantidad_consumida
                    ),

                    costo_unitario_real=(
                        consumo.costo_unitario_real
                    ),

                    costo_total_real=(
                        consumo.costo_total_real
                    ),

                    metodo=(
                        consumo.metodo
                    ),
                )
            )

    # =====================================================
    # 4. LOTES GENERADOS
    # =====================================================

    lotes_generados_por_detalle = defaultdict(
        list
    )

    if ids_detalles:

        stmt_lotes_generados = (
            select(
                Lote
            )
            .where(
                Lote.movimiento_detalle_origen_id.in_(
                    ids_detalles
                )
            )
            .order_by(
                Lote.movimiento_detalle_origen_id,
                Lote.id,
            )
        )

        lotes_generados = (
            db.scalars(
                stmt_lotes_generados
            ).all()
        )

        for lote in lotes_generados:

            lotes_generados_por_detalle[
                lote.movimiento_detalle_origen_id
            ].append(
                LoteGenerado(
                    lote_id=lote.id,

                    legacy_id=(
                        lote.legacy_id
                    ),

                    fecha_entrada=(
                        lote.fecha_entrada
                    ),

                    tipo_entrada=(
                        lote.tipo_entrada
                    ),

                    documento_legacy=(
                        lote.documento_legacy
                    ),

                    referencia_legacy=(
                        lote.referencia_legacy
                    ),

                    cantidad_inicial=(
                        lote.cantidad_inicial
                    ),

                    cantidad_disponible=(
                        lote.cantidad_disponible
                    ),

                    costo_unitario=(
                        lote.costo_unitario
                    ),
                )
            )

    # =====================================================
    # 5. CONSTRUIR DETALLES
    # =====================================================

    detalles = []

    cantidad_total = Decimal("0")
    costo_total = Decimal("0")

    for fila in filas_detalles:

        detalle = fila[0]
        codigo = fila.codigo

        cantidad_total += (
            detalle.cantidad
        )

        if (
            detalle.costo_total
            is not None
        ):
            costo_total += (
                detalle.costo_total
            )

        asignaciones_fifo = (
            fifo_por_detalle.get(
                detalle.id,
                [],
            )
        )

        cantidad_fifo = sum(
            (
                asignacion.cantidad_consumida
                for asignacion
                in asignaciones_fifo
            ),
            Decimal("0"),
        )

        costo_fifo_total = sum(
            (
                asignacion.costo_total_real
                for asignacion
                in asignaciones_fifo
            ),
            Decimal("0"),
        )

        lotes_del_detalle = (
            lotes_generados_por_detalle.get(
                detalle.id,
                [],
            )
        )

        detalles.append(
            MovimientoDetalleItem(
                id=detalle.id,

                legacy_id=(
                    detalle.legacy_id
                ),

                producto_id=(
                    detalle.producto_id
                ),

                codigo=codigo,

                descripcion=(
                    detalle.descripcion_snapshot
                ),

                marca=(
                    detalle.marca_snapshot
                ),

                unidad=(
                    detalle.unidad_snapshot
                ),

                cantidad=(
                    detalle.cantidad
                ),

                costo_unitario=(
                    detalle.costo_unitario
                ),

                costo_total=(
                    detalle.costo_total
                ),

                metodo_valorizacion=(
                    detalle.metodo_valorizacion
                ),

                cantidad_fifo=(
                    cantidad_fifo
                ),

                costo_fifo_total=(
                    costo_fifo_total
                ),

                fifo=(
                    asignaciones_fifo
                ),

                lotes_generados=(
                    lotes_del_detalle
                ),
            )
        )

    # =====================================================
    # 6. RESPUESTA FINAL
    # =====================================================

    return MovimientoCompleto(
        id=movimiento.id,

        fecha=movimiento.fecha,

        tipo=movimiento.tipo,

        proyecto=proyecto,

        proveedor=proveedor,

        tipo_documento=(
            movimiento.tipo_documento
        ),

        numero_documento=(
            movimiento.numero_documento
        ),

        motivo=(
            movimiento.motivo
        ),

        observacion=(
            movimiento.observacion
        ),

        usuario_id=(
            movimiento.usuario_id
        ),

        usuario=(
            usuario
        ),

        usuario_nombre=(
            usuario_nombre
        ),

        usuario_rol=(
            usuario_rol
        ),

        estado=(
            movimiento.estado
        ),

        origen=(
            movimiento.origen
        ),

        usuario_legacy=(
            movimiento.usuario_legacy
        ),

        fecha_registro_legacy=(
            movimiento.fecha_registro_legacy
        ),

        productos=len(
            detalles
        ),

        cantidad_total=(
            cantidad_total
        ),

        costo_total=(
            costo_total
        ),

        detalles=(
            detalles
        ),
    )