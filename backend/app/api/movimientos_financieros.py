import json
from datetime import date
from pathlib import Path

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    HTTPException,
    Query,
    UploadFile,
)
from app.core.file_response import VerifiedFileResponse
from sqlalchemy.orm import Session

from app.core.dependencies import requerir_roles
from app.core.dependencies import requerir_permiso
from app.database.connection import get_db
from app.models.usuario import Usuario
from app.schemas.movimiento_financiero import (
    MovimientoFinancieroArchivoRespuesta,
    MovimientoFinancieroCrear,
    MovimientoFinancieroRespuesta,
    MovimientosFinancierosListadoRespuesta,
    PagoCotizacionDetalleCrear,
    PagoCotizacionRespuesta,
    SaldosFinancierosRespuesta,
)
from app.services.movimiento_financiero import (
    crear_movimiento_financiero,
    guardar_evidencia_financiera,
    listar_movimientos_financieros,
    obtener_evidencia_financiera,
    obtener_movimiento_financiero,
    obtener_pago_cotizacion,
    obtener_saldos_financieros,
    registrar_pago_cotizacion,
)


router = APIRouter(
    tags=["Contabilidad"],
)

ROLES_FINANZAS = (
    "ADMIN",
    "CONTABILIDAD",
)


@router.get(
    "/api/contabilidad/movimientos",
    response_model=MovimientosFinancierosListadoRespuesta,
)
def listar_movimientos(
    tipo: str | None = Query(
        default=None,
    ),
    moneda: str | None = Query(
        default=None,
    ),
    fecha_desde: date | None = Query(
        default=None,
    ),
    fecha_hasta: date | None = Query(
        default=None,
    ),
    buscar: str | None = Query(
        default=None,
        max_length=100,
    ),
    limite: int = Query(
        default=50,
        ge=1,
        le=200,
    ),
    offset: int = Query(
        default=0,
        ge=0,
    ),
    db: Session = Depends(get_db),
    usuario: Usuario = Depends(
        requerir_permiso('contabilidad.movimientos.ver')
    ),
):
    return listar_movimientos_financieros(
        db,
        usuario_rol=usuario.rol,
        tipo=tipo,
        moneda=moneda,
        fecha_desde=fecha_desde,
        fecha_hasta=fecha_hasta,
        buscar=buscar,
        limite=limite,
        offset=offset,
    )


@router.post(
    "/api/contabilidad/movimientos",
    response_model=MovimientoFinancieroRespuesta,
    status_code=201,
)
def registrar_movimiento(
    datos: MovimientoFinancieroCrear,
    db: Session = Depends(get_db),
    usuario: Usuario = Depends(
        requerir_permiso("contabilidad.movimientos.crear")
    ),
):
    try:
        out = crear_movimiento_financiero(
            db,
            datos=datos,
            usuario_id=usuario.id,
            usuario_rol=usuario.rol,
        )

        db.commit()
        return out

    except HTTPException:
        db.rollback()
        raise

    except Exception:
        db.rollback()
        raise


@router.get(
    "/api/contabilidad/movimientos/saldos",
    response_model=SaldosFinancierosRespuesta,
)
def consultar_saldos(
    fecha_desde: date | None = Query(
        default=None,
    ),
    fecha_hasta: date | None = Query(
        default=None,
    ),
    db: Session = Depends(get_db),
    usuario: Usuario = Depends(
        requerir_permiso('contabilidad.movimientos.saldos.ver')
    ),
):
    return obtener_saldos_financieros(
        db,
        usuario_rol=usuario.rol,
        fecha_desde=fecha_desde,
        fecha_hasta=fecha_hasta,
    )


@router.get(
    "/api/contabilidad/movimientos/{movimiento_id}",
    response_model=MovimientoFinancieroRespuesta,
)
def consultar_movimiento(
    movimiento_id: int,
    db: Session = Depends(get_db),
    usuario: Usuario = Depends(
        requerir_permiso(
            "contabilidad.movimientos.ver",
        )
    ),
):
    return obtener_movimiento_financiero(
        db,
        movimiento_id=movimiento_id,
        usuario_rol=usuario.rol,
    )


