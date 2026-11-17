"""SIMULATED SUNAT GRE endpoints for development and automated tests. Loopback only; nothing here is SUNAT.

Serves the real REST paths (token, send, status) over real TLS for the two SUNAT hostnames, with a private CA created in
memory for this process, so the productive ClienteSunatGre/TransporteHttpsSunat code runs unchanged: TLS and hostname
verification, OAuth, hashZip, ticket, polling and a CDR XMLDSig-signed by a synthetic "SUNAT" signer. Every certificate
says SIMULADOR KARDEX; the transport it returns is marked simulado=True, so the outbox and the database can never turn a
simulated result into an official one. Synthetic credentials only: real credentials are never accepted or requested.

Scenarios, per document or as default:
  ACEPTADA            status 0 + CDR code 0
  OBSERVADA           status 0 + CDR code 0 with an observation note (4287)
  RECHAZADA           status 99 + CDR with rejection code 2335
  ERROR_SIN_CDR       status 99 without CDR (send error, codes in the body)
  PENDIENTE:<n>       status 98 for n polls, then ACEPTADA
Other controls: token_401 (OAuth rejects), vida_token (short expiry to exercise refresh) and envios (count per file name,
to prove that a retry never dispatches the same guide twice).
"""
from datetime import datetime,timedelta,timezone
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from io import BytesIO
from pathlib import Path
from urllib.parse import parse_qs
from zipfile import ZipFile,ZIP_DEFLATED
import base64,hashlib,json,re,secrets,ssl,tempfile,threading,uuid
from cryptography import x509
from cryptography.hazmat.primitives import hashes,serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import NameOID
from lxml import etree as E
from signxml import XMLSigner
from app.services.gre_cliente_offline import CredencialesMemoria
from .contracts import ErrorConector
from .oauth import PerfilToken,Tiempos
from .sunat_real import HOSTS,ClienteSunatGre,Habilitacion,TransporteHttpsSunat

ESCENARIOS=('ACEPTADA','OBSERVADA','RECHAZADA','ERROR_SIN_CDR','PENDIENTE')
NS_AR='urn:oasis:names:specification:ubl:schema:xsd:ApplicationResponse-2'
NS_CAC='urn:oasis:names:specification:ubl:schema:xsd:CommonAggregateComponents-2'
NS_CBC='urn:oasis:names:specification:ubl:schema:xsd:CommonBasicComponents-2'
REFERENCIA='SIMULADOR KARDEX: sin validez ante SUNAT'


def _clave():return rsa.generate_private_key(public_exponent=65537,key_size=2048)


def _ca(nombre,ahora,dias=30):
 k=_clave();n=x509.Name([x509.NameAttribute(NameOID.COMMON_NAME,nombre)])
 c=(x509.CertificateBuilder().subject_name(n).issuer_name(n).public_key(k.public_key()).serial_number(x509.random_serial_number())
  .not_valid_before(ahora-timedelta(days=1)).not_valid_after(ahora+timedelta(days=dias)).add_extension(x509.BasicConstraints(ca=True,path_length=None),critical=True)
  .add_extension(x509.KeyUsage(digital_signature=False,content_commitment=False,key_encipherment=False,data_encipherment=False,key_agreement=False,
   key_cert_sign=True,crl_sign=True,encipher_only=None,decipher_only=None),critical=True)
  .add_extension(x509.SubjectKeyIdentifier.from_public_key(k.public_key()),critical=False).sign(k,hashes.SHA256()))
 return k,c


def _emitido(ca_k,ca_c,nombre,ahora,*,hosts=None,dias=10):
 k=_clave();b=(x509.CertificateBuilder().subject_name(x509.Name([x509.NameAttribute(NameOID.COMMON_NAME,nombre)])).issuer_name(ca_c.subject)
  .public_key(k.public_key()).serial_number(x509.random_serial_number()).not_valid_before(ahora-timedelta(days=1)).not_valid_after(ahora+timedelta(days=dias))
  .add_extension(x509.AuthorityKeyIdentifier.from_issuer_public_key(ca_k.public_key()),critical=False)
  .add_extension(x509.SubjectKeyIdentifier.from_public_key(k.public_key()),critical=False))
 if hosts:
  b=(b.add_extension(x509.SubjectAlternativeName([x509.DNSName(h) for h in hosts]),critical=False)
   .add_extension(x509.ExtendedKeyUsage([x509.oid.ExtendedKeyUsageOID.SERVER_AUTH]),critical=False))
 else:
  b=b.add_extension(x509.KeyUsage(digital_signature=True,content_commitment=False,key_encipherment=True,data_encipherment=False,key_agreement=False,
   key_cert_sign=False,crl_sign=False,encipher_only=None,decipher_only=None),critical=True)
 return k,b.sign(ca_k,hashes.SHA256())


