from datetime import datetime

from pydantic import BaseModel


class MAAREvidenciaRespuesta(BaseModel):
    id: int
    maar_id: int

    seguimiento_id: int | None
    seguimiento_tipo: str | None

    tipo_evidencia: str

    nombre_original: str
    mime_type: str
    tamano_bytes: int

    sha256: str

    usuario_id: int | None
    usuario_subida: str | None

    creado_en: datetime


class MAAREvidenciasListadoRespuesta(BaseModel):
    maar_id: int
    maar_codigo: str

    total_evidencias: int

    evidencias: list[
        MAAREvidenciaRespuesta
    ]