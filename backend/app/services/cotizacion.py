from app.services.proyecto_scope import contexto_operativo_verificado, contexto_sesion_verificado
from app.services.documento_compra import ruta_empresarial_documento, guardar_archivo_exclusivo
from decimal import Decimal, ROUND_HALF_UP
from hashlib import sha256
from pathlib import Path

from app.core.storage import storage_root
from uuid import uuid4

from fastapi import HTTPException, UploadFile
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.models.almacen import Almacen
from app.models.producto import Producto
from app.models.proveedor import Proveedor
from app.models.requerimiento import (
    Cotizacion,
    CotizacionArchivo,
    CotizacionDetalle,
    Requerimiento,
    RequerimientoDetalle,
)
from app.models.usuario import Usuario
from app.schemas.cotizacion import (
    CotizacionAprobarPagoCrear,
    CotizacionAprobarPagoRespuesta,
    CotizacionArchivoRespuesta,
    CotizacionCrear,
    CotizacionDetalleRespuesta,
    CotizacionRespuesta,
    CotizacionesEnviarRevisionCrear,
    CotizacionesListadoRespuesta,
    CotizacionesRevisionRespuesta,
)
from app.services.auditoria import registrar_auditoria
from app.services.cantidades import validar_cantidad_por_unidad
from app.services.requerimiento import (
    _aplicar_visibilidad,
    _crear_evento,
    _normalizar_codigo,
    _texto_opcional,
)
from app.services.almacen_operativo import ROLES_HSE, almacen_por_rol, codigo_rol, filtro_roles, rol_almacen, rol_de_codigo

MAX_ARCHIVO_BYTES = 20 * 1024 * 1024
STORAGE_COTIZACIONES = storage_root() / "cotizaciones"
MONEDAS_VALIDAS = {"PEN", "USD"}
ROLES_GESTION = {
    "ALMACEN": {"PRINCIPAL"},
    "HSE": {"EPP", "BOTIQUIN", "KIT"},
}


def _validar_gestion(usuario_rol: str, almacen_codigo: str) -> None:
    rol = _normalizar_codigo(usuario_rol)
    codigo = _normalizar_codigo(almacen_codigo)

    if rol == "ADMIN":
        return

    if rol_de_codigo(db, codigo) in ROLES_GESTION.get(rol, set()):
        return

    raise HTTPException(
        status_code=403,
        detail="No tiene permisos para gestionar cotizaciones de este almacen.",
    )


def _detectar_archivo(contenido: bytes) -> tuple[str, str, set[str]]:
    if b"%PDF-" in contenido[:1024]:
        return "application/pdf", ".pdf", {".pdf"}
    if contenido.startswith(b"\xFF\xD8\xFF"):
        return "image/jpeg", ".jpg", {".jpg", ".jpeg"}
    if contenido.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png", ".png", {".png"}

    raise HTTPException(
        status_code=415,
        detail="Solo se aceptan PDF, JPG, JPEG o PNG.",
    )


def _req_gestion(
    db: Session,
    requerimiento_id: int,
    usuario_rol: str,
    *,
    bloquear: bool = False,
) -> tuple[Requerimiento, Almacen]:
    stmt = (
        select(Requerimiento, Almacen)
        .join(Almacen, Almacen.id == Requerimiento.almacen_destino_id)
        .where(Requerimiento.id == requerimiento_id)
    )
    if bloquear:
        stmt = stmt.with_for_update()

    fila = db.execute(stmt).first()
    if fila is None:
        raise HTTPException(status_code=404, detail="Requerimiento no encontrado.")

    req, almacen = fila
    _validar_gestion(usuario_rol, almacen.codigo)
    return req, almacen


