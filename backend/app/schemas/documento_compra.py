from datetime import datetime

from pydantic import BaseModel


class DocumentoCompraRespuesta(BaseModel):
    id: int
    movimiento_id: int
    expediente_compra_id: int

    tipo_documento: str

    nombre_original: str
    mime_type: str
    tamano_bytes: int

    version: int
    activo: bool

    observacion: str | None

    usuario_subida_id: int | None
    fecha_subida: datetime

    estado_documental: str


class DocumentoCompraItem(BaseModel):
    id: int
    tipo_documento: str

    nombre_original: str
    mime_type: str
    tamano_bytes: int

    version: int
    activo: bool

    observacion: str | None

    usuario_subida_id: int | None
    usuario_subida: str | None

    fecha_subida: datetime


class DocumentosCompraListadoRespuesta(BaseModel):
    movimiento_id: int
    expediente_compra_id: int

    estado_documental: str

    total_documentos: int

    documentos: list[DocumentoCompraItem]