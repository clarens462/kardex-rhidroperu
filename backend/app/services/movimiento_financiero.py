from app.services.proyecto_scope import contexto_operativo_verificado, contexto_sesion_verificado
from app.services.documento_compra import ruta_empresarial_documento, guardar_archivo_exclusivo
from datetime import date
from decimal import Decimal, ROUND_HALF_UP
from hashlib import sha256
from pathlib import Path

from app.core.storage import storage_root
from uuid import uuid4

from fastapi import HTTPException, UploadFile
from sqlalchemy import func, or_, select, update
from sqlalchemy.orm import Session

from app.models.movimiento_financiero import (
    MovimientoFinanciero,
    MovimientoFinancieroArchivo,
    MovimientoFinancieroDetalle,
)
from app.models.orden_compra import OrdenCompra
from app.models.proveedor import Proveedor
from app.models.requerimiento import (
    Cotizacion,
    CotizacionDetalle,
    Requerimiento,
    RequerimientoDetalle,
)
from app.models.usuario import Usuario
from app.schemas.movimiento_financiero import (
    MovimientoFinancieroArchivoRespuesta,
    MovimientoFinancieroCrear,
    MovimientoFinancieroRespuesta,
    MovimientosFinancierosListadoRespuesta,
    PagoCotizacionDetalleCrear,
    PagoCotizacionDetalleRespuesta,
    PagoCotizacionRespuesta,
    SaldoMonedaRespuesta,
    SaldosFinancierosRespuesta,
)
from app.services.auditoria import registrar_auditoria
from app.services.cantidades import validar_cantidad_por_unidad
from app.services.cotizacion import _cot_contexto
from app.services.requerimiento import (
    _crear_evento,
    _normalizar_codigo,
    _texto_opcional,
)


MAX_ARCHIVO_BYTES = 20 * 1024 * 1024

STORAGE_FINANZAS = (
    storage_root()
    / "finanzas"
)

ROLES_FINANZAS = {
    "ADMIN",
    "CONTABILIDAD",
}


def _validar_rol_finanzas(
    usuario_rol: str,
) -> None:
    if (
        _normalizar_codigo(usuario_rol)
        not in ROLES_FINANZAS
    ):
        raise HTTPException(
            status_code=403,
            detail=(
                "Solo Contabilidad o Administracion "
                "pueden gestionar movimientos financieros."
            ),
        )


def _monto_centimos(
    valor: Decimal,
) -> Decimal:
    return Decimal(valor).quantize(
        Decimal("0.01"),
        rounding=ROUND_HALF_UP,
    )


def _detectar_archivo(
    contenido: bytes,
) -> tuple[str, str, set[str]]:
    if b"%PDF-" in contenido[:1024]:
        return (
            "application/pdf",
            ".pdf",
            {".pdf"},
        )

    if contenido.startswith(
        b"\xFF\xD8\xFF"
    ):
        return (
            "image/jpeg",
            ".jpg",
            {
                ".jpg",
                ".jpeg",
            },
        )

    if contenido.startswith(
        b"\x89PNG\r\n\x1a\n"
    ):
        return (
            "image/png",
            ".png",
            {".png"},
        )

    raise HTTPException(
        status_code=415,
        detail=(
            "Solo se aceptan PDF, JPG, JPEG o PNG."
        ),
    )


def _archivo_respuesta(
    archivo: MovimientoFinancieroArchivo,
) -> MovimientoFinancieroArchivoRespuesta:
    return MovimientoFinancieroArchivoRespuesta(
        id=archivo.id,
        movimiento_financiero_id=(
            archivo.movimiento_financiero_id
        ),
        nombre_original=(
            archivo.nombre_original
        ),
        mime_type=archivo.mime_type,
        tamano_bytes=archivo.tamano_bytes,
        version=archivo.version,
        activo=archivo.activo,
        usuario_subida_id=(
            archivo.usuario_subida_id
        ),
        fecha_subida=archivo.fecha_subida,
        observacion=archivo.observacion,
    )


