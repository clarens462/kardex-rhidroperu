"""Productive SUNAT connector against a LOCAL mock SUNAT over real TLS. No network leaves 127.0.0.1; no real credentials.

The mock serves certificates for the real SUNAT hostnames, issued by a test CA trusted only by these tests, so TLS and
hostname verification run exactly as in production. CDRs are XMLDSig-signed by a test "SUNAT" certificate.
"""
from datetime import datetime,timedelta,timezone
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from io import BytesIO
from urllib.parse import parse_qs
from zipfile import ZipFile,ZIP_DEFLATED
import base64,hashlib,json,ssl,threading,time,uuid
import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes,serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import NameOID
from lxml import etree as E
from signxml import XMLSigner
from app.services.gre_cliente_offline import CredencialesMemoria
from app.services.gre5e.contracts import ErrorConector,Identidad
from app.services.gre5e.oauth import ErrorOAuth,Fallo,PerfilToken,Tiempos
from app.services.gre5e.sunat_real import ClienteSunatGre,ErrorSunat,Habilitacion,TransporteHttpsSunat,habilitacion_desde_json
from app.services.gre5e.cdr_real import verificar_cdr
from app.services.gre5e.firma_real import cargar_firmante_productivo,resumen_certificado
from kardex_test_network import permitir_tcp_local

RUC='20000000001';NOW=datetime.now(timezone.utc)
CRED=CredencialesMemoria('cli-MOCK_01','secreto-MOCK-xyz','USUMOCK1','claveMOCK#9')
TOKEN='eyJhbGciOiJSUzI1NiJ9.MOCK.firma-mock-0123456789abcdef'

def key():return rsa.generate_private_key(public_exponent=65537,key_size=2048)
def ca(name):
 k=key();n=x509.Name([x509.NameAttribute(NameOID.COMMON_NAME,name)])
 c=(x509.CertificateBuilder().subject_name(n).issuer_name(n).public_key(k.public_key()).serial_number(x509.random_serial_number())
  .not_valid_before(NOW-timedelta(days=1)).not_valid_after(NOW+timedelta(days=30)).add_extension(x509.BasicConstraints(ca=True,path_length=None),critical=True)
  .add_extension(x509.KeyUsage(digital_signature=False,content_commitment=False,key_encipherment=False,data_encipherment=False,key_agreement=False,key_cert_sign=True,crl_sign=True,encipher_only=None,decipher_only=None),critical=True)
  .add_extension(x509.SubjectKeyIdentifier.from_public_key(k.public_key()),critical=False).sign(k,hashes.SHA256()))
 return k,c
def issue(ca_k,ca_c,subject,*,san=None,usage=True):
 k=key();b=(x509.CertificateBuilder().subject_name(subject).issuer_name(ca_c.subject).public_key(k.public_key()).serial_number(x509.random_serial_number())
  .not_valid_before(NOW-timedelta(days=1)).not_valid_after(NOW+timedelta(days=10)))
 b=b.add_extension(x509.AuthorityKeyIdentifier.from_issuer_public_key(ca_k.public_key()),critical=False).add_extension(x509.SubjectKeyIdentifier.from_public_key(k.public_key()),critical=False)
 if san:b=b.add_extension(x509.SubjectAlternativeName([x509.DNSName(h) for h in san]),critical=False).add_extension(x509.ExtendedKeyUsage([x509.oid.ExtendedKeyUsageOID.SERVER_AUTH]),critical=False)
 if usage:b=b.add_extension(x509.KeyUsage(digital_signature=True,content_commitment=False,key_encipherment=True,data_encipherment=False,key_agreement=False,key_cert_sign=False,crl_sign=False,encipher_only=None,decipher_only=None),critical=True)
 return k,b.sign(ca_k,hashes.SHA256())
pem=lambda c:c.public_bytes(serialization.Encoding.PEM)
kpem=lambda k:k.private_bytes(serialization.Encoding.PEM,serialization.PrivateFormat.PKCS8,serialization.NoEncryption())

class Mock:
 def __init__(self):self.reset()
 def reset(self):
  self.perfil='form';self.envios=[];self.consulta=None;self.rechazar=None;self.ct_token=[];self.delay=0;self.redirect=False;self.big=False;self.hash_repr='hex';self.send_status=None;self.poll_status=None

