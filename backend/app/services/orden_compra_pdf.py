from app.services.empresa_compradora import perfil_pdf
from io import BytesIO
from xml.sax.saxutils import escape

from fastapi import HTTPException
from reportlab.lib import colors
from reportlab.lib.enums import (
    TA_CENTER,
    TA_RIGHT,
)
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import (
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)
from sqlalchemy.orm import Session

from app.schemas.orden_compra import (
    OrdenCompraRespuesta,
)
from app.services.orden_compra import (
    obtener_orden_compra,
)


AZUL = colors.HexColor("#000099")
NEGRO = colors.black
BLANCO = colors.white



ESTILO_NORMAL = ParagraphStyle(
    "oc_normal",
    fontName="Helvetica",
    fontSize=6.7,
    leading=8.0,
    textColor=NEGRO,
)

ESTILO_PEQUENO = ParagraphStyle(
    "oc_pequeno",
    fontName="Helvetica",
    fontSize=6.1,
    leading=7.1,
    textColor=NEGRO,
)

ESTILO_NEGRITA = ParagraphStyle(
    "oc_negrita",
    fontName="Helvetica-Bold",
    fontSize=6.8,
    leading=8.0,
    textColor=NEGRO,
)

ESTILO_CENTRO = ParagraphStyle(
    "oc_centro",
    parent=ESTILO_NORMAL,
    alignment=TA_CENTER,
)

ESTILO_CENTRO_NEGRITA = ParagraphStyle(
    "oc_centro_negrita",
    parent=ESTILO_NEGRITA,
    alignment=TA_CENTER,
)

ESTILO_BLANCO_CENTRO = ParagraphStyle(
    "oc_blanco_centro",
    fontName="Helvetica-Bold",
    fontSize=6.7,
    leading=8.0,
    textColor=BLANCO,
    alignment=TA_CENTER,
)

ESTILO_TITULO = ParagraphStyle(
    "oc_titulo",
    fontName="Helvetica-Bold",
    fontSize=8.5,
    leading=10.0,
    textColor=NEGRO,
    alignment=TA_CENTER,
)

ESTILO_SECCION = ParagraphStyle(
    "oc_seccion",
    fontName="Helvetica-Bold",
    fontSize=7.2,
    leading=8.4,
    textColor=NEGRO,
)

ESTILO_DERECHA = ParagraphStyle(
    "oc_derecha",
    parent=ESTILO_NORMAL,
    alignment=TA_RIGHT,
)

ESTILO_DERECHA_BLANCO = ParagraphStyle(
    "oc_derecha_blanco",
    fontName="Helvetica-Bold",
    fontSize=6.8,
    leading=8.0,
    textColor=BLANCO,
    alignment=TA_RIGHT,
)


def _texto(
    valor,
) -> str:
    if valor is None:
        return ""

    return str(valor)


def _parrafo(
    valor,
    estilo=ESTILO_NORMAL,
) -> Paragraph:
    contenido = escape(
        _texto(valor)
    ).replace(
        "\n",
        "<br/>",
    )

    return Paragraph(
        contenido,
        estilo,
    )


def _encabezado(
    valor,
) -> Paragraph:
    return _parrafo(
        valor,
        ESTILO_BLANCO_CENTRO,
    )


def _simbolo_moneda(
    moneda: str,
) -> str:
    codigo = (
        moneda or "PEN"
    ).strip().upper()

    if codigo == "PEN":
        return "S/."

    if codigo == "USD":
        return "$"

    return codigo


def _dinero(
    moneda: str,
    valor,
) -> str:
    simbolo = _simbolo_moneda(
        moneda
    )

    return (
        f"{simbolo} "
        f"{float(valor):,.2f}"
    )


def _cantidad(
    valor,
) -> str:
    numero = float(valor)

    if numero.is_integer():
        return str(
            int(numero)
        )

    return (
        f"{numero:.4f}"
        .rstrip("0")
        .rstrip(".")
    )


def _porcentaje(
    valor,
) -> str:
    numero = float(valor)

    if numero.is_integer():
        return str(
            int(numero)
        )

    return (
        f"{numero:.4f}"
        .rstrip("0")
        .rstrip(".")
    )


