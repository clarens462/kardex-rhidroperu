"""Authenticated, tenant-scoped company profile API (QA implementation only).

Do not enable until the tenant_branding migration has been applied on an
independently verified QA database and permission assignments are explicit.
"""
from __future__ import annotations

from hashlib import sha256
from io import BytesIO
import os
import logging
import warnings
from pathlib import Path
from uuid import uuid4

from fastapi import APIRouter, Depends, File, Header, HTTPException, Response, UploadFile
from pydantic import BaseModel
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.core.dependencies import obtener_usuario_actual
from app.core.file_response import VerifiedFileResponse
from app.database.connection import get_db
from app.models.authorization import Tenant
from app.models.usuario import Usuario
from app.services.auditoria import registrar_auditoria
from app.services.permission import resolver_rol_efectivo, evaluar_permiso
from app.schemas.tenant_profile import EditarPerfil, PROFILE_FIELDS, profile_options

router = APIRouter(prefix='/api/tenant/perfil', tags=['Perfil empresarial'])
MAX_UPLOAD = 2 * 1024 * 1024
PRIVATE_BASE = Path(__file__).resolve().parents[2] / '.private_uploads' / 'tenant_branding'
logger = logging.getLogger(__name__)


EditarNombre = EditarPerfil  # Compatibility for existing in-process consumers/tests.


class PerfilTenant(BaseModel):
    tenant_id: int
    nombre: str
    version: int
    tiene_logo: bool
    puede_editar: bool
    correo_corporativo: str | None = None
    telefono: str | None = None
    sitio_web: str | None = None
    pais: str | None = None
    idioma: str | None = None
    zona_horaria: str | None = None
    opciones: dict


def _tenant(db: Session, actor: Usuario, lock: bool = False) -> Tenant:
    if resolver_rol_efectivo(db, actor) == 'PROVEEDOR':
        raise HTTPException(403, 'El perfil empresarial pertenece a la administración interna.')
    if actor.tenant_id is None:
        raise HTTPException(403, 'La sesión no tiene tenant autorizado.')
    query = select(Tenant).where(Tenant.id == actor.tenant_id, Tenant.activo.is_(True))
    if lock:
        query = query.with_for_update()
    tenant = db.scalar(query)
    if tenant is None:
        raise HTTPException(403, 'Tenant no autorizado o inactivo.')
    return tenant


def _resolver_tenant(session: Session, kind: str, key: str) -> int | None:
    if kind != 'tenant':
        return None
    try:
        tenant_id = int(key)
    except (ValueError, TypeError):
        return None
    return session.scalar(select(Tenant.id).where(Tenant.id == tenant_id, Tenant.activo.is_(True)))


def _puede_editar(db: Session, actor: Usuario) -> bool:
    # Both canonical role AND tenant-restricted PDP must authorize the action.
    try:
        if resolver_rol_efectivo(db, actor) != 'ADMIN':
            return False
        decision = evaluar_permiso(
            db, actor, 'tenant.perfil.editar',
            recurso_tipo='tenant', recurso_clave=actor.tenant_id,
            resolver_tenant_recurso=_resolver_tenant,
        )
        return decision.permitido and decision.scope_mode == 'RESTRICTED'
    except ValueError:
        return False


def _exigir_edicion(db: Session, actor: Usuario) -> None:
    if not _puede_editar(db, actor):
        raise HTTPException(403, 'No tienes permiso para editar el perfil empresarial.')


def _branding(db: Session, tenant_id: int):
    return db.execute(text(
        'SELECT version, logo_storage_key, logo_sha256, logo_mime_type, logo_size_bytes '
        ', ' + ', '.join(PROFILE_FIELDS) + ' FROM tenant_branding WHERE tenant_id=:tenant_id'
    ), {'tenant_id': tenant_id}).mappings().first()


def _perfil(db: Session, tenant: Tenant, actor: Usuario) -> PerfilTenant:
    row = _branding(db, tenant.id)
    return PerfilTenant(
        tenant_id=tenant.id, nombre=tenant.nombre,
        version=int(row['version']) if row else 0,
        tiene_logo=bool(row and row['logo_storage_key']),
        puede_editar=_puede_editar(db, actor),
        **{field: row[field] if row else None for field in PROFILE_FIELDS},
        opciones=profile_options(),
    )


def _precondition(value: str | None, version: int) -> None:
    if value is None:
        raise HTTPException(428, 'Falta If-Match. Recarga el perfil antes de guardar.')
    if value.strip() != f'"{version}"':
        raise HTTPException(409, 'El perfil fue modificado por otra sesión. Recarga y reintenta.')


