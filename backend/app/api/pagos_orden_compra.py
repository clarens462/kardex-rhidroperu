import json
from datetime import date
from pathlib import Path

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    HTTPException,
    UploadFile,
)
from sqlalchemy.orm import Session

from app.core.dependencies import requerir_roles, requerir_permiso
from app.database.connection import get_db
from app.models.usuario import Usuario
from app.schemas.movimiento_financiero import (
    PagoOrdenCompraDetalleCrear,
    PagoOrdenCompraRespuesta,
    PagosOrdenCompraResumenRespuesta,
)
from app.services.pago_orden_compra import (
    listar_pagos_orden_compra,
    registrar_pago_orden_compra,
)


router = APIRouter(
    tags=["Contabilidad - Pagos OC"],
)

ROLES_FINANZAS = (
    "ADMIN",
    "CONTABILIDAD",
)


@router.post(
    "/api/ordenes-compra/{orden_compra_id}/pagos",
    response_model=PagoOrdenCompraRespuesta,
    status_code=201,
)
async def pagar_orden_compra(
    orden_compra_id: int,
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
        requerir_permiso('ordenes_compra.pagos.crear')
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
                    "detalles_json debe "
                    "ser una lista."
                )

            detalles = [
                PagoOrdenCompraDetalleCrear
                .model_validate(
                    item
                )
                for item in raw_detalles
            ]

        except Exception as exc:
            raise HTTPException(
                status_code=422,
                detail=(
                    "detalles_json no es "
                    "valido: "
                    + str(exc)
                ),
            ) from exc

        (
            respuesta,
            ruta_guardada,
        ) = (
            await registrar_pago_orden_compra(
                db,
                orden_compra_id=(
                    orden_compra_id
                ),
                fecha=fecha,
                medio_pago=medio_pago,
                numero_operacion=(
                    numero_operacion
                ),
                numero_documento=(
                    numero_documento
                ),
                observacion=(
                    observacion
                ),
                detalles=detalles,
                archivo=archivo,
                usuario_id=(
                    usuario.id
                ),
                usuario_rol=(
                    usuario.rol
                ),
            )
        )

        db.commit()

        return respuesta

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
    "/api/ordenes-compra/{orden_compra_id}/pagos",
    response_model=(
        PagosOrdenCompraResumenRespuesta
    ),
)
def consultar_pagos_orden_compra(
    orden_compra_id: int,
    db: Session = Depends(
        get_db
    ),
    usuario: Usuario = Depends(
        requerir_permiso(
            "ordenes_compra.pagos.ver",
        )
    ),
):
    return listar_pagos_orden_compra(
        db,
        orden_compra_id=(
            orden_compra_id
        ),
        usuario_id=(
            usuario.id
        ),
        usuario_rol=(
            usuario.rol
        ),
    )
