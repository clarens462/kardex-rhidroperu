"""Unsigned offline GRE candidate. No database, clock, network, sequence or inventory writes.

Profile: ordinary goods, reasons 01/04/13, one vehicle/driver or public carrier.
Special goods, foreign trade, events and special authorizations need a later profile.
An offline artifact NEVER constitutes SUNAT acceptance or permission to dispatch.
"""
from dataclasses import dataclass
from datetime import datetime, date
from decimal import Decimal, InvalidOperation
from pathlib import Path
import hashlib
import re
from urllib.parse import urlsplit
from urllib.request import url2pathname
from lxml import etree as E
from app.services.gre_catalogos import ruc_valido, documento_valido
from app.services.hora_peru import ZONA_OPERATIVA, fecha_operativa

NS = {k: 'urn:oasis:names:specification:ubl:schema:xsd:' + v + '-2' for k, v in
      [('da', 'DespatchAdvice'), ('cac', 'CommonAggregateComponents'), ('cbc', 'CommonBasicComponents')]}
CAT = 'urn:pe:gob:sunat:cpe:see:gem:catalogos:catalogo'

class ErrorGreXml(ValueError):
    pass

@dataclass(frozen=True)
class CatalogosXml:
    ubigeos: frozenset[str]
    unidades: frozenset[str]
    fuente: str
    sha256: str
    verificado: bool = False

@dataclass(frozen=True)
class ArtefactoXml:
    nombre: str
    contenido: bytes
    sha256: str
    apto_emision: bool = False

def texto(value, campo, maximum=250):
    if not isinstance(value, str) or not value.strip() or len(value) > maximum or any(ord(c) < 32 for c in value):
        raise ErrorGreXml(f'{campo}: texto obligatorio o formato inválido')
    return value

def decimal_positivo(value, campo, escala=3):
    try:
        n = Decimal(str(value))
        if not n.is_finite() or n <= 0 or n >= Decimal('1000000000000') or n.as_tuple().exponent < -escala:
            raise InvalidOperation
        return format(n, 'f')
    except (ValueError, InvalidOperation, TypeError):
        raise ErrorGreXml(f'{campo}: decimal positivo inválido') from None

def documento(p, campo):
    texto(p.get('nombre'), campo)
    numero=p.get('numero_documento','')
    if not isinstance(numero,str) or not numero.isascii() or not documento_valido(p.get('tipo_documento'), numero):
        raise ErrorGreXml(f'{campo}: documento inválido')

