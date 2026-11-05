from hashlib import sha256
import os
from pathlib import Path

from app.core.storage import storage_root
from uuid import uuid4

from fastapi import HTTPException, UploadFile
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.models.almacen import Almacen
from app.models.documento_compra import (
    DocumentoCompra,
    ExpedienteCompra,
)
from app.models.movimiento import Movimiento
from app.models.proveedor import Proveedor
from app.schemas.documento_compra import (
    DocumentoCompraItem,
    DocumentoCompraRespuesta,
    DocumentosCompraListadoRespuesta,
)
from app.services.auditoria import registrar_auditoria
from app.models.usuario import Usuario
from app.services.proyecto_scope import contexto_operativo_verificado, contexto_sesion_verificado
from app.services.almacen_operativo import ROLES_HSE, almacen_por_rol, codigo_rol, filtro_roles, rol_almacen, rol_de_codigo


# =========================================================
# CONFIGURACION
# =========================================================

MAX_ARCHIVO_BYTES = 20 * 1024 * 1024  # 20 MB

STORAGE_COMPRAS = (
    storage_root()
    / "compras"
)

TIPOS_DOCUMENTO_VALIDOS = {
    "FACTURA",
    "BOLETA",
    "GUIA_REMISION",
    "ORDEN_COMPRA",
    "COTIZACION",
    "NOTA_CREDITO",
    "NOTA_DEBITO",
    "COMPROBANTE_PAGO",
    "OTRO",
}

# Estos documentos satisfacen el requisito principal
# de sustento de la compra.
COMPROBANTES_PRINCIPALES = {
    "FACTURA",
    "BOLETA",
}


# ALFACO entrega guia de remision como
# documento principal de sus compras.
ALFACO_RUC = "20601832390"


# =========================================================
# VALIDACIONES
# =========================================================

def _validar_acceso_compra(
    db,
    almacen_codigo: str,
    usuario_rol: str,
) -> None:
    rol = usuario_rol.strip().upper()
    codigo = almacen_codigo.strip().upper()

    if rol == "ADMIN":
        return

    if rol == "CONTABILIDAD":
        return

    rol_destino = rol_de_codigo(db, codigo)

    if rol == "ALMACEN" and rol_destino == "PRINCIPAL":
        return

    if rol == "HSE" and rol_destino in ROLES_HSE:
        return

    raise HTTPException(
        status_code=403,
        detail=(
            "No tiene permiso para acceder a los "
            "documentos de esta compra."
        ),
    )


def _detectar_archivo(
    contenido: bytes,
) -> tuple[str, str, set[str]]:
    """
    Detecta el tipo real usando la firma binaria del archivo.

    Retorna:
    mime_type,
    extension_guardado,
    extensiones_originales_permitidas
    """

    if b"%PDF-" in contenido[:1024]:
        return (
            "application/pdf",
            ".pdf",
            {".pdf"},
        )

    if contenido.startswith(b"\xFF\xD8\xFF"):
        return (
            "image/jpeg",
            ".jpg",
            {".jpg", ".jpeg"},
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
            "Formato de archivo no permitido. "
            "Solo se aceptan PDF, JPG, JPEG o PNG."
        ),
    )


# =========================================================
# CONSULTA DE COMPRA
# =========================================================

def ruta_empresarial_documento(storage: Path, ruta_relativa: str, nombre: str, suffix: Path, tenant_id: int) -> Path:
    """Shared MT-05 physical-file boundary; suffix derives from authorized DB row."""
    relative = Path(ruta_relativa)
    if (not nombre or Path(nombre).name != nombre or '/' in nombre or '\\' in nombre
        or ':' in nombre or nombre in {'.', '..'}
        or relative.is_absolute() or relative.drive or '..' in relative.parts
        or '\\' in ruta_relativa or ':' in ruta_relativa
        or suffix.is_absolute() or suffix.drive or '..' in suffix.parts):
        raise HTTPException(status_code=500, detail='La ruta almacenada del documento no es valida.')
    root=storage.parent.resolve()
    ruta=(root/ruta_relativa).resolve()
    candidates=[storage.resolve()/f'tenant_{tenant_id}'/suffix/nombre,storage.resolve()/suffix/nombre]
    if not any(ruta==p and p.resolve()==p for p in candidates):
        raise HTTPException(status_code=500, detail='La ruta almacenada del documento no es valida.')
    try:ruta.relative_to(root)
    except ValueError:raise HTTPException(status_code=500,detail='La ruta almacenada del documento no es valida.')
    return ruta


