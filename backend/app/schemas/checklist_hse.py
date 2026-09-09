from datetime import date
from decimal import Decimal

from pydantic import BaseModel, Field


# =========================================================
# ITEMS
# =========================================================


class ChecklistHSEItemCrear(BaseModel):
    codigo: str = Field(
        min_length=1,
        max_length=50,
    )

    descripcion: str = Field(
        min_length=2,
    )

    tipo_control: str = Field(
        min_length=1,
        max_length=30,
    )

    producto_id: int | None = Field(
        default=None,
        ge=1,
    )

    cantidad_requerida: Decimal | None = Field(
        default=None,
        ge=0,
        decimal_places=4,
    )

    unidad: str | None = Field(
        default=None,
        max_length=30,
    )

    orden: int = Field(
        gt=0,
    )

    obligatorio: bool = True

    permite_reposicion: bool = False

    observacion: str | None = None


class ChecklistHSEItemActualizar(BaseModel):
    descripcion: str | None = Field(
        default=None,
        min_length=2,
    )

    tipo_control: str | None = Field(
        default=None,
        max_length=30,
    )

    producto_id: int | None = Field(
        default=None,
        ge=1,
    )

    cantidad_requerida: Decimal | None = Field(
        default=None,
        ge=0,
        decimal_places=4,
    )

    unidad: str | None = Field(
        default=None,
        max_length=30,
    )

    orden: int | None = Field(
        default=None,
        gt=0,
    )

    obligatorio: bool | None = None

    permite_reposicion: bool | None = None

    activo: bool | None = None

    observacion: str | None = None


class ChecklistHSEItemRespuesta(BaseModel):
    id: int

    codigo: str
    descripcion: str

    tipo_control: str

    producto_id: int | None
    producto_codigo: str | None
    producto_descripcion: str | None

    cantidad_requerida: Decimal | None
    unidad: str | None

    orden: int

    obligatorio: bool
    permite_reposicion: bool
    activo: bool

    observacion: str | None


# =========================================================
# CHECKLIST
# =========================================================


class ChecklistHSECrear(BaseModel):
    codigo: str = Field(
        min_length=1,
        max_length=50,
    )

    nombre: str = Field(
        min_length=2,
        max_length=200,
    )

    tipo_activo: str = Field(
        min_length=1,
        max_length=30,
    )

    # Si queda vacío:
    # el backend genera max(version) + 1.
    version: int | None = Field(
        default=None,
        gt=0,
    )

    vigencia_desde: date | None = None
    vigencia_hasta: date | None = None

    observacion: str | None = None

    activo: bool = True

    items: list[
        ChecklistHSEItemCrear
    ] = Field(
        min_length=1,
    )


class ChecklistHSEActualizar(BaseModel):
    nombre: str | None = Field(
        default=None,
        min_length=2,
        max_length=200,
    )

    vigencia_desde: date | None = None
    vigencia_hasta: date | None = None

    observacion: str | None = None

    activo: bool | None = None


class ChecklistHSERespuesta(BaseModel):
    id: int

    codigo: str
    nombre: str

    tipo_activo: str

    version: int

    vigencia_desde: date | None
    vigencia_hasta: date | None

    observacion: str | None

    activo: bool

    utilizado_en_inspecciones: bool

    total_items: int
    total_items_activos: int

    items: list[
        ChecklistHSEItemRespuesta
    ]