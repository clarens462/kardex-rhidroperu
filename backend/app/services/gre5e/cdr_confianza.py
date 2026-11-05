"""Fail-closed CDR trust gate. No official anchor/profile is registered, so every CDR stays NO_CONFIABLE.

Registering an anchor is a reviewed code change after authorized B2B evidence, never runtime config.
A caller-supplied verifier is NOT invoked: its answer cannot upgrade local evidence.
"""
from dataclasses import dataclass,field,fields
from app.services.gre_cdr_offline import ErrorCdr,exigir_confianza_sunat
from .contracts import EvidenciaCdrOffline

ANCLAS_OFICIALES=()

@dataclass(frozen=True)
class DictamenCdr:
 motivo:str
 estado:str=field(default='CDR_NO_CONFIABLE',init=False)
 confiable_sunat:bool=field(default=False,init=False)
 aceptacion_sunat:bool=field(default=False,init=False)
 resultado_tributario:str=field(default='NO_DETERMINADO',init=False)

def _sin_alterar(evidencia):
 # Frozen dataclasses can still be forced with object.__setattr__; defaults must match exactly.
 for f in fields(EvidenciaCdrOffline):
  if not f.init and getattr(evidencia,f.name)!=f.default:raise ErrorCdr('Evidencia CDR alterada')

def dictaminar(evidencia,verificador=None)->DictamenCdr:
 if type(evidencia) is not EvidenciaCdrOffline:raise ErrorCdr('Evidencia CDR no reconocida')
 _sin_alterar(evidencia)
 if verificador is not None:return DictamenCdr('VERIFICADOR_NO_REGISTRADO')
 if not ANCLAS_OFICIALES:return DictamenCdr('SIN_ANCLA_OFICIAL')
 raise ErrorCdr('Verificación oficial no implementada')

def exigir_aceptacion(dictamen):
 """Single exit for any future acceptance hook; currently always raises."""
 exigir_confianza_sunat(dictamen)