def guardar_archivo_exclusivo(temporal: Path, destino: Path, contenido: bytes) -> None:
    """Publish without replacing files; clean up only files created by this call.

    Reuses the MAAR evidence contract. Callers validate the authorized resource
    directory before invoking this storage primitive. Storage must be writable
    only by the backend service account, never by an interactive client.
    """
    temp_created = final_created = False
    try:
        with temporal.open('xb') as stream:
            temp_created = True
            stream.write(contenido)
        os.link(temporal, destino)
        final_created = True
        temporal.unlink()
    except Exception:
        if final_created:
            destino.unlink(missing_ok=True)
        if temp_created:
            temporal.unlink(missing_ok=True)
        raise HTTPException(status_code=500, detail='No se pudo almacenar el archivo.')


def _contexto_documental(db: Session, usuario_rol: str) -> int:
    principal = db.info.get('project_principal')
    if principal is None:
        raise HTTPException(status_code=403, detail='Contexto empresarial documental requerido.')
    contexto_operativo_verificado(db, principal[1], usuario_rol)
    return principal[0]


def obtener_compra_y_expediente(
    db: Session,
    movimiento_id: int,
    usuario_rol: str,
) -> tuple[
    Movimiento,
    Almacen,
    ExpedienteCompra,
]:
    _contexto_documental(db, usuario_rol)
    resultado = db.execute(
        select(
            Movimiento,
            Almacen,
        )
        .join(
            Almacen,
            Almacen.id == Movimiento.almacen_id,
        )
        .where(
            Movimiento.id == movimiento_id
        )
    ).first()

    if resultado is None:
        raise HTTPException(
            status_code=404,
            detail="Compra no encontrada.",
        )

    movimiento, almacen = resultado

    if movimiento.tipo != "COMPRA":
        raise HTTPException(
            status_code=400,
            detail=(
                "El movimiento indicado no corresponde "
                "a una compra."
            ),
        )

    _validar_acceso_compra(
        db,
        almacen_codigo=almacen.codigo,
        usuario_rol=usuario_rol,
    )

    expediente = db.scalar(
        select(ExpedienteCompra)
        .where(
            ExpedienteCompra.movimiento_id
            == movimiento.id
        )
        .with_for_update()
    )

    # Esto permite posteriormente manejar también
    # compras históricas que existían antes de crear
    # el módulo documentario.
    if expediente is None:
        expediente = ExpedienteCompra(
            movimiento_id=movimiento.id,
            estado_documental="PENDIENTE",
            motivo_pendiente=(
                "Expediente creado para compra "
                "registrada previamente."
            ),
            observacion_contabilidad=None,
            usuario_revision_id=None,
            fecha_revision=None,
        )

        db.add(expediente)
        db.flush()

    return movimiento, almacen, expediente


# =========================================================
# SUBIR DOCUMENTO
# =========================================================

