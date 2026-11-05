"""Official REST wire contracts over an explicitly simulated transport ONLY.

No socket implementation. No endpoint is invoked by this module without an injected
mock. No simulated response represents SUNAT acceptance or authorizes inventory.
"""
from dataclasses import dataclass,field
from datetime import datetime,timedelta,timezone
from threading import RLock
from typing import Protocol
from uuid import UUID
import base64,re
from app.services.gre_catalogos import ruc_valido
from app.services.gre_sunat import TokenSunat,empaquetar

TOKEN_URL='https://api-seguridad.sunat.gob.pe/v1/clientessol/{client_id}/oauth2/token/'
BASE='https://api-cpe.sunat.gob.pe/v1/contribuyente/gem/comprobantes/'

class ErrorContratoSunat(ValueError): pass
class ErrorHttpSunat(RuntimeError):
    def __init__(self,status):
        self.status=status
        super().__init__(f'HTTP SUNAT {status}; respuesta no acredita aceptación')

@dataclass(frozen=True,repr=False)
class CredencialesMemoria:
    client_id: str
    client_secret: str=field(repr=False)
    usuario_sol: str=field(repr=False)
    clave_sol: str=field(repr=False)

@dataclass(frozen=True)
class HttpRespuesta:
    status: int
    cuerpo: dict=field(repr=False)

class TransporteContrato(Protocol):
    simulado: bool
    def solicitar(self,metodo,url,headers,*,form=None,json=None) -> HttpRespuesta: ...

@dataclass(frozen=True)
class TicketRecibido:
    ticket: str
    fecha_recepcion: str
    simulado: bool=field(default=True,init=False)
    aceptacion_sunat: bool=field(default=False,init=False)

@dataclass(frozen=True)
class ConsultaRecibida:
    codigo: str
    cdr_zip: bytes | None=field(default=None,repr=False)
    simulado: bool=field(default=True,init=False)
    aceptacion_sunat: bool=field(default=False,init=False)

class CacheTokensOffline:
    """Tenant/RUC scoped, in memory, expiry skew and single-flight refresh.

    The credential provider must supply secrets from a future vault, never settings
    printed to a log. Form body follows the manual; its JSON-header inconsistency
    remains documented and must be confirmed before wiring a real transport.
    """
    def __init__(self,transporte,proveedor,*,reloj=lambda:datetime.now(timezone.utc)):
        if getattr(transporte,'simulado',None) is not True:
            raise ErrorContratoSunat('Solo se admite transporte explícitamente simulado')
        self._http=transporte; self._proveedor=proveedor; self._reloj=reloj; self._tokens={}; self._lock=RLock()
    def invalidar(self,tenant_id,ruc):
        with self._lock: self._tokens.pop((tenant_id,ruc),None)
    def obtener(self,tenant_id,ruc):
        if type(tenant_id) is not int or tenant_id<=0 or not ruc_valido(ruc):
            raise ErrorContratoSunat('Tenant/RUC inválido')
        with self._lock:
            now=self._reloj(); key=(tenant_id,ruc)
            if now.tzinfo is None: raise ErrorContratoSunat('Reloj sin zona')
            token=self._tokens.get(key)
            if token and token.expira_en>now+timedelta(seconds=30): return token
            credentials=self._proveedor(tenant_id,ruc)
            if not re.fullmatch('[A-Za-z0-9_-]{1,100}',credentials.client_id):
                raise ErrorContratoSunat('client_id inválido')
            response=self._http.solicitar('POST',TOKEN_URL.format(client_id=credentials.client_id),
                {'Content-Type':'application/x-www-form-urlencoded'},form=dict(grant_type='password',scope='https://api-cpe.sunat.gob.pe',
                client_id=credentials.client_id,client_secret=credentials.client_secret,username=ruc+credentials.usuario_sol,password=credentials.clave_sol))
            if response.status!=200: raise ErrorHttpSunat(response.status)
            b=response.cuerpo
            value=b.get('access_token'); expires=b.get('expires_in')
            if b.get('token_type','').lower()!='bearer' or not isinstance(value,str) or not re.fullmatch('[\x21-\x7e]{1,16000}',value) or type(expires) is not int or not 30<expires<=86400:
                raise ErrorContratoSunat('Respuesta de token inválida')
            token=TokenSunat(value,now+timedelta(seconds=expires)); self._tokens[key]=token
            return token

class ClienteContratoOffline:
    def __init__(self,transporte,tokens):
        if getattr(transporte,'simulado',None) is not True:
            raise ErrorContratoSunat('Adaptador real bloqueado')
        self._http=transporte; self._tokens=tokens
    def _request(self,tenant_id,ruc,method,url,body=None):
        token=self._tokens.obtener(tenant_id,ruc)
        response=self._http.solicitar(method,url,{'Authorization':'Bearer '+token.valor,'Content-Type':'application/json'},json=body)
        if response.status==401: self._tokens.invalidar(tenant_id,ruc)
        if response.status!=200: raise ErrorHttpSunat(response.status)
        if not isinstance(response.cuerpo,dict): raise ErrorContratoSunat('Respuesta JSON inválida')
        return response.cuerpo
    def enviar(self,tenant_id,ruc,nombre,xml_firmado):
        if not nombre.startswith(ruc+'-09-'): raise ErrorContratoSunat('Archivo ajeno al RUC')
        payload=empaquetar(nombre,xml_firmado)
        b=self._request(tenant_id,ruc,'POST',BASE+nombre[:-4],payload)
        try:
            ticket=str(UUID(b['numTicket'])); fecha=b['fecRecepcion']
            if not isinstance(fecha,str) or not re.fullmatch(r'\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}',fecha): raise ValueError
            datetime.fromisoformat(fecha)
        except (KeyError,ValueError,TypeError,AttributeError):
            raise ErrorContratoSunat('Respuesta de envío sin ticket/fecha válidos') from None
        return TicketRecibido(ticket,fecha)
    def consultar(self,tenant_id,ruc,ticket):
        try: ticket=str(UUID(ticket))
        except (ValueError,TypeError,AttributeError): raise ErrorContratoSunat('Ticket inválido') from None
        b=self._request(tenant_id,ruc,'GET',BASE+'envios/'+ticket)
        code=b.get('codRespuesta')
        if code not in ('98','99','0'): raise ErrorContratoSunat('Código de consulta no documentado')
        cdr=None
        if code=='98':
            if b.get('arcCdr') is not None: raise ErrorContratoSunat('CDR inesperada en proceso')
        else:
            if b.get('indCdrGenerado') not in ('0','1'): raise ErrorContratoSunat('Indicador CDR inválido')
            if b['indCdrGenerado']=='1':
                encoded=b.get('arcCdr')
                if not isinstance(encoded,str) or len(encoded)>7_000_000: raise ErrorContratoSunat('CDR ausente o demasiado grande')
                try: cdr=base64.b64decode(encoded,validate=True)
                except ValueError: raise ErrorContratoSunat('CDR base64 inválida') from None
            elif b.get('arcCdr') is not None: raise ErrorContratoSunat('CDR e indicador inconsistentes')
        return ConsultaRecibida(code,cdr)