def _obtener_movimiento(
    db: Session,
    *,
    movimiento_id: int,
    bloquear: bool = False,
) -> MovimientoFinanciero:
    stmt = select(
        MovimientoFinanciero
    ).where(
        MovimientoFinanciero.id
        == movimiento_id
    )

    if bloquear:
        stmt = stmt.with_for_update()

    movimiento = db.scalar(stmt)

    if movimiento is None:
        raise HTTPException(
            status_code=404,
            detail=(
                "Movimiento financiero no encontrado."
            ),
        )

    return movimiento


def _respuesta(
    db: Session,
    movimiento: MovimientoFinanciero,
) -> MovimientoFinancieroRespuesta:
    usuario_nombre = None

    if (
        movimiento.usuario_registro_id
        is not None
    ):
        usuario_nombre = db.scalar(
            select(Usuario.nombre)
            .where(
                Usuario.id
                == movimiento.usuario_registro_id
            )
        )

    evidencia = db.scalar(
        select(MovimientoFinancieroArchivo)
        .where(
            MovimientoFinancieroArchivo
            .movimiento_financiero_id
            == movimiento.id,
            MovimientoFinancieroArchivo
            .activo.is_(True),
        )
        .order_by(
            MovimientoFinancieroArchivo
            .version.desc()
        )
        .limit(1)
    )

    return MovimientoFinancieroRespuesta(
        id=movimiento.id,
        tipo=movimiento.tipo,
        fecha=movimiento.fecha,
        categoria=movimiento.categoria,
        descripcion=movimiento.descripcion,
        tipo_tercero=(
            movimiento.tipo_tercero
        ),
        tercero_nombre=(
            movimiento.tercero_nombre
        ),
        proveedor_id=(
            movimiento.proveedor_id
        ),
        medio_pago=movimiento.medio_pago,
        numero_documento=(
            movimiento.numero_documento
        ),
        numero_operacion=(
            movimiento.numero_operacion
        ),
        moneda=movimiento.moneda,
        monto=movimiento.monto,
        observacion=movimiento.observacion,
        cotizacion_id=(
            movimiento.cotizacion_id
        ),
        orden_compra_id=(
            movimiento.orden_compra_id
        ),
        compra_movimiento_id=(
            movimiento.compra_movimiento_id
        ),
        estado=movimiento.estado,
        usuario_registro_id=(
            movimiento.usuario_registro_id
        ),
        usuario_registro=usuario_nombre,
        creado_en=movimiento.creado_en,
        actualizado_en=(
            movimiento.actualizado_en
        ),
        evidencia_actual=(
            _archivo_respuesta(evidencia)
            if evidencia is not None
            else None
        ),
    )


