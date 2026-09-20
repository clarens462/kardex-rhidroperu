from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, Field


class InventarioFisicoCrear(BaseModel):
    almacen_codigo: str = Field(
        min_length=1,
        max_length=20,
    )

    fecha_ajuste: date

    responsable_nombre: str = Field(
        min_length=1,
        max_length=150,
    )

    observacion: str | None = Field(
        default=None,
        max_length=1000,
    )


class InventarioCerrarCrear(BaseModel):
    fecha: date

class InventarioConteoItem(BaseModel):
    detalle_id: int

    conteo_fisico: Decimal = Field(
        ge=0,
        decimal_places=2,
    )

    observacion: str | None = Field(
        default=None,
        max_length=1000,
    )


class InventarioConteosGuardar(BaseModel):
    detalles: list[InventarioConteoItem] = Field(
        min_length=1,
    )


class InventarioDetalleRespuesta(BaseModel):
    id: int
    producto_id: int

    codigo: str
    descripcion: str
    marca: str | None
    unidad: str

    stock_sistema: Decimal
    conteo_fisico: Decimal | None
    diferencia: Decimal | None

    resultado: str
    observacion: str | None

    contado_por_id: int | None
    contado_en: datetime | None


class InventarioResumenRespuesta(BaseModel):
    total_productos: int

    pendientes: int
    contados: int

    sin_cambio: int
    ajustes_positivos: int
    ajustes_negativos: int

    unidades_sobrantes: Decimal
    unidades_faltantes: Decimal

    operaciones_pendientes: int


class InventarioFisicoRespuesta(BaseModel):
    id: int
    codigo: str

    almacen_id: int
    almacen_codigo: str
    almacen_nombre: str

    estado: str

    fecha_ajuste: date
    responsable_nombre: str

    creado_por_id: int
    iniciado_por_id: int | None
    cerrado_por_id: int | None

    iniciado_en: datetime | None
    cerrado_en: datetime | None

    observacion: str | None

    movimiento_ajuste_positivo_id: int | None
    movimiento_ajuste_negativo_id: int | None

    creado_en: datetime
    actualizado_en: datetime

    resumen: InventarioResumenRespuesta

    detalles: list[
        InventarioDetalleRespuesta
    ] = []


class InventarioFisicoListado(BaseModel):
    total: int
    items: list[InventarioFisicoRespuesta]


class OperacionPendienteInventarioRespuesta(BaseModel):
    id: int

    inventario_id: int
    inventario_codigo: str

    almacen_id: int
    almacen_codigo: str

    tipo: str
    estado: str

    fecha: date
    numero_documento: str | None
    usuario_id: int

    creado_en: datetime

    mensaje: str