def _pem(c):return c.public_bytes(serialization.Encoding.PEM)
def _kpem(k):return k.private_bytes(serialization.Encoding.PEM,serialization.PrivateFormat.PKCS8,serialization.NoEncryption())


def _generar_pki(ahora,*,dias_ca=30,dias_hoja=10):
 """Fictitious PKI of the simulator (PEM strings). Every name says SIMULADOR KARDEX; nothing here is a real authority."""
 tls_k,tls_c=_ca('SIMULADOR KARDEX TLS CA',ahora,dias_ca)
 srv_k,srv_c=_emitido(tls_k,tls_c,'api-cpe.sunat.gob.pe',ahora,hosts=sorted(HOSTS),dias=dias_hoja)
 cdr_ca_k,cdr_ca_c=_ca('SIMULADOR KARDEX CDR CA',ahora,dias_ca)
 cdr_k,cdr_c=_emitido(cdr_ca_k,cdr_ca_c,'SIMULADOR KARDEX CDR',ahora,dias=dias_hoja)
 return {n:v.decode() for n,v in dict(ca_tls_pem=_pem(tls_c),srv_cert=_pem(srv_c),srv_key=_kpem(srv_k),ancla_cdr_pem=_pem(cdr_ca_c),
  cdr_cert=_pem(cdr_c),cdr_key=_kpem(cdr_k)).items()}


def cargar_pki(directorio):
 """The persisted fictitious PKI of a DEMO instance, created on first use (CA 10 years, leaves 1 year)."""
 d=Path(directorio);f=d/'pki_simulador.json'
 if not f.exists():
  d.mkdir(parents=True,exist_ok=True)
  f.write_text(json.dumps(_generar_pki(datetime.now(timezone.utc),dias_ca=3650,dias_hoja=365)),encoding='utf-8')
 return {k:v.encode() for k,v in json.loads(f.read_text(encoding='utf-8')).items()}