def crear_movimiento_financiero(
    db: Session,
    *,
    datos: MovimientoFinancieroCrear,
    usuario_id: int,
    usuario_rol: str,
) -> MovimientoFinancieroRespuesta:
    contexto_operativo_verificado(db, usuario_id, usuario_rol, permiso_codigo='contabilidad.movimientos.crear')
    _validar_rol_finanzas(
        usuario_rol
    )

    tipo = _normalizar_codigo(
        datos.tipo
    )

    tipo_tercero = _normalizar_codigo(
        datos.tipo_tercero
    )

    moneda = _normalizar_codigo(
        datos.moneda
    )

    proveedor = None

    if datos.proveedor_id is not None:
        proveedor = db.get(
            Proveedor,
            datos.proveedor_id,
        )

        if (
            proveedor is None
            or proveedor.estado.upper()
            != "ACTIVO"
        ):
            raise HTTPException(
                status_code=422,
                detail=(
                    "Proveedor no valido o inactivo."
                ),
            )

        if tipo_tercero != "PROVEEDOR":
            raise HTTPException(
                status_code=422,
                detail=(
                    "Si se indica proveedor_id, "
                    "tipo_tercero debe ser PROVEEDOR."
                ),
            )

    tercero_nombre = (
        proveedor.razon_social
        if proveedor is not None
        else datos.tercero_nombre.strip()
    )

    movimiento = MovimientoFinanciero(
        tipo=tipo,
        fecha=datos.fecha,
        categoria=(
            datos.categoria.strip()
        ),
        descripcion=(
            datos.descripcion.strip()
        ),
        tipo_tercero=tipo_tercero,
        tercero_nombre=tercero_nombre,
        proveedor_id=(
            proveedor.id
            if proveedor is not None
            else None
        ),
        medio_pago=(
            datos.medio_pago.strip()
        ),
        numero_documento=(
            _texto_opcional(
                datos.numero_documento
            )
        ),
        numero_operacion=(
            _texto_opcional(
                datos.numero_operacion
            )
        ),
        moneda=moneda,
        monto=_monto_centimos(
            datos.monto
        ),
        observacion=_texto_opcional(
            datos.observacion
        ),
        cotizacion_id=None,
        compra_movimiento_id=None,
        estado="ACTIVO",
        usuario_registro_id=usuario_id,
    )

    db.add(movimiento)
    db.flush()

    registrar_auditoria(
        db=db,
        usuario_id=usuario_id,
        accion=(
            "CREAR_MOVIMIENTO_FINANCIERO"
        ),
        entidad="MOVIMIENTO_FINANCIERO",
        entidad_id=movimiento.id,
        detalle=(
            f"{tipo} {moneda} "
            f"{movimiento.monto} / "
            f"{movimiento.categoria} / "
            f"{movimiento.tercero_nombre}."
        ),
    )

    db.flush()

    return _respuesta(
        db,
        movimiento,
    )


def listar_movimientos_financieros(
    db: Session,
    *,
    usuario_rol: str,
    tipo: str | None,
    moneda: str | None,
    fecha_desde: date | None,
    fecha_hasta: date | None,
    buscar: str | None,
    limite: int,
    offset: int,
) -> MovimientosFinancierosListadoRespuesta:
    contexto_sesion_verificado(db, usuario_rol, permiso_codigo='contabilidad.movimientos.ver')
    _validar_rol_finanzas(
        usuario_rol
    )

    stmt = select(
        MovimientoFinanciero
    ).where(
        MovimientoFinanciero.estado
        == "ACTIVO"
    )

    if tipo:
        stmt = stmt.where(
            MovimientoFinanciero.tipo
            == _normalizar_codigo(tipo)
        )

    if moneda:
        stmt = stmt.where(
            MovimientoFinanciero.moneda
            == _normalizar_codigo(moneda)
        )

    if fecha_desde is not None:
        stmt = stmt.where(
            MovimientoFinanciero.fecha
            >= fecha_desde
        )

    if fecha_hasta is not None:
        stmt = stmt.where(
            MovimientoFinanciero.fecha
            <= fecha_hasta
        )

    if buscar and buscar.strip():
        patron = (
            f"%{buscar.strip()}%"
        )

        stmt = stmt.where(
            or_(
                MovimientoFinanciero
                .categoria.ilike(patron),
                MovimientoFinanciero
                .descripcion.ilike(patron),
                MovimientoFinanciero
                .tercero_nombre.ilike(patron),
                MovimientoFinanciero
                .numero_documento.ilike(patron),
                MovimientoFinanciero
                .numero_operacion.ilike(patron),
            )
        )

    total = (
        db.scalar(
            select(func.count())
            .select_from(
                stmt.subquery()
            )
        )
        or 0
    )

    items = db.scalars(
        stmt.order_by(
            MovimientoFinanciero
            .fecha.desc(),
            MovimientoFinanciero
            .id.desc(),
        )
        .limit(limite)
        .offset(offset)
    ).all()

    return (
        MovimientosFinancierosListadoRespuesta(
            total=total,
            items=[
                _respuesta(
                    db,
                    item,
                )
                for item in items
            ],
        )
    )


def obtener_movimiento_financiero(
    db: Session,
    *,
    movimiento_id: int,
    usuario_rol: str,
) -> MovimientoFinancieroRespuesta:
    contexto_sesion_verificado(db, usuario_rol, permiso_codigo='contabilidad.movimientos.ver')
    _validar_rol_finanzas(
        usuario_rol
    )

    movimiento = _obtener_movimiento(
        db,
        movimiento_id=movimiento_id,
    )

    return _respuesta(
        db,
        movimiento,
    )


