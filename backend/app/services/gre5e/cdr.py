"""Conservative local correlation, not an official CDR trust/acceptance implementation."""
from io import BytesIO
from zipfile import ZipFile
from zlib import error as ErrorDeflate
import re
from lxml import etree as E
from app.services.gre_cdr_offline import inspeccionar_cdr,ErrorCdr
from .contracts import InformeCdr,EvidenciaCdrOffline
from .packet import digest

def correlacionar_cdr(cdr_zip,identidad):
 try:vista=inspeccionar_cdr(cdr_zip)  # Existing bounded ZIP/XML reader, no extraction to disk.
 except (ErrorDeflate,NotImplementedError):raise ErrorCdr('Compresión CDR inválida') from None
 if not re.fullmatch('[0-9]{1,8}',vista.codigo):raise ErrorCdr('Código CDR fuera del perfil local de correlación')
 with ZipFile(BytesIO(cdr_zip)) as z:
  entry=z.infolist()[0]
  if entry.filename!='R-'+identidad.nombre:raise ErrorCdr('Nombre CDR no corresponde al documento')
  root=E.fromstring(z.read(entry),E.XMLParser(resolve_entities=False,no_network=True,load_dtd=False))
 ns={'cac':'urn:oasis:names:specification:ubl:schema:xsd:CommonAggregateComponents-2','cbc':'urn:oasis:names:specification:ubl:schema:xsd:CommonBasicComponents-2'}
 receiver=root.findall('cac:ReceiverParty/cac:PartyIdentification/cbc:ID',ns)
 if len(receiver)!=1 or receiver[0].text!=identidad.ruc or vista.documento!=identidad.documento:raise ErrorCdr('CDR de otro emisor/documento o identidad incompleta')
 return InformeCdr(vista.codigo,vista.documento,digest(cdr_zip),True)

def evaluar_evidencia_offline(cdr_zip,identidad,*,ticket_esperado,ticket_consultado,sha256_esperado):
 """Bind local response bytes to a stored poll context, NEVER certify SUNAT.

 Tickets are not asserted to be present or cryptographically bound inside CDR.
 The expected digest must come from independently retained local receipt bytes.
 TLS or an embedded certificate cannot upgrade this evidence to trusted.
 """
 from uuid import UUID
 if not isinstance(cdr_zip,bytes) or not 0<len(cdr_zip)<=5_000_000:raise ErrorCdr('Tamaño/tipo CDR inválido')
 try:
  expected=str(UUID(ticket_esperado));observed=str(UUID(ticket_consultado))
 except (ValueError,TypeError,AttributeError):raise ErrorCdr('Ticket local inválido') from None
 if expected!=observed:raise ErrorCdr('Respuesta de otro ticket')
 if not isinstance(sha256_esperado,str) or not re.fullmatch('[0-9a-f]{64}',sha256_esperado) or digest(cdr_zip)!=sha256_esperado:
  raise ErrorCdr('Bytes CDR discordantes con recibo local')
 report=correlacionar_cdr(cdr_zip,identidad)
 return EvidenciaCdrOffline(expected,report.documento,report.sha256)
