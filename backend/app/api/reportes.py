from datetime import date, timedelta
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from app.core.dependencies import requerir_roles
from app.core.dependencies import requerir_permiso
from app.database.connection import get_db
from app.models.almacen import Almacen
from app.models.movimiento import Movimiento, MovimientoDetalle
from app.models.producto import Producto
from app.models.proveedor import Proveedor
from app.models.proyecto import Proyecto
from app.models.usuario import Usuario
from app.schemas.reporte import (
    ReporteAnalitica,
    ReporteAnaliticaProducto,
    ReporteAnaliticaProyecto,
    ReporteMovimientoTipo,
    ReporteCatalogoItem,
    ReporteDistribucionItem,
    ReporteInventarioCatalogos,
    ReporteInventarioKpis,
    ReporteKpisAnterior,
    ReporteInventarioRespuesta,
    ReportePeriodo,
    ReporteProductoItem,
    ReporteProveedorItem,
    ReporteProyectoItem,
    ReporteTendenciaItem,
)


router = APIRouter(
    prefix="/api/reportes",
    tags=["Reportes"],
)


TIPOS_COMPRA = ("COMPRA",)
TIPOS_CONSUMO = (
    "ENTREGA",
    "HISTORICO_EPP",
)
TIPOS_DEVOLUCION = ("DEVOLUCION",)
TIPOS_APERTURA = ("APERTURA",)
TIPOS_AJUSTE_POSITIVO = ("AJUSTE_POSITIVO",)
TIPOS_AJUSTE_NEGATIVO = ("AJUSTE_NEGATIVO",)
TIPOS_AJUSTES = (
    "AJUSTE_POSITIVO",
    "AJUSTE_NEGATIVO",
)


def _decimal(valor) -> Decimal:
    if valor is None:
        return Decimal("0")

    if isinstance(valor, Decimal):
        return valor

    return Decimal(str(valor))


def _resolver_periodo(
    fecha_desde: date | None,
    fecha_hasta: date | None,
) -> tuple[date, date, date, date]:
    hoy = date.today()
    hasta = fecha_hasta or hoy
    desde = fecha_desde or hasta.replace(day=1)

    if desde > hasta:
        raise HTTPException(
            status_code=400,
            detail=(
                "La fecha desde no puede ser "
                "posterior a la fecha hasta."
            ),
        )

    dias = (hasta - desde).days + 1
    anterior_hasta = desde - timedelta(days=1)
    anterior_desde = (
        anterior_hasta
        - timedelta(days=dias - 1)
    )

    return (
        desde,
        hasta,
        anterior_desde,
        anterior_hasta,
    )


def _filtros(
    desde: date,
    hasta: date,
    proyecto_id: int | None,
    proveedor_id: int | None,
    almacen_id: int | None,
):
    filtros = [
        Movimiento.estado == "CONFIRMADO",
        Movimiento.fecha >= desde,
        Movimiento.fecha <= hasta,
    ]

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

    if almacen_id:
        filtros.append(
            Movimiento.almacen_id
            == almacen_id
        )

    return filtros


def _obtener_kpis(
    db: Session,
    desde: date,
    hasta: date,
    proyecto_id: int | None,
    proveedor_id: int | None,
    almacen_id: int | None,
):
    costo = func.coalesce(
        MovimientoDetalle.costo_total,
        0,
    )

    def suma_tipos(tipos: tuple[str, ...]):
        return func.coalesce(
            func.sum(
                case(
                    (
                        Movimiento.tipo.in_(tipos),
                        costo,
                    ),
                    else_=0,
                )
            ),
            0,
        )

    stmt = (
        select(
            func.count(
                func.distinct(Movimiento.id)
            ).label("total_movimientos"),
            func.coalesce(
                func.sum(costo),
                0,
            ).label("valor_movido"),
            suma_tipos(TIPOS_COMPRA).label(
                "compras_valor"
            ),
            suma_tipos(TIPOS_CONSUMO).label(
                "entregas_valor"
            ),
            suma_tipos(TIPOS_DEVOLUCION).label(
                "devoluciones_valor"
            ),
            suma_tipos(TIPOS_APERTURA).label(
                "apertura_valor"
            ),
            suma_tipos(TIPOS_AJUSTE_POSITIVO).label(
                "ajustes_positivos_valor"
            ),
            suma_tipos(TIPOS_AJUSTE_NEGATIVO).label(
                "ajustes_negativos_valor"
            ),
        )
        .select_from(Movimiento)
        .join(
            MovimientoDetalle,
            MovimientoDetalle.movimiento_id
            == Movimiento.id,
        )
        .where(
            *_filtros(
                desde,
                hasta,
                proyecto_id,
                proveedor_id,
                almacen_id,
            )
        )
    )

    return db.execute(stmt).one()