def obtener_saldos_financieros(
    db: Session,
    *,
    usuario_rol: str,
    fecha_desde: date | None,
    fecha_hasta: date | None,
) -> SaldosFinancierosRespuesta:
    contexto_sesion_verificado(db, usuario_rol, permiso_codigo='contabilidad.movimientos.saldos.ver')
    _validar_rol_finanzas(
        usuario_rol
    )

    stmt = (
        select(
            MovimientoFinanciero.moneda,
            MovimientoFinanciero.tipo,
            func.sum(
                MovimientoFinanciero.monto
            ),
        )
        .where(
            MovimientoFinanciero.estado
            == "ACTIVO"
        )
    )

    if fecha_desde is not None:
        stmt = stmt.where(
            MovimientoFinanciero.fecha
            >= fecha_desde
        )

    if fecha_hasta is not None:
        stmt = stmt.where(
            MovimientoFinanciero.fecha
            <= fecha_hasta
        )

    filas = db.execute(
        stmt.group_by(
            MovimientoFinanciero.moneda,
            MovimientoFinanciero.tipo,
        )
        .order_by(
            MovimientoFinanciero.moneda
        )
    ).all()

    acumulado: dict[
        str,
        dict[str, Decimal],
    ] = {}

    for moneda, tipo, total in filas:
        grupo = acumulado.setdefault(
            moneda,
            {
                "INGRESO": Decimal("0.00"),
                "SALIDA": Decimal("0.00"),
            },
        )

        grupo[tipo] = _monto_centimos(
            total or Decimal("0")
        )

    items = []

    for moneda in sorted(acumulado):
        ingresos = acumulado[moneda][
            "INGRESO"
        ]

        salidas = acumulado[moneda][
            "SALIDA"
        ]

        items.append(
            SaldoMonedaRespuesta(
                moneda=moneda,
                ingresos=ingresos,
                salidas=salidas,
                saldo=_monto_centimos(
                    ingresos - salidas
                ),
            )
        )

    return SaldosFinancierosRespuesta(
        items=items
    )


