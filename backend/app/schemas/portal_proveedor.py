from datetime import date, datetime
from decimal import Decimal
from typing import Any

from pydantic import (
    BaseModel,
    Field,
    field_validator,
    model_validator,
)

from app.schemas.orden_compra import (
    EmpresaCompradoraSnapshot,
    OrdenCompraDatosPdf,
    OrdenCompraDetalleRespuesta,
)


ACCIONES_PROVEEDOR = {
    "ACEPTAR",
    "OBSERVAR",
    "RECHAZAR",
}


class OrdenCompraProveedorRespuestaCrear(
    BaseModel
):
    accion: str

    comentario: str | None = Field(
        default=None,
        max_length=5000,
    )

    propuesta: dict[str, Any] | None = None

    @field_validator("accion")
    @classmethod
    def normalizar_accion(
        cls,
        valor: str,
    ) -> str:
        valor = valor.strip().upper()

        if valor not in ACCIONES_PROVEEDOR:
            raise ValueError(
                "Accion invalida. Use ACEPTAR, "
                "OBSERVAR o RECHAZAR."
            )

        return valor

    @field_validator("comentario")
    @classmethod
    def normalizar_comentario(
        cls,
        valor: str | None,
    ) -> str | None:
        if valor is None:
            return None

        valor = valor.strip()

        return valor or None

    @model_validator(mode="after")
    def validar_respuesta(self):
        if (
            self.accion == "OBSERVAR"
            and self.comentario is None
            and not self.propuesta
        ):
            raise ValueError(
                "Para OBSERVAR debe indicar un "
                "comentario o una propuesta."
            )

        if (
            self.accion == "RECHAZAR"
            and self.comentario is None
        ):
            raise ValueError(
                "Para RECHAZAR debe indicar "
                "el motivo."
            )

        if (
            self.accion != "OBSERVAR"
            and self.propuesta is not None
        ):
            raise ValueError(
                "La propuesta solo se permite "
                "al OBSERVAR una orden."
            )

        return self


class RespuestaProveedorResumen(BaseModel):
    id: int
    tipo: str
    comentario: str | None
    propuesta: dict[str, Any] | None
    creado_en: datetime


class OrdenCompraProveedorListadoItem(BaseModel):
    id: int
    codigo: str
    version: int
    fecha_emision: date
    moneda: str
    proyecto: str | None
    total: Decimal
    estado: str
    enviado_proveedor_en: datetime | None
    visto_proveedor_en: datetime | None


class OrdenCompraProveedorListadoRespuesta(BaseModel):
    total: int
    items: list[
        OrdenCompraProveedorListadoItem
    ]


class OrdenCompraProveedorRespuesta(BaseModel):
    empresa_compradora: EmpresaCompradoraSnapshot | None = None
    id: int
    codigo: str
    version: int
    fecha_emision: date
    moneda: str

    proveedor: str
    proveedor_ruc: str | None
    cotizacion_numero: str | None
    proyecto: str | None

    subtotal: Decimal
    igv_porcentaje: Decimal
    igv_monto: Decimal
    total: Decimal

    estado: str

    datos_pdf: OrdenCompraDatosPdf

    condiciones_generales: str | None
    condiciones_pago: str | None
    plazo_entrega: str | None
    garantia: str | None
    lugar_entrega: str | None
    observacion: str | None

    enviado_proveedor_en: datetime | None
    visto_proveedor_en: datetime | None

    respuesta_proveedor: (
        RespuestaProveedorResumen | None
    )

    detalles: list[
        OrdenCompraDetalleRespuesta
    ]


class OrdenCompraProveedorVistaRespuesta(BaseModel):
    orden_compra_id: int
    codigo: str
    estado_anterior: str
    estado_nuevo: str
    visto_proveedor_en: datetime


class OrdenCompraProveedorAccionRespuesta(
    BaseModel
):
    respuesta_id: int
    orden_compra_id: int
    codigo: str
    accion: str
    estado_anterior: str
    estado_nuevo: str
    comentario: str | None
    propuesta: dict[str, Any] | None
    creado_en: datetime
