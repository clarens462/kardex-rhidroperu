"""Pinned official snapshots and explicit quantity-preserving unit mappings."""
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType
import hashlib,json,re,unicodedata
from app.services.gre_xml import CatalogosXml

BUNDLE_SHA256='02db30d7508a67adfdc64cf1b0e3c871ea05e6d93fd2537e92c532a549ab8e8a'
class ErrorCatalogo(ValueError):pass
def freeze(value):
 if isinstance(value,dict):return MappingProxyType({k:freeze(v) for k,v in value.items()})
 if isinstance(value,list):return tuple(freeze(v) for v in value)
 return value
def norm(value):
 if not isinstance(value,str):raise ErrorCatalogo('Nombre geográfico inválido')
 return ''.join(c for c in unicodedata.normalize('NFKD',value.strip().upper()) if not unicodedata.combining(c))
@dataclass(frozen=True)
class AprobacionPresentacion:
 tenant_id:int
 producto_id:int
 unidad_original:str
 codigo_sunat:str
 referencia_revision:str
 version:str='KARDEX_SUNAT03_MAP_V1'
 semantica:str='MISMA_CANTIDAD_SIN_CONVERSION'

class Catalogos5C:
 def __init__(self,directory=None):
  directory=Path(directory or Path(__file__).parent/'data').resolve()
  raw=(directory/'MANIFEST.json').read_bytes()
  if hashlib.sha256(raw).hexdigest()!=BUNDLE_SHA256:raise ErrorCatalogo('Manifest de catálogos alterado/no revisado')
  self.manifest=json.loads(raw);records={}
  for name,digest in self.manifest['files'].items():
   path=(directory/name).resolve()
   if not path.is_relative_to(directory) or not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest()!=digest:raise ErrorCatalogo('Datos oficiales/derivados alterados: '+name)
   records[name]=json.loads(path.read_text(encoding='utf-8'))
  records=freeze(records)
  self.unidades=records['catalogo_03.json'];self.sunat_ubigeos=records['catalogo_13.json']
  self.ubigeos=records['ubigeos_inei.json'];self.config=records['equivalencias.json']
  self.reglas=MappingProxyType({r['fila']:r for r in records['reglas_remitente.json']})
 def unidad(self,original,*,tenant_id,producto_id,aprobaciones=()):
  if not isinstance(original,str) or type(tenant_id) is not int or tenant_id<=0 or type(producto_id) is not int or producto_id<=0:raise ErrorCatalogo('Contexto/unidad inválidos')
  code=original.strip().upper()
  if code in self.config['servicios_prohibidos']:raise ErrorCatalogo('Servicios fuera del perfil GRE de bienes')
  direct=self.config['aliases_directos'].get(code)
  if direct:
   if direct not in self.unidades:raise ErrorCatalogo('Equivalencia ausente del catálogo oficial')
   return direct
  matches=[a for a in aprobaciones if a.tenant_id==tenant_id and a.producto_id==producto_id and a.unidad_original==original]
  if len(matches)!=1:raise ErrorCatalogo('Unidad desconocida/presentación sin una revisión inequívoca por producto y tenant')
  approved=matches[0]
  if not approved.referencia_revision.strip() or approved.version!=self.config['version'] or approved.semantica!='MISMA_CANTIDAD_SIN_CONVERSION':raise ErrorCatalogo('Revisión incompleta o conversión no autorizada')
  allowed=self.config['revision_producto'].get(code,[])
  if approved.codigo_sunat not in allowed or approved.codigo_sunat not in self.unidades:raise ErrorCatalogo('Equivalencia de presentación no sustentada')
  return approved.codigo_sunat
 def ubicacion(self,codigo,*,departamento=None,provincia=None,distrito=None,exigir_sunat=True):
  if not isinstance(codigo,str) or not re.fullmatch('[0-9]{6}',codigo):raise ErrorCatalogo('Ubigeo debe ser texto de seis dígitos; no se infiere ni rellena')
  row=self.ubigeos.get(codigo)
  if row is None:raise ErrorCatalogo('Código no confirmado en directorio INEI 14/10/2026; requiere revisión humana')
  for field,value in [('departamento',departamento),('provincia',provincia),('distrito',distrito)]:
   if value is not None and norm(value)!=norm(row[field]):raise ErrorCatalogo('Código/nombre geográfico discordante: '+field)
  if exigir_sunat and codigo not in self.sunat_ubigeos:raise ErrorCatalogo('INEI válido, pero no confirmado por snapshot SFS 2.5; no implica rechazo actual SUNAT')
  return dict(ubigeo=codigo,**row)
 def buscar_nombre(self,distrito):
  """Human-review candidates only; a name match never chooses a code automatically."""
  return [dict(ubigeo=code,**row) for code,row in self.ubigeos.items() if norm(row['distrito'])==norm(distrito)]
 def para_xml(self):
  return CatalogosXml(frozenset(set(self.ubigeos)&set(self.sunat_ubigeos)),frozenset(set(self.unidades)-set(self.config['servicios_prohibidos'])),
   'SUNAT_SFS_2.5_20260925+INEI_20261014',BUNDLE_SHA256,True)

def preparar_bienes(bienes,catalogos,*,tenant_id,aprobaciones=()):
 result=[]
 for b in bienes:
  if b.get('tenant_id')!=tenant_id:raise ErrorCatalogo('Bien ajeno al tenant')
  code=catalogos.unidad(b.get('unidad_kardex'),tenant_id=tenant_id,producto_id=b.get('producto_id'),aprobaciones=aprobaciones)
  result.append(dict(tenant_id=tenant_id,codigo=b['codigo'],descripcion=b['descripcion'],cantidad=b['cantidad'],unidad_sunat=code))
 return result
