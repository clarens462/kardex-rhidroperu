"""Technical states are local, not SUNAT document statuses."""
from dataclasses import dataclass,field
from enum import StrEnum
from typing import Protocol
import re
from app.services.gre_catalogos import ruc_valido

class ErrorConector(ValueError):pass
class Conflicto(ErrorConector):pass
class NoEncontrado(ErrorConector):pass
class NoAutorizado(ErrorConector):pass

class Estado(StrEnum):
 PREPARADA='PREPARADA'
 PENDIENTE_ENVIO='PENDIENTE_ENVIO'
 ENVIADA_CON_TICKET='ENVIADA_CON_TICKET'
 EN_PROCESAMIENTO='EN_PROCESAMIENTO'
 RESULTADO_VERIFICADO='RESULTADO_VERIFICADO'  # Reserved, unreachable until a trusted verifier exists.
 ERROR_VALIDACION='ERROR_VALIDACION'
 ERROR_TRANSPORTE='ERROR_TRANSPORTE'
 RESULTADO_DESCONOCIDO='RESULTADO_DESCONOCIDO'
 RECHAZADA='RECHAZADA'  # Not inferred from HTTP or REST99.

@dataclass(frozen=True)
class Identidad:
 tenant_id:int
 empresa_id:int
 guia_id:int
 actor_id:int
 ruc:str
 serie:str
 correlativo:int
 def __post_init__(self):
  if any(type(v) is not int or v<=0 for v in (self.tenant_id,self.empresa_id,self.guia_id,self.actor_id,self.correlativo)):
   raise ErrorConector('Identidad interna inválida')
  if not isinstance(self.ruc,str) or not re.fullmatch('[0-9]{11}',self.ruc) or not ruc_valido(self.ruc):raise ErrorConector('RUC inválido')
  if not isinstance(self.serie,str) or not re.fullmatch('T[A-Z0-9]{3}',self.serie) or self.correlativo>99999999:raise ErrorConector('Numeración GRE09 inválida')
 @property
 def ambito(self):return self.tenant_id,self.empresa_id,self.ruc
 @property
 def documento(self):return f'{self.serie}-{self.correlativo}'
 @property
 def nombre(self):return f'{self.ruc}-09-{self.documento}.xml'

class Autorizador(Protocol):
 def exigir(self,identidad:Identidad,capacidad:str)->None:...

class Credenciales(Protocol):
 def revision(self,identidad:Identidad)->str:...
 def cargar(self,identidad:Identidad,revision:str):...

class Tokens(Protocol):
 def obtener(self,identidad:Identidad):...
 def invalidar(self,identidad:Identidad)->None:...

class RepositorioOutbox(Protocol):
 def preparar(self,identidad,paquete,operacion):...
 def obtener(self,identidad,envio_id):...
 def pendiente(self,identidad,envio_id):...
 def reclamar(self,identidad,envio_id,tipo):...
 def error_autenticacion(self,identidad,envio_id,status):...
 def finalizar(self,identidad,envio_id,reclamo,estado,*,issue,recibo=None,cdr=None):...
 def recuperar(self,identidad,envio_id):...

class AuditoriaOutbox(Protocol):
 """Adapter must insert the event atomically with each outbox state change."""
 def eventos(self,identidad,envio_id):...

@dataclass(frozen=True)
class InformeCdr:
 codigo_observado:str
 documento:str
 sha256:str
 correlacion_local:bool
 confiable_sunat:bool=field(default=False,init=False)
 aceptacion_sunat:bool=field(default=False,init=False)

@dataclass(frozen=True)
class EvidenciaCdrOffline:
 """Local evidence stages; none establishes official provenance or authenticity."""
 ticket:str
 documento:str
 sha256:str
 respuesta_recibida:bool=field(default=True,init=False)
 correlacion_local:bool=field(default=True,init=False)
 integridad_local:bool=field(default=True,init=False)
 origen:str=field(default='SIMULADOR_LOCAL',init=False)
 origen_sunat_verificado:bool=field(default=False,init=False)
 autenticidad_verificada:bool=field(default=False,init=False)
 confiable_sunat:bool=field(default=False,init=False)
 aceptacion_sunat:bool=field(default=False,init=False)
 resultado_tributario:str=field(default='NO_DETERMINADO',init=False)
 estado:str=field(default='CDR_NO_CONFIABLE',init=False)