async def guardar_evidencia_financiera(
    db: Session,
    *,
    movimiento_id: int,
    archivo: UploadFile,
    observacion: str | None,
    usuario_id: int,
    usuario_rol: str,
) -> tuple[
    MovimientoFinancieroArchivoRespuesta,
    Path,
]:
    contexto_operativo_verificado(db, usuario_id, usuario_rol, permiso_codigo='contabilidad.movimientos.evidencia.crear')
    _validar_rol_finanzas(
        usuario_rol
    )

    movimiento = _obtener_movimiento(
        db,
        movimiento_id=movimiento_id,
        bloquear=True,
    )

    if movimiento.estado != "ACTIVO":
        raise HTTPException(
            status_code=409,
            detail=(
                "No se puede cargar evidencia "
                "a un movimiento anulado."
            ),
        )

    contenido = await archivo.read(
        MAX_ARCHIVO_BYTES + 1
    )

    if not contenido:
        raise HTTPException(
            status_code=400,
            detail=(
                "El archivo esta vacio."
            ),
        )

    if len(contenido) > MAX_ARCHIVO_BYTES:
        raise HTTPException(
            status_code=413,
            detail=(
                "El archivo supera 20 MB."
            ),
        )

    mime, ext_guardado, ext_validas = (
        _detectar_archivo(
            contenido
        )
    )

    nombre_original = Path(
        archivo.filename
        or "evidencia"
    ).name

    ext_original = (
        Path(nombre_original)
        .suffix
        .lower()
    )

    if ext_original not in ext_validas:
        raise HTTPException(
            status_code=415,
            detail=(
                "La extension no coincide "
                "con el contenido real."
            ),
        )

    if len(nombre_original) > 255:
        nombre_original = (
            nombre_original[-255:]
        )

    hash_archivo = sha256(
        contenido
    ).hexdigest()

    duplicado = db.scalar(
        select(
            MovimientoFinancieroArchivo.id
        )
        .where(
            MovimientoFinancieroArchivo
            .movimiento_financiero_id
            == movimiento.id,
            MovimientoFinancieroArchivo
            .hash_sha256
            == hash_archivo,
        )
        .limit(1)
    )

    if duplicado is not None:
        raise HTTPException(
            status_code=409,
            detail=(
                "Este mismo archivo ya fue cargado."
            ),
        )

    ultima_version = db.scalar(
        select(
            func.max(
                MovimientoFinancieroArchivo.version
            )
        )
        .where(
            MovimientoFinancieroArchivo
            .movimiento_financiero_id
            == movimiento.id
        )
    )

    version = (
        int(ultima_version)
        if ultima_version is not None
        else 0
    ) + 1

    db.execute(
        update(
            MovimientoFinancieroArchivo
        )
        .where(
            MovimientoFinancieroArchivo
            .movimiento_financiero_id
            == movimiento.id,
            MovimientoFinancieroArchivo
            .activo.is_(True),
        )
        .values(
            activo=False
        )
    )

    carpeta = (
        STORAGE_FINANZAS
        / f"tenant_{db.info['project_principal'][0]}"
        / str(movimiento.fecha.year)
        / f"{movimiento.fecha.month:02d}"
        / f"MOV_{movimiento.id:06d}"
    )

    if carpeta.resolve()!=STORAGE_FINANZAS.resolve()/carpeta.relative_to(STORAGE_FINANZAS):
        raise HTTPException(status_code=500,detail='La ruta de almacenamiento no es valida.')
    carpeta.mkdir(
        parents=True,
        exist_ok=True,
    )

    nombre_guardado = (
        f"EVIDENCIA_v{version}_"
        f"{uuid4().hex[:12]}"
        f"{ext_guardado}"
    )

    ruta = (
        carpeta
        / nombre_guardado
    )

    temporal = (
        carpeta
        / f".{nombre_guardado}.tmp"
    )

    guardar_archivo_exclusivo(temporal, ruta, contenido)

    ruta_relativa = (
        ruta
        .relative_to(
            STORAGE_FINANZAS.parent
        )
        .as_posix()
    )

    try:
        registro = (
            MovimientoFinancieroArchivo(
                movimiento_financiero_id=(
                    movimiento.id
                ),
                nombre_original=(
                    nombre_original
                ),
                nombre_guardado=(
                    nombre_guardado
                ),
                ruta_relativa=(
                    ruta_relativa
                ),
                mime_type=mime,
                tamano_bytes=(
                    len(contenido)
                ),
                hash_sha256=(
                    hash_archivo
                ),
                version=version,
                activo=True,
                usuario_subida_id=(
                    usuario_id
                ),
                observacion=(
                    _texto_opcional(
                        observacion
                    )
                ),
            )
        )

        db.add(
            registro
        )

        db.flush()

        registrar_auditoria(
            db=db,
            usuario_id=usuario_id,
            accion=(
                "SUBIR_EVIDENCIA_FINANCIERA"
            ),
            entidad=(
                "MOVIMIENTO_FINANCIERO_ARCHIVO"
            ),
            entidad_id=registro.id,
            detalle=(
                f"Evidencia v{version} "
                f"del movimiento financiero "
                f"{movimiento.id}."
            ),
        )

        db.flush()

        return (
            _archivo_respuesta(
                registro
            ),
            ruta,
        )

    except Exception:
        ruta.unlink(
            missing_ok=True
        )

        raise


