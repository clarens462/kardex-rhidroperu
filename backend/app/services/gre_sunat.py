"""Offline boundary contracts. No production HTTP adapter, credentials or acceptance shortcut."""
from dataclasses import dataclass, field
from datetime import datetime
from typing import Protocol
from io import BytesIO
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED
import base64
import hashlib
import re

@dataclass(frozen=True)
class TokenSunat:
    valor: str = field(repr=False)
    expira_en: datetime

class TokensSunat(Protocol):
    def obtener(self, tenant_id: int, ruc: str) -> TokenSunat: ...
    def invalidar(self, tenant_id: int, ruc: str) -> None: ...

class FirmadorGre(Protocol):
    def firmar(self, xml: bytes, *, tenant_id: int, ruc: str) -> bytes: ...

class VerificadorCdr(Protocol):
    """Must establish SUNAT trust chain, signature, document identity, hash and result.

    Unzipping or reading ResponseCode=0 alone is never a verification.
    Must reject oversized ZIP/XML, duplicate entries, DTDs, wrapping and wrong recipients.
    """
    def verificar(self, cdr_zip: bytes, *, tenant_id: int, ruc: str, numero: str, xml_sha256: str): ...

class RepositorioEnvios(Protocol):
    """Transactional outbox: unique (tenant, RUC, document), frozen signed bytes and hashes.

    Persist before send; prohibit reusing a number with different bytes. Persist each
    attempt and ticket. Timeout -> uncertain -> reconcile ticket; no blind new send.
    """
    def preparar(self, tenant_id: int, nombre: str, xml_firmado: bytes, hash_xml: str): ...
    def registrar_intento(self, envio_id: int, *, resultado: str, ticket: str | None): ...

class ClienteSunat(Protocol):
    def enviar(self, tenant_id: int, nombre: str, xml_firmado: bytes): ...
    def consultar(self, tenant_id: int, ticket: str): ...

def empaquetar(nombre: str, xml_firmado: bytes):
    """Deterministic official request envelope (does not imply signature validity)."""
    if not re.fullmatch(r'[0-9]{11}-09-T[A-Z0-9]{3}-[1-9][0-9]{0,7}\.xml',nombre):
        raise ValueError('Nombre de archivo GRE inválido')
    buf=BytesIO()
    with ZipFile(buf,'w',compression=ZIP_DEFLATED) as z:
        entry=ZipInfo(nombre,date_time=(1980,1,1,0,0,0)); entry.compress_type=ZIP_DEFLATED
        z.writestr(entry,xml_firmado)
    data=buf.getvalue()
    return {'archivo': {'nomArchivo': nombre[:-4]+'.zip','arcGreZip':base64.b64encode(data).decode('ascii'),
                        'hashZip':hashlib.sha256(data).hexdigest()}}

class ClienteSunatRealBloqueado:
    def enviar(self,*args,**kwargs):
        raise RuntimeError('Adaptador real deshabilitado: requiere firma, credenciales, outbox y CDR confiable')
    def consultar(self,*args,**kwargs):
        raise RuntimeError('Consulta real deshabilitada')

@dataclass(frozen=True)
class ResultadoSimulado:
    ticket: str
    estado: str
    simulado: bool = True
    aceptacion_sunat: bool = False

class ClienteSunatSimulado:
    """In-memory fixture only; cannot create ACCEPTED or a CDR."""
    def __init__(self):
        self._envios={}
    def enviar(self,tenant_id,nombre,xml_firmado):
        key=(tenant_id,nombre); digest=hashlib.sha256(xml_firmado).hexdigest()
        if key in self._envios and self._envios[key]!=digest:
            raise ValueError('Número repetido con contenido diferente')
        self._envios[key]=digest
        return ResultadoSimulado('SIM-'+hashlib.sha256(f'{tenant_id}:{nombre}:{digest}'.encode()).hexdigest(),'PENDIENTE_SIMULADO')
    def consultar(self,tenant_id,ticket):
        valid=any(t==tenant_id and 'SIM-'+hashlib.sha256(f'{t}:{n}:{h}'.encode()).hexdigest()==ticket for (t,n),h in self._envios.items())
        if not valid:
            raise ValueError('Ticket simulado no pertenece al tenant')
        return ResultadoSimulado(ticket,'PENDIENTE_SIMULADO')