M=Mock()
class H(BaseHTTPRequestHandler):
 def log_message(self,*a):pass
 def _send(self,status,obj=None,ct='application/json',raw=None,headers=()):
  body=raw if raw is not None else (json.dumps(obj).encode() if obj is not None else b'')
  self.send_response(status);self.send_header('Content-Type',ct);self.send_header('Content-Length',str(len(body)))
  for k,v in headers:self.send_header(k,v)
  try:self.end_headers();self.wfile.write(body)
  except (BrokenPipeError,ConnectionResetError,ssl.SSLError):pass  # Expected client timeout/size-limit disconnect.
 def do_POST(self):
  n=int(self.headers.get('Content-Length','0'));data=self.rfile.read(n)
  if M.delay:time.sleep(M.delay)
  if self.path.startswith('/v1/clientessol/'):
   M.ct_token.append(self.headers.get('Content-Type'))
   if M.redirect:return self._send(302,{},headers=(('Location','https://example.invalid/'),))
   want='application/x-www-form-urlencoded' if M.perfil=='form' else 'Application/json'
   if self.headers.get('Content-Type')!=want:return self._send(415,{'cod':'415','msg':'unsupported'})
   q={k:v[0] for k,v in parse_qs(data.decode()).items()}
   ok=q.get('grant_type')=='password' and q.get('client_secret')==CRED.client_secret and q.get('username')==RUC+CRED.usuario_sol and q.get('password')==CRED.clave_sol
   if not ok:return self._send(401,{'cod':'401','msg':'Unauthorized '+CRED.client_secret})
   if M.big:return self._send(200,raw=b'x'*9_000_000)
   return self._send(200,{'access_token':TOKEN,'token_type':'JWT','expires_in':3600})
  if self.path.startswith('/v1/contribuyente/gem/comprobantes/'):
   if self.headers.get('Authorization')!='Bearer '+TOKEN:return self._send(401,{'cod':'401'})
   if M.send_status:return self._send(M.send_status,{})
   a=json.loads(data)['archivo'];z=base64.b64decode(a['arcGreZip']);h=hashlib.sha256(z)
   expected=h.hexdigest() if M.hash_repr=='hex' else base64.b64encode(h.digest()).decode()
   if a['hashZip']!=expected:return self._send(422,{'cod':'422','errors':[{'codError':'0156','desError':'hash'}]})
   if M.rechazar:return self._send(422,{'cod':'422','errors':[{'codError':M.rechazar,'desError':'x'}]})
   M.envios.append(a['nomArchivo']);return self._send(200,{'numTicket':str(uuid.uuid4()),'fecRecepcion':'2026-10-29T10:00:00'})
  self._send(404,{})
 def do_GET(self):
  if self.headers.get('Authorization')!='Bearer '+TOKEN:return self._send(401,{'cod':'401'})
  if M.poll_status:return self._send(M.poll_status,{})
  self._send(200,M.consulta)

@pytest.fixture(scope='module')
def env(tmp_path_factory):
 d=tmp_path_factory.mktemp('mock');ca_k,ca_c=ca('MOCK TLS ROOT CA')
 sk,sc=issue(ca_k,ca_c,x509.Name([x509.NameAttribute(NameOID.COMMON_NAME,'api-cpe.sunat.gob.pe')]),san=['api-cpe.sunat.gob.pe','api-seguridad.sunat.gob.pe'],usage=False)
 (d/'srv.pem').write_bytes(pem(sc));(d/'srv.key').write_bytes(kpem(sk));(d/'ca.pem').write_bytes(pem(ca_c))
 sctx=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER);sctx.load_cert_chain(d/'srv.pem',d/'srv.key')
 srv=ThreadingHTTPServer(('127.0.0.1',0),H);srv.socket=sctx.wrap_socket(srv.socket,server_side=True)
 th=threading.Thread(target=srv.serve_forever,daemon=True);th.start()
 port=srv.server_address[1];dest={h:('127.0.0.1',port) for h in ('api-cpe.sunat.gob.pe','api-seguridad.sunat.gob.pe')}
 try:
  with permitir_tcp_local('127.0.0.1',port):
   yield dict(dir=d,dest=dest,cafile=str(d/'ca.pem'))
 finally:
  srv.shutdown();srv.server_close();th.join(timeout=5)

