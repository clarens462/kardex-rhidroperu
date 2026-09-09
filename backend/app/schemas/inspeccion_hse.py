from datetime import date
from decimal import Decimal

from pydantic import (
    BaseModel,
    Field,
)


# =========================================================
# ENTRADA POR ITEM
# =========================================================


class InspeccionHSEDetalleCrear(BaseModel):
    checklist_item_id: int = Field(
        ge=1,
    )

    # Para CUMPLIMIENTO.
    # En otros tipos puede omitirse.
    cumple: bool | None = None

    # Para CANTIDAD.
    cantidad_actual: Decimal | None = Field(
        default=None,
        ge=0,
        decimal_places=4,
    )

    # Para ESTADO:
    # BUENO / REGULAR / MALO.
    estado_item: str | None = Field(
        default=None,
        max_length=20,
    )

    # Para VENCIMIENTO.
    fecha_vencimiento: date | None = None

    # Para TEXTO o comentarios adicionales.
    observacion: str | None = None


# =========================================================
# CREAR INSPECCION
# =========================================================


class InspeccionHSECrear(BaseModel):
    activo_hse_id: int = Field(
        ge=1,
    )

    fecha: date

    inspector_trabajador_id: int | None = Field(
        default=None,
        ge=1,
    )

    observacion_general: str | None = None

    detalles: list[
        InspeccionHSEDetalleCrear
    ] = Field(
        min_length=1,
    )


# =========================================================
# RESPUESTA DETALLE
# =========================================================


class InspeccionHSEDetalleRespuesta(BaseModel):
    id: int

    checklist_item_id: int

    codigo: str
    descripcion: str

    tipo_control: str

    producto_id: int | None
    producto_codigo: str | None
    producto_descripcion: str | None

    obligatorio: bool

    cantidad_requerida: Decimal | None
    unidad: str | None

    cumple: bool | None
    cantidad_actual: Decimal | None

    estado_item: str | None

    fecha_vencimiento: date | None

    resultado_item: str

    requiere_reposicion: bool
    cantidad_reponer: Decimal

    observacion: str | None


# =========================================================
# REPOSICIONES CALCULADAS
# =========================================================


class ReposicionHSEPendiente(BaseModel):
    inspeccion_detalle_id: int

    checklist_item_id: int

    producto_id: int
    producto_codigo: str
    producto_descripcion: str

    cantidad_reponer: Decimal
    unidad: str | None


# =========================================================
# RESPUESTA INSPECCION
# =========================================================


class InspeccionHSERespuesta(BaseModel):
    id: int

    activo_hse_id: int
    activo_codigo: str
    activo_tipo: str
    activo_nombre: str

    checklist_id: int
    checklist_codigo: str
    checklist_version: int
    checklist_nombre: str

    asignacion_id: int | None

    proyecto_id: int | None
    responsable_trabajador_id: int | None
    ubicacion: str | None

    fecha: date

    inspector_trabajador_id: int | None
    inspector: str | None

    estado_resultado: str

    observacion_general: str | None

    total_items: int
    total_conformes: int
    total_observados: int
    total_no_conformes: int
    total_no_evaluados: int

    total_reposiciones: int

    detalles: list[
        InspeccionHSEDetalleRespuesta
    ]

    reposiciones: list[
        ReposicionHSEPendiente
    ]


# =========================================================
# HISTORIAL DEL ACTIVO
# =========================================================


class InspeccionHSEResumen(BaseModel):
    id: int
    fecha: date

    checklist_id: int
    checklist_codigo: str
    checklist_version: int

    estado_resultado: str

    inspector_trabajador_id: int | None
    inspector: str | None

    total_reposiciones: int


class HistorialInspeccionesActivoHSE(BaseModel):
    activo_hse_id: int
    activo_codigo: str

    total_inspecciones: int

    inspecciones: list[
        InspeccionHSEResumen
    ]