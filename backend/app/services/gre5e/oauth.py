"""SUNAT GRE OAuth token request, offline and profile-explicit. Inert: no network code, no default profile.

Manual_Servicios_GRE (sha256 d69739d5...67a2f7) p4-5 is internally contradictory: header "Content-Type Application/json"
while the body "deberá ser de tipo x-www-form-urlencoded". Both profiles are modelled; NONE is the default and there is
no automatic fallback between them (a 415 is reported, never retried with the other profile). The choice must come
from an official clarification or from the separately authorized token-only check (SOLO_TOKEN_PROCEDURE.md).
Secrets live only in CredencialesMemoria; nothing here logs, stores or returns them, and tokens are redacted in repr.
"""
from dataclasses import dataclass,field
from datetime import datetime,timedelta
from enum import StrEnum
from urllib.parse import quote,urlencode
import json,re
from app.services.gre_cliente_offline import CredencialesMemoria
from .contracts import ErrorConector

URL_TOKEN='https://api-seguridad.sunat.gob.pe/v1/clientessol/{client_id}/oauth2/token/'
SCOPE='https://api-cpe.sunat.gob.pe'
MARGEN_EXPIRACION=timedelta(seconds=60)
MAX_EXPIRES_IN=86400

class PerfilToken(StrEnum):
 STANDARD_FORM='STANDARD_FORM'            # RFC 6749 4.3.2: header matches the form body
 GRE_MANUAL_LITERAL='GRE_MANUAL_LITERAL'  # Manual header literal, form body as the manual states

CONTENT_TYPE={PerfilToken.STANDARD_FORM:'application/x-www-form-urlencoded',PerfilToken.GRE_MANUAL_LITERAL:'Application/json'}

class Fallo(StrEnum):
 SOLICITUD_INVALIDA='SOLICITUD_INVALIDA'          # 400: never repeat unchanged (manual Anexo I)
 CREDENCIAL_RECHAZADA='CREDENCIAL_RECHAZADA'      # 401: stop, administrator reviews custody; no guessing
 SIN_AUTORIZACION='SIN_AUTORIZACION'              # 403
 MEDIA_TYPE_NO_SOPORTADO='MEDIA_TYPE_NO_SOPORTADO'  # 415: evidence about the profile; no automatic switch
 SERVICIO_NO_DISPONIBLE='SERVICIO_NO_DISPONIBLE'  # 5xx: bounded retry allowed (no document involved)
 TIEMPO_AGOTADO='TIEMPO_AGOTADO'
 RESPUESTA_NO_DOCUMENTADA='RESPUESTA_NO_DOCUMENTADA'

class ErrorOAuth(ErrorConector):
 """Sanitized: carries only the class, HTTP status and a numeric SUNAT code, never bodies, headers or secrets."""
 def __init__(self,fallo,status=None,codigo=None):
  self.fallo=Fallo(fallo);self.status=status if type(status) is int else None
  self.codigo=codigo if isinstance(codigo,str) and re.fullmatch('[0-9]{1,8}',codigo) else None
  self.reintentable=self.fallo in (Fallo.SERVICIO_NO_DISPONIBLE,Fallo.TIEMPO_AGOTADO)
  self.invalidar_credencial=self.fallo==Fallo.CREDENCIAL_RECHAZADA
  super().__init__(f'OAuth {self.fallo} status={self.status} cod={self.codigo}')

@dataclass(frozen=True)
class Tiempos:
 conexion:float=5.0
 lectura:float=15.0
 def __post_init__(self):
  if any(type(v) not in (int,float) or not 0<v<=30 for v in (self.conexion,self.lectura)):raise ErrorConector('Tiempos de espera fuera de límites')

@dataclass(frozen=True,repr=False)
class SolicitudToken:
 perfil:PerfilToken
 url:str
 headers:dict
 cuerpo:bytes=field(repr=False)
 tiempos:Tiempos=Tiempos()
 def __repr__(self):return f'SolicitudToken(perfil={self.perfil},url=<redacted client_id>,cuerpo=<redacted>)'

@dataclass(frozen=True,repr=False)
class TokenOAuth:
 valor:str=field(repr=False)
 tipo:str
 expira:datetime
 def vigente(self,ahora):return ahora<self.expira
 def __repr__(self):return f'TokenOAuth(tipo={self.tipo},expira={self.expira.isoformat()},valor=<redacted>)'