@router.post(
    "/api/contabilidad/movimientos/{movimiento_id}/evidencia",
    response_model=MovimientoFinancieroArchivoRespuesta,
    status_code=201,
)
async def subir_evidencia(
    movimiento_id: int,
    observacion: str | None = Form(
        default=None,
    ),
    archivo: UploadFile = File(...),
    db: Session = Depends(get_db),
    usuario: Usuario = Depends(
        requerir_permiso("contabilidad.movimientos.evidencia.crear")
    ),
):
    ruta_guardada: Path | None = None

    try:
        out, ruta_guardada = (
            await guardar_evidencia_financiera(
                db,
                movimiento_id=movimiento_id,
                archivo=archivo,
                observacion=observacion,
                usuario_id=usuario.id,
                usuario_rol=usuario.rol,
            )
        )

        db.commit()
        return out

    except HTTPException:
        db.rollback()

        if ruta_guardada is not None:
            ruta_guardada.unlink(
                missing_ok=True
            )

        raise

    except Exception:
        db.rollback()

        if ruta_guardada is not None:
            ruta_guardada.unlink(
                missing_ok=True
            )

        raise


@router.get(
    "/api/contabilidad/movimientos/{movimiento_id}/evidencia",
)
def ver_evidencia(
    movimiento_id: int,
    descargar: bool = Query(
        default=False,
    ),
    db: Session = Depends(get_db),
    usuario: Usuario = Depends(
        requerir_permiso(
            "contabilidad.movimientos.evidencia.ver",
        )
    ),
):
    archivo, ruta = obtener_evidencia_financiera(
        db,
        movimiento_id=movimiento_id,
        usuario_rol=usuario.rol,
    )

    return VerifiedFileResponse(
        path=str(ruta),
        expected_sha256=archivo.hash_sha256,
        expected_size=archivo.tamano_bytes,
        media_type=archivo.mime_type,
        filename=archivo.nombre_original,
        content_disposition_type=(
            "attachment"
            if descargar
            else "inline"
        ),
        headers={
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": (
                "private, no-store"
            ),
        },
    )


@router.post(
    "/api/cotizaciones/{cotizacion_id}/pago",
    response_model=PagoCotizacionRespuesta,
    status_code=201,
)
async def pagar_cotizacion(
    cotizacion_id: int,
    fecha: date = Form(...),
    medio_pago: str = Form(...),
    numero_operacion: str = Form(...),
    numero_documento: str | None = Form(
        default=None,
    ),
    observacion: str | None = Form(
        default=None,
    ),
    detalles_json: str = Form(...),
    archivo: UploadFile = File(...),
    db: Session = Depends(get_db),
    usuario: Usuario = Depends(
        requerir_permiso('cotizaciones.pago.crear')
    ),
):
    ruta_guardada: Path | None = None

    try:
        try:
            raw_detalles = json.loads(
                detalles_json
            )

            if not isinstance(
                raw_detalles,
                list,
            ):
                raise ValueError(
                    "detalles_json debe ser una lista."
                )

            detalles = [
                PagoCotizacionDetalleCrear.model_validate(
                    item
                )
                for item in raw_detalles
            ]

        except Exception as exc:
            raise HTTPException(
                status_code=422,
                detail=(
                    "detalles_json no es valido: "
                    + str(exc)
                ),
            ) from exc

        out, ruta_guardada = (
            await registrar_pago_cotizacion(
                db,
                cotizacion_id=cotizacion_id,
                fecha=fecha,
                medio_pago=medio_pago,
                numero_operacion=numero_operacion,
                numero_documento=numero_documento,
                observacion=observacion,
                detalles=detalles,
                archivo=archivo,
                usuario_id=usuario.id,
                usuario_rol=usuario.rol,
            )
        )

        db.commit()
        return out

    except HTTPException:
        db.rollback()

        if ruta_guardada is not None:
            ruta_guardada.unlink(
                missing_ok=True
            )

        raise

    except Exception:
        db.rollback()

        if ruta_guardada is not None:
            ruta_guardada.unlink(
                missing_ok=True
            )

        raise


@router.get(
    "/api/cotizaciones/{cotizacion_id}/pago",
    response_model=MovimientoFinancieroRespuesta,
)
def consultar_pago_cotizacion(
    cotizacion_id: int,
    db: Session = Depends(get_db),
    usuario: Usuario = Depends(
        requerir_permiso(
            "cotizaciones.pago.ver",
        )
    ),
):
    return obtener_pago_cotizacion(
        db,
        cotizacion_id=cotizacion_id,
        usuario_id=usuario.id,
        usuario_rol=usuario.rol,
    )
