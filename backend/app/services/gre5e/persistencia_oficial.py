"""Reviewed CDR policy and productive preparation evidence. No I/O or activation loader."""
from dataclasses import dataclass, field
from datetime import datetime, timezone
import hashlib
import json
import re
from cryptography import x509
from .contracts import ErrorConector
from .cdr_real import verificar_cdr, _encadenado
from .firma_real import MARCAS_PRUEBA
from app.services.gre_firma import validar_certificado


@dataclass(frozen=True)
class PoliticaCdr:
    tenant_id: int
    empresa_id: int
    ruc: str
    referencia: str
    anclas_pem: tuple = field(repr=False)
    clasificacion: tuple = ()

    def __post_init__(self):
        if (any(type(v) is not int or v <= 0 for v in (self.tenant_id, self.empresa_id))
            or not re.fullmatch('[0-9]{11}', self.ruc) or not 1 <= len(self.referencia.strip()) <= 200
            or type(self.anclas_pem) is not tuple or not self.anclas_pem
            or type(self.clasificacion) is not tuple):
            raise ErrorConector('POLITICA_CDR_INVALIDA')
        for pem in self.anclas_pem:
            cert = x509.load_pem_x509_certificate(pem)
            if not cert.extensions.get_extension_for_class(x509.BasicConstraints).value.ca:
                raise ErrorConector('ANCLA_CDR_NO_ES_CA')
        codes = dict(self.clasificacion)
        if len(codes) != len(self.clasificacion) or any(
            not re.fullmatch('[0-9]{1,4}', k) or k == '0' or v not in ('ACEPTADA_CON_OBSERVACIONES','RECHAZADA','EXCEPCION')
            for k, v in codes.items()):
            raise ErrorConector('CLASIFICACION_CDR_INVALIDA')

    @property
    def sha256(self):
        value = [self.tenant_id, self.empresa_id, self.ruc, self.referencia,
                 sorted(hashlib.sha256(p).hexdigest() for p in self.anclas_pem), sorted(self.clasificacion)]
        return hashlib.sha256(json.dumps(value, separators=(',', ':')).encode()).hexdigest()

    def exigir(self, identidad):
        if identidad.ambito != (self.tenant_id, self.empresa_id, self.ruc):
            raise ErrorConector('POLITICA_CDR_FUERA_DE_AMBITO')

    def verificar(self, data, identidad):
        self.exigir(identidad)
        return verificar_cdr(data, identidad, anclas_pem=self.anclas_pem, clasificacion_codigos=dict(self.clasificacion))


def procedencia_preparacion(identidad, paquete, habilitacion, politica, anclas_emisor):
    """Backend-only trusted configuration; HTTP preparation continues to use DEMO.

    Paquete.comprobar independently verifies XML signature and document binding.
    Additional checks prohibit promoting a DEMO/self-signed/foreign certificate.
    """
    politica.exigir(identidad)
    habilitacion.exigir(identidad.ruc, 'EMISION', datetime.now(timezone.utc))
    paquete.comprobar()
    cert = x509.load_pem_x509_certificate(paquete._certificado)
    names = ' '.join(str(a.value).upper() for a in list(cert.subject) + list(cert.issuer))
    if cert.subject == cert.issuer or any(mark in names for mark in MARCAS_PRUEBA):
        raise ErrorConector('DEMO_NO_PUEDE_SER_OFICIAL')
    validar_certificado(cert, identidad.ruc, datetime.now(timezone.utc))
    if not _encadenado(cert, anclas_emisor, datetime.now(timezone.utc)):
        raise ErrorConector('FIRMA_EMISOR_NO_ENCADENA')
    return dict(origen='SUNAT_HTTPS', perfil_sha256=politica.sha256,
                firma_sha256=hashlib.sha256(paquete._certificado).hexdigest(),
                aprobacion_referencia=habilitacion.referencia)
