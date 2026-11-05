"""Operational attachments API. One explicit route per entity and action so every guard stays a literal capability."""
from fastapi import APIRouter, Depends, File, Form, Path, Query, UploadFile
from sqlalchemy.orm import Session

from app.core.dependencies import requerir_permiso
from app.core.file_response import VerifiedFileResponse
from app.database.connection import get_db
from app.models.usuario import Usuario
from app.services.adjunto_operativo import listar_adjuntos, obtener_archivo_adjunto, subir_adjunto

router = APIRouter(prefix='/api/adjuntos', tags=['Adjuntos operativos'])


def _archivo(row, ruta, descargar: bool):
    return VerifiedFileResponse(path=str(ruta), expected_sha256=row.sha256, expected_size=row.tamano_bytes, media_type=row.mime_type,
                                filename=row.nombre_original, content_disposition_type='attachment' if descargar else 'inline',
                                headers={'X-Content-Type-Options': 'nosniff', 'Cache-Control': 'private, no-store'})


# ---------------------------------------------------------------- productos (fotografías)
@router.get('/productos/{entidad_id}')
def listar_adjuntos_producto(entidad_id: int = Path(gt=0), historial: bool = Query(default=False), db: Session = Depends(get_db),
                             usuario: Usuario = Depends(requerir_permiso('productos.ver'))):
    return listar_adjuntos(db, usuario.id, 'PRODUCTO', entidad_id, historial)


@router.post('/productos/{entidad_id}', status_code=201)
async def subir_adjunto_producto(entidad_id: int = Path(gt=0), archivo: UploadFile = File(...), descripcion: str | None = Form(default=None),
                                 reemplaza_id: int | None = Form(default=None), db: Session = Depends(get_db),
                                 usuario: Usuario = Depends(requerir_permiso('productos.editar'))):
    return await subir_adjunto(db, usuario.id, 'PRODUCTO', entidad_id, archivo, descripcion, reemplaza_id)


@router.get('/productos/archivo/{adjunto_id}')
def archivo_adjunto_producto(adjunto_id: int = Path(gt=0), descargar: bool = Query(default=False), db: Session = Depends(get_db),
                             usuario: Usuario = Depends(requerir_permiso('productos.ver'))):
    return _archivo(*obtener_archivo_adjunto(db, usuario.id, 'PRODUCTO', adjunto_id), descargar)


# ---------------------------------------------------------------- compras (evidencia de recepción)
@router.get('/compras/{entidad_id}')
def listar_adjuntos_compra(entidad_id: int = Path(gt=0), historial: bool = Query(default=False), db: Session = Depends(get_db),
                           usuario: Usuario = Depends(requerir_permiso('documentos.archivo.ver'))):
    return listar_adjuntos(db, usuario.id, 'COMPRA', entidad_id, historial)


@router.post('/compras/{entidad_id}', status_code=201)
async def subir_adjunto_compra(entidad_id: int = Path(gt=0), archivo: UploadFile = File(...), descripcion: str | None = Form(default=None),
                               reemplaza_id: int | None = Form(default=None), db: Session = Depends(get_db),
                               usuario: Usuario = Depends(requerir_permiso('movimientos.documentos.crear'))):
    return await subir_adjunto(db, usuario.id, 'COMPRA', entidad_id, archivo, descripcion, reemplaza_id)


@router.get('/compras/archivo/{adjunto_id}')
def archivo_adjunto_compra(adjunto_id: int = Path(gt=0), descargar: bool = Query(default=False), db: Session = Depends(get_db),
                           usuario: Usuario = Depends(requerir_permiso('documentos.archivo.ver'))):
    return _archivo(*obtener_archivo_adjunto(db, usuario.id, 'COMPRA', adjunto_id), descargar)


# ---------------------------------------------------------------- entregas (evidencia de entrega)
@router.get('/entregas/{entidad_id}')
def listar_adjuntos_entrega(entidad_id: int = Path(gt=0), historial: bool = Query(default=False), db: Session = Depends(get_db),
                            usuario: Usuario = Depends(requerir_permiso('movimientos.documentos.ver'))):
    return listar_adjuntos(db, usuario.id, 'ENTREGA', entidad_id, historial)


@router.post('/entregas/{entidad_id}', status_code=201)
async def subir_adjunto_entrega(entidad_id: int = Path(gt=0), archivo: UploadFile = File(...), descripcion: str | None = Form(default=None),
                                reemplaza_id: int | None = Form(default=None), db: Session = Depends(get_db),
                                usuario: Usuario = Depends(requerir_permiso('movimientos.entregas.crear'))):
    return await subir_adjunto(db, usuario.id, 'ENTREGA', entidad_id, archivo, descripcion, reemplaza_id)


@router.get('/entregas/archivo/{adjunto_id}')
def archivo_adjunto_entrega(adjunto_id: int = Path(gt=0), descargar: bool = Query(default=False), db: Session = Depends(get_db),
                            usuario: Usuario = Depends(requerir_permiso('movimientos.documentos.ver'))):
    return _archivo(*obtener_archivo_adjunto(db, usuario.id, 'ENTREGA', adjunto_id), descargar)


# ---------------------------------------------------------------- devoluciones (evidencia)
@router.get('/devoluciones/{entidad_id}')
def listar_adjuntos_devolucion(entidad_id: int = Path(gt=0), historial: bool = Query(default=False), db: Session = Depends(get_db),
                               usuario: Usuario = Depends(requerir_permiso('movimientos.documentos.ver'))):
    return listar_adjuntos(db, usuario.id, 'DEVOLUCION', entidad_id, historial)


@router.post('/devoluciones/{entidad_id}', status_code=201)
async def subir_adjunto_devolucion(entidad_id: int = Path(gt=0), archivo: UploadFile = File(...), descripcion: str | None = Form(default=None),
                                   reemplaza_id: int | None = Form(default=None), db: Session = Depends(get_db),
                                   usuario: Usuario = Depends(requerir_permiso('devoluciones.crear'))):
    return await subir_adjunto(db, usuario.id, 'DEVOLUCION', entidad_id, archivo, descripcion, reemplaza_id)


@router.get('/devoluciones/archivo/{adjunto_id}')
def archivo_adjunto_devolucion(adjunto_id: int = Path(gt=0), descargar: bool = Query(default=False), db: Session = Depends(get_db),
                               usuario: Usuario = Depends(requerir_permiso('movimientos.documentos.ver'))):
    return _archivo(*obtener_archivo_adjunto(db, usuario.id, 'DEVOLUCION', adjunto_id), descargar)