def transporte(env,**kw):return TransporteHttpsSunat(contexto_tls=ssl.create_default_context(cafile=env['cafile']),destinos=env['dest'],tiempos=kw.pop('tiempos',Tiempos(2,2)),**kw)
def hab(**kw):
 base=dict(ruc=RUC,modo='EMISION',perfil_token=PerfilToken.STANDARD_FORM,aprobado_por='Responsable Prueba',aprobado_en=NOW-timedelta(hours=1),valido_hasta=NOW+timedelta(hours=1),referencia='TEST-LOCAL',representacion_hashzip='hex')
 base.update(kw);return Habilitacion(**base)
def cliente(env,**kw):return ClienteSunatGre(transporte(env),hab(**kw),lambda ruc:CRED)
@pytest.fixture(autouse=True)
def _reset():M.reset()

# --- transport / TLS
def test_tls_verified_token_ok(env):
 t=cliente(env).token();assert t.tipo=='Bearer' and t.valor==TOKEN and M.ct_token==['application/x-www-form-urlencoded']
def test_untrusted_ca_is_rejected(env):
 c=ClienteSunatGre(TransporteHttpsSunat(destinos=env['dest'],tiempos=Tiempos(2,2)),hab(),lambda r:CRED)
 with pytest.raises(ErrorConector,match='TLS_RECHAZADO'):c.token()
def test_insecure_context_and_foreign_hosts_refused(env):
 ctx=ssl.create_default_context();ctx.check_hostname=False;ctx.verify_mode=ssl.CERT_NONE
 with pytest.raises(ErrorConector,match='TLS_SIN_VERIFICACION'):TransporteHttpsSunat(contexto_tls=ctx)
 with pytest.raises(ErrorConector,match='DESTINO_NO_PERMITIDO'):TransporteHttpsSunat(destinos={'evil.example':('127.0.0.1',1)})
 t=transporte(env)
 for url in ('http://api-cpe.sunat.gob.pe/v1/x','https://evil.example/x','https://api-cpe.sunat.gob.pe:8443/x','https://u:p@api-cpe.sunat.gob.pe/x'):
  with pytest.raises(ErrorConector,match='URL_NO_PERMITIDA'):t.solicitar('GET',url,{})
def test_redirect_not_followed(env):
 M.redirect=True
 with pytest.raises(ErrorOAuth) as e:cliente(env).token()
 assert e.value.fallo==Fallo.RESPUESTA_NO_DOCUMENTADA
def test_timeout(env):
 M.delay=3
 c=ClienteSunatGre(transporte(env,tiempos=Tiempos(1,1)),hab(),lambda r:CRED)
 with pytest.raises(ErrorOAuth) as e:c.token()
 assert e.value.fallo==Fallo.TIEMPO_AGOTADO
def test_oversized_response(env):
 M.big=True
 with pytest.raises(ErrorConector,match='RESPUESTA_DEMASIADO_GRANDE'):cliente(env).token()

# --- habilitacion / profiles
def test_no_habilitacion_no_traffic(env):
 with pytest.raises(ErrorConector,match='NO_HABILITADA'):ClienteSunatGre(transporte(env),None,lambda r:CRED)
@pytest.mark.parametrize('kw,err',[(dict(valido_hasta=NOW-timedelta(minutes=1)),'FUERA_DE_VIGENCIA'),
 (dict(modo='SOLO_TOKEN'),'SOLO_TOKEN'),(dict(representacion_hashzip=None),'HASHZIP_NO_CONFIRMADA')])
def test_habilitacion_blocks_emission(env,kw,err):
 with pytest.raises(ErrorConector,match=err):cliente(env,**kw).enviar(f'{kw.get("ruc",RUC)}-09-T001-1.xml',b'<x/>')
 assert M.envios==[]
def test_habilitacion_of_other_ruc_refused():
 with pytest.raises(ErrorConector,match='OTRO_RUC'):hab().exigir('20999999991','EMISION',NOW)