def _tabla_basica(
    datos,
    anchos,
    *,
    filas_azules=(),
    alturas=None,
) -> Table:
    tabla = Table(
        datos,
        colWidths=anchos,
        rowHeights=alturas,
    )

    comandos = [
        (
            "GRID",
            (0, 0),
            (-1, -1),
            0.45,
            NEGRO,
        ),
        (
            "VALIGN",
            (0, 0),
            (-1, -1),
            "MIDDLE",
        ),
        (
            "LEFTPADDING",
            (0, 0),
            (-1, -1),
            3,
        ),
        (
            "RIGHTPADDING",
            (0, 0),
            (-1, -1),
            3,
        ),
        (
            "TOPPADDING",
            (0, 0),
            (-1, -1),
            2,
        ),
        (
            "BOTTOMPADDING",
            (0, 0),
            (-1, -1),
            2,
        ),
    ]

    for fila in filas_azules:
        comandos.extend(
            [
                (
                    "BACKGROUND",
                    (0, fila),
                    (-1, fila),
                    AZUL,
                ),
                (
                    "TEXTCOLOR",
                    (0, fila),
                    (-1, fila),
                    BLANCO,
                ),
            ]
        )

    tabla.setStyle(
        TableStyle(
            comandos
        )
    )

    return tabla


def _normalizar_nombre_archivo(
    codigo: str,
) -> str:
    permitido = []

    for caracter in codigo:
        if (
            caracter.isalnum()
            or caracter in {
                "-",
                "_",
            }
        ):
            permitido.append(
                caracter
            )
        else:
            permitido.append(
                "_"
            )

    base = "".join(
        permitido
    ).strip("_")

    if not base:
        base = "orden_compra"

    return (
        f"{base}.pdf"
    )


def perfil_empresa_documental(db: Session) -> dict:
    """Datos de la empresa principal de la organización; nunca los de otra."""
    import json,os
    from app.models.authorization import Tenant
    from app.services.proyecto_scope import contexto_sesion_verificado
    actor=contexto_sesion_verificado(db)
    tenant=db.get(Tenant,actor.tenant_id)
    from sqlalchemy import select
    from app.models.empresa_gestionada import EmpresaGestionada
    principal=db.scalar(select(EmpresaGestionada).where(EmpresaGestionada.tenant_id==tenant.id,EmpresaGestionada.tipo=='PRINCIPAL',EmpresaGestionada.activo.is_(True)))
    if principal is not None and principal.ruc and principal.domicilio_fiscal and principal.direccion_documentos:
        nombre=principal.razon_social or principal.nombre
        return dict(nombre=nombre,ruc=principal.ruc,domicilio=principal.domicilio_fiscal,direccion_documentos=principal.direccion_documentos,autor=nombre)
    try:
        profile=json.loads(os.environ.get('KARDEX_EMPRESAS_DOCUMENTOS','{}'))[tenant.codigo]
        if not all(isinstance(profile[k],str) and profile[k].strip() for k in ('nombre','ruc','domicilio','direccion_documentos')):
            raise ValueError('INCOMPLETE_PROFILE')
        if len(profile['ruc'])!=11 or not profile['ruc'].isdigit():raise ValueError('INVALID_RUC')
    except (KeyError,ValueError,TypeError):
        raise HTTPException(status_code=503,detail='Perfil fiscal empresarial no configurado. Completa razón social, RUC y domicilio de la empresa principal en Maestros > Empresas.')
    return {**profile,'autor':profile['nombre']}


