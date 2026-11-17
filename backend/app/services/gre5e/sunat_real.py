"""PRODUCTIVE SUNAT GRE connector: real HTTPS, locked behind an explicit, per-RUC, time-boxed Habilitacion.

Without a valid Habilitacion nothing leaves the process. The token profile (Content-Type) and the hashZip
representation are NOT defaulted: they must be fixed in the Habilitacion after official confirmation or an
authorized SOLO_TOKEN check, so the documented ambiguities are never resolved by guessing.
TLS is always verified (system CAs; a test CA only through an explicit context), only the two SUNAT hosts are
reachable, redirects are never followed, every call has connect/read timeouts and a response size ceiling.
Tokens, secrets and bodies are never logged or put in exceptions. Not imported by any route; inert until wired.
"""
from dataclasses import dataclass,field
from datetime import datetime,timedelta,timezone
from urllib.parse import urlsplit
from uuid import UUID
import base64,http.client,re,socket,ssl
import json as jsonlib
from app.services.gre_cliente_offline import CredencialesMemoria,HttpRespuesta,TicketRecibido
from app.services.gre_sunat import empaquetar
from .contracts import ErrorConector
from .oauth import ErrorOAuth,Fallo,PerfilToken,Tiempos,construir_solicitud,interpretar_respuesta

HOSTS=frozenset({'api-seguridad.sunat.gob.pe','api-cpe.sunat.gob.pe'})
BASE='https://api-cpe.sunat.gob.pe/v1/contribuyente/gem/comprobantes/'
MODOS=('SOLO_TOKEN','EMISION')

class ErrorSunat(ErrorConector):
 """Sanitized HTTP/contract error: status, numeric SUNAT codes and whether a retry is safe (never for an uncertain POST)."""
 def __init__(self,motivo,status=None,codigos=(),reintentable=False):
  self.motivo=motivo;self.status=status if type(status) is int else None
  self.codigos=tuple(c for c in codigos if isinstance(c,str) and re.fullmatch('[0-9]{1,8}',c))[:100];self.reintentable=reintentable
  super().__init__(f'SUNAT {motivo} status={self.status} codigos={",".join(self.codigos)}')

@dataclass(frozen=True)
class Habilitacion:
 """Owner/emitter approval for real traffic of ONE RUC. Loaded from protected configuration, never from the client."""
 ruc:str
 modo:str
 perfil_token:PerfilToken
 aprobado_por:str
 aprobado_en:datetime
 valido_hasta:datetime
 referencia:str
 representacion_hashzip:str|None=None
 def __post_init__(self):
  if (not isinstance(self.ruc,str) or not re.fullmatch('[0-9]{11}',self.ruc)
      or self.modo not in MODOS or type(self.perfil_token) is not PerfilToken
      or any(not isinstance(v,str) or not v.strip() for v in (self.aprobado_por,self.referencia))
      or any(not isinstance(v,datetime) or v.utcoffset() is None for v in (self.aprobado_en,self.valido_hasta))):
   raise ErrorConector('HABILITACION_INVALIDA')
  if not timedelta(0)<self.valido_hasta-self.aprobado_en<=timedelta(days=366):raise ErrorConector('HABILITACION_VIGENCIA_INVALIDA')
  if self.representacion_hashzip not in (None,'hex','base64'):raise ErrorConector('REPRESENTACION_HASHZIP_NO_CONFIRMADA')
 def exigir(self,ruc,modo,ahora):
  if modo not in MODOS or self.modo not in MODOS:raise ErrorConector('MODO_SUNAT_INVALIDO')
  if ruc!=self.ruc:raise ErrorConector('HABILITACION_DE_OTRO_RUC')
  if not self.aprobado_en<=ahora<=self.valido_hasta:raise ErrorConector('HABILITACION_FUERA_DE_VIGENCIA')
  if modo=='EMISION' and self.modo!='EMISION':raise ErrorConector('HABILITACION_SOLO_TOKEN')
  if modo=='EMISION' and self.representacion_hashzip not in ('hex','base64'):raise ErrorConector('REPRESENTACION_HASHZIP_NO_CONFIRMADA')