def test_solo_token_mode_returns_only_safe_facts(env):
 r=cliente(env,modo='SOLO_TOKEN',representacion_hashzip=None).prueba_solo_token()
 assert r['obtenido'] and TOKEN not in json.dumps(r) and CRED.client_secret not in json.dumps(r)
def test_manual_literal_profile_and_415(env):
 M.perfil='json'
 assert cliente(env,perfil_token=PerfilToken.GRE_MANUAL_LITERAL).token().valor==TOKEN
 with pytest.raises(ErrorOAuth) as e:cliente(env).token()
 assert e.value.fallo==Fallo.MEDIA_TYPE_NO_SOPORTADO and M.ct_token[-1]=='application/x-www-form-urlencoded'  # no silent switch
def test_bad_credentials_401_sanitized(env):
 c=ClienteSunatGre(transporte(env),hab(),lambda r:CredencialesMemoria(CRED.client_id,'otro-secreto','USUMOCK1','x'))
 with pytest.raises(ErrorOAuth) as e:c.token()
 assert e.value.fallo==Fallo.CREDENCIAL_RECHAZADA and CRED.client_secret not in str(e.value)
def test_habilitacion_json_validation():
 ok=habilitacion_desde_json(dict(ruc=RUC,modo='EMISION',perfil_token='STANDARD_FORM',aprobado_por='X',aprobado_en=NOW.isoformat(),valido_hasta=(NOW+timedelta(days=1)).isoformat(),referencia='R',representacion_hashzip='hex'))
 assert ok.modo=='EMISION'
 for bad in (dict(modo='TODO'),dict(valido_hasta=(NOW+timedelta(days=400)).isoformat()),dict(aprobado_por=' '),dict(aprobado_en='2026-10-29T10:00:00')):
  data=dict(ruc=RUC,modo='EMISION',perfil_token='STANDARD_FORM',aprobado_por='X',aprobado_en=NOW.isoformat(),valido_hasta=(NOW+timedelta(days=1)).isoformat(),referencia='R');data.update(bad)
  with pytest.raises(ErrorConector):habilitacion_desde_json(data)

# --- send / hashZip / ticket / status
@pytest.mark.parametrize('repr_',['hex','base64'])
def test_send_hashzip_representation_and_ticket(env,repr_):
 M.hash_repr=repr_
 t=cliente(env,representacion_hashzip=repr_).enviar(f'{RUC}-09-T001-7.xml',b'<DespatchAdvice/>')
 assert uuid.UUID(t.ticket) and M.envios==[f'{RUC}-09-T001-7.zip']
def test_wrong_hash_representation_rejected_by_server(env):
 M.hash_repr='base64'
 with pytest.raises(ErrorSunat) as e:cliente(env,representacion_hashzip='hex').enviar(f'{RUC}-09-T001-8.xml',b'<x/>')
 assert e.value.status==422 and e.value.codigos==('0156',) and not e.value.reintentable
def test_send_name_must_belong_to_ruc(env):
 for bad in ('20999999991-09-T001-1.xml',f'{RUC}-01-F001-1.xml',f'{RUC}-09-T001-0.xml'):
  with pytest.raises(ErrorConector,match='NOMBRE_ARCHIVO_INVALIDO'):cliente(env).enviar(bad,b'<x/>')
 assert M.envios==[]
def test_status_98_99_and_contract_violations(env):
 c=cliente(env)
 M.consulta={'codRespuesta':'98'};assert c.consultar(uuid.uuid4()).codigo=='98'
 M.consulta={'codRespuesta':'99','indCdrGenerado':'0','error':{'numError':'2335','desError':'x'}}
 r=c.consultar(uuid.uuid4());assert r.codigo=='99' and r.codigos==('2335',) and r.cdr_zip is None
 for bad in ({'codRespuesta':'7'},{'codRespuesta':'98','arcCdr':'AA=='},{'codRespuesta':'0','indCdrGenerado':'2'},{'codRespuesta':'0','indCdrGenerado':'1','arcCdr':'%%%'}):
  M.consulta=bad
  with pytest.raises(ErrorSunat):c.consultar(uuid.uuid4())

