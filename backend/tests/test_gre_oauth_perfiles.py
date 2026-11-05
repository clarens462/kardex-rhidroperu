"""Offline tests of the profile-explicit SUNAT GRE OAuth request/response handling. No DB, no network, synthetic secrets."""
from datetime import datetime,timedelta,timezone
from urllib.parse import parse_qs
import json,logging
import pytest
from app.services.gre_cliente_offline import CredencialesMemoria
from app.services.gre5e.contracts import ErrorConector
from app.services.gre5e.oauth import (PerfilToken,Fallo,ErrorOAuth,Tiempos,TokenOAuth,construir_solicitud,interpretar_respuesta,redactar,obtener_token,URL_TOKEN)

RUC='20999999991'
CRED=CredencialesMemoria('cli-SINTETICO_01','secreto-SINTETICO-xyz','USUSINT1','claveSINT#9')
NOW=datetime(2026,10,29,12,0,tzinfo=timezone.utc)
TOKEN='eyJhbGciOiJSUzI1NiJ9.SINTETICO.firma-sintetica-0123456789'
SECRETS=(CRED.client_secret,CRED.clave_sol,TOKEN)
ok=lambda **k:(200,'application/json',json.dumps({'access_token':TOKEN,'token_type':'JWT','expires_in':3600,**k}).encode())

@pytest.mark.parametrize('perfil,ct',[(PerfilToken.STANDARD_FORM,'application/x-www-form-urlencoded'),(PerfilToken.GRE_MANUAL_LITERAL,'Application/json')])
def test_both_profiles_same_form_body_only_header_differs(perfil,ct):
 s=construir_solicitud(perfil,RUC,CRED)
 assert s.headers['Content-Type']==ct and s.url==URL_TOKEN.format(client_id=CRED.client_id)
 assert parse_qs(s.cuerpo.decode())=={'grant_type':['password'],'scope':['https://api-cpe.sunat.gob.pe'],'client_id':[CRED.client_id],
  'client_secret':[CRED.client_secret],'username':[RUC+CRED.usuario_sol],'password':[CRED.clave_sol]}

def test_profile_must_be_explicit_no_default():
 for bad in (None,'STANDARD_FORM',1):
  with pytest.raises(ErrorConector):construir_solicitud(bad,RUC,CRED)

@pytest.mark.parametrize('client_id',['../evil','a/b','x?y','',' ','a'*101])
def test_client_id_cannot_alter_url(client_id):
 with pytest.raises(ErrorConector):construir_solicitud(PerfilToken.STANDARD_FORM,RUC,CredencialesMemoria(client_id,'s','u','p'))

@pytest.mark.parametrize('ruc',['2099999999','209999999911','ABCDEFGHIJK',None])
def test_invalid_ruc_refused(ruc):
 with pytest.raises(ErrorConector):construir_solicitud(PerfilToken.STANDARD_FORM,ruc,CRED)

def test_token_parsed_bearer_with_expiry_margin():
 t=interpretar_respuesta(*ok(),NOW)
 assert t.tipo=='Bearer' and t.expira==NOW+timedelta(seconds=3540) and t.vigente(NOW+timedelta(seconds=3539)) and not t.vigente(NOW+timedelta(seconds=3540))

def test_short_expiry_margin_never_negative():
 t=interpretar_respuesta(*ok(expires_in=10),NOW);assert t.expira==NOW+timedelta(seconds=5)

@pytest.mark.parametrize('field,value',[('expires_in',0),('expires_in',-1),('expires_in',True),('expires_in','3600'),('expires_in',86401),('token_type','MAC'),('access_token','corto'),('access_token',None)])
def test_malformed_success_rejected(field,value):
 with pytest.raises(ErrorOAuth) as e:interpretar_respuesta(*ok(**{field:value}),NOW)
 assert e.value.fallo==Fallo.RESPUESTA_NO_DOCUMENTADA

def test_success_requires_json_content_type():
 with pytest.raises(ErrorOAuth):interpretar_respuesta(200,'text/html',ok()[2],NOW)

