from datetime import date

from pydantic import (
    BaseModel,
    Field,
    model_validator,
)


# =========================================================
# ACTIVO
# =========================================================


class ActivoHSECrear(BaseModel):
    codigo: str = Field(
        min_length=1,
        max_length=50,
    )

    tipo: str = Field(
        min_length=1,
        max_length=30,
    )

    nombre: str = Field(
        min_length=2,
        max_length=150,
    )

    qr_codigo: str | None = Field(
        default=None,
        max_length=100,
    )

    descripcion: str | None = None

    marca: str | None = Field(
        default=None,
        max_length=100,
    )

    modelo: str | None = Field(
        default=None,
        max_length=100,
    )

    serie: str | None = Field(
        default=None,
        max_length=100,
    )

    producto_id: int | None = Field(
        default=None,
        ge=1,
    )

    lote_origen_id: int | None = Field(
        default=None,
        ge=1,
    )

    fecha_alta: date | None = None

    observacion: str | None = None


class ActivoHSEActualizar(BaseModel):
    nombre: str | None = Field(
        default=None,
        min_length=2,
        max_length=150,
    )

    qr_codigo: str | None = Field(
        default=None,
        max_length=100,
    )

    descripcion: str | None = None

    marca: str | None = Field(
        default=None,
        max_length=100,
    )

    modelo: str | None = Field(
        default=None,
        max_length=100,
    )

    serie: str | None = Field(
        default=None,
        max_length=100,
    )

    estado: str | None = Field(
        default=None,
        max_length=30,
    )

    fecha_baja: date | None = None

    observacion: str | None = None

    activo: bool | None = None


# =========================================================
# ASIGNACION
# =========================================================


class ActivoHSEAsignar(BaseModel):
    proyecto_id: int | None = Field(
        default=None,
        ge=1,
    )

    responsable_trabajador_id: int | None = Field(
        default=None,
        ge=1,
    )

    ubicacion: str | None = Field(
        default=None,
        max_length=250,
    )

    fecha_desde: date

    motivo: str | None = Field(
        default=None,
        max_length=150,
    )

    observacion: str | None = None

    @model_validator(
        mode="after"
    )
    def validar_destino(self):
        ubicacion = (
            self.ubicacion.strip()
            if self.ubicacion
            else None
        )

        if (
            self.proyecto_id is None
            and self.responsable_trabajador_id
            is None
            and not ubicacion
        ):
            raise ValueError(
                "Debe indicar al menos proyecto, "
                "responsable o ubicacion."
            )

        return self


class ActivoHSECerrarAsignacion(BaseModel):
    fecha_hasta: date

    motivo: str | None = Field(
        default=None,
        max_length=150,
    )

    observacion: str | None = None


# =========================================================
# RESPUESTAS
# =========================================================


class ActivoHSEAsignacionRespuesta(BaseModel):
    id: int

    activo_hse_id: int

    proyecto_id: int | None
    proyecto: str | None

    responsable_trabajador_id: int | None
    responsable: str | None

    ubicacion: str | None

    fecha_desde: date
    fecha_hasta: date | None

    motivo: str | None
    observacion: str | None

    vigente: bool


class ActivoHSERespuesta(BaseModel):
    id: int

    codigo: str
    qr_codigo: str | None

    tipo: str
    nombre: str
    descripcion: str | None

    marca: str | None
    modelo: str | None
    serie: str | None

    producto_id: int | None
    lote_origen_id: int | None

    fecha_alta: date | None
    fecha_baja: date | None

    estado: str
    observacion: str | None

    activo: bool

    asignacion_actual: (
        ActivoHSEAsignacionRespuesta
        | None
    )


class ActivoHSEHistorialRespuesta(BaseModel):
    activo: ActivoHSERespuesta

    total_asignaciones: int

    historial: list[
        ActivoHSEAsignacionRespuesta
    ]