def _cot_contexto(
    db: Session,
    cotizacion_id: int,
    usuario_id: int,
    usuario_rol: str,
    *,
    bloquear: bool = False,
) -> tuple[Cotizacion, Requerimiento, Almacen]:
    stmt = (
        select(Cotizacion, Requerimiento, Almacen)
        .join(Requerimiento, Requerimiento.id == Cotizacion.requerimiento_id)
        .join(Almacen, Almacen.id == Requerimiento.almacen_destino_id)
        .where(Cotizacion.id == cotizacion_id)
    )
    stmt = _aplicar_visibilidad(
        stmt,
        usuario_id=usuario_id,
        usuario_rol=usuario_rol,
    )
    if bloquear:
        stmt = stmt.with_for_update()

    fila = db.execute(stmt).first()
    if fila is None:
        raise HTTPException(status_code=404, detail="Cotizacion no encontrada.")
    return fila


def _respuesta(db: Session, cotizacion: Cotizacion) -> CotizacionRespuesta:
    cabecera = db.execute(
        select(
            Requerimiento.codigo,
            Proveedor.razon_social,
            Usuario.nombre,
        )
        .select_from(Cotizacion)
        .join(
            Requerimiento,
            Requerimiento.id
            == Cotizacion.requerimiento_id,
        )
        .join(
            Proveedor,
            Proveedor.id
            == Cotizacion.proveedor_id,
        )
        .outerjoin(
            Usuario,
            Usuario.id
            == Cotizacion.usuario_cotizador_id,
        )
        .where(
            Cotizacion.id
            == cotizacion.id
        )
    ).first()

    if cabecera is None:
        raise HTTPException(status_code=500, detail="No se pudo reconstruir la cotizacion.")

    req_codigo, proveedor_nombre, usuario_nombre = cabecera

    filas = db.execute(
        select(
            CotizacionDetalle,
            RequerimientoDetalle,
            Producto.codigo,
        )
        .select_from(CotizacionDetalle)
        .join(
            RequerimientoDetalle,
            RequerimientoDetalle.id
            == CotizacionDetalle.requerimiento_detalle_id,
        )
        .join(
            Producto,
            Producto.id
            == RequerimientoDetalle.producto_id,
        )
        .where(
            CotizacionDetalle.cotizacion_id
            == cotizacion.id
        )
        .order_by(
            CotizacionDetalle.id
        )
    ).all()

    archivo = db.scalar(
        select(CotizacionArchivo)
        .where(
            CotizacionArchivo.cotizacion_id == cotizacion.id,
            CotizacionArchivo.activo.is_(True),
        )
        .order_by(CotizacionArchivo.version.desc())
        .limit(1)
    )

    archivo_out = None
    if archivo is not None:
        archivo_out = CotizacionArchivoRespuesta(
            id=archivo.id,
            cotizacion_id=archivo.cotizacion_id,
            nombre_original=archivo.nombre_original,
            mime_type=archivo.mime_type,
            tamano_bytes=archivo.tamano_bytes,
            version=archivo.version,
            activo=archivo.activo,
            usuario_subida_id=archivo.usuario_subida_id,
            fecha_subida=archivo.fecha_subida,
            observacion=archivo.observacion,
        )

    return CotizacionRespuesta(
        id=cotizacion.id,
        requerimiento_id=cotizacion.requerimiento_id,
        requerimiento_codigo=req_codigo,
        proveedor_id=cotizacion.proveedor_id,
        proveedor=proveedor_nombre,
        numero=cotizacion.numero,
        fecha=cotizacion.fecha,
        moneda=cotizacion.moneda,
        importe_total=cotizacion.importe_total,
        prioridad=cotizacion.prioridad,
        motivo_prioridad=cotizacion.motivo_prioridad,
        estado=cotizacion.estado,
        usuario_cotizador_id=cotizacion.usuario_cotizador_id,
        usuario_cotizador=usuario_nombre,
        observacion=cotizacion.observacion,
        creado_en=cotizacion.creado_en,
        actualizado_en=cotizacion.actualizado_en,
        detalles=[
            CotizacionDetalleRespuesta(
                id=detalle.id,
                requerimiento_detalle_id=detalle.requerimiento_detalle_id,
                producto_id=req_det.producto_id,
                producto_codigo=codigo,
                descripcion=req_det.descripcion_snapshot,
                unidad=req_det.unidad_snapshot,
                cantidad_requerida=req_det.cantidad,
                cantidad_cotizada=detalle.cantidad,
                precio_unitario=detalle.precio_unitario,
                subtotal=detalle.subtotal,
            )
            for detalle, req_det, codigo in filas
        ],
        archivo_actual=archivo_out,
    )


