"""GRE inside Entregas + transport masters. Service-guarded (gre.* / transporte.*, RESTRICTED tenant), like Almacenes."""
from datetime import date
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Path, Query, Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from pydantic import BaseModel, Field

from app.services import salida_entrega
from app.core.dependencies import obtener_usuario_actual
from app.database.connection import get_db
from app.models.usuario import Usuario
from app.schemas.gre import ConductorDatos, GrePreparar, SerieDatos, VehiculoDatos
from app.services import gre as service
from app.services.gre_catalogos import catalogos as catalogos_sunat
from app.services.gre5e.cdr_documentos import cdr_envio as documento

class GreCancelar(BaseModel):
    motivo: str = Field(min_length=5, max_length=300)


router = APIRouter(prefix='/api/gre', tags=['Guías de remisión (GRE)'])


def _tx(db, fn, *args, **kwargs):
    try:
        result = fn(db, *args, **kwargs)
        db.commit()
        return result
    except HTTPException:
        db.rollback()
        raise
    except Exception:
        db.rollback()
        raise


def _conductor(c):
    return dict(id=c.id, tipo_documento=c.tipo_documento, numero_documento=c.numero_documento, nombres=c.nombres, apellidos=c.apellidos,
                licencia=c.licencia, activo=c.activo)


def _vehiculo(v):
    return dict(id=v.id, placa=v.placa, descripcion=v.descripcion, conductor_habitual_id=v.conductor_habitual_id, activo=v.activo)


def _guia(db, g, actor_id=None):
    return dict(id=g.id, estado=g.estado, numero=service.numero(db, g), destino_tipo=g.destino_tipo, clave_idempotencia=g.clave_idempotencia,
                entrega=g.entrega, partida=g.partida, llegada=g.llegada, destinatario=g.destinatario, transporte=g.transporte,
                motivo=g.motivo, descripcion_motivo=g.descripcion_motivo, modalidad=g.modalidad, fecha_inicio_traslado=g.fecha_inicio_traslado,
                peso_bruto=g.peso_bruto, unidad_peso=g.unidad_peso, movimiento_id=g.movimiento_id, operacion_pendiente_id=g.operacion_pendiente_id,
                bloqueos_emision=service.bloqueos_emision(g), traslado=salida_entrega.traslado(db, actor_id, g) if actor_id else None)


@router.get('/capacidades')
def capacidades(db: Session = Depends(get_db), actor: Usuario = Depends(obtener_usuario_actual)):
    return service.capacidades(db, actor.id)


@router.get('/catalogos')
def catalogos(db: Session = Depends(get_db), actor: Usuario = Depends(obtener_usuario_actual)):
    service.autorizar(db, actor.id, 'gre.ver', 'gre.preparar')
    return catalogos_sunat()


@router.get('/transporte')
def transporte(db: Session = Depends(get_db), actor: Usuario = Depends(obtener_usuario_actual)):
    conductores, vehiculos = service.listar_transporte(db, actor.id)
    return dict(conductores=[_conductor(c) for c in conductores], vehiculos=[_vehiculo(v) for v in vehiculos])


@router.post('/conductores', status_code=201)
def crear_conductor(datos: ConductorDatos, db: Session = Depends(get_db), actor: Usuario = Depends(obtener_usuario_actual)):
    return _conductor(_tx(db, service.guardar_conductor, actor.id, datos))


@router.put('/conductores/{conductor_id}')
def editar_conductor(datos: ConductorDatos, conductor_id: int = Path(gt=0), db: Session = Depends(get_db), actor: Usuario = Depends(obtener_usuario_actual)):
    return _conductor(_tx(db, service.guardar_conductor, actor.id, datos, conductor_id))


@router.post('/vehiculos', status_code=201)
def crear_vehiculo(datos: VehiculoDatos, db: Session = Depends(get_db), actor: Usuario = Depends(obtener_usuario_actual)):
    return _vehiculo(_tx(db, service.guardar_vehiculo, actor.id, datos))


@router.put('/vehiculos/{vehiculo_id}')
def editar_vehiculo(datos: VehiculoDatos, vehiculo_id: int = Path(gt=0), db: Session = Depends(get_db), actor: Usuario = Depends(obtener_usuario_actual)):
    return _vehiculo(_tx(db, service.guardar_vehiculo, actor.id, datos, vehiculo_id))


@router.get('/series')
def listar_series(db: Session = Depends(get_db), actor: Usuario = Depends(obtener_usuario_actual)):
    return [dict(id=s.id, empresa_id=s.empresa_id, serie=s.serie, ultimo_correlativo=s.ultimo_correlativo) for s in service.listar_series(db, actor.id)]


@router.post('/series', status_code=201)
def crear_serie(datos: SerieDatos, db: Session = Depends(get_db), actor: Usuario = Depends(obtener_usuario_actual)):
    s = _tx(db, service.guardar_serie, actor.id, datos)
    return dict(id=s.id, empresa_id=s.empresa_id, serie=s.serie, ultimo_correlativo=s.ultimo_correlativo)


@router.post('/guias', status_code=201)
def preparar_guia(datos: GrePreparar, db: Session = Depends(get_db), actor: Usuario = Depends(obtener_usuario_actual)):
    guia, _nueva = _tx(db, service.preparar, actor.id, datos)
    return _guia(db, guia)