def construir_pdf_orden_compra(
    orden: OrdenCompraRespuesta,
    *, empresa: dict,
) -> bytes:
    salida = BytesIO()

    documento = SimpleDocTemplate(
        salida,
        pagesize=A4,
        rightMargin=8 * mm,
        leftMargin=8 * mm,
        topMargin=8 * mm,
        bottomMargin=8 * mm,
        title=orden.codigo,
        author=empresa['autor'],
        subject="Orden de compra",
    )

    ancho = (
        A4[0]
        - 16 * mm
    )

    elementos = []

    # =====================================================
    # CABECERA
    # =====================================================

    titulo = (
        "ORDEN DE COMPRA:\n"
        f"{orden.proveedor}"
    )

    cabecera = Table(
        [
            [
                _parrafo(
                    titulo,
                    ESTILO_TITULO,
                ),
                _encabezado(
                    "CONSECUTIVO"
                ),
            ],
            [
                "",
                _parrafo(
                    orden.codigo,
                    ESTILO_CENTRO_NEGRITA,
                ),
            ],
        ],
        colWidths=[
            ancho * 0.79,
            ancho * 0.21,
        ],
        rowHeights=[
            13 * mm,
            7 * mm,
        ],
    )

    cabecera.setStyle(
        TableStyle(
            [
                (
                    "GRID",
                    (0, 0),
                    (-1, -1),
                    0.45,
                    NEGRO,
                ),
                (
                    "BACKGROUND",
                    (1, 0),
                    (1, 0),
                    AZUL,
                ),
                (
                    "VALIGN",
                    (0, 0),
                    (-1, -1),
                    "MIDDLE",
                ),
                (
                    "ALIGN",
                    (0, 0),
                    (-1, -1),
                    "CENTER",
                ),
            ]
        )
    )

    elementos.extend(
        [
            cabecera,
            Spacer(
                1,
                3 * mm,
            ),
        ]
    )

    datos = orden.datos_pdf

    # =====================================================
    # DATOS PROVEEDOR
    # =====================================================

    elementos.extend(
        [
            _parrafo(
                "DATOS PROVEEDOR",
                ESTILO_SECCION,
            ),
            Spacer(
                1,
                1 * mm,
            ),
        ]
    )

    elementos.append(
        _tabla_basica(
            [
                [
                    _encabezado(
                        "Nombre o Razon Social:"
                    ),
                    _encabezado(
                        "Atencion"
                    ),
                    _encabezado(
                        "TELEFONO"
                    ),
                    _encabezado(
                        "Correo"
                    ),
                ],
                [
                    _parrafo(
                        orden.proveedor,
                        ESTILO_CENTRO,
                    ),
                    _parrafo(
                        datos.contacto_proveedor_nombre,
                        ESTILO_CENTRO,
                    ),
                    _parrafo(
                        datos.contacto_proveedor_telefono,
                        ESTILO_CENTRO,
                    ),
                    _parrafo(
                        datos.contacto_proveedor_email,
                        ESTILO_CENTRO,
                    ),
                ],
            ],
            [
                ancho * 0.30,
                ancho * 0.34,
                ancho * 0.16,
                ancho * 0.20,
            ],
            filas_azules=(
                0,
            ),
        )
    )

    elementos.append(
        _tabla_basica(
            [
                [
                    _encabezado(
                        "Direccion"
                    ),
                    _encabezado(
                        "Distrito"
                    ),
                ],
                [
                    _parrafo(
                        datos.proveedor_direccion,
                        ESTILO_CENTRO,
                    ),
                    _parrafo(
                        datos.proveedor_distrito,
                        ESTILO_CENTRO,
                    ),
                ],
            ],
            [
                ancho * 0.65,
                ancho * 0.35,
            ],
            filas_azules=(
                0,
            ),
        )
    )

    # =====================================================
    # CONTACTO REPRESENTANTE
    # =====================================================

    elementos.extend(
        [
            Spacer(
                1,
                3 * mm,
            ),
            _parrafo(
                (
                    "CONTACTO - REPRESENTANTE "
                    "DE LA EMPRESA"
                ),
                ESTILO_SECCION,
            ),
            Spacer(
                1,
                1 * mm,
            ),
        ]
    )

    representantes = [
        [
            _encabezado(
                "Nombre:"
            ),
            _encabezado(
                "E-mail:"
            ),
            _encabezado(
                "Cargo:"
            ),
            _encabezado(
                "Telefono:"
            ),
        ],
        [
            _parrafo(
                datos.representante_1_nombre,
                ESTILO_CENTRO,
            ),
            _parrafo(
                datos.representante_1_email,
                ESTILO_CENTRO,
            ),
            _parrafo(
                datos.representante_1_cargo,
                ESTILO_CENTRO,
            ),
            _parrafo(
                datos.representante_1_telefono,
                ESTILO_CENTRO,
            ),
        ],
        [
            _encabezado(
                "Nombre:"
            ),
            _encabezado(
                "E-mail:"
            ),
            _encabezado(
                "Cargo:"
            ),
            _encabezado(
                "Telefono:"
            ),
        ],
        [
            _parrafo(
                datos.representante_2_nombre,
                ESTILO_CENTRO,
            ),
            _parrafo(
                datos.representante_2_email,
                ESTILO_CENTRO,
            ),
            _parrafo(
                datos.representante_2_cargo,
                ESTILO_CENTRO,
            ),
            _parrafo(
                datos.representante_2_telefono,
                ESTILO_CENTRO,
            ),
        ],
    ]

    elementos.append(
        _tabla_basica(
            representantes,
            [
                ancho * 0.25,
                ancho * 0.34,
                ancho * 0.25,
                ancho * 0.16,
            ],
            filas_azules=(
                0,
                2,
            ),
        )
    )

    # =====================================================
    # DATOS DEL SERVICIO
    # =====================================================

    elementos.extend(
        [
            Spacer(
                1,
                3 * mm,
            ),
            _parrafo(
                "DATOS DEL SERVICIO",
                ESTILO_SECCION,
            ),
            Spacer(
                1,
                1 * mm,
            ),
        ]
    )

    elementos.append(
        _tabla_basica(
            [
                [
                    _encabezado(
                        "CTA. CONTRATO"
                    ),
                    _encabezado(
                        "COTIZACION"
                    ),
                    _encabezado(
                        "VALOR COTIZACION"
                    ),
                    _encabezado(
                        "GABINETE"
                    ),
                    _encabezado(
                        "PIG"
                    ),
                ],
                [
                    _parrafo(
                        datos.cta_contrato,
                        ESTILO_CENTRO,
                    ),
                    _parrafo(
                        orden.cotizacion_numero,
                        ESTILO_CENTRO,
                    ),
                    _parrafo(
                        "",
                        ESTILO_CENTRO,
                    ),
                    _parrafo(
                        datos.gabinete,
                        ESTILO_CENTRO,
                    ),
                    _parrafo(
                        datos.pig,
                        ESTILO_CENTRO,
                    ),
                ],
            ],
            [
                ancho * 0.16,
                ancho * 0.20,
                ancho * 0.24,
                ancho * 0.18,
                ancho * 0.22,
            ],
            filas_azules=(
                0,
            ),
        )
    )

    elementos.append(
        _tabla_basica(
            [
                [
                    _encabezado(
                        "Nombre del Proyecto"
                    ),
                    _encabezado(
                        "DNI/RUC"
                    ),
                    _encabezado(
                        "Direccion"
                    ),
                    _encabezado(
                        "Distrito"
                    ),
                ],
                [
                    _parrafo(
                        orden.proyecto,
                        ESTILO_CENTRO,
                    ),
                    _parrafo(
                        datos.cliente_documento,
                        ESTILO_CENTRO,
                    ),
                    _parrafo(
                        datos.cliente_direccion,
                        ESTILO_CENTRO,
                    ),
                    _parrafo(
                        datos.cliente_distrito,
                        ESTILO_CENTRO,
                    ),
                ],
            ],
            [
                ancho * 0.25,
                ancho * 0.18,
                ancho * 0.37,
                ancho * 0.20,
            ],
            filas_azules=(
                0,
            ),
        )
    )

    elementos.append(
        _tabla_basica(
            [
                [
                    _encabezado(
                        "Nombre de Cliente"
                    ),
                    _encabezado(
                        "Telefono"
                    ),
                ],
                [
                    _parrafo(
                        datos.cliente_nombre,
                        ESTILO_CENTRO,
                    ),
                    _parrafo(
                        datos.cliente_telefono,
                        ESTILO_CENTRO,
                    ),
                ],
            ],
            [
                ancho * 0.55,
                ancho * 0.45,
            ],
            filas_azules=(
                0,
            ),
        )
    )

    # =====================================================
    # DETALLE
    # =====================================================

    elementos.extend(
        [
            Spacer(
                1,
                3 * mm,
            ),
            _parrafo(
                "DETALLE DEL SERVICIO",
                ESTILO_SECCION,
            ),
            Spacer(
                1,
                1 * mm,
            ),
        ]
    )

    detalle_pdf = [
        [
            _encabezado(
                "ITEM"
            ),
            _encabezado(
                "CANTIDAD"
            ),
            _encabezado(
                "CONCEPTO\n( Descripcion del Servicio )"
            ),
            _encabezado(
                "VALOR COTIZADO"
            ),
            _encabezado(
                "PRECIO UNITARIO"
            ),
            _encabezado(
                "TOTAL"
            ),
        ]
    ]

    for item in orden.detalles:
        precio = _dinero(
            orden.moneda,
            item.precio_unitario,
        )

        detalle_pdf.append(
            [
                _parrafo(
                    item.item_numero,
                    ESTILO_CENTRO,
                ),
                _parrafo(
                    _cantidad(
                        item.cantidad_ordenada
                    ),
                    ESTILO_CENTRO,
                ),
                _parrafo(
                    item.descripcion,
                    ESTILO_PEQUENO,
                ),
                _parrafo(
                    precio,
                    ESTILO_DERECHA,
                ),
                _parrafo(
                    precio,
                    ESTILO_DERECHA,
                ),
                _parrafo(
                    _dinero(
                        orden.moneda,
                        item.subtotal,
                    ),
                    ESTILO_DERECHA,
                ),
            ]
        )

    tabla_detalle = Table(
        detalle_pdf,
        colWidths=[
            ancho * 0.065,
            ancho * 0.075,
            ancho * 0.42,
            ancho * 0.14,
            ancho * 0.14,
            ancho * 0.16,
        ],
        repeatRows=1,
        splitByRow=1,
    )

    tabla_detalle.setStyle(
        TableStyle(
            [
                (
                    "BACKGROUND",
                    (0, 0),
                    (-1, 0),
                    AZUL,
                ),
                (
                    "TEXTCOLOR",
                    (0, 0),
                    (-1, 0),
                    BLANCO,
                ),
                (
                    "GRID",
                    (0, 0),
                    (-1, -1),
                    0.45,
                    NEGRO,
                ),
                (
                    "VALIGN",
                    (0, 0),
                    (-1, -1),
                    "MIDDLE",
                ),
                (
                    "VALIGN",
                    (2, 1),
                    (2, -1),
                    "TOP",
                ),
                (
                    "LEFTPADDING",
                    (0, 0),
                    (-1, -1),
                    3,
                ),
                (
                    "RIGHTPADDING",
                    (0, 0),
                    (-1, -1),
                    3,
                ),
                (
                    "TOPPADDING",
                    (0, 1),
                    (-1, -1),
                    5,
                ),
                (
                    "BOTTOMPADDING",
                    (0, 1),
                    (-1, -1),
                    5,
                ),
            ]
        )
    )

    elementos.append(
        tabla_detalle
    )

    # =====================================================
    # FACTURACION + TOTALES
    # =====================================================

    elementos.append(
        Spacer(
            1,
            1.5 * mm,
        )
    )

    facturacion = (
        "Factura a Nombre de: "
        f"{empresa['nombre']}\n"
        "DNI O RUC: "
        f"{empresa['ruc']}\n"
        "Domicilio: "
        f"{empresa['domicilio']}\n"
        "Direccion para entrega de Facturas y/o Boletas:\n"
        f"{empresa['direccion_documentos']}"
    )

    caja_facturacion = Table(
        [
            [
                _parrafo(
                    facturacion,
                    ESTILO_PEQUENO,
                )
            ]
        ],
        colWidths=[
            ancho * 0.55
        ],
        rowHeights=[
            29 * mm
        ],
    )

    caja_facturacion.setStyle(
        TableStyle(
            [
                (
                    "BOX",
                    (0, 0),
                    (-1, -1),
                    0.45,
                    NEGRO,
                ),
                (
                    "VALIGN",
                    (0, 0),
                    (-1, -1),
                    "TOP",
                ),
                (
                    "LEFTPADDING",
                    (0, 0),
                    (-1, -1),
                    5,
                ),
                (
                    "RIGHTPADDING",
                    (0, 0),
                    (-1, -1),
                    5,
                ),
                (
                    "TOPPADDING",
                    (0, 0),
                    (-1, -1),
                    4,
                ),
            ]
        )
    )

    totales = Table(
        [
            [
                _parrafo(
                    "Sub Total",
                    ESTILO_DERECHA_BLANCO,
                ),
                _parrafo(
                    _dinero(
                        orden.moneda,
                        orden.subtotal,
                    ),
                    ESTILO_DERECHA,
                ),
            ],
            [
                _parrafo(
                    (
                        "IGV "
                        f"{_porcentaje(orden.igv_porcentaje)}%"
                    ),
                    ESTILO_DERECHA_BLANCO,
                ),
                _parrafo(
                    _dinero(
                        orden.moneda,
                        orden.igv_monto,
                    ),
                    ESTILO_DERECHA,
                ),
            ],
            [
                _parrafo(
                    "Total a Pagar",
                    ESTILO_DERECHA_BLANCO,
                ),
                _parrafo(
                    _dinero(
                        orden.moneda,
                        orden.total,
                    ),
                    ESTILO_DERECHA,
                ),
            ],
        ],
        colWidths=[
            ancho * 0.27,
            ancho * 0.18,
        ],
        rowHeights=[
            7 * mm,
            7 * mm,
            7 * mm,
        ],
    )

    totales.setStyle(
        TableStyle(
            [
                (
                    "BACKGROUND",
                    (0, 0),
                    (0, -1),
                    AZUL,
                ),
                (
                    "GRID",
                    (0, 0),
                    (-1, -1),
                    0.45,
                    NEGRO,
                ),
                (
                    "VALIGN",
                    (0, 0),
                    (-1, -1),
                    "MIDDLE",
                ),
                (
                    "LEFTPADDING",
                    (0, 0),
                    (-1, -1),
                    3,
                ),
                (
                    "RIGHTPADDING",
                    (0, 0),
                    (-1, -1),
                    3,
                ),
            ]
        )
    )

    bloque_inferior = Table(
        [
            [
                caja_facturacion,
                totales,
            ]
        ],
        colWidths=[
            ancho * 0.55,
            ancho * 0.45,
        ],
    )

    bloque_inferior.setStyle(
        TableStyle(
            [
                (
                    "VALIGN",
                    (0, 0),
                    (-1, -1),
                    "TOP",
                ),
                (
                    "LEFTPADDING",
                    (0, 0),
                    (-1, -1),
                    0,
                ),
                (
                    "RIGHTPADDING",
                    (0, 0),
                    (-1, -1),
                    0,
                ),
                (
                    "TOPPADDING",
                    (0, 0),
                    (-1, -1),
                    0,
                ),
                (
                    "BOTTOMPADDING",
                    (0, 0),
                    (-1, -1),
                    0,
                ),
            ]
        )
    )

    elementos.append(
        bloque_inferior
    )

    # =====================================================
    # CONDICIONES / NOTAS
    # =====================================================

    elementos.append(
        Spacer(
            1,
            4 * mm,
        )
    )

    notas = []

    for bloque in (
        orden.condiciones_generales,
        orden.condiciones_pago,
        orden.plazo_entrega,
        orden.garantia,
        orden.lugar_entrega,
        orden.observacion,
    ):
        if not bloque:
            continue

        for linea in str(
            bloque
        ).splitlines():
            limpia = linea.strip()

            if limpia:
                notas.append(
                    limpia
                )

    contenido_notas = [
        [
            _parrafo(
                "NOTA:",
                ESTILO_NEGRITA,
            ),
            _parrafo(
                "Condiciones Generales",
                ESTILO_NORMAL,
            ),
        ]
    ]

    contenido_notas.extend(
        [
            [
                "",
                _parrafo(
                    linea,
                    ESTILO_NORMAL,
                ),
            ]
            for linea in notas
        ]
    )

    tabla_notas = Table(
        contenido_notas,
        colWidths=[
            ancho * 0.065,
            ancho * 0.935,
        ],
    )

    tabla_notas.setStyle(
        TableStyle(
            [
                (
                    "VALIGN",
                    (0, 0),
                    (-1, -1),
                    "TOP",
                ),
                (
                    "LEFTPADDING",
                    (0, 0),
                    (-1, -1),
                    0,
                ),
                (
                    "RIGHTPADDING",
                    (0, 0),
                    (-1, -1),
                    2,
                ),
                (
                    "TOPPADDING",
                    (0, 0),
                    (-1, -1),
                    1,
                ),
                (
                    "BOTTOMPADDING",
                    (0, 0),
                    (-1, -1),
                    1,
                ),
            ]
        )
    )

    elementos.append(
        tabla_notas
    )

    documento.build(
        elementos
    )

    contenido = salida.getvalue()

    if not contenido.startswith(
        b"%PDF"
    ):
        raise HTTPException(
            status_code=500,
            detail=(
                "No se pudo generar un PDF valido "
                "para la orden de compra."
            ),
        )

    return contenido


def generar_pdf_orden_compra(
    db: Session,
    *,
    orden_compra_id: int,
    usuario_id: int,
    usuario_rol: str,
) -> tuple[
    bytes,
    str,
]:
    orden = obtener_orden_compra(
        db,
        orden_compra_id=orden_compra_id,
        usuario_id=usuario_id,
        usuario_rol=usuario_rol,
    )

    contenido = construir_pdf_orden_compra(
        orden, empresa=perfil_pdf(orden)
    )

    nombre = _normalizar_nombre_archivo(
        orden.codigo
    )

    return (
        contenido,
        nombre,
    )