def habilitacion_desde_json(data):
 try:
  h=Habilitacion(ruc=data['ruc'],modo=data['modo'],perfil_token=PerfilToken(data['perfil_token']),aprobado_por=data['aprobado_por'],
   aprobado_en=datetime.fromisoformat(data['aprobado_en']),valido_hasta=datetime.fromisoformat(data['valido_hasta']),referencia=data['referencia'],
   representacion_hashzip=data.get('representacion_hashzip'))
 except (KeyError,ValueError,TypeError):raise ErrorConector('HABILITACION_INVALIDA') from None
 if not re.fullmatch('[0-9]{11}',h.ruc) or h.modo not in MODOS or h.aprobado_en.tzinfo is None or h.valido_hasta.tzinfo is None:raise ErrorConector('HABILITACION_INVALIDA')
 if h.valido_hasta-h.aprobado_en>timedelta(days=366):raise ErrorConector('HABILITACION_DEMASIADO_EXTENSA')
 if not h.aprobado_por.strip() or not h.referencia.strip():raise ErrorConector('HABILITACION_SIN_RESPONSABLE')
 return h

@dataclass(frozen=True)
class ConfiguracionConexionOficial:
 """Trusted operator configuration, never loaded from an URL, browser or environment flag.

 References identify separately reviewed protocol, custody and emitter binding.
 No default instance or activation loader is installed in current environments.
 """
 tenant_id:int
 empresa_id:int
 habilitacion:Habilitacion
 referencia_perfil_confirmado:str
 referencia_custodia:str
 referencia_identidad_emisor:str
 def __post_init__(self):
  if any(type(v) is not int or v<=0 for v in (self.tenant_id,self.empresa_id)) or type(self.habilitacion) is not Habilitacion:
   raise ErrorConector('CONFIGURACION_OFICIAL_INVALIDA')
  if any(not isinstance(v,str) or not v.strip() or len(v)>200 for v in
     (self.referencia_perfil_confirmado,self.referencia_custodia,self.referencia_identidad_emisor)):
   raise ErrorConector('CONFIGURACION_OFICIAL_SIN_REVISION')

class _Conexion(http.client.HTTPSConnection):
 """Connects to an explicit address while verifying the certificate for the real SUNAT hostname (tests only)."""
 def __init__(self,host,destino,**kw):super().__init__(host,**kw);self._destino=destino
 def connect(self):
  sock=socket.create_connection(self._destino,self.timeout)
  self.sock=self._context.wrap_socket(sock,server_hostname=self.host)

