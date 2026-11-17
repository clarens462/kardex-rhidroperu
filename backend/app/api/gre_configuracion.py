"""Alta SUNAT GRE por empresa (Administración → Empresas → Configuración SUNAT GRE). Ninguna respuesta contiene secretos.

Los cuerpos con secretos se leen a mano (sin modelos Pydantic) para que un error de validación nunca repita lo enviado. La empresa
sale de la URL pero se resuelve contra la organización de la sesión; tenant y RUC nunca se aceptan del cliente.
"""
from fastapi import APIRouter, Depends, HTTPException, Path, Request, Response
from sqlalchemy.orm import Session

from app.core.dependencies import obtener_usuario_actual
from app.database.connection import get_db
from app.models.usuario import Usuario
from app.services.gre5e import configuracion_empresa as servicio

router = APIRouter(prefix='/api/gre/configuracion', tags=['GRE configuración por empresa'])
MAX_CUERPO = 200_000


def _sin_cache(response: Response):
    response.headers['Cache-Control'] = 'no-store'; response.headers['Pragma'] = 'no-cache'


def _tx(db, fn, *args):
    try:
        resultado = fn(db, *args); db.commit(); return resultado
    except Exception:
        db.rollback(); raise


async def _json(request: Request):
    if request.headers.get('content-type', '').split(';')[0].strip().lower() != 'application/json':
        raise HTTPException(415, 'Envía los datos como JSON.')
    cuerpo = await request.body()
    if len(cuerpo) > MAX_CUERPO: raise HTTPException(413, 'Solicitud demasiado grande.')
    try:
        import json
        datos = json.loads(cuerpo or b'{}')
    except ValueError:
        raise HTTPException(422, 'JSON no válido.') from None
    if not isinstance(datos, dict): raise HTTPException(422, 'Se esperaba un objeto JSON.')
    return datos


@router.get('/empresas')
def empresas(response: Response, db: Session = Depends(get_db), actor: Usuario = Depends(obtener_usuario_actual)):
    _sin_cache(response); return servicio.listar_empresas(db, actor.id)


@router.get('/empresas/{empresa_id}')
def estado(response: Response, empresa_id: int = Path(gt=0), db: Session = Depends(get_db), actor: Usuario = Depends(obtener_usuario_actual)):
    _sin_cache(response); return servicio.estado(db, actor.id, empresa_id)


@router.post('/empresas/{empresa_id}/credenciales')
async def guardar_credenciales(request: Request, response: Response, empresa_id: int = Path(gt=0), db: Session = Depends(get_db),
                               actor: Usuario = Depends(obtener_usuario_actual)):
    datos = await _json(request); _sin_cache(response)
    try:
        return _tx(db, servicio.guardar_credenciales, actor.id, empresa_id, datos)
    finally:
        datos.clear()


@router.post('/empresas/{empresa_id}/credenciales/{revision}/{accion}')
def cambiar_revision(response: Response, empresa_id: int = Path(gt=0), revision: str = Path(max_length=64), accion: str = Path(pattern='^(activar|revocar)$'),
                     db: Session = Depends(get_db), actor: Usuario = Depends(obtener_usuario_actual)):
    _sin_cache(response); return _tx(db, servicio.cambiar_revision, actor.id, empresa_id, revision, accion)


@router.post('/empresas/{empresa_id}/certificado')
async def guardar_certificado(request: Request, response: Response, empresa_id: int = Path(gt=0), db: Session = Depends(get_db),
                              actor: Usuario = Depends(obtener_usuario_actual)):
    if not request.headers.get('content-type', '').lower().startswith('multipart/form-data'):
        raise HTTPException(415, 'Adjunta el certificado como formulario multipart.')
    if int(request.headers.get('content-length') or 0) > MAX_CUERPO: raise HTTPException(413, 'Solicitud demasiado grande.')
    formulario = await request.form()
    archivo, clave = formulario.get('archivo'), formulario.get('clave')
    if archivo is None or not hasattr(archivo, 'read') or not isinstance(clave, str):
        raise HTTPException(422, 'Adjunta el archivo .p12 o .pfx y escribe su contraseña.')
    p12 = await archivo.read(servicio.MAX_P12 + 1); _sin_cache(response)
    try:
        return _tx(db, servicio.guardar_certificado, actor.id, empresa_id, p12, clave.encode('utf-8'))
    finally:
        p12 = clave = None; await formulario.close()


@router.post('/empresas/{empresa_id}/series', status_code=201)
async def crear_serie(request: Request, response: Response, empresa_id: int = Path(gt=0), db: Session = Depends(get_db), actor: Usuario = Depends(obtener_usuario_actual)):
    datos = await _json(request); _sin_cache(response)
    return _tx(db, servicio.crear_serie, actor.id, empresa_id, datos.get('serie'))


@router.patch('/empresas/{empresa_id}/series/{serie_id}')
async def cambiar_serie(request: Request, response: Response, empresa_id: int = Path(gt=0), serie_id: int = Path(gt=0), db: Session = Depends(get_db),
                        actor: Usuario = Depends(obtener_usuario_actual)):
    datos = await _json(request); _sin_cache(response)
    return _tx(db, servicio.cambiar_serie, actor.id, empresa_id, serie_id, datos.get('activo'))


@router.post('/empresas/{empresa_id}/verificar')
async def verificar(request: Request, response: Response, empresa_id: int = Path(gt=0), db: Session = Depends(get_db), actor: Usuario = Depends(obtener_usuario_actual)):
    datos = await _json(request); _sin_cache(response)
    escenario = datos.get('escenario') if servicio.modo() != 'PRODUCCION' else None   # simulated outcomes only outside production
    return _tx(db, servicio.verificar_conexion, actor.id, empresa_id, datos.get('confirmo'), escenario)
