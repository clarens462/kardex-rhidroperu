"""Bounded CDR parsing only. Parsing or response code zero NEVER establishes trust."""
from dataclasses import dataclass,field
from io import BytesIO
from pathlib import PurePosixPath
from zipfile import ZipFile,BadZipFile
from lxml import etree as E

class ErrorCdr(ValueError): pass

@dataclass(frozen=True)
class VistaCdrNoConfiable:
    codigo: str
    documento: str
    confiable: bool=field(default=False,init=False)
    aceptacion_sunat: bool=field(default=False,init=False)

def inspeccionar_cdr(cdr_zip):
    if not isinstance(cdr_zip,bytes) or len(cdr_zip)>5_000_000: raise ErrorCdr('CDR demasiado grande')
    try:
        with ZipFile(BytesIO(cdr_zip)) as z:
            entries=z.infolist()
            if len(entries)!=1: raise ErrorCdr('CDR requiere un único XML')
            entry=entries[0]; name=PurePosixPath(entry.filename)
            if name.name!=entry.filename or '\\' in entry.filename or not entry.filename.lower().endswith('.xml') or entry.flag_bits&1:
                raise ErrorCdr('Entrada ZIP no admitida')
            if entry.file_size>5_000_000 or entry.file_size>max(1,entry.compress_size)*200:
                raise ErrorCdr('CDR expandida demasiado grande')
            xml=z.read(entry)
        root=E.fromstring(xml,E.XMLParser(resolve_entities=False,load_dtd=False,no_network=True))
        if root.getroottree().docinfo.doctype or any(isinstance(n,E._Entity) for n in root.iter()): raise ErrorCdr('DTD/entidades no admitidos')
        ns={'ar':'urn:oasis:names:specification:ubl:schema:xsd:ApplicationResponse-2',
            'cac':'urn:oasis:names:specification:ubl:schema:xsd:CommonAggregateComponents-2',
            'cbc':'urn:oasis:names:specification:ubl:schema:xsd:CommonBasicComponents-2'}
        if root.tag!=f'{{{ns["ar"]}}}ApplicationResponse': raise ErrorCdr('Raíz CDR inválida')
        responses=root.findall('cac:DocumentResponse',ns)
        if len(responses)!=1: raise ErrorCdr('CDR ambigua')
        code=responses[0].findall('cac:Response/cbc:ResponseCode',ns)
        doc=responses[0].findall('cac:DocumentReference/cbc:ID',ns)
        if len(code)!=1 or len(doc)!=1 or not code[0].text or not doc[0].text: raise ErrorCdr('CDR incompleta')
        return VistaCdrNoConfiable(code[0].text,doc[0].text)
    except (BadZipFile,E.XMLSyntaxError,RuntimeError,ValueError) as exc:
        if isinstance(exc,ErrorCdr): raise
        raise ErrorCdr('CDR inválida') from None

def exigir_confianza_sunat(*args,**kwargs):
    raise ErrorCdr('Falta verificador criptográfico CDR y ancla SUNAT; emisión/aceptación bloqueadas')
