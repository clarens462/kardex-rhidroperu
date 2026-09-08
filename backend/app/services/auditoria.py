from sqlalchemy.orm import Session

from app.models.auditoria import Auditoria


def registrar_auditoria(
    db: Session,
    *,
    usuario_id: int | None,
    accion: str,
    entidad: str,
    entidad_id: int | None = None,
    detalle: str | None = None,
) -> Auditoria:
    """
    Registra una acción en la tabla auditoria.

    Este servicio NO realiza commit.
    La auditoría participa en la misma transacción
    de la operación principal.
    """

    accion_limpia = accion.strip().upper()
    entidad_limpia = entidad.strip().upper()

    if not accion_limpia:
        raise ValueError(
            "La acción de auditoría no puede estar vacía."
        )

    if not entidad_limpia:
        raise ValueError(
            "La entidad de auditoría no puede estar vacía."
        )

    detalle_limpio = None

    if detalle is not None:
        detalle_limpio = detalle.strip()

        if not detalle_limpio:
            detalle_limpio = None

    registro = Auditoria(
        usuario_id=usuario_id,
        accion=accion_limpia,
        entidad=entidad_limpia,
        entidad_id=entidad_id,
        detalle=detalle_limpio,
    )

    db.add(registro)

    # Necesitamos el ID sin hacer commit.
    db.flush()

    return registro