"""Archivos de una GRE externa: detección por contenido, límites y cotejo con lo registrado. Nunca es una validación oficial.

El XML (UBL DespatchAdvice) se analiza con defusedxml: sin DTD, entidades ni referencias externas; si no es una GRE remitente bien formada
se rechaza. Un PDF o una imagen se conservan con su hash pero sus campos quedan NO_VERIFICADO: extraer texto de ellos no es fiable.
COINCIDE / DISCREPA / NO_VERIFICADO / NO_APLICA describen el archivo frente al registro; no dicen nada sobre su aceptación en SUNAT.
"""
import os
from decimal import Decimal, InvalidOperation

from defusedxml import ElementTree as SafeXML
from defusedxml.common import DefusedXmlException
from fastapi import HTTPException

NS = {'da': 'urn:oasis:names:specification:ubl:schema:xsd:DespatchAdvice-2',
      'cac': 'urn:oasis:names:specification:ubl:schema:xsd:CommonAggregateComponents-2',
      'cbc': 'urn:oasis:names:specification:ubl:schema:xsd:CommonBasicComponents-2'}
MB_DEFECTO, MB_MINIMO, MB_MAXIMO = 10, 1, 20
NATURALEZA = 'COTEJO_LOCAL_NO_OFICIAL'


def max_bytes() -> int:
    """KARDEX_GRE_EXTERNA_MAX_MB (1–20 MB). Un valor ausente o inválido usa 10 MB; fuera de rango se acota."""
    try:
        mb = int(os.environ.get('KARDEX_GRE_EXTERNA_MAX_MB', MB_DEFECTO))
    except ValueError:
        mb = MB_DEFECTO
    return min(max(mb, MB_MINIMO), MB_MAXIMO) * 1024 * 1024


def detectar(contenido: bytes) -> tuple[str, str, str]:
    """(formato, mime, extensión) por la firma del contenido; la extensión o el tipo declarados por el navegador no cuentan."""
    if contenido.startswith(b'%PDF-'):
        if b'%%EOF' not in contenido[-2048:]:
            raise HTTPException(422, 'El PDF está incompleto o dañado.')
        return 'PDF', 'application/pdf', '.pdf'
    if contenido.startswith(b'\xFF\xD8\xFF'):
        return 'IMAGEN', 'image/jpeg', '.jpg'
    if contenido.startswith(b'\x89PNG\r\n\x1a\n'):
        return 'IMAGEN', 'image/png', '.png'
    cabeza = contenido.lstrip(b'\xef\xbb\xbf \t\r\n')[:5]
    if cabeza.startswith(b'<?xml') or cabeza.startswith(b'<'):
        return 'XML', 'application/xml', '.xml'
    raise HTTPException(415, 'Solo se aceptan XML, PDF, JPG o PNG reconocidos por su contenido.')


def _txt(nodo, ruta):
    e = nodo.find(ruta, NS)
    return e.text.strip() if e is not None and e.text and e.text.strip() else None