def crear_cotizacion(
    db: Session,
    *,
    requerimiento_id: int,
    datos: CotizacionCrear,
    usuario_id: int,
    usuario_rol: str,
) -> CotizacionRespuesta:
    contexto_operativo_verificado(db, usuario_id, usuario_rol, permiso_codigo='requerimientos.cotizaciones.crear')
    req, almacen = _req_gestion(
        db,
        requerimiento_id,
        usuario_rol,
        bloquear=True,
    )

    if req.estado_actual not in {"ENVIADO", "EN_COTIZACION"}:
        raise HTTPException(
            status_code=409,
            detail="El requerimiento debe estar ENVIADO o EN_COTIZACION.",
        )

    proveedor = db.get(Proveedor, datos.proveedor_id)
    if proveedor is None or proveedor.estado.upper() != "ACTIVO":
        raise HTTPException(status_code=422, detail="Proveedor no valido o inactivo.")

    moneda = _normalizar_codigo(datos.moneda)
    if moneda not in MONEDAS_VALIDAS:
        raise HTTPException(status_code=422, detail="Moneda no valida. Use PEN o USD.")

    prioridad = _normalizar_codigo(datos.prioridad)
    motivo = _texto_opcional(datos.motivo_prioridad)
    if prioridad in {"IMPORTANTE", "URGENTE"} and not motivo:
        raise HTTPException(status_code=422, detail="Debe indicar el motivo de prioridad.")

    ids = [x.requerimiento_detalle_id for x in datos.detalles]
    if len(ids) != len(set(ids)):
        raise HTTPException(status_code=422, detail="No repita materiales en una cotizacion.")

    req_detalles = db.scalars(
        select(RequerimientoDetalle)
        .where(
            RequerimientoDetalle.id.in_(ids),
            RequerimientoDetalle.requerimiento_id == req.id,
        )
    ).all()

    por_id = {x.id: x for x in req_detalles}
    if any(x not in por_id for x in ids):
        raise HTTPException(
            status_code=422,
            detail="Uno o mas detalles no pertenecen al requerimiento.",
        )

    cot = Cotizacion(
        requerimiento_id=req.id,
        proveedor_id=proveedor.id,
        numero=_texto_opcional(datos.numero),
        fecha=datos.fecha,
        moneda=moneda,
        importe_total=Decimal("0"),
        prioridad=prioridad,
        motivo_prioridad=motivo,
        estado="REGISTRADA",
        usuario_cotizador_id=usuario_id,
        observacion=_texto_opcional(datos.observacion),
    )
    db.add(cot)
    db.flush()

    total = Decimal("0")
    for entrada in datos.detalles:
        req_det = por_id[entrada.requerimiento_detalle_id]
        cantidad = validar_cantidad_por_unidad(
            entrada.cantidad,
            req_det.unidad_snapshot,
            codigo=None,
        )
        if cantidad > req_det.cantidad:
            raise HTTPException(
                status_code=422,
                detail="La cantidad cotizada no puede superar la requerida.",
            )

        precio = Decimal(entrada.precio_unitario)
        subtotal = (cantidad * precio).quantize(
            Decimal("0.01"),
            rounding=ROUND_HALF_UP,
        )

        db.add(
            CotizacionDetalle(
                cotizacion_id=cot.id,
                requerimiento_detalle_id=req_det.id,
                cantidad=cantidad,
                precio_unitario=precio,
                subtotal=subtotal,
            )
        )
        total += subtotal

    cot.importe_total = total.quantize(
        Decimal("0.01"),
        rounding=ROUND_HALF_UP,
    )

    anterior = req.estado_actual
    if anterior == "ENVIADO":
        req.estado_actual = "EN_COTIZACION"

    db.flush()

    _crear_evento(
        db,
        requerimiento_id=req.id,
        tipo_evento="COTIZACION_REGISTRADA",
        usuario_id=usuario_id,
        estado_anterior=anterior,
        estado_nuevo=req.estado_actual,
        comentario=(
            f"Cotizacion de {proveedor.razon_social} registrada "
            f"con prioridad {prioridad}."
        ),
        entidad_tipo="COTIZACION",
        entidad_id=cot.id,
    )

    registrar_auditoria(
        db=db,
        usuario_id=usuario_id,
        accion="CREAR_COTIZACION",
        entidad="COTIZACION",
        entidad_id=cot.id,
        detalle=(
            f"Cotizacion para {req.codigo} / {almacen.codigo}. "
            f"Proveedor: {proveedor.razon_social}."
        ),
    )
    db.flush()
    return _respuesta(db, cot)