def validar_datos(d, cat, *, tenant_id, empresa_id):
    required={'tenant_id','empresa_id','estado','serie','correlativo','remitente','destinatario','destino_tipo','motivo',
              'emision','fecha_inicio_traslado','partida','llegada','peso_bruto','unidad_peso','modalidad','transporte','bienes'}
    if not isinstance(d,dict) or required-d.keys():
        raise ErrorGreXml('Snapshot GRE incompleto')
    if d.keys()-(required|{'descripcion_motivo','documentos'}):
        raise ErrorGreXml('Campos fuera del perfil offline; no se omiten silenciosamente')
    for field in ('remitente','destinatario','partida','llegada','transporte'):
        if not isinstance(d[field],dict):
            raise ErrorGreXml(f'{field}: estructura inválida')
    if d.get('tenant_id') != tenant_id or d.get('empresa_id') != empresa_id:
        raise ErrorGreXml('Empresa/tenant ajeno')
    if d.get('estado') != 'CORRELATIVO_RESERVADO':
        raise ErrorGreXml('Se requiere guía validada con correlativo reservado')
    if not re.fullmatch(r'T[A-Z0-9]{3}', d.get('serie', '')) or type(d.get('correlativo')) is not int or not 1 <= d['correlativo'] <= 99999999:
        raise ErrorGreXml('Numeración reservada inválida')
    if not cat.verificado or not cat.fuente or not re.fullmatch('[0-9a-f]{64}', cat.sha256):
        raise ErrorGreXml('Catálogos sin evidencia verificada')
    em = d['remitente']
    if not ruc_valido(em.get('ruc')) or not re.fullmatch('[0-9]{11}', em.get('ruc', '')):
        raise ErrorGreXml('RUC remitente inválido')
    texto(em.get('nombre'), 'remitente')
    documento(d['destinatario'], 'destinatario')
    if d.get('destino_tipo') not in ('PROYECTO', 'ALMACEN', 'TERCERO'):
        raise ErrorGreXml('Destino inválido')
    if d['destino_tipo'] != 'TERCERO' and (d['destinatario']['tipo_documento'] != '6' or d['destinatario']['numero_documento'] != em['ruc']):
        raise ErrorGreXml('Destinatario inconsistente con empresa remitente')
    if d.get('motivo') not in ('01', '04', '13'):
        raise ErrorGreXml('Motivo fuera del perfil offline implementado')
    if d['motivo'] == '01' and d['destino_tipo'] != 'TERCERO':
        raise ErrorGreXml('Venta requiere destinatario tercero')
    if d['motivo'] == '13':
        texto(d.get('descripcion_motivo'), 'descripción motivo', 100)
    for punto in ('partida', 'llegada'):
        p = d[punto]
        if not re.fullmatch('[0-9]{6}', p.get('ubigeo', '')) or p['ubigeo'] not in cat.ubigeos:
            raise ErrorGreXml(f'{punto}: ubigeo no verificado')
        texto(p.get('direccion'), punto, 500)
        if p.get('codigo_establecimiento') is not None and not re.fullmatch('[0-9]{4}', p['codigo_establecimiento']):
            raise ErrorGreXml('Código establecimiento inválido')
        owner=p.get('ruc_establecimiento')
        if owner is not None and (not ruc_valido(owner) or not re.fullmatch('[0-9]{11}',owner)):
            raise ErrorGreXml('RUC de establecimiento inválido')
        if p.get('codigo_establecimiento') and d['motivo']=='04' and owner not in (None,em['ruc']):
            raise ErrorGreXml('Motivo 04 requiere establecimientos del remitente (regla 3414)')
        if punto=='llegada' and p.get('codigo_establecimiento') and d['motivo']=='01' and (owner is None or owner==em['ruc']):
            raise ErrorGreXml('Venta: declara RUC propietario de llegada distinto del remitente (regla 3411)')
    if d['motivo'] == '04' and (d['destino_tipo'] == 'TERCERO' or not all(d[p].get('codigo_establecimiento') for p in ('partida','llegada'))):
        raise ErrorGreXml('Traslado entre establecimientos incompleto')
    issue = d.get('emision')
    if not isinstance(issue, datetime) or issue.tzinfo is None or issue.utcoffset() is None:
        raise ErrorGreXml('Fecha/hora de emisión explícita con zona obligatoria')
    if type(d['fecha_inicio_traslado']) is not date or d['fecha_inicio_traslado'] < fecha_operativa(issue):
        raise ErrorGreXml('Fecha traslado anterior a emisión')
    decimal_positivo(d.get('peso_bruto'), 'peso bruto')
    if d.get('unidad_peso') not in ('KGM', 'TNE'):
        raise ErrorGreXml('Unidad peso inválida')
    if not isinstance(d.get('bienes'),(list,tuple)) or not d['bienes'] or not all(isinstance(b,dict) for b in d['bienes']):
        raise ErrorGreXml('Bienes obligatorios')
    for b in d['bienes']:
        if b.keys()-{'tenant_id','codigo','descripcion','cantidad','unidad_sunat'}:
            raise ErrorGreXml('Bien fuera del perfil offline')
        if b.get('tenant_id') != tenant_id:
            raise ErrorGreXml('Bien ajeno al tenant')
        texto(b.get('codigo'), 'código bien', 50)
        texto(b.get('descripcion'), 'descripción bien', 300)
        decimal_positivo(b.get('cantidad'), 'cantidad', 10)
        if b.get('unidad_sunat') not in cat.unidades:
            raise ErrorGreXml('Unidad SUNAT no verificada; no inferir desde BOL/VAR/UND')
    t = d['transporte']
    if t.get('modalidad') != d.get('modalidad') or d['modalidad'] not in ('01','02'):
        raise ErrorGreXml('Modalidad inconsistente')
    if d['modalidad'] == '02':
        if t.get('transportista') or not re.fullmatch('[A-Z0-9]{6,8}', t.get('vehiculo',{}).get('placa','')):
            raise ErrorGreXml('Vehículo privado inválido')
        c = t.get('conductor',{})
        documento(dict(c,nombre=c.get('nombres')), 'conductor')
        texto(c.get('apellidos'), 'apellidos conductor')
        if not re.fullmatch('[A-Z0-9]{9,10}', c.get('licencia','')):
            raise ErrorGreXml('Licencia inválida')
    else:
        carrier = t.get('transportista',{})
        if t.get('vehiculo') or t.get('conductor') or not ruc_valido(carrier.get('ruc')):
            raise ErrorGreXml('Transportista público inválido')
        texto(carrier.get('razon_social'), 'transportista')
    for ref in d.get('documentos', ()):
        # Closed subset of catalogue 61, as published in the pinned rules workbook.
        if ref.get('tipo') not in ('01','03') or not ruc_valido(ref.get('ruc')):
            raise ErrorGreXml('Documento vinculado fuera del perfil o RUC inválido')
        texto(ref.get('numero'), 'documento vinculado', 100)

