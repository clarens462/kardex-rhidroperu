from datetime import datetime

from pydantic import BaseModel


class AuditoriaRespuesta(BaseModel):
    id: int

    usuario_id: int | None
    usuario: str | None
    usuario_nombre: str | None

    accion: str
    entidad: str
    entidad_id: int | None

    detalle: str | None
    fecha_hora: datetime


class AuditoriaListado(BaseModel):
    total: int
    pagina: int
    limite: int
    total_paginas: int

    items: list[AuditoriaRespuesta]