"""Explicit partial local implementation of pinned SUNAT GRE rules. Never certifies emission."""
from dataclasses import dataclass,field
from datetime import date,time
from decimal import Decimal,InvalidOperation
import re
from lxml import etree as E
from app.services.gre_xml import NS,ErrorGreXml,validar_xsd
from app.services.gre_validacion_sunat import verificar_bundle

@dataclass(frozen=True)
class Hallazgo:
 codigo:str
 severidad:str
 descripcion:str
 ruta:str
 fuente:str
 bloqueo_local:bool=True

@dataclass(frozen=True)
class Resultado5C:
 hallazgos:tuple[Hallazgo,...]
 filas_comprobadas:tuple[int,...]
 xsd:str
 estado:str=field(default='PARCIAL_LOCAL',init=False)
 sfs:str=field(default='NO_EJECUTADO',init=False)
 apto_emision:bool=field(default=False,init=False)
 aceptacion_sunat:bool=field(default=False,init=False)

def validar_xml(xml,catalogos,*,bundle):
 if not isinstance(xml,bytes) or len(xml)>5_000_000 or b'<!DOCTYPE' in xml.upper() or b'<!ENTITY' in xml.upper():raise ErrorGreXml('XML/DTD/entidades fuera del perfil seguro')
 root=E.fromstring(xml,E.XMLParser(resolve_entities=False,no_network=True,load_dtd=False))
 if root.tag!='{'+NS['da']+'}DespatchAdvice':raise ErrorGreXml('Se requiere DespatchAdvice UBL2.1')
 findings=[];checked=set()
 def local(code,text,path=''):
  findings.append(Hallazgo(code,'ERROR',text,path,'POLITICA_LOCAL_GRE5C_NO_CODIGO_SUNAT'))
 def official(row,path):
  rule=catalogos.reglas[row];checked.add(row)
  findings.append(Hallazgo(rule['codigo'],rule['severidad'],rule['descripcion'],path,'SUNAT_REGLAS_20260925_FILA_'+str(row)))
 info=verificar_bundle(bundle)
 if not info or not info.get('xsd_remitente'):raise ErrorGreXml('Falta bundle XSD SUNAT verificado')
 xsd='PASS_XSD_SUNAT'
 try:validar_xsd(xml,__import__('pathlib').Path(bundle)/info['xsd_remitente'])
 except (ErrorGreXml,E.DocumentInvalid,E.XMLSyntaxError) as exc:
  xsd='FAIL_XSD_SUNAT';local('LOCAL_XSD',str(exc)[:300])
 for path,value,missing,invalid in [('cbc:UBLVersionID','2.1',5,6),('cbc:CustomizationID','2.0',7,8),('cbc:DespatchAdviceTypeCode','09',19,20)]:
  nodes=root.findall(path,NS);checked.update([missing,invalid])
  if not nodes or not nodes[0].text:official(missing,path)
  elif len(nodes)!=1 or nodes[0].text!=value:official(invalid,path)
 number=root.findtext('cbc:ID',namespaces=NS);checked.add(9)
 if not isinstance(number,str) or not re.fullmatch('T[A-Z0-9]{3}-[0-9]{1,8}',number):official(9,'cbc:ID')
 checked.update([14,17,18])
 try:
  issue=root.findtext('cbc:IssueDate',namespaces=NS)
  if not issue or not re.fullmatch('[0-9]{4}-[0-9]{2}-[0-9]{2}',issue):raise ValueError()
  date.fromisoformat(issue)
 except ValueError:official(14,'cbc:IssueDate')
 issue_time=root.findtext('cbc:IssueTime',namespaces=NS)
 if issue_time is None:official(17,'cbc:IssueTime')
 else:
  try:
   if not re.fullmatch('[0-9]{2}:[0-9]{2}:[0-9]{2}',issue_time):raise ValueError()
   time.fromisoformat(issue_time)
  except ValueError:official(18,'cbc:IssueTime')
 motive=root.findtext('cac:Shipment/cbc:HandlingCode',namespaces=NS)
 related=root.findall('cac:AdditionalDocumentReference/cbc:DocumentTypeCode',NS)
 if motive not in ('01','04','13') or any(n.text not in ('01','03') for n in related):local('LOCAL_PERFIL','Solo bienes ordinarios: motivos 01/04/13 y documentos 01/03; DAM/DS y Cat65 no implementados')
 for path,rows in [('cac:Shipment/cac:Delivery/cac:Despatch/cac:DespatchAddress/cbc:ID',(404,405,406)),('cac:Shipment/cac:Delivery/cac:DeliveryAddress/cbc:ID',(433,434,435))]:
  nodes=root.findall(path,NS);checked.update(rows);value=nodes[0].text if len(nodes)==1 else None
  if not value:official(rows[0],path)
  elif not re.fullmatch('[0-9]{6}',value):official(rows[1],path)
  elif value not in catalogos.sunat_ubigeos:official(rows[2],path)
  elif value not in catalogos.ubigeos:local('LOCAL_INEI_NO_CONFIRMADO','Código SFS no confirmado como distrito en snapshot INEI; no se declara obsoleto automáticamente',path)
  elif value.endswith('00'):local('LOCAL_DISTRITO','Se requiere distrito, no departamento/provincia',path)
 lines=root.findall('cac:DespatchLine',NS)
 if not lines:local('LOCAL_BIENES','Se requiere al menos un bien')
 for index,line in enumerate(lines,1):
  path=f'cac:DespatchLine[{index}]/cbc:DeliveredQuantity';nodes=line.findall('cbc:DeliveredQuantity',NS)
  checked.update([484,488]);quantity=nodes[0] if len(nodes)==1 else None
  if quantity is None:official(484,path);continue
  value=quantity.text or ''
  try:
   valid=bool(re.fullmatch(r'[0-9]{1,12}(\.[0-9]{1,10})?',value)) and Decimal(value).is_finite() and Decimal(value)>0
  except (InvalidOperation,ValueError):valid=False
  if not valid:
   if any(n.text!='91' for n in related):official(485,path)
   else:local('LOCAL_CANTIDAD','Perfil local: cantidad decimal positiva (12 enteros, hasta 10 decimales); no se atribuye 2780 cuando falta su condición XSL',path)
  code=quantity.get('unitCode')
  if not code:official(488,path+'/@unitCode')
  elif code not in catalogos.unidades or code in catalogos.config['servicios_prohibidos']:
   if motive in ('01','04') and code not in catalogos.config['servicios_prohibidos']:official(489,path+'/@unitCode')
   else:local('LOCAL_UNIDAD','Unidad fuera del Cat03 inequívoco/perfil de bienes; Cat65 no evaluado',path+'/@unitCode')
 return Resultado5C(tuple(findings),tuple(sorted(checked)),xsd)
