"""UAT-004: GRE simulada desde Entregas. Cada ruta exige en el servidor la instancia de ensayo autorizada (gre_simulada_guardia) y
corre sin red. La salida no tiene ruta propia: usa POST /api/entregas con gre_simulada_id."""
from datetime import date
from typing import Literal

from fastapi import APIRouter, Depends, Query, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from app.api.gre_externa import Linea, Traslado
from app.schemas.gre import ConductorDatos, VehiculoDatos
from app.core.dependencies import obtener_usuario_actual, requerir_permiso
from app.database.connection import get_db
from app.models.usuario import Usuario
from app.services import gre_simulada as servicio

router = APIRouter(prefix='/api/gre-simulada', tags=['GRE simulada (ensayo)'])
CLAVE = dict(min_length=16, max_length=64, pattern=r'^[A-Za-z0-9-]+$')


class Maestros(BaseModel):
    """UAT-005: qué registro de cada maestro eligió el usuario. El servidor relee cada uno y decide el origen de cada dato."""
    model_config = ConfigDict(extra='forbid')
    partida_almacen_id: int | None = Field(default=None, gt=0)
    llegada_proyecto_id: int | None = Field(default=None, gt=0)
    vehiculo_id: int | None = Field(default=None, gt=0)
    conductor_id: int | None = Field(default=None, gt=0)
    transportista_id: int | None = Field(default=None, gt=0)
    peso: Literal['PRODUCTOS', 'MANUAL']
    peso_confirmado: bool = False


class Autocompletar(BaseModel):
    model_config = ConfigDict(extra='forbid')
    proyecto_id: int = Field(gt=0)
    detalles: list[Linea] = Field(min_length=1, max_length=100)


class GreSimuladaEmitir(BaseModel):
    model_config = ConfigDict(extra='forbid')
    clave_idempotencia: str = Field(**CLAVE)
    empresa_id: int = Field(gt=0)
    proyecto_id: int = Field(gt=0)
    fecha_traslado: date
    observacion: str | None = Field(default=None, max_length=500)
    detalles: list[Linea] = Field(min_length=1, max_length=100)
    traslado: Traslado
    maestros: Maestros | None = None  # UAT-005; sin él (cliente de UAT-004) todo queda como ingresado manualmente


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


@router.post('/autocompletar')
def autocompletar(datos: Autocompletar, db: Session = Depends(get_db), usuario: Usuario = Depends(requerir_permiso('movimientos.entregas.crear'))):
    """UAT-005: lo que Kardex ya sabe para esta entrega (partida, llegada, destinatario, transporte, peso y matriz de campos). Solo lectura."""
    return servicio.autocompletar(db, usuario, datos.proyecto_id, datos.detalles)


@router.post('/maestro/conductores', status_code=201)
def registrar_conductor(datos: ConductorDatos, db: Session = Depends(get_db), usuario: Usuario = Depends(requerir_permiso('movimientos.entregas.crear'))):
    """UAT-005: registra el conductor una sola vez en el maestro existente, para elegirlo en las siguientes GRE."""
    return _tx(db, lambda: servicio.registrar_transporte(db, usuario, 'conductor', datos))


@router.post('/maestro/vehiculos', status_code=201)
def registrar_vehiculo(datos: VehiculoDatos, db: Session = Depends(get_db), usuario: Usuario = Depends(requerir_permiso('movimientos.entregas.crear'))):
    return _tx(db, lambda: servicio.registrar_transporte(db, usuario, 'vehiculo', datos))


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


@router.post('/vista-previa')
def vista_previa(datos: GreSimuladaEmitir, db: Session = Depends(get_db), usuario: Usuario = Depends(requerir_permiso('movimientos.entregas.crear'))):
    """UAT-008: misma validación que la emisión, sin guardar nada (savepoint revertido y transacción cerrada sin confirmar)."""
    try:
        return servicio.vista_previa(db, usuario, datos)
    finally:
        db.rollback()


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
