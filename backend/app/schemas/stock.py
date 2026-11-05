from decimal import Decimal

from pydantic import BaseModel


class AlmacenStockItem(BaseModel):
    id: int
    codigo: str
    nombre: str


class StockItem(BaseModel):
    stock_id: int | None
    producto_id: int

    almacen_id: int
    almacen_codigo: str
    almacen_nombre: str

    codigo: str
    descripcion: str
    marca: str | None
    unidad: str

    cantidad: Decimal
    reservado: Decimal
    disponible: Decimal

    costo_promedio_actual: Decimal
    valor_stock: Decimal

    stock_minimo: Decimal
    estado_stock: str
    faltante_minimo: Decimal


class StockListado(BaseModel):
    total: int
    pagina: int
    limite: int
    total_paginas: int

    valor_inventario: Decimal
    cantidad_total: Decimal
    reservado_total: Decimal
    disponible_total: Decimal

    registros_con_disponibilidad: int
    registros_sin_disponibilidad: int
    productos_bajo_minimo: int

    items: list[StockItem]



class StockMinimoActualizar(BaseModel):
    stock_minimo: Decimal