# --- CDR authenticity
@pytest.fixture(scope='module')
def sunat_pki():
 ca_k,ca_c=ca('MOCK SUNAT ROOT');sk,sc=issue(ca_k,ca_c,x509.Name([x509.NameAttribute(NameOID.COMMON_NAME,'MOCK SUNAT CDR SIGNER')]))
 return dict(ca=pem(ca_c),key=kpem(sk),cert=pem(sc))
IDN=Identidad(1,1,1,1,RUC,'T001',7)
def cdr(pki,*,ruc=RUC,doc='T001-7',code='0',note=None,tamper=False,name=None,doctype=None):
 ar='urn:oasis:names:specification:ubl:schema:xsd:ApplicationResponse-2';cac=Identidad and 'urn:oasis:names:specification:ubl:schema:xsd:CommonAggregateComponents-2';cbc='urn:oasis:names:specification:ubl:schema:xsd:CommonBasicComponents-2'
 r=E.Element('{%s}ApplicationResponse'%ar,nsmap={None:ar,'cac':cac,'cbc':cbc})
 E.SubElement(r,'{%s}ID'%cbc).text='CDR-1'
 if note:E.SubElement(r,'{%s}Note'%cbc).text=note
 rp=E.SubElement(E.SubElement(r,'{%s}ReceiverParty'%cac),'{%s}PartyIdentification'%cac);E.SubElement(rp,'{%s}ID'%cbc).text=ruc
 dr=E.SubElement(r,'{%s}DocumentResponse'%cac);rs=E.SubElement(dr,'{%s}Response'%cac);E.SubElement(rs,'{%s}ResponseCode'%cbc).text=code
 E.SubElement(rs,'{%s}Description'%cbc).text='La Guia ha sido aceptada' if code=='0' else 'Rechazo'
 E.SubElement(E.SubElement(dr,'{%s}DocumentReference'%cac),'{%s}ID'%cbc).text=doc
 if doctype is not None:E.SubElement(dr.find('{%s}DocumentReference'%cac),'{%s}DocumentTypeCode'%cbc).text=doctype
 signed=XMLSigner().sign(r,key=pki['key'],cert=pki['cert'].decode())
 xml=E.tostring(signed,xml_declaration=True,encoding='UTF-8')
 if tamper:xml=xml.replace(b'>'+code.encode()+b'</cbc:ResponseCode>',b'>4321</cbc:ResponseCode>')
 b=BytesIO()
 with ZipFile(b,'w',ZIP_DEFLATED) as z:z.writestr(name or 'R-'+IDN.nombre,xml)
 return b.getvalue()
def test_cdr_accepted_only_with_valid_signature_and_anchor(sunat_pki):
 z=cdr(sunat_pki)
 assert verificar_cdr(z,IDN).estado=='NO_VERIFICADA'  # no trust anchor configured
 d=verificar_cdr(z,IDN,anclas_pem=(sunat_pki['ca'],));assert d.estado=='ACEPTADA' and d.confiable and d.codigo=='0'
def test_cdr_observed_rejected_exception(sunat_pki):
 a=(sunat_pki['ca'],)
 profile={'4000':'ACEPTADA_CON_OBSERVACIONES','2335':'RECHAZADA','0150':'EXCEPCION'}  # Synthetic test profile, not an official catalogue.
 assert verificar_cdr(cdr(sunat_pki,note='4287 - observacion'),IDN,anclas_pem=a).estado=='ACEPTADA_CON_OBSERVACIONES'
 assert verificar_cdr(cdr(sunat_pki,code='4000'),IDN,anclas_pem=a,clasificacion_codigos=profile).estado=='ACEPTADA_CON_OBSERVACIONES'
 assert verificar_cdr(cdr(sunat_pki,code='2335'),IDN,anclas_pem=a,clasificacion_codigos=profile).estado=='RECHAZADA'
 assert verificar_cdr(cdr(sunat_pki,code='0150'),IDN,anclas_pem=a,clasificacion_codigos=profile).estado=='EXCEPCION'