async def guardar_documento_compra(
    db: Session,
    movimiento_id: int,
    tipo_documento: str,
    numero_documento: str | None,
    archivo: UploadFile,
    observacion: str | None,
    usuario_id: int,
    usuario_rol: str,
) -> tuple[
    DocumentoCompraRespuesta,
    Path,
]:
    contexto_operativo_verificado(db, usuario_id, usuario_rol, permiso_codigo='movimientos.documentos.crear')
    tenant_id = _contexto_documental(db, usuario_rol)
    tipo = tipo_documento.strip().upper()

    if tipo not in TIPOS_DOCUMENTO_VALIDOS:
        raise HTTPException(
            status_code=400,
            detail="Tipo de documento no valido.",
        )

    movimiento, almacen, expediente = (
        obtener_compra_y_expediente(
            db=db,
            movimiento_id=movimiento_id,
            usuario_rol=usuario_rol,
        )
    )

    proveedor = (
        db.get(
            Proveedor,
            movimiento.proveedor_id,
        )
        if movimiento.proveedor_id is not None
        else None
    )

    es_alfaco = (
        proveedor is not None
        and (proveedor.ruc or "").strip()
        == ALFACO_RUC
    )

    documento_principal_permitido = (
        tipo in COMPROBANTES_PRINCIPALES
        or (
            es_alfaco
            and tipo == "GUIA_REMISION"
        )
    )

    # =====================================================
    # COMPLETAR DOCUMENTO PRINCIPAL DE COMPRA PENDIENTE
    # =====================================================

    numero = None

    if (
        numero_documento
        and numero_documento.strip()
    ):
        numero = numero_documento.strip()

    tipo_actual = (
        movimiento.tipo_documento or ""
    ).strip().upper()

    numero_actual = (
        movimiento.numero_documento or ""
    ).strip()

    # Si la compra nacio sin factura/boleta,
    # al cargar el comprobante principal completamos
    # tambien sus datos en el movimiento original.
    if (
        documento_principal_permitido
        and not tipo_actual
        and not numero_actual
    ):
        if not numero:
            raise HTTPException(
                status_code=400,
                detail=(
                    "Debe indicar el numero del "
                    "comprobante."
                ),
            )

        documento_existente = db.scalar(
            select(Movimiento.id)
            .where(
                Movimiento.tipo == "COMPRA",
                Movimiento.id != movimiento.id,
                Movimiento.proveedor_id
                == movimiento.proveedor_id,
                Movimiento.tipo_documento == tipo,
                Movimiento.numero_documento == numero,
                Movimiento.estado == "CONFIRMADO",
            )
            .limit(1)
        )

        if documento_existente is not None:
            raise HTTPException(
                status_code=409,
                detail=(
                    "Ya existe una compra confirmada "
                    "con ese documento para el proveedor."
                ),
            )

        movimiento.tipo_documento = tipo
        movimiento.numero_documento = numero

        db.flush()

    # Detectamos una inconsistencia previa en vez de
    # completar parcialmente los datos.
    elif (
        bool(tipo_actual)
        != bool(numero_actual)
    ):
        raise HTTPException(
            status_code=409,
            detail=(
                "La compra tiene datos documentales "
                "incompletos y requiere revision."
            ),
        )

    # Si se esta reemplazando el comprobante principal,
    # no permitimos cambiar silenciosamente su numero.
    elif (
        tipo_actual
        and tipo == tipo_actual
        and numero
        and numero != numero_actual
    ):
        raise HTTPException(
            status_code=409,
            detail=(
                "El numero indicado no coincide con "
                "el comprobante registrado en la compra."
            ),
        )

    # =====================================================
    # LEER ARCHIVO CON LIMITE
    # =====================================================

    contenido = await archivo.read(
        MAX_ARCHIVO_BYTES + 1
    )

    if not contenido:
        raise HTTPException(
            status_code=400,
            detail="El archivo esta vacio.",
        )

    if len(contenido) > MAX_ARCHIVO_BYTES:
        raise HTTPException(
            status_code=413,
            detail=(
                "El archivo supera el limite "
                "permitido de 20 MB."
            ),
        )

    mime_real, extension_guardado, extensiones_validas = (
        _detectar_archivo(contenido)
    )

    # =====================================================
    # VALIDAR EXTENSION ORIGINAL
    # =====================================================

    nombre_original = Path(
        archivo.filename or "archivo"
    ).name

    extension_original = (
        Path(nombre_original)
        .suffix
        .lower()
    )

    if extension_original not in extensiones_validas:
        raise HTTPException(
            status_code=415,
            detail=(
                "La extension del archivo no coincide "
                "con su contenido real."
            ),
        )

    if len(nombre_original) > 255:
        nombre_original = nombre_original[-255:]

    # =====================================================
    # HASH SHA-256
    # =====================================================

    hash_archivo = sha256(
        contenido
    ).hexdigest()

    duplicado = db.scalar(
        select(DocumentoCompra.id)
        .where(
            DocumentoCompra.expediente_compra_id
            == expediente.id,
            DocumentoCompra.hash_sha256
            == hash_archivo,
        )
        .limit(1)
    )

    if duplicado is not None:
        raise HTTPException(
            status_code=409,
            detail=(
                "Este mismo archivo ya fue cargado "
                "en la compra."
            ),
        )

    # =====================================================
    # VERSION
    # =====================================================

    ultima_version = db.scalar(
        select(
            func.max(
                DocumentoCompra.version
            )
        )
        .where(
            DocumentoCompra.expediente_compra_id
            == expediente.id,
            DocumentoCompra.tipo_documento
            == tipo,
        )
    )

    version = (
        int(ultima_version)
        if ultima_version is not None
        else 0
    ) + 1

    # La nueva version pasa a ser la activa.
    db.execute(
        update(DocumentoCompra)
        .where(
            DocumentoCompra.expediente_compra_id
            == expediente.id,
            DocumentoCompra.tipo_documento
            == tipo,
            DocumentoCompra.activo.is_(True),
        )
        .values(
            activo=False
        )
    )

    # =====================================================
    # DIRECTORIO DE ALMACENAMIENTO
    # =====================================================

    carpeta = (
        STORAGE_COMPRAS
        / f"tenant_{tenant_id}"
        / str(movimiento.fecha.year)
        / f"{movimiento.fecha.month:02d}"
        / f"CMP_{movimiento.id:06d}"
    )

    # A directory symlink/junction must not redirect a company's write.
    expected_folder = STORAGE_COMPRAS.resolve() / carpeta.relative_to(STORAGE_COMPRAS)
    if carpeta.resolve() != expected_folder:
        raise HTTPException(status_code=500, detail='La ruta de almacenamiento no es valida.')
    carpeta.mkdir(
        parents=True,
        exist_ok=True,
    )

    nombre_guardado = (
        f"{tipo}_v{version}_"
        f"{uuid4().hex[:12]}"
        f"{extension_guardado}"
    )

    ruta_absoluta = (
        carpeta / nombre_guardado
    )

    ruta_temporal = (
        carpeta
        / f".{nombre_guardado}.tmp"
    )

    # =====================================================
    # GUARDADO ATOMICO
    # =====================================================

    guardar_archivo_exclusivo(ruta_temporal, ruta_absoluta, contenido)

    # Ruta que guardamos en BD, relativa a backend/storage
    ruta_relativa = (
        ruta_absoluta
        .relative_to(
            STORAGE_COMPRAS.parent
        )
        .as_posix()
    )

       # =====================================================
    # CREAR REGISTRO DOCUMENTAL
    #
    # Si cualquier operacion de BD falla despues de haber
    # escrito el archivo fisico, eliminamos ese archivo
    # antes de propagar la excepcion.
    # =====================================================

    try:
        documento = DocumentoCompra(
            expediente_compra_id=expediente.id,
            tipo_documento=tipo,
            nombre_original=nombre_original,
            nombre_guardado=nombre_guardado,
            ruta_relativa=ruta_relativa,
            mime_type=mime_real,
            tamano_bytes=len(contenido),
            hash_sha256=hash_archivo,
            version=version,
            activo=True,
            observacion=(
                observacion.strip()
                if observacion
                and observacion.strip()
                else None
            ),
            usuario_subida_id=usuario_id,
        )

        db.add(documento)
        db.flush()

                # =================================================
        # DETERMINAR SI EL ARCHIVO CUMPLE EL COMPROBANTE
        # PRINCIPAL DECLARADO EN LA COMPRA
        # =================================================

        tipo_compra = (
            movimiento.tipo_documento or ""
        ).strip().upper()

        if tipo_compra in COMPROBANTES_PRINCIPALES:
            comprobante_valido = (
                tipo == tipo_compra
            )

        elif (
            es_alfaco
            and tipo_compra == "GUIA_REMISION"
        ):
            comprobante_valido = (
                tipo == "GUIA_REMISION"
            )

        else:
            # Para compras antiguas sin tipo declarado,
            # factura/boleta siguen siendo principales.
            # Para ALFACO tambien lo es la guia.
            comprobante_valido = (
                tipo in COMPROBANTES_PRINCIPALES
                or (
                    es_alfaco
                    and tipo == "GUIA_REMISION"
                )
            )

        if comprobante_valido:
            expediente.estado_documental = "ADJUNTA"

            # Ya existe el sustento principal.
            expediente.motivo_pendiente = None

            # Una nueva version requiere una nueva
            # revision de Contabilidad.
            expediente.usuario_revision_id = None
            expediente.fecha_revision = None
            expediente.observacion_contabilidad = None

        db.flush()

        # =================================================
        # AUDITORIA
        # =================================================

        registrar_auditoria(
            db=db,
            usuario_id=usuario_id,
            accion="SUBIR_DOCUMENTO_COMPRA",
            entidad="DOCUMENTO_COMPRA",
            entidad_id=documento.id,
            detalle=(
                f"{tipo} v{version} cargado para "
                f"compra {movimiento.id} "
                f"({almacen.codigo})."
            ),
        )

        db.flush()

        respuesta = DocumentoCompraRespuesta(
            id=documento.id,
            movimiento_id=movimiento.id,
            expediente_compra_id=expediente.id,
            tipo_documento=documento.tipo_documento,
            nombre_original=documento.nombre_original,
            mime_type=documento.mime_type,
            tamano_bytes=documento.tamano_bytes,
            version=documento.version,
            activo=documento.activo,
            observacion=documento.observacion,
            usuario_subida_id=documento.usuario_subida_id,
            fecha_subida=documento.fecha_subida,
            estado_documental=(
                expediente.estado_documental
            ),
        )

        return respuesta, ruta_absoluta

    except Exception:
        if ruta_absoluta.exists():
            ruta_absoluta.unlink(
                missing_ok=True
            )

        raise

   # =========================================================
