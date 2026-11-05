"""Authentic CDR verdict: XMLDSig of the ApplicationResponse + certificate chained to a CONFIGURED SUNAT trust anchor.

Without trust anchors, with a broken signature, a foreign issuer/document or an unknown code the verdict is
NO_VERIFICADA and nothing official is derived. Parsing a well-formed CDR, or code 0 alone, never means acceptance.
Nonzero codes require an explicit confirmed classification; numeric ranges alone
never establish a fiscal verdict. Transport provenance is checked by the caller.
"""
from dataclasses import dataclass,field
from copy import deepcopy
from datetime import datetime,timezone
from io import BytesIO
from zipfile import ZipFile
import hashlib,re
from cryptography import x509
from cryptography.hazmat.primitives.asymmetric import padding
from lxml import etree as E
from signxml import XMLVerifier
from app.services.gre_cdr_offline import ErrorCdr
from .cdr import correlacionar_cdr

NS={'cac':'urn:oasis:names:specification:ubl:schema:xsd:CommonAggregateComponents-2','cbc':'urn:oasis:names:specification:ubl:schema:xsd:CommonBasicComponents-2',
    'ds':'http://www.w3.org/2000/09/xmldsig#'}

@dataclass(frozen=True)
class DictamenCdrReal:
 estado:str            # ACEPTADA | ACEPTADA_CON_OBSERVACIONES | RECHAZADA | EXCEPCION | NO_VERIFICADA
 codigo:str|None
 observaciones:tuple
 confiable:bool
 motivo:str
 sha256:str
 descripcion:str|None=field(default=None)

def _estado(code,notas,clasificacion):
 if code=='0':return 'ACEPTADA_CON_OBSERVACIONES' if notas else 'ACEPTADA'
 state=(clasificacion or {}).get(code)
 return state if state in ('ACEPTADA_CON_OBSERVACIONES','RECHAZADA','EXCEPCION') else None

def _encadenado(cert,anclas,ahora):
 for pem in anclas:
  try:
   ca=x509.load_pem_x509_certificate(pem)
   if cert.issuer!=ca.subject or not ca.not_valid_before_utc<=ahora<=ca.not_valid_after_utc:continue
   if not ca.extensions.get_extension_for_class(x509.BasicConstraints).value.ca:continue
   try:
    if not ca.extensions.get_extension_for_class(x509.KeyUsage).value.key_cert_sign:continue
   except x509.ExtensionNotFound:pass
   ca.public_key().verify(cert.signature,cert.tbs_certificate_bytes,padding.PKCS1v15(),cert.signature_hash_algorithm)
   return True
  except Exception:continue
 return False

def verificar_cdr(cdr_zip,identidad,*,anclas_pem=(),ahora=None,clasificacion_codigos=None):
 ahora=ahora or datetime.now(timezone.utc);sha=hashlib.sha256(cdr_zip).hexdigest()
 informe=correlacionar_cdr(cdr_zip,identidad)  # bounded parse + name/issuer/document correlation (raises ErrorCdr)
 with ZipFile(BytesIO(cdr_zip)) as z:xml=z.read(z.infolist()[0])
 root=E.fromstring(xml,E.XMLParser(resolve_entities=False,no_network=True,load_dtd=False))
 resp=root.find('cac:DocumentResponse/cac:Response',NS)
 notas=tuple(n.text.strip()[:500] for n in root.findall('cbc:Note',NS)+resp.findall('cbc:Note',NS) if n.text and n.text.strip())[:50]
 desc=resp.findtext('cbc:Description',namespaces=NS)
 code=informe.codigo_observado
 def no(motivo):return DictamenCdrReal('NO_VERIFICADA',code,notas,False,motivo,sha,desc)
 tipos=root.findall('cac:DocumentResponse/cac:DocumentReference/cbc:DocumentTypeCode',NS)
 if len(tipos)>1 or any(t.text!='09' for t in tipos):return no('TIPO_DOCUMENTO_CDR_DISCORDANTE')
 if not anclas_pem:return no('SIN_ANCLA_DE_CONFIANZA_SUNAT')
 certs=root.findall('.//ds:Signature/ds:KeyInfo/ds:X509Data/ds:X509Certificate',NS)
 if len(certs)!=1 or not certs[0].text:return no('FIRMA_CDR_AUSENTE_O_AMBIGUA')
 der=re.sub(r'\s+','',certs[0].text)
 pem=('-----BEGIN CERTIFICATE-----\n'+'\n'.join(der[i:i+64] for i in range(0,len(der),64))+'\n-----END CERTIFICATE-----\n').encode()
 try:cert=x509.load_pem_x509_certificate(pem)
 except ValueError:return no('CERTIFICADO_CDR_INVALIDO')
 if not cert.not_valid_before_utc<=ahora<=cert.not_valid_after_utc:return no('CERTIFICADO_CDR_FUERA_DE_VIGENCIA')
 try:
  if cert.extensions.get_extension_for_class(x509.BasicConstraints).value.ca:return no('CERTIFICADO_CDR_ES_CA')
 except x509.ExtensionNotFound:pass
 try:
  if not cert.extensions.get_extension_for_class(x509.KeyUsage).value.digital_signature:return no('CERTIFICADO_CDR_SIN_USO_DE_FIRMA')
 except x509.ExtensionNotFound:pass
 if not _encadenado(cert,anclas_pem,ahora):return no('CERTIFICADO_CDR_NO_ENCADENA_A_SUNAT')
 try:verified=XMLVerifier().verify(xml,x509_cert=pem.decode())
 except Exception:return no('FIRMA_CDR_INVALIDA')
 # Read verdicts only when the verified reference covers this entire ApplicationResponse.
 # XMLVerifier may validly verify an Id-referenced nested subtree; that does not sign its parent.
 unsigned=deepcopy(root)
 signatures=unsigned.findall('.//ds:Signature',NS)
 if len(signatures)!=1:return no('FIRMA_CDR_AUSENTE_O_AMBIGUA')
 signatures[0].getparent().remove(signatures[0])
 if E.tostring(verified.signed_xml,method='c14n')!=E.tostring(unsigned,method='c14n'):
  return no('FIRMA_CDR_NO_CUBRE_DOCUMENTO')
 if not re.fullmatch('[0-9]{1,4}',code):return no('CODIGO_CDR_FUERA_DE_PERFIL')
 estado=_estado(code,notas,clasificacion_codigos)
 if estado is None:return no('CODIGO_CDR_NO_CONFIRMADO')
 return DictamenCdrReal(estado,code,notas,True,'FIRMA_Y_CADENA_VERIFICADAS',sha,desc)
