from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, Field


class RequerimientoDetalleCrear(BaseModel):
    producto_id: int

    cantidad: Decimal = Field(
        gt=0,
        decimal_places=4,
    )

    observacion: str | None = Field(
        default=None,
        max_length=1000,
    )


class RequerimientoCrear(BaseModel):
    area_codigo: str = Field(
        min_length=1,
        max_length=30,
    )

    almacen_codigo: str = Field(
        min_length=1,
        max_length=20,
    )

    fecha: date
    proyecto_id: int | None = None

    obra_frente: str | None = Field(
        default=None,
        max_length=200,
    )

    observacion: str | None = Field(
        default=None,
        max_length=2000,
    )

    detalles: list[RequerimientoDetalleCrear] = Field(
        min_length=1,
    )


class RequerimientoEnviarCrear(BaseModel):
    comentario: str | None = Field(
        default=None,
        max_length=2000,
    )


class RequerimientoAlmacenCatalogoItem(BaseModel):
    id: int
    codigo: str
    nombre: str
    total_productos: int


class RequerimientoAreaCatalogoItem(BaseModel):
    id: int
    codigo: str
    nombre: str
    almacenes: list[RequerimientoAlmacenCatalogoItem]
    # UAT-010B: el servidor decide si la sesion puede pedir a nombre del area (lo vuelve a comprobar al crear).
    solo_usuarios_area: bool = False
    puede_pedir: bool = True


class RequerimientoCatalogosRespuesta(BaseModel):
    areas: list[RequerimientoAreaCatalogoItem]


class RequerimientoProductoCatalogoItem(BaseModel):
    id: int
    codigo: str
    descripcion: str
    marca: str | None
    unidad: str


class RequerimientoDetalleRespuesta(BaseModel):
    id: int
    producto_id: int
    producto_codigo: str
    cantidad: Decimal
    descripcion_snapshot: str
    marca_snapshot: str | None
    unidad_snapshot: str
    observacion: str | None


class RequerimientoEventoRespuesta(BaseModel):
    id: int
    tipo_evento: str
    estado_anterior: str | None
    estado_nuevo: str | None
    usuario_id: int | None
    usuario_nombre: str | None
    comentario: str | None
    entidad_tipo: str | None
    entidad_id: int | None
    creado_en: datetime


class RequerimientoResumen(BaseModel):
    id: int
    codigo: str
    fecha: date
    area_codigo: str
    area_nombre: str
    almacen_id: int
    almacen_codigo: str
    almacen_nombre: str
    proyecto_id: int | None
    proyecto_nombre: str | None
    solicitante_usuario_id: int | None
    solicitante_nombre: str | None
    obra_frente: str | None
    observacion: str | None
    estado_actual: str
    total_items: int
    creado_en: datetime
    actualizado_en: datetime


class RequerimientoRespuesta(RequerimientoResumen):
    detalles: list[RequerimientoDetalleRespuesta]
    tracker: list[RequerimientoEventoRespuesta]


class RequerimientosListadoRespuesta(BaseModel):
    total: int
    items: list[RequerimientoResumen]
