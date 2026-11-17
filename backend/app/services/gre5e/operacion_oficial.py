"""Trusted operator configuration for REAL SUNAT traffic. Absent by default: then nothing official exists.

KARDEX_GRE_OFICIAL_CONFIG names a JSON file OUTSIDE the repository, written by the owner/operator (never by the browser):
  {"tenant_id": 1, "empresa_id": 1,
   "habilitacion": {"ruc": "...", "modo": "SOLO_TOKEN"|"EMISION", "perfil_token": "STANDARD_FORM"|"GRE_MANUAL_LITERAL",
                    "aprobado_por": "...", "aprobado_en": "ISO8601+zona", "valido_hasta": "ISO8601+zona", "referencia": "...",
                    "representacion_hashzip": "hex"|"base64"},
   "referencia_perfil_confirmado": "...", "referencia_custodia": "...", "referencia_identidad_emisor": "...",
   "anclas_emisor": ["ca_emisora.pem"],                          (CA that issued the emitter's signing certificate)
   "politica_cdr": {"referencia": "...", "anclas": ["sunat_cdr_ca.pem"], "clasificacion": [["2335", "RECHAZADA"]]},
   "guias_autorizadas": [123]}                                    (EMISION only: the exact guides the owner authorized)
PEM paths are relative to the file's folder. Credentials and the signing PKCS#12 come only from the KXBK2 custody
(secretos_proveedor_v2, entorno PRODUCCION); nothing secret is read from this file, logged or returned.
"""
from dataclasses import dataclass
from pathlib import Path
import json,os,re
from .contracts import ErrorConector
from .persistencia_oficial import PoliticaCdr
from .sunat_real import ClienteSunatGre,ConfiguracionConexionOficial,TransporteHttpsSunat,habilitacion_desde_json

ENV='KARDEX_GRE_OFICIAL_CONFIG'
REPOSITORIO=Path(__file__).resolve().parents[4]


@dataclass(frozen=True)
class ConfiguracionOficial:
 conexion:ConfiguracionConexionOficial
 politica:PoliticaCdr|None
 anclas_emisor:tuple
 guias_autorizadas:frozenset
 def __repr__(self):return f'ConfiguracionOficial(ruc={self.conexion.habilitacion.ruc},modo={self.conexion.habilitacion.modo})'
 @property
 def habilitacion(self):return self.conexion.habilitacion
 @property
 def ambito(self):return self.conexion.tenant_id,self.conexion.empresa_id,self.habilitacion.ruc
 def autoriza_emision(self,identidad):
  """The single gate for an official row: this scope, EMISION in force, a CDR policy and the guide explicitly listed."""
  from datetime import datetime,timezone
  if identidad.ambito!=self.ambito or self.politica is None or identidad.guia_id not in self.guias_autorizadas:return False
  try:self.habilitacion.exigir(identidad.ruc,'EMISION',datetime.now(timezone.utc))
  except ErrorConector:return False
  return True


def _pems(base,nombres,campo):
 if not isinstance(nombres,list) or not 1<=len(nombres)<=10:raise ErrorConector(f'CONFIGURACION_OFICIAL_{campo}_INVALIDA')
 out=[]
 for n in nombres:
  p=(base/str(n)).resolve()
  if not p.is_relative_to(base) or not p.is_file():raise ErrorConector(f'CONFIGURACION_OFICIAL_{campo}_INVALIDA')
  out.append(p.read_bytes())
 return tuple(out)


