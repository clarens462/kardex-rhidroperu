from datetime import (
    date,
    datetime,
)

from pydantic import (
    BaseModel,
    Field,
)


# =========================================================
# CREAR MAAR
# =========================================================


class MAARCrear(BaseModel):
    fecha: date

    proyecto_id: int = Field(
        ge=1,
    )

    trabajador_observado_id: int | None = Field(
        default=None,
        ge=1,
    )

    supervisor_id: int | None = Field(
        default=None,
        ge=1,
    )

    tipo_hallazgo: str = Field(
        min_length=1,
        max_length=30,
    )

    nivel_riesgo: str = Field(
        min_length=1,
        max_length=20,
    )

    descripcion_hallazgo: str = Field(
        min_length=2,
    )

    ubicacion: str | None = Field(
        default=None,
        max_length=250,
    )

    accion_inmediata: str | None = None

    accion_correctiva: str | None = None

    responsable_accion_id: int | None = Field(
        default=None,
        ge=1,
    )

    fecha_compromiso: date | None = None


# =========================================================
# SEGUIMIENTO
# =========================================================


class MAARSeguimientoCrear(BaseModel):
    fecha: date

    tipo: str = Field(
        default="SEGUIMIENTO",
        min_length=1,
        max_length=30,
    )

    comentario: str = Field(
        min_length=2,
    )

    porcentaje_avance: int | None = Field(
        default=None,
        ge=0,
        le=100,
    )

    responsable_id: int | None = Field(
        default=None,
        ge=1,
    )


# =========================================================
# CIERRE / ANULACION
# =========================================================


class MAARCerrar(BaseModel):
    fecha_cierre: date

    resultado_cierre: str = Field(
        min_length=2,
    )


class MAARAnular(BaseModel):
    motivo_anulacion: str = Field(
        min_length=2,
    )


# =========================================================
# RESPUESTAS
# =========================================================


class MAARSeguimientoRespuesta(BaseModel):
    id: int
    maar_id: int

    fecha: date
    tipo: str

    comentario: str

    porcentaje_avance: int | None

    responsable_id: int | None
    responsable: str | None

    usuario_id: int | None

    creado_en: datetime


class MAARRespuesta(BaseModel):
    id: int
    codigo: str

    fecha: date

    proyecto_id: int
    proyecto: str | None

    trabajador_observado_id: int | None
    trabajador_observado: str | None
    cargo_snapshot: str | None

    supervisor_id: int | None
    supervisor: str | None

    tipo_hallazgo: str
    nivel_riesgo: str

    descripcion_hallazgo: str
    ubicacion: str | None

    accion_inmediata: str | None
    accion_correctiva: str | None

    responsable_accion_id: int | None
    responsable_accion: str | None

    fecha_compromiso: date | None

    estado: str

    fecha_cierre: date | None
    resultado_cierre: str | None

    motivo_anulacion: str | None

    usuario_creador_id: int | None
    usuario_cierre_id: int | None

    total_seguimientos: int
    total_evidencias: int

    creado_en: datetime
    actualizado_en: datetime


class MAARHistorialRespuesta(BaseModel):
    maar: MAARRespuesta

    total_seguimientos: int

    seguimientos: list[
        MAARSeguimientoRespuesta
    ]