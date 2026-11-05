"""Reuse signature, XSD/local rules and deterministic ZIP. This never certifies SUNAT readiness."""
from dataclasses import dataclass,field
from datetime import datetime,timezone
from io import BytesIO
from zipfile import ZipFile, BadZipFile, ZIP_DEFLATED
import base64,hashlib
from zlib import error as ErrorDeflate
from lxml import etree as E
from app.services.gre_firma import verificar_firma_independiente
from app.services.gre_xml import NS
from app.services.gre_sunat import empaquetar
from app.services.gre5c.validation import validar_xml
from .contracts import ErrorConector,Identidad

def digest(value):return hashlib.sha256(value).hexdigest()

def integridad(identidad,xml,zip_bytes,hash_xml,hash_zip):
 if not isinstance(xml,bytes) or not 0<len(xml)<=5_000_000 or not isinstance(zip_bytes,bytes) or len(zip_bytes)>6_000_000:raise ErrorConector('Tamaño/tipo XML o ZIP inválido')
 if digest(xml)!=hash_xml or digest(zip_bytes)!=hash_zip:raise ErrorConector('Integridad XML/ZIP alterada')
 try:root=E.fromstring(xml,E.XMLParser(resolve_entities=False,no_network=True,load_dtd=False))
 except E.XMLSyntaxError:raise ErrorConector('XML malformado') from None
 if root.getroottree().docinfo.doctype:raise ErrorConector('DTD prohibido')
 ids=root.findall('cbc:ID',NS);issuer=root.findall('cac:DespatchSupplierParty/cac:Party/cac:PartyIdentification/cbc:ID',NS)
 if root.tag!='{'+NS['da']+'}DespatchAdvice' or len(ids)!=1 or ids[0].text!=identidad.documento or len(issuer)!=1 or issuer[0].text!=identidad.ruc:
  raise ErrorConector('Documento/número/emisor discordante')
 try:
  with ZipFile(BytesIO(zip_bytes)) as z:
   entries=z.infolist()
   if len(entries)!=1:raise ErrorConector('ZIP requiere un único XML')
   entry=entries[0]
   # Check metadata BEFORE decompression. No extraction or caller supplied path.
   if (entry.filename!=identidad.nombre or entry.flag_bits&1 or entry.is_dir()
       or entry.compress_type!=ZIP_DEFLATED or entry.file_size!=len(xml)
       or entry.file_size>max(1,entry.compress_size)*200):raise ErrorConector('ZIP discordante o expansión excesiva')
   if z.read(entry)!=xml:raise ErrorConector('ZIP discordante')
 except (BadZipFile,RuntimeError,NotImplementedError,ErrorDeflate):raise ErrorConector('ZIP malformado') from None
 expected=empaquetar(identidad.nombre,xml)['archivo']
 if expected['hashZip']!=hash_zip or base64.b64decode(expected['arcGreZip'])!=zip_bytes:raise ErrorConector('Empaquetado no canónico')

@dataclass(frozen=True,repr=False)
class Paquete:
 identidad:Identidad
 xml:bytes=field(repr=False)
 zip:bytes=field(repr=False)
 hash_xml:str
 hash_zip:str
 _certificado:bytes=field(repr=False)
 _catalogos:object=field(repr=False)
 _bundle:object=field(repr=False)
 modo:str=field(default='OFFLINE',init=False)
 aceptacion_sunat:bool=field(default=False,init=False)
 def comprobar(self):
  integridad(self.identidad,self.xml,self.zip,self.hash_xml,self.hash_zip)
  verificado=verificar_firma_independiente(self.xml,self._certificado,ruc=self.identidad.ruc,ahora=datetime.now(timezone.utc))
  if verificado.xml_sha256!=self.hash_xml:raise ErrorConector('Firma/bytes diferentes')
  resultado=validar_xml(self.xml,self._catalogos,bundle=self._bundle)
  if resultado.hallazgos or resultado.xsd!='PASS_XSD_SUNAT':raise ErrorConector('XML inválido o fuera del perfil local')

def preparar_paquete(identidad,xml_firmado,certificado_publico,*,catalogos,bundle):
 # Local resource ceiling, not a claimed official SUNAT upload maximum.
 if not isinstance(xml_firmado,bytes) or not 0<len(xml_firmado)<=5_000_000:raise ErrorConector('Tamaño/tipo XML inválido')
 payload=empaquetar(identidad.nombre,xml_firmado)['archivo'];z=base64.b64decode(payload['arcGreZip'])
 result=Paquete(identidad,xml_firmado,z,digest(xml_firmado),payload['hashZip'],certificado_publico,catalogos,bundle)
 result.comprobar();return result