def _actualizar_metadata(db: Session, tenant_id: int, row, changes: dict) -> None:
    next_version = int(row['version']) + 1 if row else 1
    vals = {
        'tenant_id': tenant_id, 'version': next_version,
        'logo_storage_key': changes.get('logo_storage_key', row['logo_storage_key'] if row else None),
        'logo_sha256': changes.get('logo_sha256', row['logo_sha256'] if row else None),
        'logo_mime_type': changes.get('logo_mime_type', row['logo_mime_type'] if row else None),
        'logo_size_bytes': changes.get('logo_size_bytes', row['logo_size_bytes'] if row else None),
        **{field: changes.get(field, row[field] if row else None) for field in PROFILE_FIELDS},
    }
    if row:
        db.execute(text(
            'UPDATE tenant_branding SET version=:version, logo_storage_key=:logo_storage_key, '
            'logo_sha256=:logo_sha256, logo_mime_type=:logo_mime_type, '
            'logo_size_bytes=:logo_size_bytes, ' + ', '.join(f'{field}=:{field}' for field in PROFILE_FIELDS) + ', actualizado_en=now() WHERE tenant_id=:tenant_id'
        ), vals)
    else:
        db.execute(text(
            'INSERT INTO tenant_branding(' + ','.join(vals) + ') VALUES(' + ','.join(':' + field for field in vals) + ')'
        ), vals)


def _respond(db: Session, tenant: Tenant, actor: Usuario, response: Response) -> PerfilTenant:
    result = _perfil(db, tenant, actor)
    response.headers['ETag'] = f'"{result.version}"'
    response.headers['Cache-Control'] = 'private, no-store'
    return result


@router.get('', response_model=PerfilTenant)
def consultar_perfil(response: Response, db: Session = Depends(get_db), actor: Usuario = Depends(obtener_usuario_actual)):
    tenant = _tenant(db, actor)
    return _respond(db, tenant, actor, response)


@router.patch('', response_model=PerfilTenant)
def actualizar_nombre(datos: EditarPerfil, response: Response, if_match: str | None = Header(None),
                      db: Session = Depends(get_db), actor: Usuario = Depends(obtener_usuario_actual)):
    _exigir_edicion(db, actor)
    try:
        tenant = _tenant(db, actor, lock=True)
        row = _branding(db, tenant.id)
        _precondition(if_match, int(row['version']) if row else 0)
        changes = datos.model_dump(exclude_unset=True)
        if 'nombre' in changes:
            tenant.nombre = changes.pop('nombre')
        _actualizar_metadata(db, tenant.id, row, changes)
        name_only = datos.model_fields_set == {'nombre'}
        registrar_auditoria(db, usuario_id=actor.id, accion='TENANT_PERFIL_NOMBRE' if name_only else 'TENANT_PERFIL_ACTUALIZAR',
                            entidad='TENANT', entidad_id=tenant.id, detalle='Campos actualizados: ' + ', '.join(sorted(datos.model_fields_set)) + '.')
        db.commit()
        db.refresh(tenant)
    except Exception:
        db.rollback()
        raise
    return _respond(db, tenant, actor, response)


def _normalizar_imagen(contenido: bytes) -> bytes:
    try:
        from PIL import Image, ImageOps, UnidentifiedImageError
    except ImportError as exc:
        raise HTTPException(503, 'Procesamiento de imágenes no disponible: falta Pillow.') from exc
    try:
        with warnings.catch_warnings():
            warnings.simplefilter('error', Image.DecompressionBombWarning)
            image = Image.open(BytesIO(contenido))
        if image.format not in {'PNG', 'JPEG', 'WEBP'}:
            raise ValueError('Formato no permitido')
        if getattr(image, 'n_frames', 1) != 1:
            raise ValueError('El logo debe ser estático')
        if ((image.format == 'PNG' and not contenido.endswith(b'\x00\x00\x00\x00IEND\xaeB`\x82'))
                or (image.format == 'JPEG' and not contenido.endswith(b'\xff\xd9'))
                or (image.format == 'WEBP' and int.from_bytes(contenido[4:8], 'little') + 8 != len(contenido))):
            raise ValueError('Contenido adicional o truncado')
        image.verify()
        image = Image.open(BytesIO(contenido))
        if image.width < 1 or image.height < 1 or image.width > 4096 or image.height > 4096 or image.width * image.height > 4_000_000:
            raise ValueError('Dimensiones inválidas')
        image = ImageOps.exif_transpose(image)
        image.thumbnail((1024, 1024))
        transparent = 'A' in image.getbands() or 'transparency' in image.info
        mode = 'RGBA' if transparent else 'RGB'
        clean = Image.new(mode, image.size)
        clean.paste(image.convert(mode))
        buffer = BytesIO()
        clean.save(buffer, format='WEBP', quality=85, method=4)
        result = buffer.getvalue()
        if not result or len(result) > MAX_UPLOAD:
            raise ValueError('Archivo procesado demasiado grande')
        return result
    except (ValueError, OSError, SyntaxError, Image.DecompressionBombError, Image.DecompressionBombWarning, UnidentifiedImageError) as exc:
        raise HTTPException(422, 'El logotipo debe ser una imagen PNG, JPG o WebP válida, de hasta 2 MB.') from exc


