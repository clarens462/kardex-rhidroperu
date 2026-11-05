"""Fecha operativa de los documentos: la de Perú, nunca la de UTC ni la del reloj local del servidor."""
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

ZONA_OPERATIVA = ZoneInfo('America/Lima')


def _instante():
    return datetime.now(timezone.utc)


def ahora_peru():
    return _instante().astimezone(ZONA_OPERATIVA)


def hoy_peru():
    return ahora_peru().date()


def fecha_operativa(instante):
    """Exige un instante con zona: sin ella no se sabe a qué día corresponde."""
    if instante.tzinfo is None or instante.utcoffset() is None:
        raise ValueError('Instante sin zona horaria')
    return instante.astimezone(ZONA_OPERATIVA).date()