def construir_solicitud(perfil,ruc,credencial,*,tiempos=Tiempos()):
 if type(perfil) is not PerfilToken:raise ErrorConector('Perfil OAuth explícito requerido')
 if type(credencial) is not CredencialesMemoria:raise ErrorConector('Credencial con tipo no admitido')
 if not isinstance(ruc,str) or not re.fullmatch('[0-9]{11}',ruc):raise ErrorConector('RUC inválido')
 if not isinstance(credencial.client_id,str) or not re.fullmatch('[A-Za-z0-9_-]{1,100}',credencial.client_id):raise ErrorConector('client_id con formato no admitido')
 for value in (credencial.client_secret,credencial.usuario_sol,credencial.clave_sol):
  if not isinstance(value,str) or not re.fullmatch('[\x21-\x7e]{1,200}',value):raise ErrorConector('Credencial con formato no admitido')
 body=urlencode(dict(grant_type='password',scope=SCOPE,client_id=credencial.client_id,client_secret=credencial.client_secret,
  username=ruc+credencial.usuario_sol,password=credencial.clave_sol)).encode('utf-8')
 return SolicitudToken(perfil,URL_TOKEN.format(client_id=quote(credencial.client_id,safe='')),
  {'Content-Type':CONTENT_TYPE[perfil],'Accept':'application/json'},body,tiempos)

def interpretar_respuesta(status,content_type,cuerpo,ahora):
 """Maps an HTTP answer to a TokenOAuth or a sanitized ErrorOAuth. Body text never leaves this function."""
 if type(status) is not int:raise ErrorOAuth(Fallo.RESPUESTA_NO_DOCUMENTADA)
 data=None
 if isinstance(content_type,str) and content_type.split(';')[0].strip().lower()=='application/json' and isinstance(cuerpo,(bytes,bytearray)) and len(cuerpo)<=65536:
  try:data=json.loads(bytes(cuerpo).decode('utf-8'))
  except ValueError:data=None
 code=data.get('cod') if isinstance(data,dict) else None
 code=str(code) if type(code) in (int,str) else None
 if status==200:
  if not isinstance(data,dict):raise ErrorOAuth(Fallo.RESPUESTA_NO_DOCUMENTADA,status)
  token,tipo,expires=data.get('access_token'),data.get('token_type'),data.get('expires_in')
  if not isinstance(token,str) or not re.fullmatch('[\x21-\x7e]{16,8192}',token):raise ErrorOAuth(Fallo.RESPUESTA_NO_DOCUMENTADA,status)
  if tipo not in ('JWT','Bearer','bearer'):raise ErrorOAuth(Fallo.RESPUESTA_NO_DOCUMENTADA,status)
  if type(expires) is not int or not 0<expires<=MAX_EXPIRES_IN:raise ErrorOAuth(Fallo.RESPUESTA_NO_DOCUMENTADA,status)
  # JWT is the token format the manual shows; the HTTP scheme it documents is always "Bearer".
  return TokenOAuth(token,'Bearer',ahora+timedelta(seconds=expires)-min(MARGEN_EXPIRACION,timedelta(seconds=expires//2)))
 fallo={400:Fallo.SOLICITUD_INVALIDA,401:Fallo.CREDENCIAL_RECHAZADA,403:Fallo.SIN_AUTORIZACION,415:Fallo.MEDIA_TYPE_NO_SOPORTADO}.get(status)
 if fallo is None and status in (500,502,503,504):fallo=Fallo.SERVICIO_NO_DISPONIBLE
 raise ErrorOAuth(fallo or Fallo.RESPUESTA_NO_DOCUMENTADA,status,code)

def redactar(texto,*secretos):
 """For any diagnostic line built by a future operator: removes every secret value and bearer-looking material."""
 out=str(texto)
 for s in secretos:
  if isinstance(s,str) and s:out=out.replace(s,'<redacted>')
 return re.sub(r'(?i)(bearer\s+|access_token["\'=:\s]+|client_secret["\'=:\s]+|password["\'=:\s]+)[^\s"&,}]+',r'\1<redacted>',out)

def obtener_token(transporte,perfil,ruc,credencial,ahora,*,tiempos=Tiempos()):
 """Single attempt through an injected transport that MUST be simulated in this phase (no real HTTP exists here)."""
 if getattr(transporte,'simulado',None) is not True:raise ErrorConector('Transporte real no autorizado')
 solicitud=construir_solicitud(perfil,ruc,credencial,tiempos=tiempos)
 try:status,content_type,cuerpo=transporte.post(solicitud)
 except TimeoutError:raise ErrorOAuth(Fallo.TIEMPO_AGOTADO) from None
 except ErrorConector:raise
 except Exception:raise ErrorOAuth(Fallo.RESPUESTA_NO_DOCUMENTADA) from None
 return interpretar_respuesta(status,content_type,cuerpo,ahora)