def test_cdr_tampered_foreign_or_untrusted(sunat_pki):
 a=(sunat_pki['ca'],)
 assert verificar_cdr(cdr(sunat_pki,tamper=True),IDN,anclas_pem=a).motivo=='FIRMA_CDR_INVALIDA'
 other_k,other_c=ca('OTHER ROOT');assert verificar_cdr(cdr(sunat_pki),IDN,anclas_pem=(pem(other_c),)).motivo=='CERTIFICADO_CDR_NO_ENCADENA_A_SUNAT'
 from app.services.gre_cdr_offline import ErrorCdr
 for kw in (dict(ruc='20999999991'),dict(doc='T001-8'),dict(name='R-otro.xml')):
  with pytest.raises(ErrorCdr):verificar_cdr(cdr(sunat_pki,**kw),IDN,anclas_pem=a)

# --- productive signer
def p12(k,c,pw=b'pw-mock'):
 from cryptography.hazmat.primitives.serialization import pkcs12,BestAvailableEncryption
 return pkcs12.serialize_key_and_certificates(b'x',k,c,None,BestAvailableEncryption(pw))
def emitter(ca_k,ca_c,cn='EMPRESA EMISORA SAC',ruc=RUC):
 return issue(ca_k,ca_c,x509.Name([x509.NameAttribute(NameOID.COMMON_NAME,cn),x509.NameAttribute(NameOID.SERIAL_NUMBER,ruc)]))
def test_productive_signer_requires_ca_chain_and_ruc():
 ca_k,ca_c=ca('MOCK ENTIDAD CERTIFICADORA');k,c=emitter(ca_k,ca_c)
 f,cert=cargar_firmante_productivo(p12(k,c),b'pw-mock',ruc=RUC,tenant_id=1,anclas_ca_pem=(pem(ca_c),))
 assert resumen_certificado(cert)['ruc']==RUC
 for args,err in (((p12(k,c),b'pw-mock'),dict(ruc='20999999991')),):
  with pytest.raises(ErrorConector,match='CERTIFICADO_NO_VALIDO'):cargar_firmante_productivo(*args,tenant_id=1,anclas_ca_pem=(pem(ca_c),),**err)
 with pytest.raises(ErrorConector,match='SIN_CA_EMISORA'):cargar_firmante_productivo(p12(k,c),b'pw-mock',ruc=RUC,tenant_id=1,anclas_ca_pem=())
 o_k,o_c=ca('OTRA CA');
 with pytest.raises(ErrorConector,match='NO_ENCADENA'):cargar_firmante_productivo(p12(k,c),b'pw-mock',ruc=RUC,tenant_id=1,anclas_ca_pem=(pem(o_c),))
 dk,dc=emitter(ca_k,ca_c,cn='KARDEX PILOTO DEMO SINTETICO')
 with pytest.raises(ErrorConector,match='DE_PRUEBA'):cargar_firmante_productivo(p12(dk,dc),b'pw-mock',ruc=RUC,tenant_id=1,anclas_ca_pem=(pem(ca_c),))
def test_pilot_demo_certificate_can_never_sign_officially():
 sk=key();n=x509.Name([x509.NameAttribute(NameOID.COMMON_NAME,'EMISOR'),x509.NameAttribute(NameOID.SERIAL_NUMBER,RUC)])
 sc=(x509.CertificateBuilder().subject_name(n).issuer_name(n).public_key(sk.public_key()).serial_number(1).not_valid_before(NOW-timedelta(days=1)).not_valid_after(NOW+timedelta(days=1))
  .add_extension(x509.KeyUsage(digital_signature=True,content_commitment=False,key_encipherment=False,data_encipherment=False,key_agreement=False,key_cert_sign=False,crl_sign=False,encipher_only=None,decipher_only=None),critical=True).sign(sk,hashes.SHA256()))
 with pytest.raises(ErrorConector,match='AUTOFIRMADO'):cargar_firmante_productivo(p12(sk,sc),b'pw-mock',ruc=RUC,tenant_id=1,anclas_ca_pem=(pem(sc),))

def test_no_secret_in_reprs(env):
 c=cliente(env);c.token();text=repr(c)+repr(c._t)+repr(c._token)
 assert TOKEN not in text and CRED.client_secret not in text