class SimuladorSunat:
 """One in-process simulator. Use as a context manager; it binds 127.0.0.1 on an ephemeral port and stops on exit."""
 def __init__(self,ruc,*,escenario='ACEPTADA',vida_token=3600,perfil=PerfilToken.STANDARD_FORM,representacion_hashzip='hex',pki_dir=None):
  if not re.fullmatch('[0-9]{11}',str(ruc)):raise ErrorConector('RUC inválido')
  self.ruc=ruc;self.perfil=perfil;self.representacion_hashzip=representacion_hashzip
  self.escenario=escenario;self.escenarios={};self.vida_token=vida_token;self.token_401=False
  self.envios={};self.tokens_emitidos=0;self.consultas={}
  self._tickets={};self._tokens={};self._lock=threading.Lock()
  self.credenciales=CredencialesMemoria('SIMULADOR-'+secrets.token_hex(6),secrets.token_urlsafe(18),'SIMUL01',secrets.token_urlsafe(12))
  pki=cargar_pki(pki_dir) if pki_dir else {k:v.encode() for k,v in _generar_pki(datetime.now(timezone.utc)).items()}
  self._cdr_k,self._cdr_c=pki['cdr_key'],pki['cdr_cert']   # PEM
  self.ca_tls_pem=pki['ca_tls_pem'];self.ancla_cdr_pem=pki['ancla_cdr_pem']
  with tempfile.TemporaryDirectory(prefix='kardex-sim-') as d:   # ssl needs files; synthetic keys only, removed at once
   (Path(d)/'s.pem').write_bytes(pki['srv_cert']);(Path(d)/'s.key').write_bytes(pki['srv_key'])
   self._ctx=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER);self._ctx.load_cert_chain(Path(d)/'s.pem',Path(d)/'s.key')
  self._srv=None;self._hilo=None

 def __repr__(self):return f'SimuladorSunat(ruc={self.ruc},escenario={self.escenario})'

 def __enter__(self):
  sim=self
  class Manejador(_Manejador):simulador=sim
  self._srv=ThreadingHTTPServer(('127.0.0.1',0),Manejador)
  self._srv.socket=self._ctx.wrap_socket(self._srv.socket,server_side=True)
  self._hilo=threading.Thread(target=self._srv.serve_forever,name='simulador-sunat',daemon=True);self._hilo.start()
  return self

 def __exit__(self,*exc):
  if self._srv is not None:self._srv.shutdown();self._srv.server_close();self._hilo.join(timeout=5);self._srv=None

 @property
 def puerto(self):return self._srv.server_address[1]
 @property
 def destinos(self):return {h:('127.0.0.1',self.puerto) for h in HOSTS}

 def transporte(self,*,tiempos=Tiempos(3,5)):
  return TransporteHttpsSunat(contexto_tls=ssl.create_default_context(cadata=self.ca_tls_pem.decode()),destinos=self.destinos,tiempos=tiempos)

 def habilitacion(self):
  ahora=datetime.now(timezone.utc)
  return Habilitacion(ruc=self.ruc,modo='EMISION',perfil_token=self.perfil,aprobado_por='SIMULADOR KARDEX',aprobado_en=ahora-timedelta(minutes=1),
   valido_hasta=ahora+timedelta(hours=12),referencia=REFERENCIA,representacion_hashzip=self.representacion_hashzip)

 def cliente(self,*,credenciales=None):
  """ClienteSunatGre (productive code) bound to this simulator: transport simulado=True, synthetic credentials only."""
  cred=credenciales or self.credenciales
  return ClienteSunatGre(self.transporte(),self.habilitacion(),lambda ruc:cred)

 # --- server side
 def _escenario(self,documento):
  e=self.escenarios.get(documento,self.escenario)
  nombre,_,n=e.partition(':')
  if nombre not in ESCENARIOS or (nombre=='PENDIENTE')!=bool(n) or (n and not n.isdigit()):raise ErrorConector('ESCENARIO_SIMULADOR_INVALIDO')
  return nombre,int(n or 0)

 def _cdr(self,nombre_xml,documento,codigo,nota=None):
  r=E.Element('{%s}ApplicationResponse'%NS_AR,nsmap={None:NS_AR,'cac':NS_CAC,'cbc':NS_CBC})
  E.SubElement(r,'{%s}ID'%NS_CBC).text='SIM-'+uuid.uuid4().hex[:12]
  E.SubElement(r,'{%s}IssueDate'%NS_CBC).text=datetime.now(timezone.utc).date().isoformat()
  if nota:E.SubElement(r,'{%s}Note'%NS_CBC).text=nota
  E.SubElement(E.SubElement(E.SubElement(r,'{%s}ReceiverParty'%NS_CAC),'{%s}PartyIdentification'%NS_CAC),'{%s}ID'%NS_CBC).text=self.ruc
  dr=E.SubElement(r,'{%s}DocumentResponse'%NS_CAC);rs=E.SubElement(dr,'{%s}Response'%NS_CAC)
  E.SubElement(rs,'{%s}ResponseCode'%NS_CBC).text=codigo
  E.SubElement(rs,'{%s}Description'%NS_CBC).text='SIMULADOR: la guía sería aceptada' if codigo=='0' else 'SIMULADOR: rechazo sintético'
  ref=E.SubElement(dr,'{%s}DocumentReference'%NS_CAC);E.SubElement(ref,'{%s}ID'%NS_CBC).text=documento
  E.SubElement(ref,'{%s}DocumentTypeCode'%NS_CBC).text='09'
  firmado=XMLSigner().sign(r,key=self._cdr_k,cert=self._cdr_c.decode())
  b=BytesIO()
  with ZipFile(b,'w',ZIP_DEFLATED) as z:z.writestr('R-'+nombre_xml,E.tostring(firmado,xml_declaration=True,encoding='UTF-8'))
  return b.getvalue()

 def _token_valido(self,cabecera):
  with self._lock:
   expira=self._tokens.get((cabecera or '').removeprefix('Bearer '))
  return expira is not None and datetime.now(timezone.utc)<expira


