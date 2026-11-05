"""Company-scoped rotation over existing token validation; secrets stay in provider memory."""
import re
from threading import RLock
from app.services.gre_cliente_offline import CacheTokensOffline,ErrorHttpSunat,HttpRespuesta
from .contracts import ErrorConector

class TokensPorEmpresa:
 def __init__(self,transporte,proveedor,*,reloj):
  if getattr(transporte,'simulado',None) is not True:raise ErrorConector('Solo transporte OFFLINE simulado')
  self._transporte=transporte;self._proveedor=proveedor;self._reloj=reloj;self._caches={};self._lock=RLock()
 def obtener(self,identidad):
  with self._lock:
   try:
    revision=self._proveedor.revision(identidad)
    if not isinstance(revision,str) or not re.fullmatch('[A-Za-z0-9_.-]{1,64}',revision):raise ErrorConector('Revisión inválida')
    key=identidad.ambito;entry=self._caches.get(key)
    if entry is None or entry[0]!=revision:
     def provider(tenant,ruc):
      if (tenant,ruc)!=(identidad.tenant_id,identidad.ruc):raise ErrorConector('Credencial fuera de ámbito')
      # Provider must atomically reject an obsolete revision, never silently return another company's secret.
      return self._proveedor.cargar(identidad,revision)
     transport=self._transporte
     class TokenWireV1:
      simulado=True
      def solicitar(self,*args,**kwargs):
       response=transport.solicitar(*args,**kwargs)
       if response.status!=200:return response
       body=response.cuerpo
       # SUNAT Manual Servicios GRE p6 illustration says token_type JWT (integer expires_in).
       # JWT is the token format; the documented HTTP scheme remains Authorization: Bearer.
       # Only this explicit alias is normalized for the unchanged predecessor cache.
       if not isinstance(body,dict) or body.get('token_type') not in ('JWT','Bearer','bearer'):raise ErrorConector('Tipo de token no documentado/soportado')
       return HttpRespuesta(response.status,{**body,'token_type':'Bearer'})
     entry=(revision,CacheTokensOffline(TokenWireV1(),provider,reloj=self._reloj));self._caches[key]=entry
    return entry[1].obtener(identidad.tenant_id,identidad.ruc)
   except ErrorHttpSunat as error:raise ErrorHttpSunat(error.status) from None
   except Exception:raise ErrorConector('Autenticación offline fallida; revisar proveedor/contrato') from None
 def invalidar(self,identidad):
  with self._lock:self._caches.pop(identidad.ambito,None)
