"""Operational attachments: product photos and purchase/delivery/return evidence.

Reuses the MT-05 document primitives (binary type detection, enterprise path boundary, exclusive publish, verified
response). Every call binds the verified operating context, the entity-specific capability and the record's tenant.
Replacing never deletes: the previous file stays on disk and its row is marked inactive (evidence is retained).
"""
from hashlib import sha256
from io import BytesIO
from pathlib import Path
import warnings
from uuid import uuid4

from fastapi import HTTPException, UploadFile
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.storage import storage_root
from app.models.adjunto_operativo import AdjuntoOperativo
from app.models.almacen import Almacen
from app.models.movimiento import Movimiento
from app.models.producto import Producto
from app.services.auditoria import registrar_auditoria
from app.services.documento_compra import _detectar_archivo, guardar_archivo_exclusivo, ruta_empresarial_documento
from app.services.proyecto_scope import contexto_operativo_verificado

STORAGE_ADJUNTOS = storage_root() / 'adjuntos'
MAX_ADJUNTO_BYTES = 10 * 1024 * 1024
MAX_ADJUNTOS_ACTIVOS = 20
# entidad -> (folder, movement type or None, read capability, write capability, accepts PDF)
ENTIDADES = {
    'PRODUCTO': ('productos', None, 'productos.ver', 'productos.editar', False),
    'COMPRA': ('compras', 'COMPRA', 'documentos.archivo.ver', 'movimientos.documentos.crear', True),
    'ENTREGA': ('entregas', 'ENTREGA', 'movimientos.documentos.ver', 'movimientos.entregas.crear', True),
    'DEVOLUCION': ('devoluciones', 'DEVOLUCION', 'movimientos.documentos.ver', 'devoluciones.crear', True),
}


def _puede_subir(db: Session, actor, entidad: str) -> bool:
    from app.services.autorizacion_v2 import decidir
    from app.services.permission import contexto_permiso_catalogo, resolver_rol_efectivo, tiene_permiso
    if resolver_rol_efectivo(db, actor) == 'PROVEEDOR':
        return False
    codigo = ENTIDADES[entidad][3]
    decision = decidir(db, actor, codigo)
    return bool(decision if decision is not None else tiene_permiso(db, actor, codigo, **contexto_permiso_catalogo(db, actor, codigo)))


def _validar_imagen(contenido: bytes, mime: str) -> None:
    """Validate the actual image without rewriting the private original."""
    from PIL import Image, UnidentifiedImageError
    try:
        with warnings.catch_warnings():
            warnings.simplefilter('error', Image.DecompressionBombWarning)
            with Image.open(BytesIO(contenido)) as image:
                if image.format != {'image/png': 'PNG', 'image/jpeg': 'JPEG'}[mime]:
                    raise ValueError('IMAGE_TYPE_MISMATCH')
                if image.width * image.height > 20_000_000:
                    raise HTTPException(413, 'La imagen supera el máximo de 20 megapíxeles.')
                image.verify()
            with Image.open(BytesIO(contenido)) as image:
                image.load()
        ending = b'\x00\x00\x00\x00IEND\xaeB`\x82' if mime == 'image/png' else b'\xff\xd9'
        if not contenido.endswith(ending):
            raise ValueError('TRUNCATED_OR_APPENDED_IMAGE')
    except (ValueError, OSError, SyntaxError, UnidentifiedImageError, Image.DecompressionBombError, Image.DecompressionBombWarning):
        raise HTTPException(415, 'La imagen está dañada o no es un JPG o PNG válido.') from None


def _contexto(db: Session, usuario_id: int, entidad: str, escritura: bool = False) -> tuple[object, int]:
    if entidad not in ENTIDADES:
        raise HTTPException(status_code=404, detail='Tipo de registro no admite adjuntos.')
    # The entity-specific capability is enforced by each route's requerir_permiso guard (ENTIDADES[entidad][2|3]).
    actor = contexto_operativo_verificado(db, usuario_id)
    if escritura and not _puede_subir(db, actor, entidad):
        raise HTTPException(403, 'No tiene permiso para adjuntar archivos a esta operación.')
    return actor, actor.tenant_id


