from datetime import date, datetime, time

from fastapi import (
    APIRouter,
    Depends,
    Query,
)
from sqlalchemy import (
    func,
    or_,
    select,
)
from sqlalchemy.orm import Session

from app.core.dependencies import requerir_roles
from app.database.connection import get_db
from app.models.auditoria import Auditoria
from app.models.usuario import Usuario
from app.schemas.auditoria import (
    AuditoriaListado,
    AuditoriaRespuesta,
)
from app.core.dependencies import requerir_permiso
from app.services.auditoria import criterio_auditoria_visible


router = APIRouter(
    prefix="/api/auditoria",
    tags=["Auditoria"],
)


@router.get(
    "",
    response_model=AuditoriaListado,
)
def listar_auditoria(
    buscar: str | None = Query(
        default=None,
        max_length=100,
    ),
    accion: str | None = Query(
        default=None,
        max_length=60,
    ),
    entidad: str | None = Query(
        default=None,
        max_length=60,
    ),
    usuario_id: int | None = Query(
        default=None,
        ge=1,
    ),
    fecha_desde: date | None = Query(
        default=None,
    ),
    fecha_hasta: date | None = Query(
        default=None,
    ),
    pagina: int = Query(
        default=1,
        ge=1,
    ),
    limite: int = Query(
        default=25,
        ge=1,
        le=100,
    ),
    db: Session = Depends(get_db),
    usuario_actual: Usuario = Depends(
        requerir_permiso('auditoria.ver')
    ),
):
    filtros = [criterio_auditoria_visible(db)]

    # =====================================================
    # BUSQUEDA GENERAL
    # =====================================================

    if buscar:
        buscar = buscar.strip()

        if buscar:
            patron = f"%{buscar}%"

            filtros.append(
                or_(
                    Auditoria.accion.ilike(patron),
                    Auditoria.entidad.ilike(patron),
                    Auditoria.detalle.ilike(patron),
                    Usuario.username.ilike(patron),
                    Usuario.nombre.ilike(patron),
                )
            )

    # =====================================================
    # FILTROS
    # =====================================================

    if accion:
        accion = accion.strip().upper()

        if accion:
            filtros.append(
                Auditoria.accion == accion
            )

    if entidad:
        entidad = entidad.strip().upper()

        if entidad:
            filtros.append(
                Auditoria.entidad == entidad
            )

    if usuario_id is not None:
        filtros.append(
            Auditoria.usuario_id == usuario_id
        )

    if fecha_desde:
        filtros.append(
            Auditoria.fecha_hora
            >= datetime.combine(
                fecha_desde,
                time.min,
            )
        )

    if fecha_hasta:
        filtros.append(
            Auditoria.fecha_hora
            <= datetime.combine(
                fecha_hasta,
                time.max,
            )
        )

    # =====================================================
    # TOTAL
    # =====================================================

    stmt_total = (
        select(
            func.count(Auditoria.id)
        )
        .select_from(Auditoria)
        .outerjoin(
            Usuario,
            Usuario.id == Auditoria.usuario_id,
        )
    )

    if filtros:
        stmt_total = stmt_total.where(
            *filtros
        )

    total = (
        db.scalar(stmt_total)
        or 0
    )

    # =====================================================
    # CONSULTA
    # =====================================================

    stmt = (
        select(
            Auditoria.id,
            Auditoria.usuario_id,

            Usuario.username.label(
                "usuario"
            ),

            Usuario.nombre.label(
                "usuario_nombre"
            ),

            Auditoria.accion,
            Auditoria.entidad,
            Auditoria.entidad_id,
            Auditoria.detalle,
            Auditoria.fecha_hora,
        )
        .select_from(Auditoria)
        .outerjoin(
            Usuario,
            Usuario.id == Auditoria.usuario_id,
        )
    )

    if filtros:
        stmt = stmt.where(
            *filtros
        )

    stmt = (
        stmt
        .order_by(
            Auditoria.fecha_hora.desc(),
            Auditoria.id.desc(),
        )
        .offset(
            (pagina - 1) * limite
        )
        .limit(limite)
    )

    filas = db.execute(
        stmt
    ).all()

    items = [
        AuditoriaRespuesta(
            id=fila.id,
            usuario_id=fila.usuario_id,
            usuario=fila.usuario,
            usuario_nombre=fila.usuario_nombre,
            accion=fila.accion,
            entidad=fila.entidad,
            entidad_id=fila.entidad_id,
            detalle=fila.detalle,
            fecha_hora=fila.fecha_hora,
        )
        for fila in filas
    ]

    total_paginas = (
        (total + limite - 1) // limite
        if total
        else 0
    )

    return AuditoriaListado(
        total=total,
        pagina=pagina,
        limite=limite,
        total_paginas=total_paginas,
        items=items,
    )
