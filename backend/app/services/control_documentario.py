from datetime import date, datetime, timezone
from decimal import Decimal

from fastapi import HTTPException
from sqlalchemy import (
    func,
    select,
)
from sqlalchemy.orm import Session

from app.models.almacen import Almacen
from app.models.documento_compra import (
    DocumentoCompra,
    ExpedienteCompra,
)
from app.models.movimiento import (
    Movimiento,
    MovimientoDetalle,
)
from app.models.proveedor import Proveedor
from app.schemas.control_documentario import (
    CompraDocumentalResumen,
    ControlDocumentarioRespuesta,
    RevisionDocumentalCrear,
    RevisionDocumentalRespuesta,
)
from app.services.auditoria import registrar_auditoria
from app.services.proyecto_scope import contexto_operativo_verificado, contexto_sesion_verificado


ALMACENES_HSE = {
    "HSE-EPP",
    "HSE-BOT",
    "HSE-KIT",
    "HSE-GEN",
}

ESTADOS_DOCUMENTALES = {
    "PENDIENTE",
    "ADJUNTA",
    "OBSERVADA",
    "VERIFICADA",
}

COMPROBANTES_PRINCIPALES = {
    "FACTURA",
    "BOLETA",
}


# Para ALFACO la guia de remision es
# documento principal suficiente.
ALFACO_RUC = "20601832390"


def _area_de_almacen(
    codigo: str,
) -> str:
    codigo = codigo.upper()

    if codigo == "ALM-001":
        return "ALMACEN"

    if codigo in ALMACENES_HSE:
        return "HSE"

    return "OTRO"


def _prioridad_documental(
    estado: str,
    antiguedad_dias: int,
) -> str:
    if estado == "VERIFICADA":
        return "CERRADO"

    if antiguedad_dias <= 3:
        return "NORMAL"

    if antiguedad_dias <= 7:
        return "ATENCION"

    if antiguedad_dias <= 15:
        return "URGENTE"

    return "CRITICO"


def _aplicar_permiso_consulta(
    stmt,
    usuario_rol: str,
):
    rol = usuario_rol.strip().upper()

    if rol in {
        "ADMIN",
        "CONTABILIDAD",
    }:
        return stmt

    if rol == "ALMACEN":
        return stmt.where(
            Almacen.codigo == "ALM-001"
        )

    if rol == "HSE":
        return stmt.where(
            Almacen.codigo.in_(
                ALMACENES_HSE
            )
        )

    raise HTTPException(
        status_code=403,
        detail=(
            "No tiene permiso para consultar "
            "el control documentario."
        ),
    )


def _obtener_comprobante_activo(
    db: Session,
    expediente_id: int,
    tipo_compra: str | None,
    proveedor_id: int | None,
) -> DocumentoCompra | None:
    tipo = (
        tipo_compra or ""
    ).strip().upper()

    proveedor = (
        db.get(
            Proveedor,
            proveedor_id,
        )
        if proveedor_id is not None
        else None
    )

    es_alfaco = (
        proveedor is not None
        and (proveedor.ruc or "").strip()
        == ALFACO_RUC
    )

    tipos_principales = set(
        COMPROBANTES_PRINCIPALES
    )

    if es_alfaco:
        tipos_principales.add(
            "GUIA_REMISION"
        )

    stmt = (
        select(DocumentoCompra)
        .where(
            DocumentoCompra.expediente_compra_id
            == expediente_id,
            DocumentoCompra.activo.is_(True),
        )
    )

    # Si la compra ya declara un documento
    # principal concreto, buscamos ese mismo.
    if tipo in tipos_principales:
        stmt = stmt.where(
            DocumentoCompra.tipo_documento
            == tipo
        )

    else:
        # Compatibilidad con compras antiguas
        # cuyo movimiento aun no tenga tipo.
        stmt = stmt.where(
            DocumentoCompra.tipo_documento.in_(
                tipos_principales
            )
        )

    stmt = stmt.order_by(
        DocumentoCompra.fecha_subida.desc(),
        DocumentoCompra.id.desc(),
    )

    return db.scalar(
        stmt.limit(1)
    )