def obtener_evidencia_financiera(
    db: Session,
    *,
    movimiento_id: int,
    usuario_rol: str,
) -> tuple[
    MovimientoFinancieroArchivo,
    Path,
]:
    contexto_sesion_verificado(db, usuario_rol, permiso_codigo='contabilidad.movimientos.evidencia.ver')
    _validar_rol_finanzas(
        usuario_rol
    )

    movimiento = _obtener_movimiento(
        db,
        movimiento_id=movimiento_id,
    )

    archivo = db.scalar(
        select(
            MovimientoFinancieroArchivo
        )
        .where(
            MovimientoFinancieroArchivo
            .movimiento_financiero_id
            == movimiento.id,
            MovimientoFinancieroArchivo
            .activo.is_(True),
        )
        .order_by(
            MovimientoFinancieroArchivo
            .version.desc()
        )
        .limit(1)
    )

    if archivo is None:
        raise HTTPException(
            status_code=404,
            detail=(
                "El movimiento no tiene "
                "evidencia activa."
            ),
        )

    root = (
        STORAGE_FINANZAS.parent.resolve()
    )

    ruta = (
        root
        / archivo.ruta_relativa
    ).resolve()
    ruta = ruta_empresarial_documento(STORAGE_FINANZAS,archivo.ruta_relativa,archivo.nombre_guardado,
        Path(str(movimiento.fecha.year))/f"{movimiento.fecha.month:02d}"/f"MOV_{movimiento.id:06d}",db.info['project_principal'][0])

    try:
        ruta.relative_to(
            root
        )

    except ValueError:
        raise HTTPException(
            status_code=500,
            detail=(
                "Ruta de evidencia no valida."
            ),
        )

    if not ruta.is_file():
        raise HTTPException(
            status_code=404,
            detail=(
                "La evidencia fisica no fue encontrada."
            ),
        )

    return archivo, ruta


