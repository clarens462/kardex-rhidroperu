from datetime import date

from pydantic import BaseModel, Field


# =========================================================
# CARGOS
# =========================================================


class CargoCrear(BaseModel):
    nombre: str = Field(
        min_length=2,
        max_length=150,
    )

    descripcion: str | None = Field(
        default=None,
        max_length=500,
    )


class CargoActualizar(BaseModel):
    nombre: str | None = Field(
        default=None,
        min_length=2,
        max_length=150,
    )

    descripcion: str | None = Field(
        default=None,
        max_length=500,
    )

    activo: bool | None = None


class CargoRespuesta(BaseModel):
    id: int
    nombre: str
    descripcion: str | None
    activo: bool

    total_trabajadores_activos: int
    total_matrices_activas: int


# =========================================================
# TRABAJADORES
# =========================================================


class TrabajadorCrear(BaseModel):
    documento: str | None = Field(
        default=None,
        max_length=20,
    )

    nombre_completo: str = Field(
        min_length=2,
        max_length=200,
    )

    cargo_id: int | None = Field(
        default=None,
        ge=1,
    )

    area: str | None = Field(
        default=None,
        max_length=100,
    )

    telefono: str | None = Field(
        default=None,
        max_length=30,
    )

    fecha_ingreso: date | None = None

    observacion: str | None = None


class TrabajadorActualizar(BaseModel):
    documento: str | None = Field(
        default=None,
        max_length=20,
    )

    nombre_completo: str | None = Field(
        default=None,
        min_length=2,
        max_length=200,
    )

    cargo_id: int | None = Field(
        default=None,
        ge=1,
    )

    area: str | None = Field(
        default=None,
        max_length=100,
    )

    telefono: str | None = Field(
        default=None,
        max_length=30,
    )

    fecha_ingreso: date | None = None

    observacion: str | None = None

    activo: bool | None = None


class TrabajadorRespuesta(BaseModel):
    id: int

    documento: str | None
    nombre_completo: str

    cargo_id: int | None
    cargo: str | None

    area: str | None
    telefono: str | None

    fecha_ingreso: date | None
    observacion: str | None

    activo: bool


# =========================================================
# DETALLE MATRIZ
# =========================================================


class MatrizEPPDetalleCrear(BaseModel):
    tipo_epp_id: int = Field(
        ge=1,
    )

    cantidad_requerida: int = Field(
        default=1,
        gt=0,
    )

    vida_util_valor: int | None = Field(
        default=None,
        gt=0,
    )

    vida_util_unidad: str | None = Field(
        default=None,
        max_length=10,
    )

    obligatorio: bool = True

    observacion: str | None = None


class MatrizEPPDetalleActualizar(BaseModel):
    cantidad_requerida: int | None = Field(
        default=None,
        gt=0,
    )

    vida_util_valor: int | None = Field(
        default=None,
        gt=0,
    )

    vida_util_unidad: str | None = Field(
        default=None,
        max_length=10,
    )

    obligatorio: bool | None = None

    observacion: str | None = None


class MatrizEPPDetalleRespuesta(BaseModel):
    id: int

    tipo_epp_id: int
    tipo_epp_codigo: str
    tipo_epp: str
    categoria: str | None

    cantidad_requerida: int

    vida_util_valor: int | None
    vida_util_unidad: str | None

    vida_util_general_valor: int | None
    vida_util_general_unidad: str | None

    obligatorio: bool

    observacion: str | None


# =========================================================
# MATRIZ
# =========================================================


class MatrizEPPCrear(BaseModel):
    cargo_id: int = Field(
        ge=1,
    )

    nombre: str = Field(
        min_length=2,
        max_length=200,
    )

    vigencia_desde: date | None = None
    vigencia_hasta: date | None = None

    observacion: str | None = None

    activo: bool = True

    detalles: list[
        MatrizEPPDetalleCrear
    ] = Field(
        min_length=1,
    )


class MatrizEPPActualizar(BaseModel):
    nombre: str | None = Field(
        default=None,
        min_length=2,
        max_length=200,
    )

    vigencia_desde: date | None = None
    vigencia_hasta: date | None = None

    observacion: str | None = None

    activo: bool | None = None


class MatrizEPPRespuesta(BaseModel):
    id: int

    cargo_id: int
    cargo: str

    nombre: str

    vigencia_desde: date | None
    vigencia_hasta: date | None

    observacion: str | None

    activo: bool

    total_detalles: int

    detalles: list[
        MatrizEPPDetalleRespuesta
    ]