# LISTAR DOCUMENTOS DE UNA COMPRA
# =========================================================

def listar_documentos_compra(
    db: Session,
    movimiento_id: int,
    usuario_rol: str,
) -> DocumentosCompraListadoRespuesta:
    contexto_sesion_verificado(db, usuario_rol, permiso_codigo='movimientos.documentos.ver')
    movimiento, almacen, expediente = (
        obtener_compra_y_expediente(
            db=db,
            movimiento_id=movimiento_id,
            usuario_rol=usuario_rol,
        )
    )

    filas = db.execute(
        select(
            DocumentoCompra,
            Usuario.username,
        )
        .outerjoin(
            Usuario,
            Usuario.id
            == DocumentoCompra.usuario_subida_id,
        )
        .where(
            DocumentoCompra.expediente_compra_id
            == expediente.id
        )
        .order_by(
            DocumentoCompra.tipo_documento,
            DocumentoCompra.version.desc(),
            DocumentoCompra.id.desc(),
        )
    ).all()

    documentos = []

    for documento, username in filas:
        documentos.append(
            DocumentoCompraItem(
                id=documento.id,
                tipo_documento=(
                    documento.tipo_documento
                ),
                nombre_original=(
                    documento.nombre_original
                ),
                mime_type=documento.mime_type,
                tamano_bytes=(
                    documento.tamano_bytes
                ),
                version=documento.version,
                activo=documento.activo,
                observacion=documento.observacion,
                usuario_subida_id=(
                    documento.usuario_subida_id
                ),
                usuario_subida=username,
                fecha_subida=(
                    documento.fecha_subida
                ),
            )
        )

    return DocumentosCompraListadoRespuesta(
        movimiento_id=movimiento.id,
        expediente_compra_id=expediente.id,
        estado_documental=(
            expediente.estado_documental
        ),
        total_documentos=len(documentos),
        documentos=documentos,
    )


