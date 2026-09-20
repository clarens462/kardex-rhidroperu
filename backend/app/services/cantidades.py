from decimal import Decimal, InvalidOperation

from fastapi import HTTPException


UNIDADES_ENTERAS = {
    "UND",
    "PAR",
}

DOS_DECIMALES = Decimal("0.01")


def normalizar_unidad(
    unidad: str | None,
) -> str:
    return (
        unidad
        or ""
    ).strip().upper()


def validar_cantidad_por_unidad(
    valor: Decimal | int | float | str,
    unidad: str | None,
    *,
    codigo: str | None = None,
    permitir_cero: bool = False,
) -> Decimal:
    try:
        cantidad = Decimal(str(valor))
    except (
        InvalidOperation,
        TypeError,
        ValueError,
    ) as error:
        raise HTTPException(
            status_code=422,
            detail="La cantidad no es valida.",
        ) from error

    if not cantidad.is_finite():
        raise HTTPException(
            status_code=422,
            detail="La cantidad no es valida.",
        )

    minimo_valido = (
        cantidad >= 0
        if permitir_cero
        else cantidad > 0
    )

    if not minimo_valido:
        raise HTTPException(
            status_code=422,
            detail=(
                "La cantidad debe ser mayor o igual "
                "a cero."
                if permitir_cero
                else "La cantidad debe ser mayor que cero."
            ),
        )

    unidad_normalizada = normalizar_unidad(
        unidad
    )

    referencia = (
        f" para el producto {codigo}"
        if codigo
        else ""
    )

    if unidad_normalizada in UNIDADES_ENTERAS:
        if cantidad != cantidad.to_integral_value():
            raise HTTPException(
                status_code=422,
                detail=(
                    f"La cantidad{referencia} debe ser "
                    f"entera porque la unidad es "
                    f"{unidad_normalizada}."
                ),
            )

        return cantidad

    try:
        a_dos_decimales = cantidad.quantize(
            DOS_DECIMALES
        )
    except InvalidOperation as error:
        raise HTTPException(
            status_code=422,
            detail="La cantidad no es valida.",
        ) from error

    if cantidad != a_dos_decimales:
        raise HTTPException(
            status_code=422,
            detail=(
                f"La cantidad{referencia} admite como "
                "maximo 2 decimales."
            ),
        )

    return cantidad