def listar_cotizaciones_requerimiento(
    db: Session,
    *,
    requerimiento_id: int,
    usuario_id: int,
    usuario_rol: str,
) -> CotizacionesListadoRespuesta:
    contexto_operativo_verificado(db, usuario_id, usuario_rol, permiso_codigo='requerimientos.cotizaciones.ver')
    stmt = (
        select(Cotizacion)
        .join(Requerimiento, Requerimiento.id == Cotizacion.requerimiento_id)
        .join(Almacen, Almacen.id == Requerimiento.almacen_destino_id)
        .where(Requerimiento.id == requerimiento_id)
    )
    stmt = _aplicar_visibilidad(
        stmt,
        usuario_id=usuario_id,
        usuario_rol=usuario_rol,
    )

    items = db.scalars(
        stmt.order_by(Cotizacion.fecha.desc(), Cotizacion.id.desc())
    ).all()

    return CotizacionesListadoRespuesta(
        total=len(items),
        items=[_respuesta(db, item) for item in items],
    )


def obtener_cotizacion(
    db: Session,
    *,
    cotizacion_id: int,
    usuario_id: int,
    usuario_rol: str,
) -> CotizacionRespuesta:
    contexto_operativo_verificado(db, usuario_id, usuario_rol, permiso_codigo='cotizaciones.ver')
    cot, _req, _almacen = _cot_contexto(
        db,
        cotizacion_id,
        usuario_id,
        usuario_rol,
    )
    return _respuesta(db, cot)