def _validar_registro(db: Session, entidad: str, entidad_id: int, tenant_id: int) -> None:
    tipo = ENTIDADES[entidad][1]
    if tipo is None:
        encontrado = db.scalar(select(Producto.id).where(Producto.id == entidad_id, Producto.tenant_id == tenant_id))
    else:
        encontrado = db.scalar(select(Movimiento.id).join(Almacen, Almacen.id == Movimiento.almacen_id)
                               .where(Movimiento.id == entidad_id, Movimiento.tipo == tipo, Almacen.tenant_id == tenant_id))
    if encontrado is None:
        raise HTTPException(status_code=404, detail='Registro no encontrado.')


def _vista(row: AdjuntoOperativo) -> dict:
    return dict(id=row.id, entidad=row.entidad, entidad_id=row.entidad_id, categoria=row.categoria, descripcion=row.descripcion,
                nombre_original=row.nombre_original, mime_type=row.mime_type, tamano_bytes=row.tamano_bytes, activo=row.activo,
                reemplaza_id=row.reemplaza_id, subido_por_id=row.subido_por_id, creado_en=row.creado_en)


def listar_adjuntos(db: Session, usuario_id: int, entidad: str, entidad_id: int, incluir_reemplazados: bool = False) -> dict:
    actor, tenant_id = _contexto(db, usuario_id, entidad, False)
    _validar_registro(db, entidad, entidad_id, tenant_id)
    query = select(AdjuntoOperativo).where(AdjuntoOperativo.tenant_id == tenant_id, AdjuntoOperativo.entidad == entidad,
                                           AdjuntoOperativo.entidad_id == entidad_id)
    if not incluir_reemplazados:
        query = query.where(AdjuntoOperativo.activo.is_(True))
    rows = db.scalars(query.order_by(AdjuntoOperativo.creado_en.desc(), AdjuntoOperativo.id.desc())).all()
    return dict(items=[_vista(r) for r in rows], total=len(rows), puede_subir=_puede_subir(db, actor, entidad))