# =========================================================
# OBTENER ARCHIVO FISICO DE UN DOCUMENTO
# =========================================================

def obtener_archivo_documento_compra(
    db: Session,
    documento_id: int,
    usuario_rol: str,
) -> tuple[
    DocumentoCompra,
    Path,
]:
    contexto_sesion_verificado(db, usuario_rol, permiso_codigo='documentos.archivo.ver')
    tenant_id = _contexto_documental(db, usuario_rol)
    resultado = db.execute(
        select(
            DocumentoCompra,
            ExpedienteCompra,
            Movimiento,
            Almacen,
        )
        .join(
            ExpedienteCompra,
            ExpedienteCompra.id
            == DocumentoCompra.expediente_compra_id,
        )
        .join(
            Movimiento,
            Movimiento.id
            == ExpedienteCompra.movimiento_id,
        )
        .join(
            Almacen,
            Almacen.id
            == Movimiento.almacen_id,
        )
        .where(
            DocumentoCompra.id
            == documento_id
        )
    ).first()

    if resultado is None:
        raise HTTPException(
            status_code=404,
            detail="Documento no encontrado.",
        )

    (
        documento,
        expediente,
        movimiento,
        almacen,
    ) = resultado

    if movimiento.tipo != "COMPRA":
        raise HTTPException(
            status_code=400,
            detail=(
                "El documento no corresponde "
                "a una compra."
            ),
        )

    _validar_acceso_compra(
        db,
        almacen_codigo=almacen.codigo,
        usuario_rol=usuario_rol,
    )

    # =====================================================
    # RECONSTRUIR RUTA SIN CONFIAR EN LA ENTRADA DEL USUARIO
    # =====================================================

    # Scope the physical file as well as its database row. Retain historical
    # server-generated movement directories without relocating existing files.
    # A stored path must match this authorized movement and saved basename.
    name = documento.nombre_guardado
    if not name or Path(name).name != name or '/' in name or '\\' in name:
        raise HTTPException(status_code=500, detail='La ruta almacenada del documento no es valida.')
    suffix = Path(str(movimiento.fecha.year)) / f"{movimiento.fecha.month:02d}" / f"CMP_{movimiento.id:06d}"
    ruta = ruta_empresarial_documento(
        STORAGE_COMPRAS, documento.ruta_relativa, name, suffix, tenant_id,
    )

    if not ruta.is_file():
        raise HTTPException(
            status_code=404,
            detail=(
                "El registro documental existe, "
                "pero el archivo fisico no fue encontrado."
            ),
        )

    # Solo deberian existir los tipos permitidos
    # por nuestro proceso de carga.
    if documento.mime_type not in {
        "application/pdf",
        "image/jpeg",
        "image/png",
    }:
        raise HTTPException(
            status_code=415,
            detail=(
                "El tipo del archivo almacenado "
                "no esta permitido."
            ),
        )

    return documento, ruta
