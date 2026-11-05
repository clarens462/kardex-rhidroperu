from datetime import date
from decimal import Decimal

from fastapi import APIRouter, Depends, File, Form, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from app.core.dependencies import obtener_usuario_actual, requerir_permiso
from app.database.connection import get_db
from app.models.usuario import Usuario
from app.services import gre_externa as servicio

router = APIRouter(prefix='/api/gre-externas', tags=['GRE externa'])


class Linea(BaseModel):
    producto_id: int = Field(gt=0)
    cantidad: Decimal = Field(gt=0)


class GreExternaCrear(BaseModel):
    model_config = ConfigDict(extra='forbid')
    ruc_emisor: str = Field(pattern=r'^[0-9]{11}$')
    serie: str = Field(min_length=4, max_length=4)
    correlativo: int = Field(gt=0, le=99999999)
    fecha_emision: date
    fecha_traslado: date
    proyecto_id: int = Field(gt=0)
    detalles: list[Linea] = Field(min_length=1)


@router.get('')
def listar(db: Session = Depends(get_db), usuario: Usuario = Depends(obtener_usuario_actual)):
    return [servicio.vista(f) for f in servicio.listar(db, usuario)]


@router.post('', status_code=201)
def registrar(datos: GreExternaCrear, db: Session = Depends(get_db), usuario: Usuario = Depends(requerir_permiso('movimientos.entregas.crear'))):
    try:
        out = servicio.vista(servicio.registrar(db, usuario, datos)); db.commit(); return out
    except Exception:
        db.rollback(); raise


@router.post('/{gre_id}/evidencia')
async def evidencia(gre_id: int, archivo: UploadFile = File(...), db: Session = Depends(get_db), usuario: Usuario = Depends(requerir_permiso('movimientos.entregas.crear'))):
    try:
        out = servicio.vista(await servicio.adjuntar_evidencia(db, usuario, gre_id, archivo)); db.commit(); return out
    except Exception:
        db.rollback(); raise


@router.post('/{gre_id}/solicitar-verificacion')
def solicitar(gre_id: int, db: Session = Depends(get_db), usuario: Usuario = Depends(requerir_permiso('movimientos.entregas.crear'))):
    try:
        out = servicio.vista(servicio.solicitar_verificacion(db, usuario, gre_id)); db.commit(); return out
    except Exception:
        db.rollback(); raise


@router.post('/{gre_id}/verificar')
async def verificar(gre_id: int, resultado: str = Form(...), observacion: str = Form(...), fecha_consulta: date = Form(...), consulta_propia: bool = Form(False), emisor_contrastado: bool = Form(False), traslado_contrastado: bool = Form(False), archivo: UploadFile = File(...), db: Session = Depends(get_db), usuario: Usuario = Depends(requerir_permiso('ordenes_compra.aprobar'))):
    try:
        out = servicio.vista(await servicio.verificar(db, usuario, gre_id, resultado, observacion, archivo, fecha_consulta=fecha_consulta, consulta_propia=consulta_propia, emisor_contrastado=emisor_contrastado, traslado_contrastado=traslado_contrastado)); db.commit(); return out
    except Exception:
        db.rollback(); raise


@router.get('/{gre_id}/archivo/{tipo}')
def archivo(gre_id: int, tipo: str, db: Session = Depends(get_db), usuario: Usuario = Depends(obtener_usuario_actual)):
    ruta, mime = servicio.archivo_evidencia(db, usuario, gre_id, 'guia' if tipo == 'guia' else 'consulta')
    return FileResponse(ruta, media_type=mime)
