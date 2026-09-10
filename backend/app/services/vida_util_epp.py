from __future__ import annotations

from calendar import monthrange
from datetime import date, timedelta


UNIDADES_VIDA_UTIL = {
    "DIAS",
    "SEMANAS",
    "MESES",
    "ANIOS",
}


def normalizar_unidad_vida_util(
    unidad: str | None,
) -> str | None:
    """
    Normaliza la unidad utilizada para la vida útil
    de un EPP.

    Valores internos válidos:
    - DIAS
    - SEMANAS
    - MESES
    - ANIOS
    """

    if unidad is None:
        return None

    valor = (
        str(unidad)
        .strip()
        .upper()
    )

    equivalencias = {
        "DIA": "DIAS",
        "DÍAS": "DIAS",
        "DÍA": "DIAS",
        "DIAS": "DIAS",

        "SEMANA": "SEMANAS",
        "SEMANAS": "SEMANAS",

        "MES": "MESES",
        "MESES": "MESES",

        "AÑO": "ANIOS",
        "AÑOS": "ANIOS",
        "ANO": "ANIOS",
        "ANOS": "ANIOS",
        "ANIO": "ANIOS",
        "ANIOS": "ANIOS",
    }

    valor = equivalencias.get(
        valor,
        valor,
    )

    if valor not in UNIDADES_VIDA_UTIL:
        raise ValueError(
            "Unidad de vida util EPP no valida: "
            f"{unidad}"
        )

    return valor


def validar_vida_util(
    valor: int | None,
    unidad: str | None,
) -> tuple[int | None, str | None]:
    """
    Valida una vida útil.

    Ambos valores deben:
    - estar presentes juntos, o
    - ser NULL juntos.
    """

    if (
        valor is None
        and unidad is None
    ):
        return None, None

    if (
        valor is None
        or unidad is None
    ):
        raise ValueError(
            "La vida util requiere valor "
            "y unidad."
        )

    if valor <= 0:
        raise ValueError(
            "La vida util debe ser mayor "
            "que cero."
        )

    unidad_normalizada = (
        normalizar_unidad_vida_util(
            unidad
        )
    )

    return (
        valor,
        unidad_normalizada,
    )


def _sumar_meses(
    fecha: date,
    meses: int,
) -> date:
    """
    Suma meses calendario respetando el último día
    válido del mes destino.
    """

    total_meses = (
        fecha.year * 12
        + fecha.month
        - 1
        + meses
    )

    anio = (
        total_meses // 12
    )

    mes = (
        total_meses % 12
        + 1
    )

    ultimo_dia = monthrange(
        anio,
        mes,
    )[1]

    dia = min(
        fecha.day,
        ultimo_dia,
    )

    return date(
        anio,
        mes,
        dia,
    )


def sumar_vida_util(
    fecha: date,
    valor: int | None,
    unidad: str | None,
) -> date | None:
    """
    Calcula la fecha de próxima reposición.

    Ejemplos:

    10 DIAS
        fecha + 10 días

    2 SEMANAS
        fecha + 14 días

    3 MESES
        fecha + 3 meses calendario

    1 ANIOS
        fecha + 12 meses calendario
    """

    (
        valor_validado,
        unidad_validada,
    ) = validar_vida_util(
        valor,
        unidad,
    )

    if valor_validado is None:
        return None

    if unidad_validada == "DIAS":

        return (
            fecha
            + timedelta(
                days=valor_validado
            )
        )

    if unidad_validada == "SEMANAS":

        return (
            fecha
            + timedelta(
                weeks=valor_validado
            )
        )

    if unidad_validada == "MESES":

        return _sumar_meses(
            fecha,
            valor_validado,
        )

    if unidad_validada == "ANIOS":

        return _sumar_meses(
            fecha,
            valor_validado * 12,
        )

    raise ValueError(
        "Unidad de vida util EPP "
        "no soportada."
    )