from decimal import Decimal

from pydantic import BaseModel


class AlmacenStockItem(BaseModel):
    id: int
    codigo: str
    nombre: str


class StockItem(BaseModel):
    stock_id: int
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


class StockListado(BaseModel):
    total: int
    pagina: int
    limite: int
    total_paginas: int
    items: list[StockItem]