def _variacion(
    actual: Decimal,
    anterior: Decimal,
) -> float | None:
    if anterior == 0:
        return None

    return round(
        float(
            (
                (actual - anterior)
                / anterior
            )
            * Decimal("100")
        ),
        2,
    )


def _meses_entre(
    desde: date,
    hasta: date,
):
    year = desde.year
    month = desde.month

    while (
        year < hasta.year
        or (
            year == hasta.year
            and month <= hasta.month
        )
    ):
        yield f"{year:04d}-{month:02d}"

        if month == 12:
            year += 1
            month = 1
        else:
            month += 1


LIMITE_ANALITICA = 500


def _obtener_analitica(
    db: Session,
    filtros_actuales: list,
) -> ReporteAnalitica:
    """UAT-009B: listas completas para rankings inversos, Pareto, devoluciones y movimientos por tipo.

    Mismas condiciones que el resto del reporte (CONFIRMADO, periodo y filtros); solo lectura."""
    costo = func.coalesce(
        MovimientoDetalle.costo_total,
        0,
    )
    cantidad = func.coalesce(
        MovimientoDetalle.cantidad,
        0,
    )
    es_consumo = Movimiento.tipo.in_(TIPOS_CONSUMO)
    es_devolucion = Movimiento.tipo.in_(TIPOS_DEVOLUCION)

    def suma(condicion, valor):
        return func.coalesce(
            func.sum(case((condicion, valor), else_=0)),
            0,
        )

    entregas = suma(es_consumo, costo)
    devoluciones = suma(es_devolucion, costo)
    consumo = entregas - devoluciones
    base = (
        select()
        .select_from(Movimiento)
        .join(
            MovimientoDetalle,
            MovimientoDetalle.movimiento_id
            == Movimiento.id,
        )
    )
    filtro_consumo = (
        *filtros_actuales,
        Movimiento.tipo.in_(
            TIPOS_CONSUMO
            + TIPOS_DEVOLUCION
        ),
    )

    proyectos = db.execute(
        base.add_columns(
            Proyecto.id,
            Proyecto.nombre,
            entregas.label("entregas"),
            devoluciones.label("devoluciones"),
        )
        .join(Proyecto, Proyecto.id == Movimiento.proyecto_id)
        .where(*filtro_consumo)
        .group_by(Proyecto.id, Proyecto.nombre)
        .order_by(consumo.desc(), Proyecto.nombre)
        .limit(LIMITE_ANALITICA + 1)
    ).all()

    productos = db.execute(
        base.add_columns(
            Producto.id,
            Producto.codigo,
            Producto.descripcion,
            Producto.unidad,
            (
                suma(es_consumo, cantidad)
                - suma(es_devolucion, cantidad)
            ).label("cantidad_neta"),
            suma(es_devolucion, cantidad).label(
                "cantidad_devuelta"
            ),
            entregas.label("entregas"),
            devoluciones.label("devoluciones"),
        )
        .join(Producto, Producto.id == MovimientoDetalle.producto_id)
        .where(*filtro_consumo)
        .group_by(
            Producto.id,
            Producto.codigo,
            Producto.descripcion,
            Producto.unidad,
        )
        .order_by(consumo.desc(), Producto.codigo)
        .limit(LIMITE_ANALITICA + 1)
    ).all()

    proveedores = db.execute(
        base.add_columns(
            Proveedor.id,
            Proveedor.razon_social,
            func.count(func.distinct(Movimiento.id)).label("compras"),
            func.coalesce(func.sum(costo), 0).label("valor"),
        )
        .join(Proveedor, Proveedor.id == Movimiento.proveedor_id)
        .where(
            *filtros_actuales,
            Movimiento.tipo.in_(TIPOS_COMPRA),
        )
        .group_by(Proveedor.id, Proveedor.razon_social)
        .order_by(func.sum(costo).desc(), Proveedor.razon_social)
        .limit(LIMITE_ANALITICA + 1)
    ).all()

    movimientos_tipo = db.execute(
        base.add_columns(
            Movimiento.tipo,
            func.count(func.distinct(Movimiento.id)).label("movimientos"),
            func.coalesce(func.sum(costo), 0).label("valor"),
        )
        .where(*filtros_actuales)
        .group_by(Movimiento.tipo)
        .order_by(Movimiento.tipo)
    ).all()

    return ReporteAnalitica(
        limite=LIMITE_ANALITICA,
        truncado=any(
            len(filas) > LIMITE_ANALITICA
            for filas in (proyectos, productos, proveedores)
        ),
        proyectos=[
            ReporteAnaliticaProyecto(
                proyecto_id=item.id,
                nombre=item.nombre,
                valor_entregas=_decimal(item.entregas),
                valor_devoluciones=_decimal(item.devoluciones),
                valor_consumo=(
                    _decimal(item.entregas)
                    - _decimal(item.devoluciones)
                ),
            )
            for item in proyectos[:LIMITE_ANALITICA]
        ],
        productos=[
            ReporteAnaliticaProducto(
                producto_id=item.id,
                codigo=item.codigo,
                descripcion=item.descripcion,
                unidad=item.unidad,
                cantidad_neta=_decimal(item.cantidad_neta),
                cantidad_devuelta=_decimal(item.cantidad_devuelta),
                valor_entregas=_decimal(item.entregas),
                valor_devoluciones=_decimal(item.devoluciones),
                valor_consumo=(
                    _decimal(item.entregas)
                    - _decimal(item.devoluciones)
                ),
            )
            for item in productos[:LIMITE_ANALITICA]
        ],
        proveedores=[
            ReporteProveedorItem(
                proveedor_id=item.id,
                razon_social=item.razon_social,
                compras=int(item.compras or 0),
                valor_compras=_decimal(item.valor),
            )
            for item in proveedores[:LIMITE_ANALITICA]
        ],
        movimientos_tipo=[
            ReporteMovimientoTipo(
                tipo=item.tipo,
                movimientos=int(item.movimientos or 0),
                valor=_decimal(item.valor),
            )
            for item in movimientos_tipo
        ],
    )


