from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, Field, StrictBool
from sqlalchemy.exc import IntegrityError, OperationalError
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool
from app.core.dependencies import obtener_usuario_actual
from app.database.connection import get_db
from app.services.onboarding_autorizacion import autorizar
from app.services.onboarding_excel import MAX_BYTES, plantilla
from app.services.onboarding_productos import preparar_catalogos, aprobar_unidad, previsualizar, consultar, confirmar_productos
from app.services.apertura_inventario import registrar_apertura_inventario
from app.services.lecturas_peticion import reutilizar_lecturas

router=APIRouter(prefix='/api/onboarding/productos',tags=['Configuración inicial'])


class UnidadAprobar(BaseModel):
    model_config=ConfigDict(extra='forbid')
    codigo: str=Field(min_length=1,max_length=30)


class Confirmacion(BaseModel):
    model_config=ConfigDict(extra='forbid')
    contenido_hash: str=Field(pattern=r'^[a-f0-9]{64}$')
    confirmar: StrictBool


class AperturaConfirmar(Confirmacion):
    motivo: str=Field(min_length=3,max_length=500)
    aceptar_costo_cero: StrictBool=False


def transaccion(db, funcion, *args, **kwargs):
    try:
        result=funcion(db,*args,**kwargs)
        db.commit()
        return result
    except (IntegrityError,OperationalError) as e:
        db.rollback()
        raise HTTPException(409,'El catálogo o inventario cambió. Revisa el lote y vuelve a confirmar; no se aplicaron cambios parciales.') from e
    except Exception:
        db.rollback()
        raise


@router.get('/catalogos')
def catalogos(db:Session=Depends(get_db),usuario=Depends(obtener_usuario_actual)):
    with reutilizar_lecturas(db, usuario):
        return preparar_catalogos(db,usuario.id)


@router.post('/unidades')
def unidades(datos:UnidadAprobar,db:Session=Depends(get_db),usuario=Depends(obtener_usuario_actual)):
    return transaccion(db,aprobar_unidad,usuario.id,datos.codigo)


@router.get('/plantilla')
def descargar_plantilla(db:Session=Depends(get_db),usuario=Depends(obtener_usuario_actual)):
    data=preparar_catalogos(db,usuario.id)
    contenido=plantilla([w for w in data['almacenes'] if w['apertura'] and w['disponible'] and not w['codigo'].upper().startswith('HSE-')],data['unidades'])
    return Response(contenido,media_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        headers={'Content-Disposition':'attachment; filename="kardex-productos-inventario.xlsx"','Cache-Control':'no-store'})


@router.post('/lotes',status_code=201)
async def subir_lote(request:Request,db:Session=Depends(get_db),usuario=Depends(obtener_usuario_actual)):
    autorizar(db,usuario.id)
    data=bytearray()
    async for chunk in request.stream():
        if len(data)+len(chunk)>MAX_BYTES:
            raise HTTPException(413,'El archivo supera 10 MiB.')
        data.extend(chunk)
    return await run_in_threadpool(transaccion,db,previsualizar,usuario.id,bytes(data))


@router.get('/lotes/{identificador}')
def consultar_lote(identificador:str,db:Session=Depends(get_db),usuario=Depends(obtener_usuario_actual)):
    return consultar(db,usuario.id,identificador)


@router.post('/lotes/{identificador}/productos')
def productos(identificador:str,datos:Confirmacion,db:Session=Depends(get_db),usuario=Depends(obtener_usuario_actual)):
    if not datos.confirmar:
        raise HTTPException(422,'Debes confirmar expresamente la creación del catálogo.')
    return transaccion(db,confirmar_productos,usuario.id,identificador,datos.contenido_hash)


@router.post('/lotes/{identificador}/apertura')
def apertura(identificador:str,datos:AperturaConfirmar,db:Session=Depends(get_db),usuario=Depends(obtener_usuario_actual)):
    if not datos.confirmar:
        raise HTTPException(422,'Debes confirmar expresamente las cantidades y costos iniciales.')
    return transaccion(db,registrar_apertura_inventario,usuario.id,identificador,datos.contenido_hash,datos.motivo,datos.aceptar_costo_cero)