async def guardar_archivo_cotizacion(
    db: Session,
    *,
    cotizacion_id: int,
    archivo: UploadFile,
    observacion: str | None,
    usuario_id: int,
    usuario_rol: str,
) -> tuple[CotizacionArchivoRespuesta, Path]:
    contexto_operativo_verificado(db, usuario_id, usuario_rol, permiso_codigo='cotizaciones.archivo.crear')
    cot, req, almacen = _cot_contexto(
        db,
        cotizacion_id,
        usuario_id,
        usuario_rol,
        bloquear=True,
    )
    _validar_gestion(usuario_rol, almacen.codigo)

    if cot.estado not in {"REGISTRADA", "OBSERVADA"}:
        raise HTTPException(
            status_code=409,
            detail="No se puede reemplazar el archivo en el estado actual.",
        )

    contenido = await archivo.read(MAX_ARCHIVO_BYTES + 1)
    if not contenido:
        raise HTTPException(status_code=400, detail="El archivo esta vacio.")
    if len(contenido) > MAX_ARCHIVO_BYTES:
        raise HTTPException(status_code=413, detail="El archivo supera 20 MB.")

    mime, ext_guardado, ext_validas = _detectar_archivo(contenido)
    nombre = Path(archivo.filename or "cotizacion").name
    ext_original = Path(nombre).suffix.lower()

    if ext_original not in ext_validas:
        raise HTTPException(
            status_code=415,
            detail="La extension no coincide con el contenido real.",
        )

    if len(nombre) > 255:
        nombre = nombre[-255:]

    hash_archivo = sha256(contenido).hexdigest()
    duplicado = db.scalar(
        select(CotizacionArchivo.id)
        .where(
            CotizacionArchivo.cotizacion_id == cot.id,
            CotizacionArchivo.hash_sha256 == hash_archivo,
        )
        .limit(1)
    )
    if duplicado is not None:
        raise HTTPException(status_code=409, detail="El archivo ya fue cargado.")

    ultima = db.scalar(
        select(func.max(CotizacionArchivo.version))
        .where(CotizacionArchivo.cotizacion_id == cot.id)
    )
    version = (int(ultima) if ultima is not None else 0) + 1

    db.execute(
        update(CotizacionArchivo)
        .where(
            CotizacionArchivo.cotizacion_id == cot.id,
            CotizacionArchivo.activo.is_(True),
        )
        .values(activo=False)
    )

    carpeta = (
        STORAGE_COTIZACIONES
        / f"tenant_{db.info['project_principal'][0]}"
        / str(cot.fecha.year)
        / f"{cot.fecha.month:02d}"
        / req.codigo
        / f"COT_{cot.id:06d}"
    )
    if carpeta.resolve()!=STORAGE_COTIZACIONES.resolve()/carpeta.relative_to(STORAGE_COTIZACIONES):
        raise HTTPException(status_code=500,detail='La ruta de almacenamiento no es valida.')
    carpeta.mkdir(parents=True, exist_ok=True)

    nombre_guardado = (
        f"COTIZACION_v{version}_{uuid4().hex[:12]}{ext_guardado}"
    )
    ruta = carpeta / nombre_guardado
    temporal = carpeta / f".{nombre_guardado}.tmp"

    guardar_archivo_exclusivo(temporal, ruta, contenido)

    ruta_relativa = ruta.relative_to(STORAGE_COTIZACIONES.parent).as_posix()

    try:
        reg = CotizacionArchivo(
            cotizacion_id=cot.id,
            nombre_original=nombre,
            nombre_guardado=nombre_guardado,
            ruta_relativa=ruta_relativa,
            mime_type=mime,
            tamano_bytes=len(contenido),
            hash_sha256=hash_archivo,
            version=version,
            activo=True,
            usuario_subida_id=usuario_id,
            observacion=_texto_opcional(observacion),
        )
        db.add(reg)
        db.flush()

        _crear_evento(
            db,
            requerimiento_id=req.id,
            tipo_evento="ARCHIVO_COTIZACION_SUBIDO",
            usuario_id=usuario_id,
            estado_anterior=req.estado_actual,
            estado_nuevo=req.estado_actual,
            comentario=f"Archivo de cotizacion v{version} cargado.",
            entidad_tipo="COTIZACION_ARCHIVO",
            entidad_id=reg.id,
        )

        registrar_auditoria(
            db=db,
            usuario_id=usuario_id,
            accion="SUBIR_ARCHIVO_COTIZACION",
            entidad="COTIZACION_ARCHIVO",
            entidad_id=reg.id,
            detalle=f"Archivo v{version} para cotizacion {cot.id} / {req.codigo}.",
        )
        db.flush()

        return (
            CotizacionArchivoRespuesta(
                id=reg.id,
                cotizacion_id=reg.cotizacion_id,
                nombre_original=reg.nombre_original,
                mime_type=reg.mime_type,
                tamano_bytes=reg.tamano_bytes,
                version=reg.version,
                activo=reg.activo,
                usuario_subida_id=reg.usuario_subida_id,
                fecha_subida=reg.fecha_subida,
                observacion=reg.observacion,
            ),
            ruta,
        )
    except Exception:
        ruta.unlink(missing_ok=True)
        raise


