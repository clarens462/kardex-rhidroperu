"""Environment material for OFFLINE GRE preparation. Fails closed when absent; SYNTHETIC signing only in this phase.

KARDEX_GRE_PREPARACION_DIR points to a folder OUTSIDE the repository holding config.json:
  {"modo": "SINTETICO",
   "bundle": "<subfolder with the verified SUNAT XSD bundle and its MANIFEST.json>",
   "aprobaciones_unidades": [{"tenant_id":1,"producto_id":1,"unidad_original":"BOL","codigo_sunat":"BG","referencia_revision":"..."}],
   "firmas": {"<RUC>": {"perfil": "DEMO_NO_PRODUCTIVO", "p12": "<file>", "clave": "<file>"}}}
Only RUCs listed under "firmas" can be signed, and only with a self-signed certificate whose CN carries "SINTETICO":
a real certificate or an unlisted (e.g. real) RUC is refused. A production custody provider replaces this module.
"""
from dataclasses import dataclass
from pathlib import Path
import json,os
from cryptography import x509
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.serialization import pkcs12
from cryptography.x509.oid import NameOID
from app.services.gre_firma import FirmadorOffline
from app.services.gre_validacion_sunat import verificar_bundle
from app.services.gre5c.catalogues import AprobacionPresentacion
from .contracts import ErrorConector

ENV='KARDEX_GRE_PREPARACION_DIR'

@dataclass(frozen=True)
class MaterialPreparacion:
 bundle:Path
 aprobaciones:tuple
 _base:Path
 _firmas:dict
 def __repr__(self):return 'MaterialPreparacion(<redacted>)'
 def firmante(self,*,tenant_id,ruc,ahora):
  entry=self._firmas.get(ruc)
  if not isinstance(entry,dict):raise ErrorConector('FIRMA_NO_DISPONIBLE_PARA_EL_RUC')
  if entry.get('perfil')!='DEMO_NO_PRODUCTIVO':raise ErrorConector('SOLO_PERFIL_DEMO_NO_PRODUCTIVO_EN_ESTA_FASE')
  p12=self._archivo(entry.get('p12')).read_bytes();clave=self._archivo(entry.get('clave')).read_bytes().strip()
  try:_,cert,_=pkcs12.load_key_and_certificates(p12,clave)
  except Exception:raise ErrorConector('FIRMA_NO_DISPONIBLE_PARA_EL_RUC') from None
  cn=[a.value for a in cert.subject.get_attributes_for_oid(NameOID.COMMON_NAME)]
  if cert.subject!=cert.issuer or not any('SINTETICO' in v.upper() for v in cn):raise ErrorConector('SOLO_CERTIFICADOS_SINTETICOS_EN_ESTA_FASE')
  return FirmadorOffline.desde_pkcs12(p12,clave,tenant_id=tenant_id,ruc=ruc,ahora=ahora),cert.public_bytes(serialization.Encoding.PEM)
 def _archivo(self,name):
  path=(self._base/str(name or '')).resolve()
  if not path.is_relative_to(self._base) or not path.is_file():raise ErrorConector('FIRMA_NO_DISPONIBLE_PARA_EL_RUC')
  return path

def cargar():
 base=os.environ.get(ENV)
 if not base:raise ErrorConector('PREPARACION_GRE_NO_CONFIGURADA')
 base=Path(base).resolve()
 try:config=json.loads((base/'config.json').read_text(encoding='utf-8'))
 except Exception:raise ErrorConector('PREPARACION_GRE_NO_CONFIGURADA') from None
 if config.get('modo')!='SINTETICO':raise ErrorConector('SOLO_MODO_SINTETICO_EN_ESTA_FASE')
 bundle=(base/str(config.get('bundle',''))).resolve()
 try:info=verificar_bundle(bundle) if bundle.is_relative_to(base) else None
 except Exception:info=None
 if not info or not info.get('xsd_remitente'):raise ErrorConector('BUNDLE_XSD_SUNAT_NO_VERIFICADO')
 try:aprobaciones=tuple(AprobacionPresentacion(**a) for a in config.get('aprobaciones_unidades',[]))
 except TypeError:raise ErrorConector('APROBACIONES_DE_UNIDAD_INVALIDAS') from None
 firmas=config.get('firmas',{})
 if not isinstance(firmas,dict):raise ErrorConector('PREPARACION_GRE_NO_CONFIGURADA')
 return MaterialPreparacion(bundle,aprobaciones,base,firmas)