async def subir_adjunto(db: Session, usuario_id: int, entidad: str, entidad_id: int, archivo: UploadFile,
                        descripcion: str | None, reemplaza_id: int | None) -> dict:
    actor, tenant_id = _contexto(db, usuario_id, entidad, True)
    _validar_registro(db, entidad, entidad_id, tenant_id)
    contenido = await archivo.read(MAX_ADJUNTO_BYTES + 1)
    if not contenido:
        raise HTTPException(status_code=422, detail='El archivo está vacío.')
    if len(contenido) > MAX_ADJUNTO_BYTES:
        raise HTTPException(status_code=413, detail='El archivo supera el máximo de 10 MB.')
    mime, extension, extensiones = _detectar_archivo(contenido)
    acepta_pdf = ENTIDADES[entidad][4]
    if mime == 'application/pdf' and not acepta_pdf:
        raise HTTPException(status_code=415, detail='La fotografía del producto debe ser JPG o PNG.')
    nombre_original = Path(archivo.filename or 'archivo').name.strip()[:255] or 'archivo'
    if Path(nombre_original).suffix.lower() not in extensiones:
        raise HTTPException(status_code=415, detail='La extensión del archivo no coincide con su contenido.')
    if mime in {'image/png', 'image/jpeg'}:
        _validar_imagen(contenido, mime)
    texto = (descripcion or '').strip()[:200] or None
    anterior = None
    if reemplaza_id is not None:
        anterior = db.scalar(select(AdjuntoOperativo).where(AdjuntoOperativo.id == reemplaza_id, AdjuntoOperativo.tenant_id == tenant_id,
            AdjuntoOperativo.entidad == entidad, AdjuntoOperativo.entidad_id == entidad_id, AdjuntoOperativo.activo.is_(True)).with_for_update())
        if anterior is None:
            raise HTTPException(status_code=409, detail='El adjunto a reemplazar ya no está vigente. Actualiza la lista.')
    else:
        activos = db.scalars(select(AdjuntoOperativo.id).where(AdjuntoOperativo.tenant_id == tenant_id, AdjuntoOperativo.entidad == entidad,
            AdjuntoOperativo.entidad_id == entidad_id, AdjuntoOperativo.activo.is_(True))).all()
        if len(activos) >= MAX_ADJUNTOS_ACTIVOS:
            raise HTTPException(status_code=409, detail=f'Este registro ya tiene {MAX_ADJUNTOS_ACTIVOS} adjuntos vigentes.')
    sufijo = Path(ENTIDADES[entidad][0]) / str(entidad_id)
    carpeta = STORAGE_ADJUNTOS / f'tenant_{tenant_id}' / sufijo
    if carpeta.resolve() != STORAGE_ADJUNTOS.resolve() / carpeta.relative_to(STORAGE_ADJUNTOS):
        raise HTTPException(status_code=500, detail='La ruta de almacenamiento no es válida.')
    carpeta.mkdir(parents=True, exist_ok=True)
    nombre = uuid4().hex + extension
    destino = carpeta / nombre
    guardar_archivo_exclusivo(carpeta / (nombre + '.tmp'), destino, contenido)
    try:
        if anterior is not None:
            anterior.activo = False
        row = AdjuntoOperativo(tenant_id=tenant_id, entidad=entidad, entidad_id=entidad_id,
                               categoria='FOTO' if entidad == 'PRODUCTO' else 'EVIDENCIA', descripcion=texto,
                               nombre_original=nombre_original, nombre_guardado=nombre,
                               ruta_relativa=destino.relative_to(STORAGE_ADJUNTOS.parent).as_posix(), mime_type=mime,
                               tamano_bytes=len(contenido), sha256=sha256(contenido).hexdigest(),
                               reemplaza_id=anterior.id if anterior is not None else None, subido_por_id=actor.id)
        db.add(row)
        db.flush()
        registrar_auditoria(db=db, usuario_id=actor.id, accion='REEMPLAZAR_ADJUNTO' if anterior else 'SUBIR_ADJUNTO',
                            entidad='ADJUNTO_' + entidad, entidad_id=entidad_id,
                            detalle=f'adjunto={row.id}; tipo={mime}; bytes={len(contenido)}' + (f'; reemplaza={anterior.id}' if anterior else ''))
        db.commit()
    except Exception:
        db.rollback()
        destino.unlink(missing_ok=True)  # Only the file created by this request; prior evidence is never touched.
        raise
    db.refresh(row)
    return _vista(row)


def obtener_archivo_adjunto(db: Session, usuario_id: int, entidad: str, adjunto_id: int) -> tuple[AdjuntoOperativo, Path]:
    _, tenant_id = _contexto(db, usuario_id, entidad, False)
    row = db.scalar(select(AdjuntoOperativo).where(AdjuntoOperativo.id == adjunto_id, AdjuntoOperativo.tenant_id == tenant_id,
                                                   AdjuntoOperativo.entidad == entidad))
    if row is None:
        raise HTTPException(status_code=404, detail='Adjunto no encontrado.')
    _validar_registro(db, entidad, row.entidad_id, tenant_id)
    ruta = ruta_empresarial_documento(STORAGE_ADJUNTOS, row.ruta_relativa, row.nombre_guardado,
                                      Path(ENTIDADES[entidad][0]) / str(row.entidad_id), tenant_id)
    if not ruta.is_file():
        raise HTTPException(404, 'El archivo no está disponible. Informa al responsable del documento.')
    return row, ruta
