from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool
from app.core.dependencies import obtener_usuario_actual
from app.database.connection import get_db
from app.services import configuracion_integrada as service
from app.services.onboarding_productos import preparar_catalogos
from app.services.onboarding_productos import unidades_validas
from app.services.onboarding_excel import MAX_BYTES
from app.services.onboarding_productos import bloquear_tenant
from app.api.onboarding_productos import Confirmacion, transaccion
from app.services.permission import tiene_permiso, contexto_permiso_catalogo
from app.schemas.personal_matriz_epp import TrabajadorCrear, TrabajadorRespuesta

router=APIRouter(prefix='/api/configuracion',tags=['Configuración integrada'])


class ProductoManual(BaseModel):
    model_config=ConfigDict(extra='forbid')
    codigo:str|None=Field(default=None,max_length=50)
    descripcion:str=Field(min_length=2,max_length=300)
    marca:str|None=Field(default=None,max_length=100)
    unidad:str=Field(min_length=1,max_length=30)
    cantidad_inicial:str|None=None
    costo_unitario:str|None=None
    fecha_apertura:str|None=None


class CargaManual(BaseModel):
    model_config=ConfigDict(extra='forbid')
    productos:list[ProductoManual]=Field(min_length=1,max_length=1000)
    generar_codigos:bool=False


@router.get('/capacidades')
def capacidades(db:Session=Depends(get_db),actor=Depends(obtener_usuario_actual)):
    from app.services.onboarding_autorizacion import permitido
    result={code:tiene_permiso(db,actor,code,**contexto_permiso_catalogo(db,actor,code)) for code in
            ('trabajadores.ver','trabajadores.crear','trabajadores.editar','cargos.ver','cargos.crear','cargos.editar','catalogos.productos.crear','compras.catalogos.productos.ver','cotizaciones.catalogos.proveedores.ver','catalogos.proveedores.crear')}
    result['onboarding.ver']=permitido(db,actor,'onboarding.ver')
    return result


@router.get('/almacenes/{almacen_id}/plantilla')
def plantilla_productos(almacen_id:int,db:Session=Depends(get_db),actor=Depends(obtener_usuario_actual)):
    data=service.plantilla_productos(db,actor.id,almacen_id)
    return Response(data,media_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',headers={'Content-Disposition':'attachment; filename="productos-almacen.xlsx"','Cache-Control':'no-store'})


@router.post('/almacenes/{almacen_id}/manual',status_code=201)
def manual(almacen_id:int,datos:CargaManual,db:Session=Depends(get_db),actor=Depends(obtener_usuario_actual)):
    rows=[dict(fila=i,datos={k.upper():v for k,v in item.model_dump().items()}) for i,item in enumerate(datos.productos,1)]
    return transaccion(db,service.lote_productos_contextual,actor.id,almacen_id,rows,datos.generar_codigos)


async def archivo_acotado(request):
    data=bytearray()
    async for chunk in request.stream():
        if len(data)+len(chunk)>MAX_BYTES:raise HTTPException(413,'El archivo supera 10 MiB.')
        data.extend(chunk)
    return bytes(data)


@router.post('/almacenes/{almacen_id}/excel',status_code=201)
async def excel_productos(almacen_id:int,request:Request,generar_codigos:bool=False,db:Session=Depends(get_db),actor=Depends(obtener_usuario_actual)):
    service.almacen_contexto(db,actor.id,almacen_id)
    data=await archivo_acotado(request)
    return await run_in_threadpool(transaccion,db,service.importar_productos_contextual,actor.id,almacen_id,data,generar_codigos)


@router.get('/trabajadores/plantilla')
def plantilla_trabajadores(db:Session=Depends(get_db),actor=Depends(obtener_usuario_actual)):
    return Response(service.plantilla_trabajadores(db,actor.id),media_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',headers={'Content-Disposition':'attachment; filename="trabajadores.xlsx"','Cache-Control':'no-store'})


@router.post('/trabajadores/manual',response_model=TrabajadorRespuesta,status_code=201)
def trabajador_manual(datos:TrabajadorCrear,db:Session=Depends(get_db),actor=Depends(obtener_usuario_actual)):
    if datos.cargo_id is None:raise HTTPException(422,'Selecciona un cargo existente antes de registrar el trabajador.')
    return transaccion(db,service.crear_trabajador,datos,actor.id)


@router.post('/trabajadores/importaciones',status_code=201)
async def excel_trabajadores(request:Request,db:Session=Depends(get_db),actor=Depends(obtener_usuario_actual)):
    service.actor_personal(db,actor.id,'trabajadores.crear')
    data=await archivo_acotado(request)
    return await run_in_threadpool(transaccion,db,service.previsualizar_trabajadores,actor.id,data)


@router.get('/trabajadores/importaciones/{id}')
def consultar_trabajadores(id:str,db:Session=Depends(get_db),actor=Depends(obtener_usuario_actual)):
    who,batch=service.obtener_importacion(db,actor.id,id)
    return service.vista_importacion(db,who,batch)


@router.post('/trabajadores/importaciones/{id}/confirmar')
def confirmar_trabajadores(id:str,datos:Confirmacion,db:Session=Depends(get_db),actor=Depends(obtener_usuario_actual)):
    if not datos.confirmar:raise HTTPException(422,'Confirma expresamente el registro de trabajadores.')
    return transaccion(db,service.confirmar_trabajadores,actor.id,id,datos.contenido_hash)