def nodo(parent, prefix, tag, value=None, **attrs):
    n = E.SubElement(parent, E.QName(NS[prefix], tag), **attrs)
    if value is not None:
        n.text = str(value)
    return n

def identificacion(parent, numero, tipo):
    nodo(parent,'cbc','ID',numero,schemeID=tipo,schemeName='Documento de Identidad',schemeAgencyName='PE:SUNAT',schemeURI=CAT+'06')

def party(parent, tag, numero, tipo, nombre):
    p = nodo(parent,'cac',tag)
    if tag in ('DespatchSupplierParty','DeliveryCustomerParty'):
        p = nodo(p,'cac','Party')
    identificacion(nodo(p,'cac','PartyIdentification'),numero,tipo)
    nodo(nodo(p,'cac','PartyLegalEntity'),'cbc','RegistrationName',nombre)
    return p

def direccion(parent, tag, p, ruc):
    a = nodo(parent,'cac',tag)
    nodo(a,'cbc','ID',p['ubigeo'],schemeAgencyName='PE:INEI',schemeName='Ubigeos')
    if p.get('codigo_establecimiento'):
        nodo(a,'cbc','AddressTypeCode',p['codigo_establecimiento'],listID=p.get('ruc_establecimiento') or ruc,listAgencyName='PE:SUNAT',listName='Establecimientos anexos')
    nodo(nodo(a,'cac','AddressLine'),'cbc','Line',p['direccion'])