async def registrar_pago_cotizacion(
    db: Session,
    *,
    cotizacion_id: int,
    fecha: date,
    medio_pago: str,
    numero_operacion: str,
    numero_documento: str | None,
    observacion: str | None,
    detalles: list[PagoCotizacionDetalleCrear],
    archivo: UploadFile,
    usuario_id: int,
    usuario_rol: str,
) -> tuple[
    PagoCotizacionRespuesta,
    Path,
]:
    contexto_operativo_verificado(db, usuario_id, usuario_rol, permiso_codigo='cotizaciones.pago.crear')
    _validar_rol_finanzas(usuario_rol)

    cotizacion, requerimiento, _almacen = _cot_contexto(
        db,
        cotizacion_id,
        usuario_id,
        usuario_rol,
        bloquear=True,
    )

    # PAGO_LEGACY_BLOQUEADO_POR_OC
    orden_actual = db.scalar(
        select(
            OrdenCompra.id
        )
        .where(
            OrdenCompra.cotizacion_id
            == cotizacion.id,
            OrdenCompra.es_actual.is_(True),
        )
        .limit(1)
    )

    if orden_actual is not None:
        raise HTTPException(
            status_code=409,
            detail=(
                "La cotizacion ya tiene una "
                "orden de compra. Registre "
                "el pago desde la orden "
                "de compra."
            ),
        )

    if cotizacion.estado != "APROBADA_PAGO":
        raise HTTPException(
            status_code=409,
            detail="La cotizacion debe estar APROBADA_PAGO.",
        )

    if requerimiento.estado_actual != "APROBADO_PAGO":
        raise HTTPException(
            status_code=409,
            detail="El requerimiento debe estar APROBADO_PAGO.",
        )

    if not detalles:
        raise HTTPException(
            status_code=422,
            detail="Debe seleccionar al menos un item para registrar el pago.",
        )

    existente = db.scalar(
        select(MovimientoFinanciero.id)
        .where(
            MovimientoFinanciero.cotizacion_id == cotizacion.id
        )
        .limit(1)
    )

    if existente is not None:
        raise HTTPException(
            status_code=409,
            detail="La cotizacion ya tiene un movimiento financiero asociado.",
        )

    proveedor = db.get(Proveedor, cotizacion.proveedor_id)

    if proveedor is None:
        raise HTTPException(
            status_code=409,
            detail="No se encontro el proveedor de la cotizacion.",
        )

    operacion = _texto_opcional(numero_operacion)
    if not operacion:
        raise HTTPException(
            status_code=422,
            detail="El numero de operacion es obligatorio.",
        )

    medio = medio_pago.strip()
    if not medio:
        raise HTTPException(
            status_code=422,
            detail="El medio de pago es obligatorio.",
        )

    ids = [
        item.cotizacion_detalle_id
        for item in detalles
    ]

    if len(ids) != len(set(ids)):
        raise HTTPException(
            status_code=422,
            detail="No puede repetir un item en el detalle del pago.",
        )

    filas = db.execute(
        select(
            CotizacionDetalle,
            RequerimientoDetalle,
        )
        .select_from(CotizacionDetalle)
        .join(
            RequerimientoDetalle,
            RequerimientoDetalle.id
            == CotizacionDetalle.requerimiento_detalle_id,
        )
        .where(
            CotizacionDetalle.cotizacion_id == cotizacion.id,
            CotizacionDetalle.id.in_(ids),
        )
        .with_for_update()
    ).all()

    por_id = {
        detalle.id: (detalle, req_detalle)
        for detalle, req_detalle in filas
    }

    if any(
        detalle_id not in por_id
        for detalle_id in ids
    ):
        raise HTTPException(
            status_code=422,
            detail="Uno o mas items no pertenecen a la cotizacion.",
        )

    preparados = []
    importe_pagado = Decimal("0.00")

    for entrada in detalles:
        detalle, req_detalle = por_id[
            entrada.cotizacion_detalle_id
        ]

        cantidad = validar_cantidad_por_unidad(
            entrada.cantidad,
            req_detalle.unidad_snapshot,
            codigo=None,
        )

        if cantidad > detalle.cantidad:
            raise HTTPException(
                status_code=422,
                detail=(
                    "La cantidad a pagar no puede "
                    "superar la cantidad cotizada."
                ),
            )

        precio = Decimal(detalle.precio_unitario)
        subtotal = _monto_centimos(
            cantidad * precio
        )

        preparados.append(
            (
                detalle,
                req_detalle,
                cantidad,
                precio,
                subtotal,
            )
        )

        importe_pagado += subtotal

    importe_pagado = _monto_centimos(
        importe_pagado
    )

    if importe_pagado <= Decimal("0.00"):
        raise HTTPException(
            status_code=422,
            detail="El importe a pagar debe ser mayor a cero.",
        )

    movimiento = MovimientoFinanciero(
        tipo="SALIDA",
        fecha=fecha,
        categoria="PAGO_PROVEEDOR",
        descripcion=(
            f"Pago de alcance aprobado de cotizacion "
            f"{cotizacion.numero or cotizacion.id} "
            f"del requerimiento {requerimiento.codigo}."
        ),
        tipo_tercero="PROVEEDOR",
        tercero_nombre=proveedor.razon_social,
        proveedor_id=proveedor.id,
        medio_pago=medio,
        numero_documento=_texto_opcional(
            numero_documento
        ),
        numero_operacion=operacion,
        moneda=cotizacion.moneda,
        monto=importe_pagado,
        observacion=_texto_opcional(
            observacion
        ),
        cotizacion_id=cotizacion.id,
        compra_movimiento_id=None,
        estado="ACTIVO",
        usuario_registro_id=usuario_id,
    )

    db.add(movimiento)
    db.flush()

    detalles_respuesta = []

    for (
        detalle,
        req_detalle,
        cantidad,
        precio,
        subtotal,
    ) in preparados:
        registro = MovimientoFinancieroDetalle(
            movimiento_financiero_id=movimiento.id,
            cotizacion_detalle_id=detalle.id,
            producto_id=req_detalle.producto_id,
            cantidad=cantidad,
            precio_unitario=precio,
            subtotal=subtotal,
        )

        db.add(registro)
        db.flush()

        detalles_respuesta.append(
            PagoCotizacionDetalleRespuesta(
                id=registro.id,
                cotizacion_detalle_id=detalle.id,
                producto_id=req_detalle.producto_id,
                cantidad_cotizada=detalle.cantidad,
                cantidad_pagada=cantidad,
                precio_unitario=precio,
                subtotal_pagado=subtotal,
            )
        )

    evidencia, ruta = await guardar_evidencia_financiera(
        db,
        movimiento_id=movimiento.id,
        archivo=archivo,
        observacion=(
            "Evidencia bancaria del pago "
            f"de {requerimiento.codigo}."
        ),
        usuario_id=usuario_id,
        usuario_rol=usuario_rol,
    )

    if evidencia.id is None:
        raise HTTPException(
            status_code=500,
            detail="No se pudo registrar la evidencia del pago.",
        )

    anterior = requerimiento.estado_actual

    cotizacion.estado = "PAGADA"
    requerimiento.estado_actual = "PAGADO"

    db.flush()

    total_items_cotizados = (
        db.scalar(
            select(func.count(CotizacionDetalle.id))
            .where(
                CotizacionDetalle.cotizacion_id
                == cotizacion.id
            )
        )
        or 0
    )

    items_eliminados = (
        total_items_cotizados
        - len(detalles_respuesta)
    )

    items_reducidos = sum(
        1
        for item in detalles_respuesta
        if (
            item.cantidad_pagada
            < item.cantidad_cotizada
        )
    )

    _crear_evento(
        db,
        requerimiento_id=requerimiento.id,
        tipo_evento="PAGO_COTIZACION_REGISTRADO",
        usuario_id=usuario_id,
        estado_anterior=anterior,
        estado_nuevo=requerimiento.estado_actual,
        comentario=(
            f"Pago registrado por {movimiento.moneda} "
            f"{movimiento.monto}. Importe cotizado original "
            f"{cotizacion.importe_total}. "
            f"Items reducidos: {items_reducidos}; "
            f"items no pagados: {items_eliminados}. "
            f"Operacion {operacion}."
        ),
        entidad_tipo="MOVIMIENTO_FINANCIERO",
        entidad_id=movimiento.id,
    )

    registrar_auditoria(
        db=db,
        usuario_id=usuario_id,
        accion="REGISTRAR_PAGO_COTIZACION",
        entidad="MOVIMIENTO_FINANCIERO",
        entidad_id=movimiento.id,
        detalle=(
            f"{requerimiento.codigo}: cotizacion {cotizacion.id}; "
            f"importe original {cotizacion.moneda} "
            f"{cotizacion.importe_total}; "
            f"importe pagado {movimiento.moneda} "
            f"{movimiento.monto}; "
            f"{len(detalles_respuesta)} item(s) pagado(s)."
        ),
    )

    db.flush()

    return (
        PagoCotizacionRespuesta(
            movimiento=_respuesta(
                db,
                movimiento,
            ),
            requerimiento_id=requerimiento.id,
            requerimiento_codigo=requerimiento.codigo,
            estado_requerimiento=requerimiento.estado_actual,
            cotizacion_id=cotizacion.id,
            estado_cotizacion=cotizacion.estado,
            importe_cotizado=cotizacion.importe_total,
            importe_pagado=movimiento.monto,
            detalles_pagados=detalles_respuesta,
        ),
        ruta,
    )

def obtener_pago_cotizacion(
    db: Session,
    *,
    cotizacion_id: int,
    usuario_id: int,
    usuario_rol: str,
) -> MovimientoFinancieroRespuesta:
    contexto_operativo_verificado(db, usuario_id, usuario_rol, permiso_codigo='cotizaciones.pago.ver')
    _validar_rol_finanzas(
        usuario_rol
    )

    cotizacion, _req, _almacen = (
        _cot_contexto(
            db,
            cotizacion_id,
            usuario_id,
            usuario_rol,
        )
    )

    movimiento = db.scalar(
        select(
            MovimientoFinanciero
        )
        .where(
            MovimientoFinanciero
            .cotizacion_id
            == cotizacion.id,
            # SOLO_PAGO_LEGACY_SIN_OC
            MovimientoFinanciero
            .orden_compra_id
            .is_(None),
        )
        .limit(1)
    )

    if movimiento is None:
        raise HTTPException(
            status_code=404,
            detail=(
                "La cotizacion no tiene "
                "un pago registrado."
            ),
        )

    return _respuesta(
        db,
        movimiento,
    )
