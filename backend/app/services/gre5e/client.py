"""Company-bound adapter of the existing simulated-only REST client. No HTTP implementation."""
import re
from dataclasses import dataclass
from app.services.gre_cliente_offline import ClienteContratoOffline,ErrorHttpSunat,ConsultaRecibida
from .contracts import ErrorConector
from .packet import integridad

class ErrorRestOffline(ErrorHttpSunat):
 def __init__(self,status,codigos=()):
  super().__init__(status);self.codigos=tuple(codigos)

@dataclass(frozen=True)
class ConsultaOffline5E(ConsultaRecibida):
 codigos_negocio:tuple=()

class ClienteRestOffline:
 modo='OFFLINE'
 def __init__(self,transporte,tokens):
  if getattr(transporte,'simulado',None) is not True:raise ErrorConector('Transporte real prohibido')
  self._transporte=transporte;self._tokens=tokens
 def _cliente(self,identidad):
  tokens=self._tokens
  transport=self._transporte
  metadata={'codes':()}
  class RespuestasSinSecretos:
   simulado=True
   def solicitar(self,metodo,url,headers,**kwargs):
    response=transport.solicitar(metodo,url,headers,**kwargs)
    if response.status!=200:
     body=response.cuerpo;codes=[]
     if isinstance(body,dict) and isinstance(body.get('errors'),list):
      for item in body['errors'][:100]:
       if not isinstance(item,dict):continue
       value=item.get('codError',item.get('cod'))
       if type(value) in (int,str) and re.fullmatch('[0-9]{1,8}',str(value)):codes.append(str(value))
     # Preserve the predecessor's 401 invalidation before raising the richer sanitized error.
     if response.status==401:tokens.invalidar(identidad)
     raise ErrorRestOffline(response.status,codes)
    if isinstance(response.cuerpo,dict) and response.cuerpo.get('codRespuesta')=='99':
     error=response.cuerpo.get('error');code=error.get('numError') if isinstance(error,dict) else None
     if not isinstance(code,str) or not re.fullmatch('[0-9]{1,8}',code):raise ErrorConector('Respuesta99 sin error contractual')
     metadata['codes']=(code,)
    return response
  class BoundTokens:
   def obtener(self,tenant,ruc):
    if (tenant,ruc)!=(identidad.tenant_id,identidad.ruc):raise ErrorConector('Token fuera del ámbito')
    return tokens.obtener(identidad)
   def invalidar(self,tenant,ruc):
    if (tenant,ruc)!=(identidad.tenant_id,identidad.ruc):raise ErrorConector('Token fuera del ámbito')
    tokens.invalidar(identidad)
  return ClienteContratoOffline(RespuestasSinSecretos(),BoundTokens()),metadata
 def autenticar(self,identidad):return self._tokens.obtener(identidad)
 def enviar(self,identidad,row):
  integridad(identidad,bytes(row['xml']),bytes(row['zip']),row['hash_xml'],row['hash_zip'])
  client,_=self._cliente(identidad)
  return client.enviar(identidad.tenant_id,identidad.ruc,identidad.nombre,bytes(row['xml']))
 def consultar(self,identidad,ticket):
  client,metadata=self._cliente(identidad);response=client.consultar(identidad.tenant_id,identidad.ruc,str(ticket))
  return ConsultaOffline5E(response.codigo,response.cdr_zip,metadata['codes'])