def generar_xml(d, catalogos, *, tenant_id, empresa_id):
    """Pure transform; caller supplies immutable snapshot and already reserved number."""
    validar_datos(d,catalogos,tenant_id=tenant_id,empresa_id=empresa_id)
    root = E.Element(E.QName(NS['da'],'DespatchAdvice'),nsmap={None:NS['da'],'cac':NS['cac'],'cbc':NS['cbc']})
    nodo(root,'cbc','UBLVersionID','2.1'); nodo(root,'cbc','CustomizationID','2.0')
    numero = f"{d['serie']}-{d['correlativo']}"
    nodo(root,'cbc','ID',numero)
    emision = d['emision'].astimezone(ZONA_OPERATIVA)
    nodo(root,'cbc','IssueDate',emision.date().isoformat())
    nodo(root,'cbc','IssueTime',emision.strftime('%H:%M:%S'))
    nodo(root,'cbc','DespatchAdviceTypeCode','09',listAgencyName='PE:SUNAT',listName='Tipo de Documento',listURI=CAT+'01')
    for ref in d.get('documentos',()):
        r=nodo(root,'cac','AdditionalDocumentReference')
        nodo(r,'cbc','ID',ref['numero'])
        nodo(r,'cbc','DocumentTypeCode',ref['tipo'],listAgencyName='PE:SUNAT',listName='Documento relacionado al transporte',listURI=CAT+'61')
        identificacion(nodo(nodo(r,'cac','IssuerParty'),'cac','PartyIdentification'),ref['ruc'],'6')
    em=d['remitente']; de=d['destinatario']
    party(root,'DespatchSupplierParty',em['ruc'],'6',em['nombre'])
    party(root,'DeliveryCustomerParty',de['numero_documento'],de['tipo_documento'],de['nombre'])
    shipment=nodo(root,'cac','Shipment'); nodo(shipment,'cbc','ID','1')
    nodo(shipment,'cbc','HandlingCode',d['motivo'],listAgencyName='PE:SUNAT',listName='Motivo de traslado',listURI=CAT+'20')
    if d.get('descripcion_motivo'):
        nodo(shipment,'cbc','HandlingInstructions',d['descripcion_motivo'])
    nodo(shipment,'cbc','GrossWeightMeasure',decimal_positivo(d['peso_bruto'],'peso'),unitCode=d['unidad_peso'])
    stage=nodo(shipment,'cac','ShipmentStage')
    nodo(stage,'cbc','TransportModeCode',d['modalidad'],listAgencyName='PE:SUNAT',listName='Modalidad de traslado',listURI=CAT+'18')
    nodo(nodo(stage,'cac','TransitPeriod'),'cbc','StartDate',d['fecha_inicio_traslado'].isoformat())
    t=d['transporte']
    if d['modalidad']=='01':
        party(stage,'CarrierParty',t['transportista']['ruc'],'6',t['transportista']['razon_social'])
    else:
        c=t['conductor']; driver=nodo(stage,'cac','DriverPerson')
        identificacion(driver,c['numero_documento'],c['tipo_documento'])
        nodo(driver,'cbc','FirstName',c['nombres']); nodo(driver,'cbc','FamilyName',c['apellidos'])
        nodo(driver,'cbc','JobTitle','Principal')
        nodo(nodo(driver,'cac','IdentityDocumentReference'),'cbc','ID',c['licencia'])
    delivery=nodo(shipment,'cac','Delivery')
    direccion(delivery,'DeliveryAddress',d['llegada'],em['ruc'])
    direccion(nodo(delivery,'cac','Despatch'),'DespatchAddress',d['partida'],em['ruc'])
    if d['modalidad']=='02':
        nodo(nodo(nodo(shipment,'cac','TransportHandlingUnit'),'cac','TransportEquipment'),'cbc','ID',t['vehiculo']['placa'])
    for i,b in enumerate(d['bienes'],1):
        line=nodo(root,'cac','DespatchLine'); nodo(line,'cbc','ID',i)
        nodo(line,'cbc','DeliveredQuantity',decimal_positivo(b['cantidad'],'cantidad',10),unitCode=b['unidad_sunat'])
        nodo(nodo(line,'cac','OrderLineReference'),'cbc','LineID',i)
        item=nodo(line,'cac','Item'); nodo(item,'cbc','Description',b['descripcion'])
        nodo(nodo(item,'cac','SellersItemIdentification'),'cbc','ID',b['codigo'])
    xml=E.tostring(root,encoding='UTF-8',xml_declaration=True,pretty_print=False)
    return ArtefactoXml(f"{em['ruc']}-09-{numero}.xml",xml,hashlib.sha256(xml).hexdigest())

def validar_xsd(xml: bytes, schema_path: Path):
    """No DTD, entity expansion, network or schemas outside the local pinned bundle."""
    if b'<!DOCTYPE' in xml.upper() or b'<!ENTITY' in xml.upper():
        raise ErrorGreXml('DTD y entidades prohibidos')
    if len(xml)>5_000_000:
        raise ErrorGreXml('XML demasiado grande')
    class LocalResolver(E.Resolver):
        def resolve(self,url,pubid,context):
            if url.startswith('file:'):
                parsed=urlsplit(url)
                if parsed.netloc:
                    raise ErrorGreXml('Import XSD remoto prohibido')
                path=Path(url2pathname(parsed.path)).resolve()
            else:
                path=Path(url).resolve()
            if ('://' in url and not url.startswith('file:')) or not path.is_relative_to(schema_path.resolve().parent.parent):
                raise ErrorGreXml('Import XSD externo prohibido')
            return self.resolve_filename(str(path),context)
    parser=E.XMLParser(resolve_entities=False,load_dtd=False,no_network=True)
    parser.resolvers.add(LocalResolver())
    try:
        schema=E.XMLSchema(E.parse(str(schema_path.resolve()),parser))
        doc=E.fromstring(xml,E.XMLParser(resolve_entities=False,load_dtd=False,no_network=True))
        schema.assertValid(doc)
    except (E.XMLSyntaxError,E.DocumentInvalid,E.XMLSchemaParseError,OSError) as exc:
        raise ErrorGreXml(f'Validación XSD falló: {exc}') from exc
