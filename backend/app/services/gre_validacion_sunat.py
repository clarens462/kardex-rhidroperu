"""Separate official contracts from OASIS. Absence/unsupported engines fail closed.

Pinned spreadsheet checks cover catalogue membership only, not all XSL/REST rules.
No result from this offline module can enable production emission or acceptance.
"""
from dataclasses import dataclass,field
from pathlib import Path
import hashlib,json
from urllib.parse import urlsplit
from urllib.request import url2pathname
from lxml import etree as E
import openpyxl
from app.services.gre_xml import validar_xsd,NS

RULES_SHA='f328721b1c530669598ed907a1e4b47004468375dd872959580bbd8c466fa066'
class ErrorContratoOficial(ValueError): pass

def catalogos_publicados(workbook):
    if hashlib.sha256(Path(workbook).read_bytes()).hexdigest()!=RULES_SHA:
        raise ErrorContratoOficial('Reglas SUNAT sin hash de versión verificado')
    book=openpyxl.load_workbook(workbook,read_only=True,data_only=True)
    try:
        # The pinned edition contains its catalogue table as the fourth sheet.
        result={}; group=None
        for row in book.worksheets[3].values:
            if str(row[0]).strip()=='No.':
                group=str(row[1]).zfill(2); result.setdefault(group,set()); continue
            value=row[0]
            if group and value is not None and row[1] is not None and str(value) not in ('Catálogo','Código'):
                code=str(value).zfill(2) if isinstance(value,int) else str(value)
                if len(code)<=4: result[group].add(code)
        return result
    finally: book.close()

@dataclass(frozen=True)
class ResultadoValidacionSunat:
    catalogos: str
    xsd: str
    xsl: str
    bloqueos: tuple[str,...]
    estado: str=field(default='PARCIAL',init=False)
    apto_emision: bool=field(default=False,init=False)

def verificar_bundle(directory):
    directory=Path(directory).resolve()
    manifest=directory/'MANIFEST.json'
    if not manifest.exists(): return None
    info=json.loads(manifest.read_text(encoding='utf-8'))
    if info.get('procedencia') not in ('SUNAT_HTTPS_VERIFICADA','SUNAT_MANUAL_REVISADA'):
        raise ErrorContratoOficial('Procedencia oficial no acreditada')
    hashes=info.get('archivos',{})
    if not hashes: raise ErrorContratoOficial('Bundle sin hashes')
    for name,digest in hashes.items():
        path=(directory/name).resolve()
        if not path.is_relative_to(directory) or not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest()!=digest:
            raise ErrorContratoOficial('Bundle oficial alterado o incompleto')
    actual={p.relative_to(directory).as_posix() for p in directory.rglob('*') if p.is_file() and p.name!='MANIFEST.json'}
    if actual!=set(hashes): raise ErrorContratoOficial('Archivos no inventariados en bundle oficial')
    for name in ('xsd_remitente','xsl_remitente'):
        if info.get(name) and info[name] not in hashes: raise ErrorContratoOficial('Contrato no inventariado')
    return info

def ejecutar_xsl_local(xml,path,bundle_root):
    """Restricted XSLT 1.0 only; never pretend lxml supports Saxon/Java extensions."""
    bundle_root=Path(bundle_root).resolve()
    class Resolver(E.Resolver):
        def resolve(self,url,pubid,context):
            parsed=urlsplit(url)
            if Path(url).is_absolute() and not url.startswith('file:'):
                candidate=Path(url).resolve()
            else:
                if parsed.scheme not in ('','file') or parsed.netloc: raise ErrorContratoOficial('Recurso externo XSL prohibido')
                candidate=Path(url2pathname(parsed.path) if parsed.scheme=='file' else url).resolve()
            if not candidate.is_relative_to(bundle_root): raise ErrorContratoOficial('Recurso fuera del bundle')
            return self.resolve_filename(str(candidate),context)
    parser=E.XMLParser(resolve_entities=False,no_network=True,load_dtd=False)
    parser.resolvers.add(Resolver())
    tree=E.parse(str(Path(path).resolve()),parser)
    if tree.docinfo.doctype or tree.getroot().get('version')!='1.0':
        raise ErrorContratoOficial('Motor XSL requerido no soportado; no se ejecutó')
    # Extension functions/Java are not provided. A failure is explicit and never PASS.
    transform=E.XSLT(tree,access_control=E.XSLTAccessControl(read_file=True,read_network=False,write_file=False,write_network=False,create_dir=False))
    source=E.fromstring(xml,parser)
    if source.getroottree().docinfo.doctype: raise ErrorContratoOficial('DTD XML prohibido')
    result=transform(source)
    if transform.error_log: raise ErrorContratoOficial('XSL produjo mensajes; revisar resultado')
    # Official success semantics must be reviewed from the actual supplied stylesheet.
    return bytes(result)