def obtener_archivo_cotizacion(
    db: Session,
    *,
    cotizacion_id: int,
    usuario_id: int,
    usuario_rol: str,
) -> tuple[CotizacionArchivo, Path]:
    contexto_operativo_verificado(db, usuario_id, usuario_rol, permiso_codigo='cotizaciones.archivo.ver')
    cot, _req, _almacen = _cot_contexto(
        db,
        cotizacion_id,
        usuario_id,
        usuario_rol,
    )

    archivo = db.scalar(
        select(CotizacionArchivo)
        .where(
            CotizacionArchivo.cotizacion_id == cot.id,
            CotizacionArchivo.activo.is_(True),
        )
        .order_by(CotizacionArchivo.version.desc())
        .limit(1)
    )
    if archivo is None:
        raise HTTPException(status_code=404, detail="La cotizacion no tiene archivo activo.")

    root = STORAGE_COTIZACIONES.parent.resolve()
    ruta = (root / archivo.ruta_relativa).resolve()
    ruta = ruta_empresarial_documento(STORAGE_COTIZACIONES,archivo.ruta_relativa,archivo.nombre_guardado,
        Path(str(cot.fecha.year))/f"{cot.fecha.month:02d}"/_req.codigo/f"COT_{cot.id:06d}",db.info['project_principal'][0])
    try:
        ruta.relative_to(root)
    except ValueError:
        raise HTTPException(status_code=500, detail="Ruta de archivo no valida.")

    if not ruta.is_file():
        raise HTTPException(status_code=404, detail="Archivo fisico no encontrado.")

    return archivo, ruta


def enviar_cotizaciones_revision(
    db: Session,
    *,
    requerimiento_id: int,
    datos: CotizacionesEnviarRevisionCrear,
    usuario_id: int,
    usuario_rol: str,
) -> CotizacionesRevisionRespuesta:
    contexto_operativo_verificado(db, usuario_id, usuario_rol, permiso_codigo='requerimientos.cotizaciones.enviar_revision')
    req, almacen = _req_gestion(
        db,
        requerimiento_id,
        usuario_rol,
        bloquear=True,
    )

    if req.estado_actual != "EN_COTIZACION":
        raise HTTPException(status_code=409, detail="El requerimiento debe estar EN_COTIZACION.")

    cotizaciones = db.scalars(
        select(Cotizacion)
        .where(
            Cotizacion.requerimiento_id == req.id,
            Cotizacion.estado == "REGISTRADA",
        )
        .order_by(Cotizacion.id)
        .with_for_update()
    ).all()

    if not cotizaciones:
        raise HTTPException(status_code=409, detail="No hay cotizaciones registradas.")

    ids = [x.id for x in cotizaciones]
    con_archivo = set(
        db.scalars(
            select(CotizacionArchivo.cotizacion_id)
            .where(
                CotizacionArchivo.cotizacion_id.in_(ids),
                CotizacionArchivo.activo.is_(True),
            )
        ).all()
    )

    if any(x.id not in con_archivo for x in cotizaciones):
        raise HTTPException(
            status_code=409,
            detail="Todas las cotizaciones deben tener archivo antes de enviarse.",
        )

    for cot in cotizaciones:
        cot.estado = "PENDIENTE_REVISION"

    anterior = req.estado_actual
    req.estado_actual = "PENDIENTE_APROBACION"
    db.flush()

    _crear_evento(
        db,
        requerimiento_id=req.id,
        tipo_evento="COTIZACIONES_ENVIADAS_REVISION",
        usuario_id=usuario_id,
        estado_anterior=anterior,
        estado_nuevo=req.estado_actual,
        comentario=(
            datos.comentario
            or f"{len(cotizaciones)} cotizacion(es) enviadas a revision."
        ),
        entidad_tipo="REQUERIMIENTO",
        entidad_id=req.id,
    )

    registrar_auditoria(
        db=db,
        usuario_id=usuario_id,
        accion="ENVIAR_COTIZACIONES_REVISION",
        entidad="REQUERIMIENTO",
        entidad_id=req.id,
        detalle=(
            f"{req.codigo}: {len(cotizaciones)} cotizacion(es) "
            f"enviadas a revision. Almacen {almacen.codigo}."
        ),
    )
    db.flush()

    return CotizacionesRevisionRespuesta(
        requerimiento_id=req.id,
        requerimiento_codigo=req.codigo,
        estado_requerimiento=req.estado_actual,
        cotizaciones_enviadas=len(cotizaciones),
    )


