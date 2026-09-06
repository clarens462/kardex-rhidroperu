from pydantic import BaseModel


class ProblemaIntegridad(BaseModel):
    tipo: str
    referencia: str
    detalle: str


class ResultadoIntegridad(BaseModel):
    estado: str

    productos_stock: int
    lotes: int
    movimientos: int
    detalles: int
    consumos_fifo: int

    diferencias_stock_lotes: int
    lotes_invalidos: int
    stocks_invalidos: int
    entregas_fifo_incompletas: int
    costos_fifo_inconsistentes: int
    lotes_fifo_inconsistentes: int
    productos_fifo_inconsistentes: int

    total_problemas: int

    problemas: list[ProblemaIntegridad]