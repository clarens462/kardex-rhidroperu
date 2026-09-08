from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.database.connection import get_db
from app.schemas.integridad import ResultadoIntegridad
from app.services.integridad import validar_integridad_kardex
from app.core.dependencies import requerir_roles

router = APIRouter(
    prefix="/api/integridad",
    tags=["Integridad"],
    dependencies=[
        Depends(
            requerir_roles(
                "ADMIN",
                "ALMACEN",
            )
        )
    ],
)


@router.get(
    "",
    response_model=ResultadoIntegridad,
)
def comprobar_integridad(
    db: Session = Depends(get_db),
):
    return validar_integridad_kardex(db)