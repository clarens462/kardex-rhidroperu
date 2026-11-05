from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Query,
)

from sqlalchemy.orm import Session

from app.core.dependencies import (
    requerir_permiso,
    requerir_roles,
)

from app.database.connection import get_db

from app.models.usuario import Usuario

from app.schemas.personal_matriz_epp import (
    CargoActualizar,
    CargoCrear,
    CargoRespuesta,
    MatrizEPPActualizar,
    MatrizEPPCrear,
    MatrizEPPDetalleActualizar,
    MatrizEPPDetalleCrear,
    MatrizEPPRespuesta,
    TrabajadorActualizar,
    TrabajadorCrear,
    TrabajadorRespuesta,
)

from app.services.personal_matriz_epp import (
    actualizar_cargo,
    actualizar_detalle_matriz_epp,
    actualizar_matriz_epp,
    actualizar_trabajador,
    agregar_detalle_matriz_epp,
    crear_cargo,
    crear_matriz_epp,
    crear_trabajador,
    listar_cargos,
    listar_matrices_epp,
    listar_trabajadores,
)


router = APIRouter(
    prefix="/api/epp",
    tags=["EPP - Personal y Matrices"],
)


# =========================================================
# CARGOS
# =========================================================


@router.get(
    "/cargos",
    response_model=list[CargoRespuesta],
)
def consultar_cargos(
    solo_activos: bool = Query(
        default=True
    ),
    db: Session = Depends(get_db),
    usuario: Usuario = Depends(
        requerir_permiso('cargos.ver')
    ),
):
    return listar_cargos(
        db=db,
        solo_activos=solo_activos,
    )


@router.post(
    "/cargos",
    response_model=CargoRespuesta,
    status_code=201,
)
def registrar_cargo(
    datos: CargoCrear,
    db: Session = Depends(get_db),
    usuario: Usuario = Depends(
        requerir_permiso("cargos.crear")
    ),
):
    try:
        respuesta = crear_cargo(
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


@router.patch(
    "/cargos/{cargo_id}",
    response_model=CargoRespuesta,
)
def modificar_cargo(
    cargo_id: int,
    datos: CargoActualizar,
    db: Session = Depends(get_db),
    usuario: Usuario = Depends(
        requerir_permiso("cargos.editar")
    ),
):
    try:
        respuesta = actualizar_cargo(
            db=db,
            cargo_id=cargo_id,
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


# =========================================================
# TRABAJADORES
# =========================================================


@router.get(
    "/trabajadores",
    response_model=list[
        TrabajadorRespuesta
    ],
)
def consultar_trabajadores(
    cargo_id: int | None = Query(
        default=None,
        ge=1,
    ),
    solo_activos: bool = Query(
        default=True
    ),
    db: Session = Depends(get_db),
    usuario: Usuario = Depends(
        requerir_permiso('trabajadores.ver')
    ),
):
    return listar_trabajadores(
        db=db,
        cargo_id=cargo_id,
        solo_activos=solo_activos,
    )


@router.post(
    "/trabajadores",
    response_model=TrabajadorRespuesta,
    status_code=201,
)
def registrar_trabajador(
    datos: TrabajadorCrear,
    db: Session = Depends(get_db),
    usuario: Usuario = Depends(
        requerir_permiso("trabajadores.crear")
    ),
):
    try:
        respuesta = crear_trabajador(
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


@router.patch(
    "/trabajadores/{trabajador_id}",
    response_model=TrabajadorRespuesta,
)
def modificar_trabajador(
    trabajador_id: int,
    datos: TrabajadorActualizar,
    db: Session = Depends(get_db),
    usuario: Usuario = Depends(
        requerir_permiso("trabajadores.editar")
    ),
):
    try:
        respuesta = actualizar_trabajador(
            db=db,
            trabajador_id=trabajador_id,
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


# =========================================================
# MATRICES
# =========================================================


@router.get(
    "/matrices",
    response_model=list[
        MatrizEPPRespuesta
    ],
)
def consultar_matrices(
    cargo_id: int | None = Query(
        default=None,
        ge=1,
    ),
    solo_activas: bool = Query(
        default=False
    ),
    db: Session = Depends(get_db),
    usuario: Usuario = Depends(
        requerir_permiso('matrices.ver')
    ),
):
    return listar_matrices_epp(
        db=db,
        cargo_id=cargo_id,
        solo_activas=solo_activas,
    )


@router.post(
    "/matrices",
    response_model=MatrizEPPRespuesta,
    status_code=201,
)
def registrar_matriz(
    datos: MatrizEPPCrear,
    db: Session = Depends(get_db),
    usuario: Usuario = Depends(
        requerir_permiso("matrices.crear")
    ),
):
    try:
        respuesta = crear_matriz_epp(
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


@router.patch(
    "/matrices/{matriz_id}",
    response_model=MatrizEPPRespuesta,
)
def modificar_matriz(
    matriz_id: int,
    datos: MatrizEPPActualizar,
    db: Session = Depends(get_db),
    usuario: Usuario = Depends(
        requerir_permiso("matrices.editar")
    ),
):
    try:
        respuesta = actualizar_matriz_epp(
            db=db,
            matriz_id=matriz_id,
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


# =========================================================
# DETALLES MATRIZ
# =========================================================


@router.post(
    "/matrices/{matriz_id}/detalles",
    response_model=MatrizEPPRespuesta,
    status_code=201,
)
def registrar_detalle_matriz(
    matriz_id: int,
    datos: MatrizEPPDetalleCrear,
    db: Session = Depends(get_db),
    usuario: Usuario = Depends(
        requerir_permiso("matrices.detalles.crear")
    ),
):
    try:
        respuesta = (
            agregar_detalle_matriz_epp(
                db=db,
                matriz_id=matriz_id,
                datos=datos,
                usuario_id=usuario.id,
            )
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
    "/matrices/detalles/{detalle_id}",
    response_model=MatrizEPPRespuesta,
)
def modificar_detalle_matriz(
    detalle_id: int,
    datos: MatrizEPPDetalleActualizar,
    db: Session = Depends(get_db),
    usuario: Usuario = Depends(
        requerir_permiso("matrices.detalles.editar")
    ),
):
    try:
        respuesta = (
            actualizar_detalle_matriz_epp(
                db=db,
                detalle_id=detalle_id,
                datos=datos,
                usuario_id=usuario.id,
            )
        )

        db.commit()

        return respuesta

    except HTTPException:
        db.rollback()
        raise

    except Exception:
        db.rollback()
        raise