class _Manejador(BaseHTTPRequestHandler):
 simulador=None
 def log_message(self,*a):pass
 def _responder(self,status,obj=None):
  cuerpo=json.dumps(obj if obj is not None else {}).encode()
  self.send_response(status);self.send_header('Content-Type','application/json');self.send_header('Content-Length',str(len(cuerpo)))
  try:self.end_headers();self.wfile.write(cuerpo)
  except (BrokenPipeError,ConnectionResetError,ssl.SSLError):pass
 def do_POST(self):
  s=self.simulador;datos=self.rfile.read(min(int(self.headers.get('Content-Length','0')),8_000_000))
  if self.path.startswith('/v1/clientessol/'):
   q={k:v[0] for k,v in parse_qs(datos.decode('utf-8','replace')).items()}
   c=s.credenciales
   if s.token_401 or not (q.get('grant_type')=='password' and q.get('client_id')==c.client_id and q.get('client_secret')==c.client_secret
                          and q.get('username')==s.ruc+c.usuario_sol and q.get('password')==c.clave_sol):
    return self._responder(401,{'cod':'401','msg':'credenciales no validas (simulador)'})
   token='SIMULADOR.'+secrets.token_urlsafe(32)
   with s._lock:s._tokens[token]=datetime.now(timezone.utc)+timedelta(seconds=s.vida_token);s.tokens_emitidos+=1
   return self._responder(200,{'access_token':token,'token_type':'JWT','expires_in':s.vida_token})
  if self.path.startswith('/v1/contribuyente/gem/comprobantes/'):
   if not s._token_valido(self.headers.get('Authorization')):return self._responder(401,{'cod':'401'})
   nombre=self.path.rsplit('/',1)[-1]+'.xml'
   try:
    a=json.loads(datos)['archivo'];z=base64.b64decode(a['arcGreZip'],validate=True);h=hashlib.sha256(z)
    esperado=h.hexdigest() if s.representacion_hashzip=='hex' else base64.b64encode(h.digest()).decode()
    with ZipFile(BytesIO(z)) as zz:contenido=[i.filename for i in zz.infolist()]
   except (ValueError,KeyError,TypeError):return self._responder(400,{'cod':'400','errors':[{'codError':'0151','desError':'estructura'}]})
   if a.get('hashZip')!=esperado:return self._responder(422,{'cod':'422','errors':[{'codError':'0156','desError':'hash'}]})
   if a.get('nomArchivo')!=nombre[:-4]+'.zip' or contenido!=[nombre] or not nombre.startswith(s.ruc+'-09-'):
    return self._responder(422,{'cod':'422','errors':[{'codError':'0154','desError':'nombre'}]})
   ticket=str(uuid.uuid4())
   with s._lock:
    s.envios[nombre]=s.envios.get(nombre,0)+1;s._tickets[ticket]=nombre
   return self._responder(200,{'numTicket':ticket,'fecRecepcion':datetime.now().strftime('%Y-%m-%dT%H:%M:%S')})
  self._responder(404)
 def do_GET(self):
  s=self.simulador
  if not s._token_valido(self.headers.get('Authorization')):return self._responder(401,{'cod':'401'})
  ticket=self.path.rsplit('/',1)[-1]
  with s._lock:
   nombre=s._tickets.get(ticket)
   if nombre:s.consultas[ticket]=s.consultas.get(ticket,0)+1;vez=s.consultas[ticket]
  if not nombre:return self._responder(404,{'cod':'404'})
  documento=nombre[:-4].split('-09-',1)[1]
  escenario,n=s._escenario(documento)
  if escenario=='PENDIENTE' and vez<=n:return self._responder(200,{'codRespuesta':'98'})
  if escenario=='ERROR_SIN_CDR':
   return self._responder(200,{'codRespuesta':'99','indCdrGenerado':'0','error':{'numError':'1033','desError':'simulador: error de envío'}})
  if escenario=='RECHAZADA':
   cdr=s._cdr(nombre,documento,'2335')
   return self._responder(200,{'codRespuesta':'99','indCdrGenerado':'1','arcCdr':base64.b64encode(cdr).decode(),'error':{'numError':'2335','desError':'simulador'}})
  nota='4287 - SIMULADOR: observación sintética' if escenario=='OBSERVADA' else None
  self._responder(200,{'codRespuesta':'0','indCdrGenerado':'1','arcCdr':base64.b64encode(s._cdr(nombre,documento,'0',nota)).decode()})
