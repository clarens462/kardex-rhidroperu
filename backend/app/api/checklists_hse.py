from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Query,
)

from sqlalchemy.orm import Session

from app.core.dependencies import (
    requerir_roles,
)
from app.core.dependencies import requerir_permiso

from app.database.connection import get_db
from app.models.usuario import Usuario

from app.schemas.checklist_hse import (
    ChecklistHSEActualizar,
    ChecklistHSECrear,
    ChecklistHSEItemActualizar,
    ChecklistHSEItemCrear,
    ChecklistHSERespuesta,
)

from app.services.checklist_hse import (
    actualizar_checklist_hse,
    actualizar_item_checklist_hse,
    agregar_item_checklist_hse,
    crear_checklist_hse,
    listar_checklists_hse,
    obtener_checklist_hse,
)


router = APIRouter(
    prefix="/api/hse/checklists",
    tags=["HSE - Checklists"],
)


@router.get(
    "",
    response_model=list[
        ChecklistHSERespuesta
    ],
)
def consultar_checklists(
    tipo_activo: str | None = Query(
        default=None
    ),
    codigo: str | None = Query(
        default=None
    ),
    solo_activos: bool = Query(
        default=True
    ),
    db: Session = Depends(get_db),
    usuario: Usuario = Depends(
        requerir_permiso('checklists.ver')
    ),
):
    return listar_checklists_hse(
        db=db,
        tipo_activo=tipo_activo,
        codigo=codigo,
        solo_activos=solo_activos,
    )


@router.post(
    "",
    response_model=ChecklistHSERespuesta,
    status_code=201,
)
def registrar_checklist(
    datos: ChecklistHSECrear,
    db: Session = Depends(get_db),
    usuario: Usuario = Depends(
        requerir_permiso('checklists.crear')
    ),
):
    try:
        respuesta = crear_checklist_hse(
            db=db,
            datos=datos,
            usuario_id=usuario.id,
        )

        db.commit()

        return respuesta

    except HTTPException:
        db.rollback()
        raise

    except Exception:
        db.rollback()
        raise


@router.get(
    "/{checklist_id}",
    response_model=ChecklistHSERespuesta,
)
def consultar_checklist(
    checklist_id: int,
    db: Session = Depends(get_db),
    usuario: Usuario = Depends(
        requerir_permiso(
            "checklists.ver",
        )
    ),
):
    return obtener_checklist_hse(
        db=db,
        checklist_id=checklist_id,
    )


@router.patch(
    "/{checklist_id}",
    response_model=ChecklistHSERespuesta,
)
def modificar_checklist(
    checklist_id: int,
    datos: ChecklistHSEActualizar,
    db: Session = Depends(get_db),
    usuario: Usuario = Depends(
        requerir_permiso("checklists.editar")
    ),
):
    try:
        respuesta = actualizar_checklist_hse(
            db=db,
            checklist_id=checklist_id,
            datos=datos,
            usuario_id=usuario.id,
        )

        db.commit()

        return respuesta

    except HTTPException:
        db.rollback()
        raise

    except Exception:
        db.rollback()
        raise


@router.post(
    "/{checklist_id}/items",
    response_model=ChecklistHSERespuesta,
    status_code=201,
)
def registrar_item(
    checklist_id: int,
    datos: ChecklistHSEItemCrear,
    db: Session = Depends(get_db),
    usuario: Usuario = Depends(
        requerir_permiso("checklists.items.crear")
    ),
):
    try:
        respuesta = agregar_item_checklist_hse(
            db=db,
            checklist_id=checklist_id,
            datos=datos,
            usuario_id=usuario.id,
        )

        db.commit()

        return respuesta

    except HTTPException:
        db.rollback()
        raise

    except Exception:
        db.rollback()
        raise


@router.patch(
    "/items/{item_id}",
    response_model=ChecklistHSERespuesta,
)
def modificar_item(
    item_id: int,
    datos: ChecklistHSEItemActualizar,
    db: Session = Depends(get_db),
    usuario: Usuario = Depends(
        requerir_permiso("items.editar")
    ),
):
    try:
        respuesta = actualizar_item_checklist_hse(
            db=db,
            item_id=item_id,
            datos=datos,
            usuario_id=usuario.id,
        )

        db.commit()

        return respuesta

    except HTTPException:
        db.rollback()
        raise

    except Exception:
        db.rollback()
        raise