def _path_for_storage(key: str, tenant_id: int) -> Path:
    # Never allow a DB value to become an arbitrary filesystem path.
    expected_prefix = f'tenant_{tenant_id}/'
    if not key.startswith(expected_prefix):
        raise HTTPException(500, 'Referencia de logo no válida.')
    name = key[len(expected_prefix):]
    if len(name) != 37 or not name.endswith('.webp') or any(c not in '0123456789abcdef' for c in name[:-5]):
        raise HTTPException(500, 'Referencia de logo no válida.')
    root = PRIVATE_BASE.absolute()
    directory = root / expected_prefix.rstrip('/')
    target = directory / name
    if root.resolve() != root or directory.is_symlink() or target.is_symlink() or target.resolve().parent != directory:
        raise HTTPException(500, 'Ruta fuera del repositorio privado.')
    return target


def _limpiar_archivo(key: str | None, tenant_id: int) -> None:
    # Cleanup must never undo a committed update or mask the original failure.
    if not key:
        return
    try:
        _path_for_storage(key, tenant_id).unlink(missing_ok=True)
    except (OSError, HTTPException):
        logger.exception('No se pudo limpiar un logo privado del tenant %s', tenant_id)


@router.post('/logo', response_model=PerfilTenant)
async def subir_logo(response: Response, archivo: UploadFile = File(...), if_match: str | None = Header(None),
                    db: Session = Depends(get_db), actor: Usuario = Depends(obtener_usuario_actual)):
    _exigir_edicion(db, actor)
    content = await archivo.read(MAX_UPLOAD + 1)
    if not content or len(content) > MAX_UPLOAD:
        raise HTTPException(413, 'El logotipo no debe superar 2 MB.')
    encoded = _normalizar_imagen(content)
    created: Path | None = None
    try:
        tenant = _tenant(db, actor, lock=True)
        row = _branding(db, tenant.id)
        _precondition(if_match, int(row['version']) if row else 0)
        key = f'tenant_{tenant.id}/{uuid4().hex}.webp'
        path = _path_for_storage(key, tenant.id)
        path.parent.mkdir(parents=True, exist_ok=True)
        descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, 'O_BINARY', 0), 0o600)
        created = path
        with os.fdopen(descriptor, 'wb') as stream:
            stream.write(encoded)
            stream.flush()
            os.fsync(stream.fileno())
        _actualizar_metadata(db, tenant.id, row, {
            'logo_storage_key': key,
            'logo_sha256': sha256(encoded).hexdigest(),
            'logo_mime_type': 'image/webp',
            'logo_size_bytes': len(encoded),
        })
        registrar_auditoria(db, usuario_id=actor.id, accion='TENANT_PERFIL_LOGO_SUBIR',
                            entidad='TENANT', entidad_id=tenant.id, detalle='Logotipo actualizado.')
        db.commit()
    except Exception:
        db.rollback()
        if created is not None:
            _limpiar_archivo(key, tenant.id)
        raise
    _limpiar_archivo(row['logo_storage_key'] if row else None, tenant.id)
    return _respond(db, tenant, actor, response)


@router.get('/logo')
def obtener_logo(db: Session = Depends(get_db), actor: Usuario = Depends(obtener_usuario_actual)):
    tenant = _tenant(db, actor)
    row = _branding(db, tenant.id)
    if not row or not row['logo_storage_key']:
        raise HTTPException(404, 'El tenant no tiene un logotipo registrado.')
    path = _path_for_storage(row['logo_storage_key'], tenant.id)
    return VerifiedFileResponse(
        path=str(path), expected_sha256=row['logo_sha256'], expected_size=row['logo_size_bytes'],
        media_type='image/webp', content_disposition_type='inline',
        headers={'Cache-Control': 'private, no-store', 'X-Content-Type-Options': 'nosniff'},
    )


@router.delete('/logo', response_model=PerfilTenant)
def quitar_logo(response: Response, if_match: str | None = Header(None),
               db: Session = Depends(get_db), actor: Usuario = Depends(obtener_usuario_actual)):
    _exigir_edicion(db, actor)
    try:
        tenant = _tenant(db, actor, lock=True)
        row = _branding(db, tenant.id)
        _precondition(if_match, int(row['version']) if row else 0)
        if not row or not row['logo_storage_key']:
            raise HTTPException(409, 'El tenant no tiene un logotipo que eliminar.')
        _actualizar_metadata(db, tenant.id, row, dict.fromkeys(
            ('logo_storage_key', 'logo_sha256', 'logo_mime_type', 'logo_size_bytes'), None
        ))
        registrar_auditoria(db, usuario_id=actor.id, accion='TENANT_PERFIL_LOGO_QUITAR',
                            entidad='TENANT', entidad_id=tenant.id, detalle='Logotipo retirado del perfil.')
        db.commit()
    except Exception:
        db.rollback()
        raise
    _limpiar_archivo(row['logo_storage_key'], tenant.id)
    return _respond(db, tenant, actor, response)