def cargar(ruta=None):
 """None when not configured (the normal state). Any malformed or unsafe file fails closed."""
 ruta=ruta or os.environ.get(ENV,'').strip()
 from .demo import exigir_no_demo
 if ruta:exigir_no_demo('CONFIGURACION_OFICIAL')   # a DEMO server never loads the owner's official configuration
 if not ruta:return None
 p=Path(ruta).resolve()
 if p.is_relative_to(REPOSITORIO):raise ErrorConector('CONFIGURACION_OFICIAL_DENTRO_DEL_REPOSITORIO')
 try:data=json.loads(p.read_text(encoding='utf-8'))
 except (OSError,ValueError):raise ErrorConector('CONFIGURACION_OFICIAL_ILEGIBLE') from None
 if not isinstance(data,dict):raise ErrorConector('CONFIGURACION_OFICIAL_ILEGIBLE')
 base=p.parent
 conexion=ConfiguracionConexionOficial(tenant_id=data.get('tenant_id'),empresa_id=data.get('empresa_id'),
  habilitacion=habilitacion_desde_json(data.get('habilitacion') or {}),referencia_perfil_confirmado=data.get('referencia_perfil_confirmado'),
  referencia_custodia=data.get('referencia_custodia'),referencia_identidad_emisor=data.get('referencia_identidad_emisor'))
 politica=None;anclas=();guias=frozenset()
 if conexion.habilitacion.modo=='EMISION':
  anclas=_pems(base,data.get('anclas_emisor'),'ANCLAS_EMISOR')
  pc=data.get('politica_cdr')
  if not isinstance(pc,dict):raise ErrorConector('CONFIGURACION_OFICIAL_SIN_POLITICA_CDR')
  politica=PoliticaCdr(conexion.tenant_id,conexion.empresa_id,conexion.habilitacion.ruc,str(pc.get('referencia') or ''),
   _pems(base,pc.get('anclas'),'ANCLAS_CDR'),tuple(tuple(x) for x in pc.get('clasificacion') or ()))
  g=data.get('guias_autorizadas')
  if not isinstance(g,list) or not g or any(type(x) is not int or x<=0 for x in g):raise ErrorConector('CONFIGURACION_OFICIAL_SIN_GUIAS_AUTORIZADAS')
  guias=frozenset(g)
 return ConfiguracionOficial(conexion,politica,anclas,guias)


def _custodia():
 from .demo import exigir_no_demo
 exigir_no_demo('CUSTODIA')
 from .credenciales import CustodioCredenciales
 from .secretos_proveedor_v2 import proveedor_de_instalacion_v2
 proveedor=proveedor_de_instalacion_v2()
 if proveedor is None:raise ErrorConector('CUSTODIA_GRE_NO_CONFIGURADA')
 if getattr(proveedor,'entorno',None)!='PRODUCCION':raise ErrorConector('ENSAYO_NO_ES_UN_AMBIENTE_SUNAT')
 return proveedor,CustodioCredenciales(proveedor)


def firmante_oficial(configuracion,identidad,ahora):
 """Productive signer from custody: CA-issued certificate of this RUC, chained to the configured emitter CA."""
 from .firma_real import cargar_firmante_productivo
 if not configuracion.autoriza_emision(identidad):raise ErrorConector('EMISION_OFICIAL_NO_AUTORIZADA_PARA_ESTA_GUIA')
 proveedor,_=_custodia()
 certificado=proveedor.leer_certificado(proveedor.vigente(identidad.tenant_id,identidad.empresa_id,identidad.ruc).referencia)
 return cargar_firmante_productivo(certificado.pkcs12,certificado.clave,ruc=identidad.ruc,tenant_id=identidad.tenant_id,
  anclas_ca_pem=configuracion.anclas_emisor,ahora=ahora)


def cliente_oficial(configuracion,identidad):
 """Productive client over the real SUNAT hosts, gated per call by the Habilitacion (SOLO_TOKEN or EMISION)."""
 from .secretos_proveedor_v2 import credenciales_para_conexion_oficial
 if identidad.ambito!=configuracion.ambito:raise ErrorConector('CONFIGURACION_OFICIAL_DE_OTRO_AMBITO')
 proveedor,custodio=_custodia()
 transporte=TransporteHttpsSunat(configuracion_oficial=configuracion.conexion)
 return ClienteSunatGre(transporte,configuracion.habilitacion,credenciales_para_conexion_oficial(identidad,custodio,proveedor))


def valida_referencia(texto):
 return isinstance(texto,str) and bool(re.fullmatch(r'[A-Za-z0-9 ._:/#-]{3,200}',texto))
