"""UAT-004: GRE simulada desde Entregas. Cada ruta exige en el servidor la instancia de ensayo autorizada (gre_simulada_guardia) y
corre sin red. La salida no tiene ruta propia: usa POST /api/entregas con gre_simulada_id."""
from datetime import date

from fastapi import APIRouter, Depends, Query, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from app.api.gre_externa import Linea, Traslado
from app.core.dependencies import obtener_usuario_actual, requerir_permiso
from app.database.connection import get_db
from app.models.usuario import Usuario
from app.services import gre_simulada as servicio

router = APIRouter(prefix='/api/gre-simulada', tags=['GRE simulada (ensayo)'])
CLAVE = dict(min_length=16, max_length=64, pattern=r'^[A-Za-z0-9-]+$')


class GreSimuladaEmitir(BaseModel):
    model_config = ConfigDict(extra='forbid')
    clave_idempotencia: str = Field(**CLAVE)
    empresa_id: int = Field(gt=0)
    proyecto_id: int = Field(gt=0)
    fecha_traslado: date
    observacion: str | None = Field(default=None, max_length=500)
    detalles: list[Linea] = Field(min_length=1, max_length=100)
    traslado: Traslado


class RespuestaSimulada(BaseModel):
    model_config = ConfigDict(extra='forbid')
    escenario: str = Field(pattern=r'^(ACEPTACION|RECHAZO|ERROR_TECNICO)$')
    clave_idempotencia: str = Field(**CLAVE)


def _tx(db, fn):
    try:
        out = fn(); db.commit(); return out
    except Exception:
        db.rollback(); raise


@router.get('/capacidad')
def capacidad(db: Session = Depends(get_db), usuario: Usuario = Depends(obtener_usuario_actual)):
    return servicio.capacidad(db, usuario)


@router.get('/contexto')
def contexto(db: Session = Depends(get_db), usuario: Usuario = Depends(requerir_permiso('movimientos.entregas.crear'))):
    return servicio.contexto(db, usuario)


@router.get('')
def listar(db: Session = Depends(get_db), usuario: Usuario = Depends(obtener_usuario_actual)):
    return servicio.listar(db, usuario)


@router.post('', status_code=201)
def emitir(datos: GreSimuladaEmitir, response: Response, db: Session = Depends(get_db), usuario: Usuario = Depends(requerir_permiso('movimientos.entregas.crear'))):
    def hacer():
        fila, nueva = servicio.emitir(db, usuario, datos)
        if not nueva:
            response.status_code = 200
        return servicio.vista(db, fila)
    return _tx(db, hacer)


@router.get('/{gre_id}')
def obtener(gre_id: int, db: Session = Depends(get_db), usuario: Usuario = Depends(obtener_usuario_actual)):
    return servicio.obtener(db, usuario, gre_id)


@router.get('/{gre_id}/pdf')
def pdf(gre_id: int, descargar: bool = Query(False), db: Session = Depends(get_db), usuario: Usuario = Depends(obtener_usuario_actual)):
    nombre, contenido = servicio.pdf(db, usuario, gre_id)
    # Como UAT-001: sin Content-Disposition salvo descarga explícita, para que el visor reciba el PDF íntegro.
    cabeceras = {'X-Content-Type-Options': 'nosniff', 'Cache-Control': 'private, no-store', 'X-Kardex-Simulado': 'true', 'X-Kardex-Emitido-Por-Sunat': 'false'}
    if descargar:
        cabeceras['Content-Disposition'] = f'attachment; filename="{nombre}"'
    return Response(contenido, media_type='application/pdf', headers=cabeceras)


@router.post('/{gre_id}/respuestas')
def responder(gre_id: int, datos: RespuestaSimulada, response: Response, db: Session = Depends(get_db),
              usuario: Usuario = Depends(requerir_permiso('movimientos.entregas.crear'))):
    def hacer():
        fila, nueva = servicio.responder(db, usuario, gre_id, datos.escenario, datos.clave_idempotencia)
        response.status_code = 201 if nueva else 200
        return servicio.vista(db, fila)
    return _tx(db, hacer)


@router.post('/{gre_id}/aprobar')
def aprobar(gre_id: int, db: Session = Depends(get_db), usuario: Usuario = Depends(requerir_permiso('movimientos.entregas.crear'))):
    return _tx(db, lambda: servicio.vista(db, servicio.aprobar(db, usuario, gre_id)))
