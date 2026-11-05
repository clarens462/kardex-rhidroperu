"""Company-bound custody facade for a FUTURE secret manager. Inert: no env/settings/file/network reads.

Implements contracts.Credenciales. The manager only ever receives a non-secret reference
(tenant, empresa, RUC, revision); secrets are returned in memory and never cached here.
"""
from dataclasses import dataclass
from enum import StrEnum
from threading import RLock
from typing import Protocol
import re
from app.services.gre_cliente_offline import CredencialesMemoria
from .contracts import ErrorConector,Identidad

REVISION='[A-Za-z0-9_.-]{1,64}'

class EstadoRevision(StrEnum):
 ACTIVA='ACTIVA'
 REVOCADA='REVOCADA'

@dataclass(frozen=True)
class Referencia:
 """Non-secret locator; safe to audit."""
 tenant_id:int
 empresa_id:int
 ruc:str
 revision:str

@dataclass(frozen=True)
class MetadatosRevision:
 referencia:Referencia
 estado:EstadoRevision

class GestorSecretos(Protocol):
 """Vault/HSM adapter, approved separately. Must reject obsolete or revoked revisions atomically."""
 def vigente(self,tenant_id:int,empresa_id:int,ruc:str)->MetadatosRevision:...
 def leer(self,referencia:Referencia)->CredencialesMemoria:...

def _valida(credencial):
 if type(credencial) is not CredencialesMemoria:raise ErrorConector('Credencial con tipo no admitido')
 if not re.fullmatch('[A-Za-z0-9_-]{1,100}',credencial.client_id):raise ErrorConector('Credencial con formato no admitido')
 for value in (credencial.client_secret,credencial.usuario_sol,credencial.clave_sol):
  if not isinstance(value,str) or not re.fullmatch('[\x21-\x7e]{1,200}',value):raise ErrorConector('Credencial con formato no admitido')

class CustodioCredenciales:
 def __init__(self,gestor):
  self._gestor=gestor;self._revocadas=set();self._lock=RLock()
 def __repr__(self):return 'CustodioCredenciales(<redacted>)'
 def _vigente(self,identidad):
  try:meta=self._gestor.vigente(identidad.tenant_id,identidad.empresa_id,identidad.ruc)
  except Exception:raise ErrorConector('Gestor de secretos no disponible') from None
  ref=getattr(meta,'referencia',None)
  if type(meta) is not MetadatosRevision or type(ref) is not Referencia:raise ErrorConector('Metadatos de credencial inválidos')
  if (ref.tenant_id,ref.empresa_id,ref.ruc)!=identidad.ambito:raise ErrorConector('Credencial fuera de ámbito')
  if not isinstance(ref.revision,str) or not re.fullmatch(REVISION,ref.revision):raise ErrorConector('Revisión inválida')
  with self._lock:revocada=ref in self._revocadas
  if meta.estado!=EstadoRevision.ACTIVA or revocada:raise ErrorConector('Credencial revocada o inactiva')
  return ref
 def revision(self,identidad:Identidad)->str:return self._vigente(identidad).revision
 def cargar(self,identidad:Identidad,revision:str):
  ref=self._vigente(identidad)
  if ref.revision!=revision:raise ErrorConector('Revisión obsoleta; rotación en curso')
  try:credencial=self._gestor.leer(ref)
  except Exception:raise ErrorConector('Gestor de secretos no disponible') from None
  _valida(credencial)
  # Re-check after the read: a rotation/revocation racing the read must not leak an old secret.
  if self._vigente(identidad)!=ref:raise ErrorConector('Revisión obsoleta; rotación en curso')
  return credencial
 def revocar(self,identidad:Identidad,revision:str,tokens=None):
  """Local deny takes effect immediately, even if the manager lags; drops this company's cached token."""
  if not isinstance(revision,str) or not re.fullmatch(REVISION,revision):raise ErrorConector('Revisión inválida')
  with self._lock:self._revocadas.add(Referencia(*identidad.ambito,revision))
  if tokens is not None:tokens.invalidar(identidad)
 def rotacion_aplicada(self,identidad:Identidad,tokens):
  """Called after the manager activates a new revision; never touches other companies."""
  tokens.invalidar(identidad)
