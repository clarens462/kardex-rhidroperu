from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
)

from sqlalchemy.orm import Session

from app.core.dependencies import (
    requerir_permiso,
    requerir_roles,
)

from app.database.connection import get_db

from app.models.usuario import Usuario

from app.schemas.dotacion_epp import (
    DotacionEPPTrabajadorRespuesta,
)

from app.schemas.entrega_epp import (
    EntregaEPPCrear,
    EntregaEPPRespuesta,
)

from app.schemas.historial_epp import (
    HistorialEPPTrabajadorRespuesta,
)

from app.services.dotacion_epp import (
    consultar_dotacion_trabajador,
)

from app.services.entrega_epp import (
    registrar_entrega_epp,
)

from app.services.historial_epp import (
    listar_historial_epp_trabajador,
)
from app.schemas.inventario_fisico import OperacionPendienteInventarioRespuesta
from app.services.cola_inventario import intentar_encolar_entrega_epp
from fastapi import Query
from sqlalchemy.exc import IntegrityError
from app.schemas.devolucion_epp import DevolucionEPPCrear, InspeccionDevolucionCrear, PoliticaReusoGuardar, DevolucionEPPAnular, ReincorporacionEPPCrear
from app.services import devolucion_epp as retornos


router = APIRouter(
    prefix="/api/epp",
    tags=["EPP"],
)


def _retorno_transaccion(db, accion, *args):
    try:
        resultado = accion(db, *args)
        db.commit()
        return resultado
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, 'La operación ya fue registrada o cambió su trazabilidad. Consulta el historial antes de reintentar.')
    except Exception:
        db.rollback()
        raise


@router.get('/trabajadores/{trabajador_id}/devoluciones')
def consultar_devoluciones_epp(trabajador_id: int, offset: int = Query(0, ge=0), origen_offset: int = Query(0, ge=0), limite: int = Query(50, ge=1, le=100), db: Session = Depends(get_db), usuario: Usuario = Depends(requerir_permiso('trabajadores.historial.ver', roles_permitidos=('ADMIN','HSE')))):
    return retornos.listar(db, trabajador_id, usuario.id, offset, origen_offset, limite)


@router.post('/devoluciones', status_code=201)
def registrar_devolucion_epp(datos: DevolucionEPPCrear, db: Session = Depends(get_db), usuario: Usuario = Depends(requerir_permiso('entregas.crear', roles_permitidos=('ADMIN','HSE')))):
    return _retorno_transaccion(db, retornos.registrar, datos, usuario.id)


@router.post('/devoluciones/{devolucion_id}/inspeccion')
def inspeccionar_devolucion_epp(devolucion_id: int, datos: InspeccionDevolucionCrear, db: Session = Depends(get_db), usuario: Usuario = Depends(requerir_permiso('inspecciones.crear', roles_permitidos=('ADMIN','HSE')))):
    return _retorno_transaccion(db, retornos.inspeccionar, devolucion_id, datos, usuario.id)


@router.put('/productos/{producto_epp_id}/reutilizacion')
def configurar_reutilizacion_epp(producto_epp_id: int, datos: PoliticaReusoGuardar, db: Session = Depends(get_db), usuario: Usuario = Depends(requerir_permiso('productos.editar', roles_permitidos=('ADMIN','HSE')))):
    return _retorno_transaccion(db, retornos.guardar_politica, producto_epp_id, datos, usuario.id)


@router.post('/devoluciones/{devolucion_id}/anular')
def anular_devolucion_epp(devolucion_id: int, datos: DevolucionEPPAnular, db: Session = Depends(get_db), usuario: Usuario = Depends(requerir_permiso('movimientos.anular', roles_permitidos=('ADMIN','HSE')))):
    return _retorno_transaccion(db, retornos.anular, devolucion_id, datos, usuario.id)


@router.post('/devoluciones/{devolucion_id}/reincorporar')
def reincorporar_devolucion_epp(devolucion_id: int, datos: ReincorporacionEPPCrear, db: Session = Depends(get_db), usuario: Usuario = Depends(requerir_permiso('reposiciones.crear', roles_permitidos=('ADMIN','HSE')))):
    return _retorno_transaccion(db, retornos.reincorporar, devolucion_id, datos, usuario.id)


# =========================================================
# REGISTRAR ENTREGA EPP
# =========================================================


@router.post(
    "/entregas",
    response_model=(
        EntregaEPPRespuesta
        | OperacionPendienteInventarioRespuesta
    ),
    status_code=201,
)
def crear_entrega_epp(
    datos: EntregaEPPCrear,

    db: Session = Depends(get_db),

    usuario: Usuario = Depends(
        requerir_permiso("entregas.crear")
    ),
):
    try:
        pendiente = intentar_encolar_entrega_epp(
            db=db,
            datos=datos,
            usuario_id=usuario.id,
            usuario_rol=usuario.rol,
        )

        if pendiente is not None:
            db.commit()
            return pendiente

        respuesta = registrar_entrega_epp(
            db=db,
            datos=datos,
            usuario_id=usuario.id,
            usuario_rol=usuario.rol,
        )

        db.commit()

        return respuesta

    except HTTPException:
        db.rollback()
        raise

    except Exception:
        db.rollback()
        raise


# =========================================================
# HISTORIAL EPP DEL TRABAJADOR
# =========================================================


@router.get(
    "/trabajadores/{trabajador_id}/historial",
    response_model=(
        HistorialEPPTrabajadorRespuesta
    ),
)
def obtener_historial_epp(
    trabajador_id: int,

    db: Session = Depends(get_db),

    usuario: Usuario = Depends(
        requerir_permiso(
            "trabajadores.historial.ver",
        )
    ),
):
    return listar_historial_epp_trabajador(
        db=db,
        trabajador_id=trabajador_id,
        usuario_rol=usuario.rol,
    )


# =========================================================
# DOTACIÓN ACTUAL / PENDIENTE
# =========================================================


@router.get(
    "/trabajadores/{trabajador_id}/dotacion",
    response_model=(
        DotacionEPPTrabajadorRespuesta
    ),
)
def obtener_dotacion_epp(
    trabajador_id: int,

    db: Session = Depends(get_db),

    usuario: Usuario = Depends(
        requerir_permiso(
            "trabajadores.dotacion.ver",
        )
    ),
):
    return consultar_dotacion_trabajador(
        db=db,
        trabajador_id=trabajador_id,
        usuario_rol=usuario.rol,
    )