def aprobar_cotizacion_pago(
    db: Session,
    *,
    cotizacion_id: int,
    datos: CotizacionAprobarPagoCrear,
    usuario_id: int,
    usuario_rol: str,
) -> CotizacionAprobarPagoRespuesta:
    contexto_operativo_verificado(db, usuario_id, usuario_rol, permiso_codigo='cotizaciones.aprobar_pago')
    rol = _normalizar_codigo(
        usuario_rol
    )

    if rol not in {
        "ADMIN",
        "CONTABILIDAD",
    }:
        raise HTTPException(
            status_code=403,
            detail=(
                "Solo Contabilidad o Administracion "
                "pueden aprobar una cotizacion para pago."
            ),
        )

    cotizacion, requerimiento, _almacen = (
        _cot_contexto(
            db,
            cotizacion_id,
            usuario_id,
            usuario_rol,
            bloquear=True,
        )
    )

    if (
        requerimiento.estado_actual
        != "PENDIENTE_APROBACION"
    ):
        raise HTTPException(
            status_code=409,
            detail=(
                "El requerimiento debe estar "
                "PENDIENTE_APROBACION."
            ),
        )

    if (
        cotizacion.estado
        != "PENDIENTE_REVISION"
    ):
        raise HTTPException(
            status_code=409,
            detail=(
                "La cotizacion seleccionada debe estar "
                "PENDIENTE_REVISION."
            ),
        )

    otras = db.scalars(
        select(Cotizacion)
        .where(
            Cotizacion.requerimiento_id
            == requerimiento.id,
            Cotizacion.id
            != cotizacion.id,
            Cotizacion.estado
            == "PENDIENTE_REVISION",
        )
        .order_by(
            Cotizacion.id
        )
        .with_for_update()
    ).all()

    cotizacion.estado = "APROBADA_PAGO"

    for otra in otras:
        otra.estado = "RECHAZADA"

    anterior = requerimiento.estado_actual
    requerimiento.estado_actual = "APROBADO_PAGO"

    comentario = _texto_opcional(
        datos.comentario
    )

    db.flush()

    _crear_evento(
        db,
        requerimiento_id=requerimiento.id,
        tipo_evento="COTIZACION_APROBADA_PAGO",
        usuario_id=usuario_id,
        estado_anterior=anterior,
        estado_nuevo=requerimiento.estado_actual,
        comentario=(
            comentario
            or (
                f"Cotizacion {cotizacion.id} "
                "seleccionada para pago. "
                f"{len(otras)} cotizacion(es) "
                "no seleccionada(s)."
            )
        ),
        entidad_tipo="COTIZACION",
        entidad_id=cotizacion.id,
    )

    registrar_auditoria(
        db=db,
        usuario_id=usuario_id,
        accion="APROBAR_COTIZACION_PAGO",
        entidad="COTIZACION",
        entidad_id=cotizacion.id,
        detalle=(
            f"{requerimiento.codigo}: "
            f"cotizacion {cotizacion.id} "
            "aprobada para pago; "
            f"{len(otras)} alternativa(s) "
            "no seleccionada(s)."
        ),
    )

    db.flush()

    return CotizacionAprobarPagoRespuesta(
        requerimiento_id=requerimiento.id,
        requerimiento_codigo=requerimiento.codigo,
        estado_requerimiento=requerimiento.estado_actual,
        cotizacion_id=cotizacion.id,
        estado_cotizacion=cotizacion.estado,
        cotizaciones_descartadas=len(otras),
    )
