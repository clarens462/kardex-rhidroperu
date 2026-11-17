"""Offline XMLDSig RSA-SHA256. SUNAT algorithm/profile certification remains pending.

Keys/passwords are memory-only inputs, never logged or persisted by this module.
The pinned certificate establishes TEST/local signer identity, not SUNAT trust or CDR.
"""
import base64
import copy
import hashlib
import hmac
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from lxml import etree as E
from cryptography import x509
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from cryptography.hazmat.primitives.serialization import pkcs12
from cryptography.x509.oid import NameOID
from signxml import XMLSigner, methods
from app.services.gre_xml import NS
from app.services.gre_catalogos import ruc_valido

DS='http://www.w3.org/2000/09/xmldsig#'
EXT='urn:oasis:names:specification:ubl:schema:xsd:CommonExtensionComponents-2'
C14N='http://www.w3.org/TR/2001/REC-xml-c14n-20010315'
RSA256='http://www.w3.org/2001/04/xmldsig-more#rsa-sha256'
SHA256='http://www.w3.org/2001/04/xmlenc#sha256'
ENVELOPED=DS+'enveloped-signature'
SIGNATURE_ID='GRE-SIGNATURE'
N={**NS,'ds':DS,'ext':EXT}

class ErrorFirma(ValueError): pass

def vinculado_al_ruc(serial,ruc):
    """Subject serialNumber of the signer: the RUC itself ('10710792157', 'RUC 10710792157', 'RUC:...') or, for a natural
    person's RUC (10 + DNI + check digit), exactly that DNI ('DNI 71079215', 'PNOPE-71079215'). Whole digit runs only."""
    if not isinstance(serial,str):return False
    if serial==ruc:return True
    grupos=re.findall(r'[0-9]+',serial)
    return len(grupos)==1 and (grupos[0]==ruc or (ruc.startswith('10') and grupos[0]==ruc[2:10]))

def leer_xml(xml):
    if not isinstance(xml,bytes) or len(xml)>5_000_000:
        raise ErrorFirma('XML inválido o demasiado grande')
    try:
        parser=E.XMLParser(resolve_entities=False,no_network=True,load_dtd=False)
        root=E.fromstring(xml,parser)
        if root.getroottree().docinfo.doctype or any(isinstance(n,E._Entity) for n in root.iter()):
            raise ErrorFirma('DTD/entidades prohibidos')
        if root.tag!=f'{{{NS["da"]}}}DespatchAdvice' or len(root.findall('cbc:ID',N))!=1:
            raise ErrorFirma('Se requiere un único documento GRE raíz')
        return root
    except E.XMLSyntaxError:
        raise ErrorFirma('XML inválido') from None

def validar_certificado(cert,ruc,ahora):
    if ahora.tzinfo is None or not ruc_valido(ruc):
        raise ErrorFirma('Fecha de verificación o RUC inválido')
    if not cert.not_valid_before_utc<=ahora<=cert.not_valid_after_utc:
        raise ErrorFirma('Certificado fuera de vigencia')
    serials=cert.subject.get_attributes_for_oid(NameOID.SERIAL_NUMBER)
    if len(serials)!=1 or not vinculado_al_ruc(serials[0].value,ruc):
        raise ErrorFirma('Certificado no vinculado al RUC esperado')
    pub=cert.public_key()
    if not isinstance(pub,rsa.RSAPublicKey) or pub.key_size<2048:
        raise ErrorFirma('Se requiere clave RSA de al menos 2048 bits')
    try:
        if not cert.extensions.get_extension_for_class(x509.KeyUsage).value.digital_signature:
            raise ErrorFirma('Certificado sin uso de firma digital')
    except x509.ExtensionNotFound:
        raise ErrorFirma('Certificado sin extensión KeyUsage') from None

@dataclass(repr=False)
class FirmadorOffline:
    tenant_id: int
    ruc: str
    _key: object = field(repr=False)
    _cert: object = field(repr=False)

    @classmethod
    def desde_pkcs12(cls,contenido,password,*,tenant_id,ruc,ahora):
        if type(tenant_id) is not int or tenant_id<=0 or not isinstance(password,bytes) or not password:
            raise ErrorFirma('Identidad o contraseña de certificado inválida')
        try:
            key,cert,_=pkcs12.load_key_and_certificates(contenido,password)
        except (ValueError,TypeError):
            raise ErrorFirma('No se pudo abrir el certificado PKCS12') from None
        if key is None or cert is None or not isinstance(key,rsa.RSAPrivateKey):
            raise ErrorFirma('PKCS12 sin clave RSA y certificado')
        validar_certificado(cert,ruc,ahora)
        if key.public_key().public_numbers()!=cert.public_key().public_numbers():
            raise ErrorFirma('La clave no corresponde al certificado')
        return cls(tenant_id,ruc,key,cert)

    def firmar(self,xml,*,tenant_id,ruc,ahora=None):
        if tenant_id!=self.tenant_id or ruc!=self.ruc:
            raise ErrorFirma('Material de firma ajeno al tenant/RUC')
        validar_certificado(self._cert,ruc,ahora or datetime.now(timezone.utc))
        root=leer_xml(xml)
        if root.findall('.//ds:Signature',N) or root.findall('ext:UBLExtensions',N) or root.findall('cac:Signature',N):
            raise ErrorFirma('Documento ya firmado o extensiones no admitidas')
        remitente=root.find('cac:DespatchSupplierParty/cac:Party/cac:PartyIdentification/cbc:ID',N)
        if remitente is None or remitente.text!=ruc:
            raise ErrorFirma('RUC del XML diferente del firmante')
        extensions=E.Element(f'{{{EXT}}}UBLExtensions',nsmap={'ext':EXT})
        content=E.SubElement(E.SubElement(extensions,f'{{{EXT}}}UBLExtension'),f'{{{EXT}}}ExtensionContent')
        E.SubElement(content,f'{{{DS}}}Signature',Id='placeholder')
        root.insert(0,extensions)
        sig=E.Element(f'{{{NS["cac"]}}}Signature')
        def add(parent,prefix,name,text):
            n=E.SubElement(parent,f'{{{N[prefix]}}}{name}'); n.text=text; return n
        add(sig,'cbc','ID',SIGNATURE_ID)
        p=E.SubElement(sig,f'{{{NS["cac"]}}}SignatoryParty')
        add(E.SubElement(p,f'{{{NS["cac"]}}}PartyIdentification'),'cbc','ID',ruc)
        legal=root.find('cac:DespatchSupplierParty/cac:Party/cac:PartyLegalEntity/cbc:RegistrationName',N)
        if legal is None or not legal.text: raise ErrorFirma('Falta razón social del firmante')
        add(E.SubElement(p,f'{{{NS["cac"]}}}PartyName'),'cbc','Name',legal.text)
        attachment=E.SubElement(sig,f'{{{NS["cac"]}}}DigitalSignatureAttachment')
        add(E.SubElement(attachment,f'{{{NS["cac"]}}}ExternalReference'),'cbc','URI','#'+SIGNATURE_ID)
        root.insert(root.index(remitente.getparent().getparent().getparent()),sig)
        signed=XMLSigner(method=methods.enveloped,signature_algorithm=RSA256,digest_algorithm=SHA256,c14n_algorithm=C14N).sign(
            root,key=self._key,cert=[self._cert])
        signed.find('.//ds:Signature',N).set('Id',SIGNATURE_ID)
        return E.tostring(signed,encoding='UTF-8',xml_declaration=True)

