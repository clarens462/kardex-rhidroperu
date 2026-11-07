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


class _Estricto(BaseModel):
    model_config = ConfigDict(extra='forbid')


class Persona(_Estricto):
    tipo_documento: str = Field(min_length=1, max_length=1)
    documento: str = Field(min_length=1, max_length=15)
    nombre: str = Field(min_length=1, max_length=250)


class Punto(_Estricto):
    ubigeo: str = Field(min_length=6, max_length=6)
    direccion: str = Field(min_length=3, max_length=500)
    establecimiento: str | None = Field(default=None, pattern=r'^[0-9]{4}$')


class Transportista(_Estricto):
    ruc: str = Field(pattern=r'^[0-9]{11}$')
    razon_social: str = Field(min_length=1, max_length=250)


class Vehiculo(_Estricto):
    placa: str = Field(min_length=6, max_length=8)


class Conductor(Persona):
    licencia: str = Field(min_length=9, max_length=10)


class DocumentoRelacionado(_Estricto):
    tipo: str = Field(pattern=r'^[0-9]{2}$')  # catálogo 61; los admitidos se validan contra el catálogo oficial en el servicio
    numero: str = Field(min_length=1, max_length=100)
    ruc: str = Field(pattern=r'^[0-9]{11}$')


class Traslado(_Estricto):
    """Datos tal como figuran en la GRE emitida. Los condicionales por motivo (catálogo 20) y por modalidad se validan en el servicio."""
    motivo: str = Field(min_length=2, max_length=2)
    motivo_descripcion: str | None = Field(default=None, max_length=100)
    modalidad: str = Field(min_length=2, max_length=2)
    destinatario: Persona
    proveedor: Persona | None = None
    comprador: Persona | None = None
    partida: Punto
    llegada: Punto | None = None
    peso_bruto: Decimal = Field(gt=0, max_digits=16, decimal_places=3)
    unidad_peso: str = Field(min_length=3, max_length=3)
    vehiculo_m1_l: bool = False
    transportista: Transportista | None = None
    vehiculo: Vehiculo | None = None
    conductor: Conductor | None = None
    documentos_relacionados: list[DocumentoRelacionado] = Field(default_factory=list, max_length=20)


class GreExternaCrear(BaseModel):
    model_config = ConfigDict(extra='forbid')
    ruc_emisor: str = Field(pattern=r'^[0-9]{11}$')
    serie: str = Field(min_length=4, max_length=4)
    correlativo: int = Field(gt=0, le=99999999)
    fecha_emision: date
    fecha_traslado: date
    proyecto_id: int = Field(gt=0)
    detalles: list[Linea] = Field(min_length=1)
    traslado: Traslado | None = None


@router.get('/habilitacion')
def habilitacion(db: Session = Depends(get_db), usuario: Usuario = Depends(obtener_usuario_actual)):
    from app.services.gre_externa_habilitacion import estado
    from app.services.hora_peru import hoy_peru
    servicio.permiso_lectura(db, usuario)
    return estado(db, usuario.tenant_id, hoy_peru())


@router.get('/catalogo')
def catalogo(db: Session = Depends(get_db), usuario: Usuario = Depends(obtener_usuario_actual)):
    from app.services import gre_externa_catalogo
    servicio.permiso_lectura(db, usuario)
    return gre_externa_catalogo.publico()


@router.get('/catalogo/ubigeo/{codigo}')
def ubigeo(codigo: str, db: Session = Depends(get_db), usuario: Usuario = Depends(obtener_usuario_actual)):
    from fastapi import HTTPException
    from app.services import gre_externa_catalogo
    servicio.permiso_lectura(db, usuario)
    fila = gre_externa_catalogo.ubigeo(codigo)
    if fila is None:
        raise HTTPException(404, 'El código no existe en el directorio INEI vigente.')
    return fila


@router.get('')
def listar(db: Session = Depends(get_db), usuario: Usuario = Depends(obtener_usuario_actual)):
    return servicio.vistas_lista(db, servicio.listar(db, usuario))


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


@router.get('/{gre_id}/historial')
def historial(gre_id: int, db: Session = Depends(get_db), usuario: Usuario = Depends(obtener_usuario_actual)):
    return servicio.historial(db, usuario, gre_id)


@router.get('/{gre_id}/documentos/{documento_id}')
def documento(gre_id: int, documento_id: int, db: Session = Depends(get_db), usuario: Usuario = Depends(obtener_usuario_actual)):
    ruta, mime = servicio.archivo_documento(db, usuario, gre_id, documento_id)
    return FileResponse(ruta, media_type=mime)


@router.post('/{gre_id}/aprobar-salida')
def aprobar_salida(gre_id: int, db: Session = Depends(get_db), usuario: Usuario = Depends(requerir_permiso('movimientos.entregas.crear'))):
    try:
        out = servicio.vista(servicio.aprobar_salida(db, usuario, gre_id)); db.commit(); return out
    except Exception:
        db.rollback(); raise


@router.post('/{gre_id}/baja')
async def baja(gre_id: int, motivo_codigo: str = Form(...), fecha_evento: date = Form(...), motivo: str = Form(...), responsable_externo: str = Form(...), archivo: UploadFile = File(...), db: Session = Depends(get_db), usuario: Usuario = Depends(requerir_permiso('movimientos.entregas.crear'))):
    try:
        out = servicio.vista(await servicio.registrar_baja(db, usuario, gre_id, motivo_codigo=motivo_codigo, fecha_evento=fecha_evento, motivo=motivo, responsable_externo=responsable_externo, archivo=archivo)); db.commit(); return out
    except Exception:
        db.rollback(); raise


@router.post('/{gre_id}/no-conformidad')
async def no_conformidad(gre_id: int, alcance: str = Form(...), campos: str = Form(''), fecha_evento: date = Form(...), motivo: str = Form(...), responsable_externo: str = Form(...), archivo: UploadFile = File(...), db: Session = Depends(get_db), usuario: Usuario = Depends(requerir_permiso('movimientos.entregas.crear'))):
    try:
        lista = [c.strip().upper() for c in campos.split(',') if c.strip()]
        out = servicio.vista(await servicio.registrar_no_conformidad(db, usuario, gre_id, alcance=alcance, campos=lista, fecha_evento=fecha_evento, motivo=motivo, responsable_externo=responsable_externo, archivo=archivo)); db.commit(); return out
    except Exception:
        db.rollback(); raise


@router.post('/{gre_id}/regularizacion')
async def regularizacion(gre_id: int, tipo: str = Form(...), motivo: str = Form(...), referencia_id: int | None = Form(None), archivo: UploadFile = File(...), db: Session = Depends(get_db), usuario: Usuario = Depends(requerir_permiso('ordenes_compra.aprobar'))):
    try:
        out = servicio.vista(await servicio.regularizar(db, usuario, gre_id, tipo=tipo, referencia_id=referencia_id, motivo=motivo, archivo=archivo)); db.commit(); return out
    except Exception:
        db.rollback(); raise