def test_cdr_nested_signed_document_cannot_authenticate_unsigned_result(sunat_pki):
 """A valid signature over a nested rejection must not authenticate an outer acceptance."""
 from copy import deepcopy
 with ZipFile(BytesIO(cdr(sunat_pki,code='2335'))) as z: signed=E.fromstring(z.read(z.infolist()[0]))
 signed.remove(signed.find('{http://www.w3.org/2000/09/xmldsig#}Signature'))
 signed.set('Id','signed-result')
 signed=XMLSigner().sign(signed,key=sunat_pki['key'],cert=sunat_pki['cert'].decode(),reference_uri='#signed-result')
 outer=deepcopy(signed)
 outer.attrib.pop('Id')
 ns={'ds':'http://www.w3.org/2000/09/xmldsig#','cac':'urn:oasis:names:specification:ubl:schema:xsd:CommonAggregateComponents-2','cbc':'urn:oasis:names:specification:ubl:schema:xsd:CommonBasicComponents-2'}
 sig=outer.find('ds:Signature',ns);outer.remove(sig)
 outer.find('cac:DocumentResponse/cac:Response/cbc:ResponseCode',ns).text='0'
 E.SubElement(outer,'unsigned-container').append(signed)
 b=BytesIO()
 with ZipFile(b,'w',ZIP_DEFLATED) as z:z.writestr('R-'+IDN.nombre,E.tostring(outer))
 result=verificar_cdr(b.getvalue(),IDN,anclas_pem=(sunat_pki['ca'],))
 assert not result.confiable and result.estado=='NO_VERIFICADA'

def test_direct_habilitacion_constructor_cannot_bypass_validation():
 for kw in (dict(perfil_token='STANDARD_FORM'),dict(aprobado_por=' '),dict(referencia=''),
            dict(valido_hasta=NOW+timedelta(days=400)),dict(aprobado_en=NOW.replace(tzinfo=None))):
  with pytest.raises(ErrorConector):hab(**kw)

def test_local_transport_is_explicitly_simulated_and_only_loopback(env):
 assert transporte(env).simulado is True
 for dest in (('example.invalid',443),('8.8.8.8',443),('127.0.0.1',0)):
  with pytest.raises(ErrorConector,match='DESTINO_LOCAL_INVALIDO'):
   TransporteHttpsSunat(destinos={'api-cpe.sunat.gob.pe':dest})

def test_partial_local_mapping_cannot_fall_through_to_official_host(env,monkeypatch):
 def no_network(*args,**kwargs):raise AssertionError('No network allowed for an unmapped host')
 monkeypatch.setattr('socket.create_connection',no_network)
 t=TransporteHttpsSunat(contexto_tls=ssl.create_default_context(cafile=env['cafile']),
  destinos={'api-cpe.sunat.gob.pe':env['dest']['api-cpe.sunat.gob.pe']})
 with pytest.raises(ErrorConector,match='DESTINO_LOCAL_NO_CONFIGURADO'):
  ClienteSunatGre(t,hab(),lambda r:CRED).token()

def test_official_transport_default_blocks_before_socket_creation(monkeypatch):
 def no_network(*a,**k):raise AssertionError('socket must not be reached')
 monkeypatch.setattr('socket.create_connection',no_network)
 with pytest.raises(ErrorConector,match='CONEXION_OFICIAL_DESACTIVADA'):
  TransporteHttpsSunat().solicitar('GET','https://api-cpe.sunat.gob.pe/v1/x',{})
 with pytest.raises(ErrorConector,match='CONFIGURACION_OFICIAL_NO_VINCULADA'):
  ClienteSunatGre(TransporteHttpsSunat(),hab(),lambda r:CRED)

@pytest.mark.parametrize('status',[400,401,403,404,409,415,429,500,502,503,504])
def test_http_statuses_do_not_retry_post_and_classify_safe_get(env,status):
 M.send_status=status
 c=cliente(env)
 with pytest.raises(ErrorSunat) as error:c.enviar(f'{RUC}-09-T001-7.xml',b'<DespatchAdvice/>')
 assert error.value.status==status and not error.value.reintentable
 assert M.envios==[]
 M.poll_status=status
 with pytest.raises(ErrorSunat) as error:c.consultar(uuid.uuid4())
 assert error.value.status==status
 assert error.value.reintentable==(status in (429,500,502,503,504))