def leer_xml(contenido: bytes) -> dict:
    """Campos de una GRE remitente UBL 2.1. Rechaza DTD/entidades y cualquier documento que no sea DespatchAdvice."""
    try:
        raiz = SafeXML.fromstring(contenido, forbid_dtd=True, forbid_entities=True, forbid_external=True)
    except (DefusedXmlException, SafeXML.ParseError, ValueError):
        raise HTTPException(422, 'El XML no es válido o contiene construcciones no permitidas (DTD o entidades).') from None
    if raiz.tag != '{%s}DespatchAdvice' % NS['da']:
        raise HTTPException(422, 'El XML no es una guía de remisión (UBL DespatchAdvice).')
    if _txt(raiz, 'cbc:DespatchAdviceTypeCode') not in (None, '09'):
        raise HTTPException(422, 'El XML no corresponde a una GRE remitente (tipo 09).')
    numero = _txt(raiz, 'cbc:ID') or ''
    serie, _, correlativo = numero.partition('-')
    envio = raiz.find('cac:Shipment', NS); etapa = envio.find('cac:ShipmentStage', NS) if envio is not None else None
    destinatario = raiz.find('cac:DeliveryCustomerParty/cac:Party/cac:PartyIdentification/cbc:ID', NS)
    peso = envio.find('cbc:GrossWeightMeasure', NS) if envio is not None else None
    lineas = []
    for linea in raiz.findall('cac:DespatchLine', NS):
        cantidad = linea.find('cbc:DeliveredQuantity', NS)
        lineas.append(dict(codigo=_txt(linea, 'cac:Item/cac:SellersItemIdentification/cbc:ID'), descripcion=_txt(linea, 'cac:Item/cbc:Description'),
                           cantidad=cantidad.text.strip() if cantidad is not None and cantidad.text else None))
    return dict(
        ruc_emisor=_txt(raiz, 'cac:DespatchSupplierParty/cac:Party/cac:PartyIdentification/cbc:ID'),
        serie=serie or None, correlativo=correlativo.lstrip('0') or None if correlativo else None,
        fecha_emision=_txt(raiz, 'cbc:IssueDate'),
        destinatario_tipo_documento=destinatario.get('schemeID') if destinatario is not None else None,
        destinatario_documento=destinatario.text.strip() if destinatario is not None and destinatario.text else None,
        destinatario_nombre=_txt(raiz, 'cac:DeliveryCustomerParty/cac:Party/cac:PartyLegalEntity/cbc:RegistrationName'),
        motivo_traslado=_txt(envio, 'cbc:HandlingCode') if envio is not None else None,
        modalidad_traslado=_txt(etapa, 'cbc:TransportModeCode') if etapa is not None else None,
        fecha_traslado=_txt(etapa, 'cac:TransitPeriod/cbc:StartDate') if etapa is not None else None,
        peso_bruto=peso.text.strip() if peso is not None and peso.text else None, unidad_peso=peso.get('unitCode') if peso is not None else None,
        partida_ubigeo=_txt(envio, 'cac:Delivery/cac:Despatch/cac:DespatchAddress/cbc:ID') if envio is not None else None,
        llegada_ubigeo=_txt(envio, 'cac:Delivery/cac:DeliveryAddress/cbc:ID') if envio is not None else None,
        transportista_ruc=_txt(etapa, 'cac:CarrierParty/cac:PartyIdentification/cbc:ID') if etapa is not None else None,
        vehiculo_placa=_txt(envio, 'cac:TransportHandlingUnit/cac:TransportEquipment/cbc:ID') if envio is not None else None,
        conductor_documento=_txt(etapa, 'cac:DriverPerson/cbc:ID') if etapa is not None else None,
        proveedor_documento=_txt(raiz, 'cac:SellerSupplierParty/cac:Party/cac:PartyIdentification/cbc:ID'),
        comprador_documento=_txt(raiz, 'cac:BuyerCustomerParty/cac:Party/cac:PartyIdentification/cbc:ID'),
        partida_establecimiento=_txt(envio, 'cac:Delivery/cac:Despatch/cac:DespatchAddress/cbc:AddressTypeCode') if envio is not None else None,
        llegada_establecimiento=_txt(envio, 'cac:Delivery/cac:DeliveryAddress/cbc:AddressTypeCode') if envio is not None else None,
        lineas=lineas)


def _igual_decimal(a, b):
    try:
        return Decimal(str(a)) == Decimal(str(b))
    except (InvalidOperation, ValueError):
        return False


# Condicionales por modalidad o por motivo (catálogo 20): ausentes en ambos lados = NO_APLICA.
OPCIONALES = ('transportista_ruc', 'vehiculo_placa', 'conductor_documento', 'llegada_ubigeo', 'proveedor_documento', 'comprador_documento',
              'partida_establecimiento', 'llegada_establecimiento')