class TransporteHttpsSunat:
 simulado=False
 def __init__(self,*,tiempos=Tiempos(),contexto_tls=None,destinos=None,max_bytes=8_000_000,configuracion_oficial=None):
  ctx=contexto_tls or ssl.create_default_context()
  if ctx.verify_mode!=ssl.CERT_REQUIRED or not ctx.check_hostname:raise ErrorConector('TLS_SIN_VERIFICACION_NO_PERMITIDO')
  ctx.minimum_version=max(ctx.minimum_version,ssl.TLSVersion.TLSv1_2)
  if destinos and set(destinos)-HOSTS:raise ErrorConector('DESTINO_NO_PERMITIDO')
  for dest in (destinos or {}).values():
   if not isinstance(dest,tuple) or len(dest)!=2 or dest[0] not in ('127.0.0.1','::1') or type(dest[1]) is not int or not 1<=dest[1]<=65535:
    raise ErrorConector('DESTINO_LOCAL_INVALIDO')
  if type(max_bytes) is not int or not 1<=max_bytes<=8_000_000:raise ErrorConector('LIMITE_RESPUESTA_INVALIDO')
  self._ctx=ctx;self._tiempos=tiempos;self._destinos=dict(destinos or {});self._max=max_bytes
  self.simulado=destinos is not None
  if not self.simulado:
   from .demo import exigir_no_demo
   exigir_no_demo('ADAPTADOR_OFICIAL')   # server-side: in DEMO no official transport can exist
  if configuracion_oficial is not None and (self.simulado or type(configuracion_oficial) is not ConfiguracionConexionOficial):
   raise ErrorConector('CONFIGURACION_OFICIAL_INVALIDA')
  self._oficial=configuracion_oficial
 def __repr__(self):return 'TransporteHttpsSunat(<sunat hosts only>)'
 def _request(self,metodo,url,headers,cuerpo):
  u=urlsplit(url)
  if u.scheme!='https' or u.hostname not in HOSTS or u.port not in (None,443) or u.username or u.password or u.fragment:raise ErrorConector('URL_NO_PERMITIDA')
  if not self.simulado:
   if self._oficial is None:raise ErrorConector('CONEXION_OFICIAL_DESACTIVADA')
   modo='SOLO_TOKEN' if u.hostname=='api-seguridad.sunat.gob.pe' else 'EMISION'
   self._oficial.habilitacion.exigir(self._oficial.habilitacion.ruc,modo,datetime.now(timezone.utc))
  path=u.path+('?'+u.query if u.query else '')
  dest=self._destinos.get(u.hostname)
  if self.simulado and dest is None:raise ErrorConector('DESTINO_LOCAL_NO_CONFIGURADO')
  conn=_Conexion(u.hostname,dest,context=self._ctx,timeout=self._tiempos.conexion) if dest else http.client.HTTPSConnection(u.hostname,443,context=self._ctx,timeout=self._tiempos.conexion)
  try:
   conn.connect()
   conn.sock.settimeout(self._tiempos.lectura)
   conn.request(metodo,path,body=cuerpo,headers=headers)
   resp=conn.getresponse()
   data=resp.read(self._max+1)
   if len(data)>self._max:raise ErrorConector('RESPUESTA_DEMASIADO_GRANDE')
   return resp.status,resp.getheader('Content-Type',''),data
  except (socket.timeout,TimeoutError):raise ErrorOAuth(Fallo.TIEMPO_AGOTADO) from None
  except ssl.SSLError:raise ErrorConector('TLS_RECHAZADO') from None
  except (OSError,http.client.HTTPException):raise ErrorConector('TRANSPORTE_SUNAT_FALLIDO') from None
  finally:conn.close()
 def post(self,solicitud):
  return self._request('POST',solicitud.url,solicitud.headers,solicitud.cuerpo)
 def solicitar(self,metodo,url,headers,*,form=None,json=None):
  if form is not None:raise ErrorConector('FORM_SOLO_PARA_TOKEN')
  body=None if json is None else jsonlib.dumps(json,separators=(',',':')).encode('utf-8')
  status,ct,data=self._request(metodo,url,headers,body)
  cuerpo=None
  if ct.split(';')[0].strip().lower()=='application/json' and data:
   try:cuerpo=jsonlib.loads(data.decode('utf-8'))
   except ValueError:cuerpo=None
  return HttpRespuesta(status,cuerpo)

def _codigos(body):
 out=[]
 if isinstance(body,dict):
  for item in (body.get('errors') or [])[:100] if isinstance(body.get('errors'),list) else []:
   v=item.get('codError',item.get('cod')) if isinstance(item,dict) else None
   if type(v) in (int,str) and re.fullmatch('[0-9]{1,8}',str(v)):out.append(str(v))
  err=body.get('error')
  if isinstance(err,dict) and isinstance(err.get('numError'),str):out.append(err['numError'])
 return out

@dataclass(frozen=True)
class ConsultaSunat:
 codigo:str          # 0 = CDR available, 98 = in process, 99 = finished with error (codigos)
 cdr_zip:bytes|None=field(repr=False)
 codigos:tuple
 ind_cdr:str|None

