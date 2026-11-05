"""Productive signer: only a CA-issued certificate of the emitter RUC can sign an official GRE. DEMO stays isolated.

Refuses self-signed or test-labelled certificates, a subject serialNumber other than the RUC, an expired certificate,
missing digitalSignature, RSA keys under 2048 bits and certificates that do not chain to a CONFIGURED issuing CA.
SOL registration of the certificate cannot be proved offline: the Habilitacion records who confirmed it.
The PKCS#12 and its password come from the custody provider in memory; nothing is stored, logged or returned.
"""
from datetime import datetime,timezone
from cryptography import x509
from cryptography.hazmat.primitives.asymmetric import padding,rsa
from cryptography.hazmat.primitives.serialization import Encoding,pkcs12
from cryptography.x509.oid import NameOID
from app.services.gre_firma import FirmadorOffline,validar_certificado,ErrorFirma
from .contracts import ErrorConector

MARCAS_PRUEBA=('SINTETICO','DEMO','TEST','PRUEBA','NO PRODUCTIVO')

def cargar_firmante_productivo(p12,clave,*,ruc,tenant_id,anclas_ca_pem,ahora=None):
 ahora=ahora or datetime.now(timezone.utc)
 if not anclas_ca_pem:raise ErrorConector('SIN_CA_EMISORA_CONFIGURADA')
 try:key,cert,_=pkcs12.load_key_and_certificates(p12,clave)
 except Exception:raise ErrorConector('CERTIFICADO_ILEGIBLE') from None
 if cert is None or key is None:raise ErrorConector('CERTIFICADO_ILEGIBLE')
 if cert.subject==cert.issuer:raise ErrorConector('CERTIFICADO_AUTOFIRMADO_NO_PERMITIDO')
 textos=' '.join(a.value.upper() for a in list(cert.subject)+list(cert.issuer) if isinstance(a.value,str))
 if any(m in textos for m in MARCAS_PRUEBA):raise ErrorConector('CERTIFICADO_DE_PRUEBA_NO_PERMITIDO')
 if not isinstance(key,rsa.RSAPrivateKey) or key.key_size<2048:raise ErrorConector('CLAVE_NO_ADMITIDA')
 try:validar_certificado(cert,ruc,ahora)
 except ErrorFirma as e:raise ErrorConector(f'CERTIFICADO_NO_VALIDO: {e}') from None
 encadenado=False
 for pem in anclas_ca_pem:
  ca=x509.load_pem_x509_certificate(pem)
  if cert.issuer!=ca.subject or not ca.not_valid_before_utc<=ahora<=ca.not_valid_after_utc:continue
  try:ca.public_key().verify(cert.signature,cert.tbs_certificate_bytes,padding.PKCS1v15(),cert.signature_hash_algorithm);encadenado=True;break
  except Exception:continue
 if not encadenado:raise ErrorConector('CERTIFICADO_NO_ENCADENA_A_CA_CONFIGURADA')
 return FirmadorOffline.desde_pkcs12(p12,clave,tenant_id=tenant_id,ruc=ruc,ahora=ahora),cert.public_bytes(Encoding.PEM)

def resumen_certificado(cert_pem):
 """Non-secret facts for the operator screen/audit (no key material)."""
 c=x509.load_pem_x509_certificate(cert_pem)
 sn=c.subject.get_attributes_for_oid(NameOID.SERIAL_NUMBER)
 return dict(sujeto=c.subject.rfc4514_string(),emisor=c.issuer.rfc4514_string(),ruc=sn[0].value if sn else None,
  vigente_desde=c.not_valid_before_utc.isoformat(),vigente_hasta=c.not_valid_after_utc.isoformat(),serie=format(c.serial_number,'x'))