@pytest.mark.parametrize('status,fallo,retry,invalidate',[(400,Fallo.SOLICITUD_INVALIDA,False,False),(401,Fallo.CREDENCIAL_RECHAZADA,False,True),(403,Fallo.SIN_AUTORIZACION,False,False),
 (415,Fallo.MEDIA_TYPE_NO_SOPORTADO,False,False),(500,Fallo.SERVICIO_NO_DISPONIBLE,True,False),(503,Fallo.SERVICIO_NO_DISPONIBLE,True,False),(302,Fallo.RESPUESTA_NO_DOCUMENTADA,False,False),(404,Fallo.RESPUESTA_NO_DOCUMENTADA,False,False)])
def test_error_mapping(status,fallo,retry,invalidate):
 body=json.dumps({'cod':str(status),'msg':'detalle '+CRED.client_secret,'exc':'trace '+TOKEN}).encode()
 with pytest.raises(ErrorOAuth) as e:interpretar_respuesta(status,'application/json',body,NOW)
 assert (e.value.fallo,e.value.reintentable,e.value.invalidar_credencial)==(fallo,retry,invalidate)
 assert not any(s in str(e.value)+repr(e.value) for s in SECRETS)

class Fake:
 simulado=True
 def __init__(self,answers):self.answers=list(answers);self.seen=[]
 def post(self,s):
  self.seen.append(s.perfil);a=self.answers.pop(0)
  if isinstance(a,BaseException):raise a
  return a

def test_415_is_reported_never_auto_switched():
 f=Fake([(415,'application/json',b'{}')])
 with pytest.raises(ErrorOAuth) as e:obtener_token(f,PerfilToken.GRE_MANUAL_LITERAL,RUC,CRED,NOW)
 assert e.value.fallo==Fallo.MEDIA_TYPE_NO_SOPORTADO and f.seen==[PerfilToken.GRE_MANUAL_LITERAL] and f.answers==[]

def test_timeout_and_transport_errors_sanitized():
 with pytest.raises(ErrorOAuth) as e:obtener_token(Fake([TimeoutError('x '+TOKEN)]),PerfilToken.STANDARD_FORM,RUC,CRED,NOW)
 assert e.value.fallo==Fallo.TIEMPO_AGOTADO and e.value.reintentable and TOKEN not in str(e.value)
 with pytest.raises(ErrorOAuth) as e:obtener_token(Fake([OSError(CRED.client_secret)]),PerfilToken.STANDARD_FORM,RUC,CRED,NOW)
 assert CRED.client_secret not in str(e.value) and e.value.__cause__ is None

def test_real_transport_refused():
 class Real:
  def post(self,s):raise AssertionError('must not be called')
 with pytest.raises(ErrorConector):obtener_token(Real(),PerfilToken.STANDARD_FORM,RUC,CRED,NOW)

@pytest.mark.parametrize('c,l',[(0,5),(5,0),(31,5),(5,31),('5',5)])
def test_timeouts_bounded(c,l):
 with pytest.raises(ErrorConector):Tiempos(c,l)

def test_secrets_never_in_repr_logs_or_token(caplog):
 s=construir_solicitud(PerfilToken.STANDARD_FORM,RUC,CRED);t=obtener_token(Fake([ok()]),PerfilToken.STANDARD_FORM,RUC,CRED,NOW)
 with caplog.at_level(logging.DEBUG):logging.getLogger('kardex.gre').info('%r %r %r',s,t,CRED)
 text=repr(s)+repr(t)+str(t)+repr(CRED)+caplog.text
 assert not any(x in text for x in SECRETS+(CRED.client_id,))
 assert isinstance(t,TokenOAuth) and t.valor==TOKEN

def test_redactar_removes_secrets_and_bearer_material():
 line=f'Authorization: Bearer {TOKEN} body client_secret={CRED.client_secret}&password={CRED.clave_sol} {{"access_token":"{TOKEN}"}}'
 out=redactar(line,CRED.client_secret,CRED.clave_sol)
 assert not any(s in out for s in SECRETS) and out.count('<redacted>')>=3

def test_module_has_no_network_client():
 import ast,pathlib,app.services.gre5e.oauth as m
 tree=ast.parse(pathlib.Path(m.__file__).read_text(encoding='utf-8'))
 mods={a.name for n in ast.walk(tree) if isinstance(n,ast.Import) for a in n.names}|{n.module or '' for n in ast.walk(tree) if isinstance(n,ast.ImportFrom)}
 bad={'requests','httpx','http','http.client','socket','ssl','urllib3','aiohttp','urllib.request'}
 assert not {x for x in mods if x in bad or x.split('.')[0] in bad-{'http'}} and 'urllib.parse' in mods