@router.get(
    "/inventario/catalogos",
    response_model=ReporteInventarioCatalogos,
)
def obtener_catalogos_reporte(
    db: Session = Depends(get_db),
    usuario_actual: Usuario = Depends(
        requerir_permiso('inventario.catalogos.ver')
    ),
):
    almacenes = db.execute(
        select(
            Almacen.id,
            Almacen.codigo,
            Almacen.nombre,
            Almacen.activo,
        ).order_by(
            Almacen.codigo
        )
    ).all()

    proyectos = db.execute(
        select(
            Proyecto.id,
            Proyecto.nombre,
            Proyecto.estado,
        ).order_by(
            Proyecto.nombre
        )
    ).all()

    proveedores = db.execute(
        select(
            Proveedor.id,
            Proveedor.razon_social,
            Proveedor.estado,
        ).order_by(
            Proveedor.razon_social
        )
    ).all()

    return ReporteInventarioCatalogos(
        almacenes=[
            ReporteCatalogoItem(
                id=item.id,
                codigo=item.codigo,
                nombre=item.nombre,
                estado=(
                    "ACTIVO"
                    if item.activo
                    else "INACTIVO"
                ),
            )
            for item in almacenes
        ],
        proyectos=[
            ReporteCatalogoItem(
                id=item.id,
                nombre=item.nombre,
                estado=item.estado,
            )
            for item in proyectos
        ],
        proveedores=[
            ReporteCatalogoItem(
                id=item.id,
                nombre=item.razon_social,
                estado=item.estado,
            )
            for item in proveedores
        ],
    )


