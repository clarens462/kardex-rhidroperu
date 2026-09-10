from decimal import Decimal

from pydantic import BaseModel, Field


# =========================================================
# TIPOS EPP
# =========================================================


class TipoEPPCrear(BaseModel):
    codigo: str = Field(
        min_length=1,
        max_length=30,
    )

    nombre: str = Field(
        min_length=2,
        max_length=150,
    )

    categoria: str | None = Field(
        default=None,
        max_length=100,
    )

    vida_util_valor: int | None = Field(
        default=None,
        gt=0,
    )

    vida_util_unidad: str | None = Field(
        default=None,
        max_length=10,
    )

    factor_riesgo: str | None = Field(
        default=None,
        max_length=150,
    )

    descripcion_riesgo: str | None = None
    uso: str | None = None
    especificaciones: str | None = None

    norma: str | None = Field(
        default=None,
        max_length=250,
    )


class TipoEPPActualizar(BaseModel):
    nombre: str | None = Field(
        default=None,
        min_length=2,
        max_length=150,
    )

    categoria: str | None = Field(
        default=None,
        max_length=100,
    )

    vida_util_valor: int | None = Field(
        default=None,
        gt=0,
    )

    vida_util_unidad: str | None = Field(
        default=None,
        max_length=10,
    )

    factor_riesgo: str | None = Field(
        default=None,
        max_length=150,
    )

    descripcion_riesgo: str | None = None
    uso: str | None = None
    especificaciones: str | None = None

    norma: str | None = Field(
        default=None,
        max_length=250,
    )

    activo: bool | None = None


class TipoEPPRespuesta(BaseModel):
    id: int
    codigo: str
    nombre: str

    categoria: str | None
    vida_util_valor: int | None
    vida_util_unidad: str | None

    factor_riesgo: str | None
    descripcion_riesgo: str | None

    uso: str | None
    especificaciones: str | None
    norma: str | None

    activo: bool

    model_config = {
        "from_attributes": True
    }


# =========================================================
# PRODUCTOS EPP
# =========================================================


class ProductoEPPCrear(BaseModel):
    # Producto general
    codigo: str = Field(
        min_length=1,
        max_length=50,
    )

    descripcion: str = Field(
        min_length=2,
        max_length=300,
    )

    marca: str | None = Field(
        default=None,
        max_length=100,
    )

    unidad: str = Field(
        default="UND",
        min_length=1,
        max_length=30,
    )

    # Ficha EPP
    tipo_epp_id: int = Field(
        ge=1,
    )

    talla: str | None = Field(
        default=None,
        max_length=30,
    )

    stock_minimo: Decimal = Field(
        default=Decimal("0"),
        ge=0,
        decimal_places=4,
    )


class ProductoEPPActualizar(BaseModel):
    descripcion: str | None = Field(
        default=None,
        min_length=2,
        max_length=300,
    )

    marca: str | None = Field(
        default=None,
        max_length=100,
    )

    unidad: str | None = Field(
        default=None,
        min_length=1,
        max_length=30,
    )

    tipo_epp_id: int | None = Field(
        default=None,
        ge=1,
    )

    talla: str | None = Field(
        default=None,
        max_length=30,
    )

    stock_minimo: Decimal | None = Field(
        default=None,
        ge=0,
        decimal_places=4,
    )

    activo: bool | None = None


class ProductoEPPRespuesta(BaseModel):
    producto_epp_id: int
    producto_id: int

    codigo: str
    descripcion: str
    marca: str | None
    unidad: str

    tipo_epp_id: int
    tipo_epp_codigo: str
    tipo_epp: str

    talla: str | None

    stock_minimo: Decimal
    stock_actual: Decimal

    activo: bool