@dataclass(frozen=True)
class FirmaVerificadaOffline:
    numero: str
    huella_certificado: str
    xml_sha256: str
    aceptacion_sunat: bool = False

def verificar_firma_independiente(xml,certificado_pem,*,ruc,ahora):
    """Independent of SignXML: restricted structure, whole-root digest, RSA PKCS1v1.5.

    Rejects external references, extra signatures, transforms, objects and wrapping.
    Trust anchor is the caller's pinned certificate, never the untrusted KeyInfo.
    """
    root=leer_xml(xml)
    cert=x509.load_pem_x509_certificate(certificado_pem)
    validar_certificado(cert,ruc,ahora)
    signatures=root.findall('.//ds:Signature',N)
    allowed=root.findall('ext:UBLExtensions/ext:UBLExtension/ext:ExtensionContent/ds:Signature',N)
    if len(signatures)!=1 or allowed!=signatures:
        raise ErrorFirma('Ubicación/número de firmas inválido')
    signature=signatures[0]
    if signature.get('Id')!=SIGNATURE_ID or signature.findall('ds:Object',N):
        raise ErrorFirma('Identificador u objetos de firma no admitidos')
    for node in root.iter():
        for name in node.attrib:
            if E.QName(name).localname.lower()=='id' and (node is not signature or name!='Id'):
                raise ErrorFirma('Identificadores alternativos no admitidos')
    def one(parent,path):
        nodes=parent.findall(path,N)
        if len(nodes)!=1: raise ErrorFirma('Estructura de firma ambigua o incompleta')
        return nodes[0]
    info=one(signature,'ds:SignedInfo')
    if one(info,'ds:CanonicalizationMethod').get('Algorithm')!=C14N or one(info,'ds:SignatureMethod').get('Algorithm')!=RSA256:
        raise ErrorFirma('Algoritmo no permitido')
    reference=one(info,'ds:Reference')
    if reference.get('URI')!='': raise ErrorFirma('La referencia debe cubrir el documento completo')
    transforms=one(reference,'ds:Transforms')
    if [n.get('Algorithm') for n in transforms]!=[ENVELOPED,C14N]:
        raise ErrorFirma('Transforms no permitidos')
    if one(reference,'ds:DigestMethod').get('Algorithm')!=SHA256:
        raise ErrorFirma('Digest no permitido')
    try:
        def b64(node):
            return base64.b64decode(re.sub(r'[ \t\r\n]','',node.text or ''),validate=True)
        embedded=b64(one(signature,'ds:KeyInfo/ds:X509Data/ds:X509Certificate'))
        if not hmac.compare_digest(embedded,cert.public_bytes(serialization.Encoding.DER)):
            raise ErrorFirma('Certificado no confiable')
        unsigned=copy.deepcopy(root)
        target=unsigned.find('.//ds:Signature',N); target.getparent().remove(target)
        digest=hashlib.sha256(E.tostring(unsigned,method='c14n',with_comments=False)).digest()
        if not hmac.compare_digest(digest,b64(one(reference,'ds:DigestValue'))):
            raise ErrorFirma('XML alterado: digest inválido')
        cert.public_key().verify(b64(one(signature,'ds:SignatureValue')),
            E.tostring(info,method='c14n',with_comments=False),padding.PKCS1v15(),hashes.SHA256())
    except (ValueError,TypeError,InvalidSignature):
        raise ErrorFirma('Firma criptográfica inválida') from None
    emisor=one(root,'cac:DespatchSupplierParty/cac:Party/cac:PartyIdentification/cbc:ID')
    if emisor.text!=ruc or one(root,'cac:Signature/cac:DigitalSignatureAttachment/cac:ExternalReference/cbc:URI').text!='#'+SIGNATURE_ID:
        raise ErrorFirma('Identidad o enlace de firma inconsistente')
    return FirmaVerificadaOffline(one(root,'cbc:ID').text,cert.fingerprint(hashes.SHA256()).hex(),hashlib.sha256(xml).hexdigest())