def listar_control_documentario(
    db: Session,
    usuario_rol: str,
    estado: str | None = None,
    area: str | None = None,
    proveedor_id: int | None = None,
    fecha_desde: date | None = None,
    fecha_hasta: date | None = None,
) -> ControlDocumentarioRespuesta:
    contexto_sesion_verificado(db, usuario_rol, permiso_codigo='movimientos.documentos.ver')
    # =====================================================
    # VALIDACIONES DE FILTROS
    # =====================================================

    estado_normalizado = None

    if estado:
        estado_normalizado = (
            estado.strip().upper()
        )

        if (
            estado_normalizado
            not in ESTADOS_DOCUMENTALES
        ):
            raise HTTPException(
                status_code=400,
                detail=(
                    "Estado documental no valido."
                ),
            )

    area_normalizada = None

    if area:
        area_normalizada = (
            area.strip().upper()
        )

        if area_normalizada not in {
            "ALMACEN",
            "HSE",
        }:
            raise HTTPException(
                status_code=400,
                detail=(
                    "Area no valida. "
                    "Use ALMACEN o HSE."
                ),
            )

    if (
        fecha_desde
        and fecha_hasta
        and fecha_desde > fecha_hasta
    ):
        raise HTTPException(
            status_code=400,
            detail=(
                "La fecha desde no puede ser "
                "posterior a la fecha hasta."
            ),
        )

    # =====================================================
    # COSTO TOTAL POR COMPRA
    # =====================================================

    costo_total = func.coalesce(
        func.sum(
            MovimientoDetalle.costo_total
        ),
        0,
    ).label("costo_total")

    stmt = (
        select(
            Movimiento.id.label(
                "movimiento_id"
            ),
            Movimiento.fecha,
            Movimiento.tipo_documento,
            Movimiento.numero_documento,

            Almacen.codigo.label(
                "almacen_codigo"
            ),

            Proveedor.id.label(
                "proveedor_id"
            ),
            Proveedor.razon_social.label(
                "proveedor"
            ),

            ExpedienteCompra.id.label(
                "expediente_id"
            ),
            ExpedienteCompra.estado_documental,
            ExpedienteCompra.motivo_pendiente,
            ExpedienteCompra.observacion_contabilidad,

            costo_total,
        )
        .join(
            ExpedienteCompra,
            ExpedienteCompra.movimiento_id
            == Movimiento.id,
        )
        .join(
            Almacen,
            Almacen.id
            == Movimiento.almacen_id,
        )
        .outerjoin(
            Proveedor,
            Proveedor.id
            == Movimiento.proveedor_id,
        )
        .outerjoin(
            MovimientoDetalle,
            MovimientoDetalle.movimiento_id
            == Movimiento.id,
        )
        .where(
            Movimiento.tipo == "COMPRA",
            Movimiento.estado == "CONFIRMADO",
        )
        .group_by(
            Movimiento.id,
            Movimiento.fecha,
            Movimiento.tipo_documento,
            Movimiento.numero_documento,

            Almacen.codigo,

            Proveedor.id,
            Proveedor.razon_social,

            ExpedienteCompra.id,
            ExpedienteCompra.estado_documental,
            ExpedienteCompra.motivo_pendiente,
            ExpedienteCompra.observacion_contabilidad,
        )
    )

    # =====================================================
    # PERMISOS POR AREA
    # =====================================================

    stmt = _aplicar_permiso_consulta(
        stmt,
        usuario_rol,
    )

    # =====================================================
    # FILTROS
    # =====================================================

    if estado_normalizado:
        stmt = stmt.where(
            ExpedienteCompra.estado_documental
            == estado_normalizado
        )

    if area_normalizada == "ALMACEN":
        stmt = stmt.where(
            Almacen.codigo == "ALM-001"
        )

    elif area_normalizada == "HSE":
        stmt = stmt.where(
            Almacen.codigo.in_(
                ALMACENES_HSE
            )
        )

    if proveedor_id is not None:
        stmt = stmt.where(
            Movimiento.proveedor_id
            == proveedor_id
        )

    if fecha_desde is not None:
        stmt = stmt.where(
            Movimiento.fecha >= fecha_desde
        )

    if fecha_hasta is not None:
        stmt = stmt.where(
            Movimiento.fecha <= fecha_hasta
        )

    stmt = stmt.order_by(
        Movimiento.fecha.desc(),
        Movimiento.id.desc(),
    )

    filas = db.execute(
        stmt
    ).all()

    # =====================================================
    # RESPUESTA
    # =====================================================

    hoy = date.today()

    items = []
    monto_total = Decimal("0")

    for fila in filas:
        antiguedad = max(
            0,
            (hoy - fila.fecha).days,
        )

        comprobante = (
            _obtener_comprobante_activo(
                db=db,
                expediente_id=fila.expediente_id,
                tipo_compra=(
                    fila.tipo_documento
                ),
                proveedor_id=(
                    fila.proveedor_id
                ),
            )
        )

        costo = Decimal(
            fila.costo_total or 0
        )

        monto_total += costo

        items.append(
            CompraDocumentalResumen(
                movimiento_id=(
                    fila.movimiento_id
                ),
                expediente_compra_id=(
                    fila.expediente_id
                ),
                fecha=fila.fecha,
                area=_area_de_almacen(
                    fila.almacen_codigo
                ),
                almacen_codigo=(
                    fila.almacen_codigo
                ),
                proveedor_id=(
                    fila.proveedor_id
                ),
                proveedor=fila.proveedor,
                tipo_documento=(
                    fila.tipo_documento
                ),
                numero_documento=(
                    fila.numero_documento
                ),
                estado_documental=(
                    fila.estado_documental
                ),
                motivo_pendiente=(
                    fila.motivo_pendiente
                ),
                observacion_contabilidad=(
                    fila.observacion_contabilidad
                ),
                costo_total=costo,
                antiguedad_dias=antiguedad,
                prioridad=(
                    _prioridad_documental(
                        fila.estado_documental,
                        antiguedad,
                    )
                ),
                tiene_comprobante_principal=(
                    comprobante is not None
                ),
                comprobante_tipo=(
                    comprobante.tipo_documento
                    if comprobante
                    else None
                ),
                comprobante_version=(
                    comprobante.version
                    if comprobante
                    else None
                ),
                fecha_subida_comprobante=(
                    comprobante.fecha_subida
                    if comprobante
                    else None
                ),
            )
        )

    return ControlDocumentarioRespuesta(
        total_registros=len(items),
        monto_total=monto_total,
        items=items,
    )