def validar_sunat_disponible(xml,*,reglas_workbook,bundle=None):
    parser=E.XMLParser(resolve_entities=False,no_network=True,load_dtd=False)
    root=E.fromstring(xml,parser)
    if root.getroottree().docinfo.doctype: raise ErrorContratoOficial('DTD XML prohibido')
    if root.tag!=f'{{{NS["da"]}}}DespatchAdvice' or root.findtext('cbc:DespatchAdviceTypeCode',namespaces=NS)!='09':
        raise ErrorContratoOficial('Se requiere GRE Remitente tipo 09')
    catalogs=catalogos_publicados(reglas_workbook)
    checks=[('cbc:DespatchAdviceTypeCode','01'),('cac:Shipment/cbc:HandlingCode','20'),
            ('cac:Shipment/cac:ShipmentStage/cbc:TransportModeCode','18')]
    for path,code in checks:
        values=root.findall(path,NS)
        if len(values)!=1 or values[0].text not in catalogs.get(code,set()):
            raise ErrorContratoOficial('Código tributario obligatorio fuera de catálogo oficial')
    # Catalogue 06 applies only where the official rules require @schemeID (rules 8, 15, 17, 19, 42 and driver 53);
    # cac:Signature/cac:SignatoryParty carries the signer RUC without schemeID and is outside this rule.
    holders=['cac:DespatchSupplierParty/cac:Party','cac:DeliveryCustomerParty/cac:Party','cac:SellerSupplierParty/cac:Party',
             'cac:BuyerCustomerParty/cac:Party','cac:Shipment/cac:ShipmentStage/cac:CarrierParty']
    ids=[i for h in holders for i in root.findall(h+'/cac:PartyIdentification/cbc:ID',NS)]
    ids+=root.findall('cac:Shipment/cac:ShipmentStage/cac:DriverPerson/cbc:ID',NS)
    for item in ids:
        if item.get('schemeID') not in catalogs.get('06',set()): raise ErrorContratoOficial('Tipo de documento fuera de catálogo 06')
    for item in root.findall('cac:AdditionalDocumentReference/cbc:DocumentTypeCode',NS):
        if item.text not in catalogs.get('61',set()): raise ErrorContratoOficial('Documento fuera de catálogo 61')
    blocks=['Catálogo territorial/unidades requiere evidencia oficial; no se certifica el provisional',
            'Reglas REST y confianza SUNAT no verificadas offline']
    xsd=xsl='NO_DISPONIBLE'
    info=verificar_bundle(bundle) if bundle else None
    if info and info.get('xsd_remitente'):
        validar_xsd(xml,Path(bundle)/info['xsd_remitente']); xsd='PASS_XSD_SUNAT'
    else: blocks.append('Falta XSD GRE SUNAT oficial')
    if info and info.get('xsl_remitente'):
        try:
            ejecutar_xsl_local(xml,Path(bundle)/info['xsl_remitente'],bundle)
            xsl='EJECUTADA_RESULTADO_PENDIENTE_INTERPRETACION_OFICIAL'
            blocks.append('Debe confirmarse la semántica de éxito de la XSL oficial suministrada')
        except (ErrorContratoOficial,E.XSLTError,E.XMLSyntaxError):
            xsl='BLOQUEADA_MOTOR_O_REGLAS'; blocks.append('XSL requiere revisión de motor/dependencias/resultado')
    else: blocks.append('Falta XSL GRE SUNAT oficial')
    return ResultadoValidacionSunat('PASS_SUBCONJUNTO_CATALOGOS_OFICIALES',xsd,xsl,tuple(blocks))
