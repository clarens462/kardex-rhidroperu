"""UAT-001: the purchase-order PDF reaches the browser intact.

Endpoint antivirus web filters (Kaspersky observed) replace a browser
response carrying a PDF Content-Disposition with an empty 204. The SPA names
the file itself, so the header is only sent on an explicit download request.
Synthetic order; no database.
"""
from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from types import SimpleNamespace

import app.api.ordenes_compra as api
from app.schemas.orden_compra import OrdenCompraRespuesta
from app.services.empresa_compradora import perfil_pdf
from app.services.orden_compra_pdf import (
    _normalizar_nombre_archivo,
    construir_pdf_orden_compra,
)


def _orden() -> OrdenCompraRespuesta:
    ahora = datetime(2026, 11, 9, 11, 0)
    detalles = [
        dict(
            id=k, cotizacion_detalle_id=k, producto_id=k, item_numero=k,
            descripcion=f"Producto sintético {k}", unidad="UND",
            cantidad_cotizada=Decimal("10"), cantidad_ordenada=Decimal(k),
            precio_unitario=Decimal("100"), subtotal=Decimal(100 * k),
        )
        for k in (1, 2)
    ]
    return OrdenCompraRespuesta(
        empresa_compradora=dict(
            id=1, razon_social="EMPRESA SINTETICA UAT SAC", ruc="20999999991",
            domicilio_fiscal="Av. Ficticia 123", direccion_documentos="Jr. Prueba 456",
        ),
        id=3, codigo="OC-UAT-0003", version=1, es_actual=True,
        requerimiento_id=1, requerimiento_codigo="REQ-UAT-1", cotizacion_id=1,
        cotizacion_numero="COT-1", proveedor_id=1, proveedor="PROVEEDOR SINTETICO EIRL",
        proveedor_ruc="20888888881", proyecto_id=None, proyecto=None,
        almacen_destino_id=1, almacen_destino_codigo="ALM-01",
        fecha_emision=date(2026, 11, 9), moneda="PEN", subtotal=Decimal("300"),
        igv_porcentaje=Decimal("18"), igv_monto=Decimal("54"), total=Decimal("354"),
        estado="BORRADOR", datos_pdf={}, condiciones_generales=None,
        condiciones_pago=None, plazo_entrega=None, garantia=None,
        lugar_entrega=None, observacion=None, creado_por_id=1,
        creado_en=ahora, actualizado_en=ahora, detalles=detalles,
    )


def _respuesta(monkeypatch, descargar: bool):
    orden = _orden()
    generado = {}

    def generar(db, **_):
        generado["pdf"] = construir_pdf_orden_compra(orden, empresa=perfil_pdf(orden))
        return generado["pdf"], _normalizar_nombre_archivo(orden.codigo)

    monkeypatch.setattr(api, "generar_pdf_orden_compra", generar)
    respuesta = api.descargar_pdf_orden_compra(
        3, descargar=descargar, db=None, usuario=SimpleNamespace(id=1, rol="ADMIN"),
    )
    return respuesta, generado["pdf"]


def test_default_pdf_response_has_no_content_disposition(monkeypatch):
    respuesta, cuerpo = _respuesta(monkeypatch, descargar=False)
    assert respuesta.media_type == "application/pdf"
    assert "content-disposition" not in respuesta.headers
    assert respuesta.headers["x-content-type-options"] == "nosniff"
    assert respuesta.headers["cache-control"] == "private, no-store"
    assert cuerpo.startswith(b"%PDF-") and cuerpo.rstrip().endswith(b"%%EOF")


def test_explicit_download_keeps_attachment_header(monkeypatch):
    respuesta, cuerpo = _respuesta(monkeypatch, descargar=True)
    assert respuesta.headers["content-disposition"] == 'attachment; filename="OC-UAT-0003.pdf"'
    assert respuesta.headers["x-content-type-options"] == "nosniff"
    assert cuerpo.startswith(b"%PDF-")