def revisar_documentacion_compra(
    db: Session,
    movimiento_id: int,
    datos: RevisionDocumentalCrear,
    usuario_id: int,
    usuario_rol: str,
) -> RevisionDocumentalRespuesta:
    contexto_operativo_verificado(db, usuario_id, usuario_rol, permiso_codigo='movimientos.revision.editar')
    rol = usuario_rol.strip().upper()

    if rol not in {
        "ADMIN",
        "CONTABILIDAD",
    }:
        raise HTTPException(
            status_code=403,
            detail=(
                "Solo Contabilidad o Administracion "
                "pueden revisar documentacion."
            ),
        )

    movimiento = db.scalar(
        select(Movimiento)
        .where(
            Movimiento.id
            == movimiento_id
        )
    )

    if movimiento is None:
        raise HTTPException(
            status_code=404,
            detail="Compra no encontrada.",
        )

    if movimiento.tipo != "COMPRA":
        raise HTTPException(
            status_code=400,
            detail=(
                "El movimiento no corresponde "
                "a una compra."
            ),
        )

    expediente = db.scalar(
        select(ExpedienteCompra)
        .where(
            ExpedienteCompra.movimiento_id
            == movimiento.id
        )
        .with_for_update()
    )

    if expediente is None:
        raise HTTPException(
            status_code=404,
            detail=(
                "La compra no tiene expediente "
                "documental."
            ),
        )

    comprobante = (
        _obtener_comprobante_activo(
            db=db,
            expediente_id=expediente.id,
            tipo_compra=(
                movimiento.tipo_documento
            ),
            proveedor_id=(
                movimiento.proveedor_id
            ),
        )
    )

    if comprobante is None:
        raise HTTPException(
            status_code=409,
            detail=(
                "No existe el comprobante principal "
                "requerido para revisar la compra."
            ),
        )

    nuevo_estado = datos.estado

    # =====================================================
    # VERIFICACION
    # =====================================================

    if nuevo_estado == "VERIFICADA":
        if expediente.estado_documental != "ADJUNTA":
            raise HTTPException(
                status_code=409,
                detail=(
                    "Solo una documentacion ADJUNTA "
                    "puede marcarse como VERIFICADA."
                ),
            )

        observacion = (
            datos.observacion.strip()
            if datos.observacion
            and datos.observacion.strip()
            else None
        )

        accion = (
            "VERIFICAR_DOCUMENTACION_COMPRA"
        )

    # =====================================================
    # OBSERVACION
    # =====================================================

    else:
        if expediente.estado_documental not in {
            "ADJUNTA",
            "VERIFICADA",
        }:
            raise HTTPException(
                status_code=409,
                detail=(
                    "La documentacion no esta en "
                    "un estado revisable."
                ),
            )

        observacion = (
            datos.observacion.strip()
        )

        accion = (
            "OBSERVAR_DOCUMENTACION_COMPRA"
        )

    expediente.estado_documental = (
        nuevo_estado
    )

    expediente.observacion_contabilidad = (
        observacion
    )

    expediente.usuario_revision_id = (
        usuario_id
    )

    expediente.fecha_revision = (
        datetime.now(timezone.utc)
    )

    db.flush()

    registrar_auditoria(
        db=db,
        usuario_id=usuario_id,
        accion=accion,
        entidad="EXPEDIENTE_COMPRA",
        entidad_id=expediente.id,
        detalle=(
            f"Compra {movimiento.id} "
            f"marcada como {nuevo_estado}."
            + (
                f" Observacion: {observacion}"
                if observacion
                else ""
            )
        ),
    )

    db.flush()

    return RevisionDocumentalRespuesta(
        movimiento_id=movimiento.id,
        expediente_compra_id=(
            expediente.id
        ),
        estado_documental=(
            expediente.estado_documental
        ),
        observacion_contabilidad=(
            expediente.observacion_contabilidad
        ),
        usuario_revision_id=(
            expediente.usuario_revision_id
        ),
        fecha_revision=(
            expediente.fecha_revision
        ),
    )