@router.get('/guias/{guia_id}')
def obtener_guia(guia_id: int = Path(gt=0), db: Session = Depends(get_db), actor: Usuario = Depends(obtener_usuario_actual)):
    return _guia(db, service.obtener(db, actor.id, guia_id), actor.id)


@router.post('/guias/{guia_id}/validar')
def validar_guia(guia_id: int = Path(gt=0), db: Session = Depends(get_db), actor: Usuario = Depends(obtener_usuario_actual)):
    return _guia(db, _tx(db, service.validar, actor.id, guia_id))


class Reserva(BaseModel):
    serie_id: int = Field(gt=0)


@router.post('/guias/{guia_id}/reservar-correlativo')
def reservar(datos: Reserva, guia_id: int = Path(gt=0), db: Session = Depends(get_db), actor: Usuario = Depends(obtener_usuario_actual)):
    return _guia(db, _tx(db, service.reservar_correlativo, actor.id, guia_id, datos.serie_id))


@router.post('/guias/{guia_id}/cancelar')
def cancelar(datos: GreCancelar, guia_id: int = Path(gt=0), db: Session = Depends(get_db), actor: Usuario = Depends(obtener_usuario_actual)):
    return _guia(db, _tx(db, salida_entrega.cancelar_guia, actor.id, guia_id, datos.motivo.strip()), actor.id)


@router.post('/guias/{guia_id}/emitir')
def emitir(guia_id: int = Path(gt=0), db: Session = Depends(get_db), actor: Usuario = Depends(obtener_usuario_actual)):
    return _tx(db, service.emitir, actor.id, guia_id)


@router.get('/guias')
def listar_guias(buscar: str | None = Query(None, max_length=40), estado: str | None = Query(None, max_length=40),
                 fecha_desde: date | None = None, fecha_hasta: date | None = None, empresa_id: int | None = Query(None, gt=0),
                 proyecto_id: int | None = Query(None, gt=0), pagina: int = Query(1, ge=1, le=10000), limite: int = Query(25, ge=1, le=100),
                 db: Session = Depends(get_db), actor: Usuario = Depends(obtener_usuario_actual)):
    """Read-only list of the verified tenant's guides with their offline preparation state (never official unless real)."""
    return service.listar_guias(db, actor.id, buscar=buscar, estado=estado, fecha_desde=fecha_desde, fecha_hasta=fecha_hasta,
                                empresa_id=empresa_id, proyecto_id=proyecto_id, pagina=pagina, limite=limite)


class PrepararEnvio(BaseModel):
    model_config = {'extra': 'forbid'}
    operacion_id: UUID


@router.post('/guias/{guia_id}/preparar-envio')
def preparar_envio(datos: PrepararEnvio, guia_id: int = Path(gt=0), db: Session = Depends(get_db), actor: Usuario = Depends(obtener_usuario_actual)):
    """Offline preparation only: XML, local validation and a PENDIENTE_ENVIO record. Never transmits to SUNAT."""
    return _tx(db, salida_entrega.preparar_envio, actor.id, guia_id, datos.operacion_id)


@router.get('/guias/{guia_id}/envio')
def estado_envio(guia_id: int = Path(gt=0), db: Session = Depends(get_db), actor: Usuario = Depends(obtener_usuario_actual)):
    return service.estado_envio(db, actor.id, guia_id)


@router.get('/guias/{guia_id}/envio/xml')
def xml_envio(guia_id: int = Path(gt=0), db: Session = Depends(get_db), actor: Usuario = Depends(obtener_usuario_actual)):
    nombre, contenido = service.xml_envio(db, actor.id, guia_id)
    return Response(contenido, media_type='application/xml', headers={'Content-Disposition': f'attachment; filename="{nombre}"',
                                                                     'X-Content-Type-Options': 'nosniff', 'Cache-Control': 'no-store',
                                                                     'X-Kardex-Simulado': str(nombre.startswith('SIMULADO-')).lower()})


class SimularEnvio(BaseModel):
    model_config = {'extra': 'forbid'}
    escenario: str = Field(default='ACEPTADA', max_length=20)


@router.post('/guias/{guia_id}/envio/simular')
def simular_envio(datos: SimularEnvio, guia_id: int = Path(gt=0), db: Session = Depends(get_db), actor: Usuario = Depends(obtener_usuario_actual)):
    """DEMO server only (KARDEX_GRE_MODO=DEMO): one simulated send or poll against the local simulator. 404 elsewhere."""
    from app.services.gre5e import demo
    return demo.procesar(db, actor.id, guia_id, datos.escenario)


@router.post('/guias/{guia_id}/confirmar-entrega')
def confirmar(guia_id: int = Path(gt=0), db: Session = Depends(get_db), actor: Usuario = Depends(obtener_usuario_actual)):
    guia, _respuesta = _tx(db, service.confirmar_entrega, actor.id, guia_id)
    return _guia(db, guia)


@router.get('/guias/{guia_id}/envio/cdr')
def cdr_envio(guia_id: int = Path(gt=0), db: Session = Depends(get_db), actor: Usuario = Depends(obtener_usuario_actual)):
    doc = documento(db, actor.id, guia_id)
    return Response(doc.contenido, media_type='application/zip', headers={
        'Content-Disposition': f'attachment; filename="{doc.nombre}"', 'X-Content-Type-Options': 'nosniff',
        'Cache-Control': 'no-store', 'X-Kardex-Simulado': str(doc.simulado).lower(),
        'X-Kardex-Aceptacion-Sunat': str(doc.aceptacion_sunat).lower()})