class ClienteSunatGre:
 """Real token/send/status calls of ONE RUC. Never retries a POST whose outcome is uncertain."""
 def __init__(self,transporte,habilitacion,credenciales,*,reloj=lambda:datetime.now(timezone.utc)):
  if getattr(transporte,'simulado',None) not in (True,False):raise ErrorConector('TRANSPORTE_INVALIDO')
  if type(habilitacion) is not Habilitacion:raise ErrorConector('TRANSMISION_SUNAT_NO_HABILITADA')
  if getattr(transporte,'simulado',None) is False:
   config=getattr(transporte,'_oficial',None)
   if type(config) is not ConfiguracionConexionOficial or config.habilitacion!=habilitacion:
    raise ErrorConector('CONFIGURACION_OFICIAL_NO_VINCULADA')
  self._t=transporte;self._h=habilitacion;self._cred=credenciales;self._reloj=reloj;self._token=None
 def __repr__(self):return f'ClienteSunatGre(ruc={self._h.ruc},modo={self._h.modo})'
 def _credencial(self):
  c=self._cred(self._h.ruc)
  if type(c) is not CredencialesMemoria:raise ErrorConector('CREDENCIAL_NO_DISPONIBLE')
  return c
 def token(self,modo='EMISION'):
  ahora=self._reloj();self._h.exigir(self._h.ruc,modo,ahora)
  if self._token and self._token.vigente(ahora):return self._token
  sol=construir_solicitud(self._h.perfil_token,self._h.ruc,self._credencial())
  status,ct,data=self._t.post(sol)
  self._token=interpretar_respuesta(status,ct,data,ahora);return self._token
 def prueba_solo_token(self):
  """The authorized first contact: obtains (and discards) one token. Returns only non-sensitive facts."""
  t=self.token('SOLO_TOKEN');self._token=None
  return dict(perfil=str(self._h.perfil_token),token_type=t.tipo,expira_en=t.expira.isoformat(),obtenido=True)
 def _llamar(self,metodo,url,body=None):
  tok=self.token('EMISION')
  r=self._t.solicitar(metodo,url,{'Authorization':'Bearer '+tok.valor,'Content-Type':'application/json','Accept':'application/json'},json=body)
  if r.status==401:self._token=None
  if r.status!=200:
   raise ErrorSunat('HTTP',r.status,_codigos(r.cuerpo),reintentable=metodo=='GET' and r.status in (429,500,502,503,504))
  if not isinstance(r.cuerpo,dict):raise ErrorSunat('RESPUESTA_NO_JSON',r.status)
  return r.cuerpo
 def enviar(self,nombre_xml,xml_firmado):
  """POST of the signed XML in its canonical ZIP. Any exception after the request is UNCERTAIN: reconcile, never resend blindly."""
  self._h.exigir(self._h.ruc,'EMISION',self._reloj())
  if not re.fullmatch(rf'{self._h.ruc}-09-T[A-Z0-9]{{3}}-[1-9][0-9]{{0,7}}\.xml',nombre_xml):raise ErrorConector('NOMBRE_ARCHIVO_INVALIDO')
  payload=empaquetar(nombre_xml,xml_firmado)
  if self._h.representacion_hashzip=='base64':payload['archivo']['hashZip']=base64.b64encode(bytes.fromhex(payload['archivo']['hashZip'])).decode('ascii')
  b=self._llamar('POST',BASE+nombre_xml[:-4],payload)
  try:
   ticket=str(UUID(b['numTicket']));fecha=b['fecRecepcion']
   if not isinstance(fecha,str) or not re.fullmatch(r'\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}',fecha):raise ValueError
   datetime.fromisoformat(fecha)
  except (KeyError,ValueError,TypeError,AttributeError):raise ErrorSunat('RESPUESTA_ENVIO_SIN_TICKET',200) from None
  return TicketRecibido(ticket,fecha)
 def consultar(self,ticket):
  ticket=str(UUID(str(ticket)))
  b=self._llamar('GET',BASE+'envios/'+ticket)
  code=b.get('codRespuesta')
  if code not in ('0','98','99'):raise ErrorSunat('CODIGO_CONSULTA_NO_DOCUMENTADO',200)
  ind=b.get('indCdrGenerado');cdr=None
  if code=='98':
   if b.get('arcCdr') is not None:raise ErrorSunat('CDR_INESPERADA_EN_PROCESO',200)
  else:
   if ind not in ('0','1'):raise ErrorSunat('INDICADOR_CDR_INVALIDO',200)
   if ind=='1':
    enc=b.get('arcCdr')
    if not isinstance(enc,str) or len(enc)>7_000_000:raise ErrorSunat('CDR_AUSENTE_O_EXCESIVA',200)
    try:cdr=base64.b64decode(enc,validate=True)
    except ValueError:raise ErrorSunat('CDR_BASE64_INVALIDA',200) from None
   elif b.get('arcCdr') is not None:raise ErrorSunat('CDR_E_INDICADOR_INCONSISTENTES',200)
  return ConsultaSunat(code,cdr,tuple(_codigos(b)),ind)