CAMPOS = ('ruc_emisor', 'serie', 'correlativo', 'fecha_emision', 'fecha_traslado', 'destinatario_tipo_documento', 'destinatario_documento',
          'destinatario_nombre', 'motivo_traslado', 'modalidad_traslado', 'peso_bruto', 'unidad_peso', 'partida_ubigeo', 'llegada_ubigeo',
          'transportista_ruc', 'vehiculo_placa', 'conductor_documento', 'proveedor_documento', 'comprador_documento', 'partida_establecimiento',
          'llegada_establecimiento')


def registrado(gre, productos: dict) -> dict:
    """Lo registrado en Kardex, en el mismo vocabulario del cotejo. productos: id -> código."""
    valor = lambda v: None if v is None else (v.isoformat() if hasattr(v, 'isoformat') else str(v))
    r = {c: valor(getattr(gre, c, None)) for c in CAMPOS}
    r['correlativo'] = str(gre.correlativo)
    r['lineas'] = [dict(codigo=productos.get(int(p)), cantidad=c) for p, c in gre.materiales]
    return r


def cotejar(formato: str, contenido: bytes, reg: dict) -> dict:
    """Resultado por campo. Un campo no extraíble o ausente en el archivo es NO_VERIFICADO; nunca se asume que coincide."""
    if formato != 'XML':
        campos = {c: dict(estado='NO_VERIFICADO', registrado=reg.get(c), documento=None, motivo='Formato sin extracción fiable') for c in (*CAMPOS, 'lineas')}
        return dict(naturaleza=NATURALEZA, formato=formato, resultado='NO_VERIFICADO', campos=campos, discrepancias=[], no_verificados=sorted(campos))
    doc = leer_xml(contenido)
    campos = {}
    for c in CAMPOS:
        esperado, hallado = reg.get(c), doc.get(c)
        if hallado is None and esperado is None and c in OPCIONALES:
            estado = 'NO_APLICA'  # p. ej. transportista en transporte privado: ausente en ambos lados
        elif hallado is None or esperado is None:
            estado = 'DISCREPA' if esperado is None and c in OPCIONALES else 'NO_VERIFICADO'
        elif c == 'peso_bruto':
            estado = 'COINCIDE' if _igual_decimal(esperado, hallado) else 'DISCREPA'
        elif c == 'destinatario_nombre':
            estado = 'COINCIDE' if ' '.join(esperado.upper().split()) == ' '.join(hallado.upper().split()) else 'DISCREPA'
        else:
            estado = 'COINCIDE' if str(esperado).strip().upper() == str(hallado).strip().upper() else 'DISCREPA'
        campos[c] = dict(estado=estado, registrado=esperado, documento=hallado)
    # Bienes: solo se cotejan por código de producto; si una línea del archivo no trae código, el conjunto queda NO_VERIFICADO.
    reg_lineas, doc_lineas = reg.get('lineas') or [], doc['lineas']
    if not doc_lineas or any(not l['codigo'] or l['cantidad'] is None for l in doc_lineas) or any(not l['codigo'] for l in reg_lineas):
        campos['lineas'] = dict(estado='NO_VERIFICADO', registrado=reg_lineas, documento=doc_lineas, motivo='El archivo o el registro no identifican los bienes por código')
    else:
        suma = lambda ls: {l['codigo'].upper(): sum((Decimal(str(x['cantidad'])) for x in ls if x['codigo'].upper() == l['codigo'].upper()), Decimal(0)) for l in ls}
        try:
            igual = suma(reg_lineas) == suma(doc_lineas)
        except (InvalidOperation, ValueError):
            igual = False
        campos['lineas'] = dict(estado='COINCIDE' if igual else 'DISCREPA', registrado=reg_lineas, documento=doc_lineas)
    discrepancias = sorted(c for c, v in campos.items() if v['estado'] == 'DISCREPA')
    no_verificados = sorted(c for c, v in campos.items() if v['estado'] == 'NO_VERIFICADO')
    resultado = 'DISCREPA' if discrepancias else 'NO_VERIFICADO' if no_verificados else 'COINCIDE'
    return dict(naturaleza=NATURALEZA, formato=formato, resultado=resultado, campos=campos, discrepancias=discrepancias, no_verificados=no_verificados)