@router.get(
    "/inventario",
    response_model=ReporteInventarioRespuesta,
)
def obtener_reporte_inventario(
    fecha_desde: date | None = Query(default=None),
    fecha_hasta: date | None = Query(default=None),
    proyecto_id: int | None = Query(default=None, ge=1),
    proveedor_id: int | None = Query(default=None, ge=1),
    almacen_id: int | None = Query(default=None, ge=1),
    db: Session = Depends(get_db),
    usuario_actual: Usuario = Depends(
        requerir_permiso('inventario.ver')
    ),
):
    (
        desde,
        hasta,
        anterior_desde,
        anterior_hasta,
    ) = _resolver_periodo(
        fecha_desde,
        fecha_hasta,
    )

    actual = _obtener_kpis(
        db,
        desde,
        hasta,
        proyecto_id,
        proveedor_id,
        almacen_id,
    )

    anterior = _obtener_kpis(
        db,
        anterior_desde,
        anterior_hasta,
        proyecto_id,
        proveedor_id,
        almacen_id,
    )

    compras = _decimal(
        actual.compras_valor
    )
    entregas = _decimal(
        actual.entregas_valor
    )
    devoluciones = _decimal(
        actual.devoluciones_valor
    )
    consumo_neto = entregas - devoluciones

    consumo_anterior = (
        _decimal(anterior.entregas_valor)
        - _decimal(anterior.devoluciones_valor)
    )

    variacion_consumo_pct = _variacion(
        consumo_neto,
        consumo_anterior,
    )

    kpis = ReporteInventarioKpis(
        total_movimientos=int(
            actual.total_movimientos or 0
        ),
        valor_movido=_decimal(
            actual.valor_movido
        ),
        compras_valor=compras,
        entregas_valor=entregas,
        devoluciones_valor=devoluciones,
        apertura_valor=_decimal(
            actual.apertura_valor
        ),
        consumo_neto=consumo_neto,
        ajustes_positivos_valor=_decimal(
            actual.ajustes_positivos_valor
        ),
        ajustes_negativos_valor=_decimal(
            actual.ajustes_negativos_valor
        ),
        variacion_consumo_pct=(
            variacion_consumo_pct
        ),
    )

    filtros_actuales = _filtros(
        desde,
        hasta,
        proyecto_id,
        proveedor_id,
        almacen_id,
    )

    costo = func.coalesce(
        MovimientoDetalle.costo_total,
        0,
    )
    cantidad = func.coalesce(
        MovimientoDetalle.cantidad,
        0,
    )

    def suma_tipos(tipos: tuple[str, ...]):
        return func.coalesce(
            func.sum(
                case(
                    (
                        Movimiento.tipo.in_(tipos),
                        costo,
                    ),
                    else_=0,
                )
            ),
            0,
        )

    periodo_expr = func.to_char(
        func.date_trunc(
            "month",
            Movimiento.fecha,
        ),
        "YYYY-MM",
    )

    tendencia_rows = db.execute(
        select(
            periodo_expr.label("periodo"),
            suma_tipos(TIPOS_COMPRA).label(
                "compras"
            ),
            suma_tipos(TIPOS_CONSUMO).label(
                "entregas"
            ),
            suma_tipos(TIPOS_DEVOLUCION).label(
                "devoluciones"
            ),
            suma_tipos(TIPOS_APERTURA).label(
                "apertura"
            ),
            func.coalesce(
                func.sum(
                    case(
                        (
                            Movimiento.tipo.in_(
                                TIPOS_AJUSTES
                            ),
                            costo,
                        ),
                        else_=0,
                    )
                ),
                0,
            ).label("ajustes"),
        )
        .select_from(Movimiento)
        .join(
            MovimientoDetalle,
            MovimientoDetalle.movimiento_id
            == Movimiento.id,
        )
        .where(*filtros_actuales)
        .group_by(periodo_expr)
        .order_by(periodo_expr)
    ).all()

    tendencia_por_mes = {
        item.periodo: item
        for item in tendencia_rows
    }

    tendencia = []

    for periodo in _meses_entre(
        desde,
        hasta,
    ):
        item = tendencia_por_mes.get(
            periodo
        )

        tendencia.append(
            ReporteTendenciaItem(
                periodo=periodo,
                compras=(
                    _decimal(item.compras)
                    if item
                    else Decimal("0")
                ),
                entregas=(
                    _decimal(item.entregas)
                    if item
                    else Decimal("0")
                ),
                devoluciones=(
                    _decimal(item.devoluciones)
                    if item
                    else Decimal("0")
                ),
                apertura=(
                    _decimal(item.apertura)
                    if item
                    else Decimal("0")
                ),
                ajustes=(
                    _decimal(item.ajustes)
                    if item
                    else Decimal("0")
                ),
            )
        )

    categoria_tipo = case(
        (
            Movimiento.tipo.in_(TIPOS_COMPRA),
            "COMPRA",
        ),
        (
            Movimiento.tipo.in_(TIPOS_CONSUMO),
            "CONSUMO",
        ),
        (
            Movimiento.tipo.in_(TIPOS_DEVOLUCION),
            "DEVOLUCION",
        ),
        (
            Movimiento.tipo.in_(TIPOS_APERTURA),
            "APERTURA",
        ),
        (
            Movimiento.tipo.in_(TIPOS_AJUSTES),
            "AJUSTES",
        ),
        else_="OTROS",
    )

    distribucion_rows = db.execute(
        select(
            categoria_tipo.label("tipo"),
            func.count(
                func.distinct(Movimiento.id)
            ).label("movimientos"),
            func.coalesce(
                func.sum(costo),
                0,
            ).label("valor"),
        )
        .select_from(Movimiento)
        .join(
            MovimientoDetalle,
            MovimientoDetalle.movimiento_id
            == Movimiento.id,
        )
        .where(*filtros_actuales)
        .group_by(categoria_tipo)
        .order_by(
            func.sum(costo).desc()
        )
    ).all()

    distribucion = [
        ReporteDistribucionItem(
            tipo=item.tipo,
            movimientos=int(
                item.movimientos or 0
            ),
            valor=_decimal(item.valor),
        )
        for item in distribucion_rows
    ]

    valor_consumo_expr = func.coalesce(
        func.sum(
            case(
                (
                    Movimiento.tipo.in_(
                        TIPOS_CONSUMO
                    ),
                    costo,
                ),
                (
                    Movimiento.tipo
                    == "DEVOLUCION",
                    -costo,
                ),
                else_=0,
            )
        ),
        0,
    )

    top_proyectos = [
        ReporteProyectoItem(
            proyecto_id=item.proyecto_id,
            nombre=item.nombre,
            valor_consumo=_decimal(
                item.valor_consumo
            ),
        )
        for item in db.execute(
            select(
                Proyecto.id.label(
                    "proyecto_id"
                ),
                Proyecto.nombre,
                valor_consumo_expr.label(
                    "valor_consumo"
                ),
            )
            .select_from(Movimiento)
            .join(
                MovimientoDetalle,
                MovimientoDetalle.movimiento_id
                == Movimiento.id,
            )
            .join(
                Proyecto,
                Proyecto.id
                == Movimiento.proyecto_id,
            )
            .where(
                *filtros_actuales,
                Movimiento.tipo.in_(
                    TIPOS_CONSUMO
                    + TIPOS_DEVOLUCION
                ),
            )
            .group_by(
                Proyecto.id,
                Proyecto.nombre,
            )
            .having(
                valor_consumo_expr > 0
            )
            .order_by(
                valor_consumo_expr.desc()
            )
            .limit(5)
        ).all()
    ]

    cantidad_neta_expr = func.coalesce(
        func.sum(
            case(
                (
                    Movimiento.tipo.in_(
                        TIPOS_CONSUMO
                    ),
                    cantidad,
                ),
                (
                    Movimiento.tipo
                    == "DEVOLUCION",
                    -cantidad,
                ),
                else_=0,
            )
        ),
        0,
    )

    top_productos = [
        ReporteProductoItem(
            producto_id=item.producto_id,
            codigo=item.codigo,
            descripcion=item.descripcion,
            unidad=item.unidad,
            cantidad_neta=_decimal(
                item.cantidad_neta
            ),
            valor_consumo=_decimal(
                item.valor_consumo
            ),
        )
        for item in db.execute(
            select(
                Producto.id.label(
                    "producto_id"
                ),
                Producto.codigo,
                Producto.descripcion,
                Producto.unidad,
                cantidad_neta_expr.label(
                    "cantidad_neta"
                ),
                valor_consumo_expr.label(
                    "valor_consumo"
                ),
            )
            .select_from(Movimiento)
            .join(
                MovimientoDetalle,
                MovimientoDetalle.movimiento_id
                == Movimiento.id,
            )
            .join(
                Producto,
                Producto.id
                == MovimientoDetalle.producto_id,
            )
            .where(
                *filtros_actuales,
                Movimiento.tipo.in_(
                    TIPOS_CONSUMO
                    + TIPOS_DEVOLUCION
                ),
            )
            .group_by(
                Producto.id,
                Producto.codigo,
                Producto.descripcion,
                Producto.unidad,
            )
            .having(
                valor_consumo_expr > 0
            )
            .order_by(
                valor_consumo_expr.desc()
            )
            .limit(8)
        ).all()
    ]

    top_proveedores = [
        ReporteProveedorItem(
            proveedor_id=item.proveedor_id,
            razon_social=(
                item.razon_social
            ),
            compras=int(
                item.compras or 0
            ),
            valor_compras=_decimal(
                item.valor_compras
            ),
        )
        for item in db.execute(
            select(
                Proveedor.id.label(
                    "proveedor_id"
                ),
                Proveedor.razon_social,
                func.count(
                    func.distinct(
                        Movimiento.id
                    )
                ).label("compras"),
                func.coalesce(
                    func.sum(costo),
                    0,
                ).label(
                    "valor_compras"
                ),
            )
            .select_from(Movimiento)
            .join(
                MovimientoDetalle,
                MovimientoDetalle.movimiento_id
                == Movimiento.id,
            )
            .join(
                Proveedor,
                Proveedor.id
                == Movimiento.proveedor_id,
            )
            .where(
                *filtros_actuales,
                Movimiento.tipo == "COMPRA",
            )
            .group_by(
                Proveedor.id,
                Proveedor.razon_social,
            )
            .order_by(
                func.sum(costo).desc()
            )
            .limit(5)
        ).all()
    ]

    hallazgos = []

    if kpis.total_movimientos == 0:
        hallazgos.append(
            "No se registraron movimientos confirmados "
            "para los filtros seleccionados."
        )
    else:
        if variacion_consumo_pct is not None:
            direccion = (
                "aumentó"
                if variacion_consumo_pct >= 0
                else "disminuyó"
            )

            hallazgos.append(
                "El consumo neto "
                f"{direccion} "
                f"{abs(variacion_consumo_pct):.1f}% "
                "frente al período anterior comparable."
            )

        if (
            top_proyectos
            and consumo_neto > 0
        ):
            participacion = (
                top_proyectos[0].valor_consumo
                / consumo_neto
                * Decimal("100")
            )

            hallazgos.append(
                f"{top_proyectos[0].nombre} concentra "
                f"{participacion:.1f}% "
                "del consumo neto valorizado."
            )

        if (
            top_productos
            and consumo_neto > 0
        ):
            participacion = (
                top_productos[0].valor_consumo
                / consumo_neto
                * Decimal("100")
            )

            hallazgos.append(
                f"{top_productos[0].codigo} es el producto "
                "de mayor impacto económico, con "
                f"{participacion:.1f}% "
                "del consumo neto valorizado."
            )

        if (
            top_proveedores
            and compras > 0
        ):
            participacion = (
                top_proveedores[0].valor_compras
                / compras
                * Decimal("100")
            )

            hallazgos.append(
                f"{top_proveedores[0].razon_social} representa "
                f"{participacion:.1f}% "
                "del valor comprado en el período."
            )

        apertura = _decimal(
            actual.apertura_valor
        )

        if apertura > 0:
            hallazgos.append(
                "El periodo incluye "
                f"S/ {apertura:,.2f} "
                "de stock de apertura; "
                "se presenta separado de compras y consumo."
            )

        if entregas > 0:
            tasa_devolucion = (
                devoluciones
                / entregas
                * Decimal("100")
            )

            hallazgos.append(
                "Las devoluciones equivalen a "
                f"{tasa_devolucion:.1f}% "
                "del valor de las entregas."
            )

    return ReporteInventarioRespuesta(
        periodo=ReportePeriodo(
            fecha_desde=desde,
            fecha_hasta=hasta,
            anterior_desde=(
                anterior_desde
            ),
            anterior_hasta=(
                anterior_hasta
            ),
        ),
        kpis=kpis,
        tendencia=tendencia,
        distribucion=distribucion,
        top_proyectos=top_proyectos,
        top_productos=top_productos,
        top_proveedores=top_proveedores,
        hallazgos=hallazgos,
        anterior=ReporteKpisAnterior(
            total_movimientos=int(
                anterior.total_movimientos or 0
            ),
            compras_valor=_decimal(
                anterior.compras_valor
            ),
            entregas_valor=_decimal(
                anterior.entregas_valor
            ),
            devoluciones_valor=_decimal(
                anterior.devoluciones_valor
            ),
            consumo_neto=consumo_anterior,
        ),
        analitica=_obtener_analitica(
            db,
            filtros_actuales,
        ),
    )
