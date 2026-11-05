"""GRE outbox, WORKER side only (architecture B, revisions e5c1..b9c4). Inert: nothing in the app imports or schedules it.

Successor of the held B2A candidate adapter. It never writes session context: isolation comes from the PostgreSQL
login itself (worker policies match current_user against gre5e_worker_scope). Before every transaction it verifies
that the connection is a dedicated, unprivileged worker login bound to exactly the tenant+empresa of the identity,
and that the operator configured bounded lock/statement timeouts on the engine. Anything else fails closed.
The backend side (preparar/pendiente) needs the kardex.gre5e_* scope and stays held: proyecto_scope.py is the only
authorized context writer for backend sessions. No HTTP client here: transmission is out of scope.
"""
import json,re,uuid,hashlib
from contextlib import contextmanager
from datetime import datetime
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError,IntegrityError
from .contracts import Estado,ErrorConector,Conflicto,NoEncontrado
from .packet import integridad

def canonical(value):return json.dumps(value,sort_keys=True,separators=(',',':'),ensure_ascii=False)

WORKER_GROUP='kardex_gre_worker'
FORBIDDEN_GROUPS=('kardex_gre_backend','kardex_gre_owner')
MAX_TIMEOUT_MS=60000

class OutboxTrabajadorPostgres:
 def __init__(self,engine,*,lease_seconds=30):
  if engine.dialect.name!='postgresql':raise ErrorConector('Requiere PostgreSQL')
  if type(lease_seconds) not in (int,float) or not .01<=lease_seconds<=300:raise ErrorConector('Duración de reclamo inválida')
  self.lease_seconds=lease_seconds;self.engine=engine;self.table='"public".gre_outbox_5e';self.audit='"public".gre_outbox_eventos_5e'
 def _verificar(self,c,i):
  who=c.execute(text('''SELECT current_user=session_user,r.rolsuper,r.rolbypassrls,r.rolcanlogin,
    pg_has_role(current_user,:w,'MEMBER'),pg_has_role(current_user,:b,'MEMBER') OR pg_has_role(current_user,:o,'MEMBER')
    FROM pg_roles r WHERE r.rolname=current_user'''),dict(w=WORKER_GROUP,b=FORBIDDEN_GROUPS[0],o=FORBIDDEN_GROUPS[1])).one()
  if not who[0] or who[1] or who[2] or not who[3] or not who[4] or who[5]:raise ErrorConector('IDENTIDAD_TRABAJADOR_NO_AUTORIZADA')
  scope=c.execute(text('SELECT tenant_id,empresa_id FROM public.gre5e_worker_scope')).all()
  if [tuple(r) for r in scope]!=[(i.tenant_id,i.empresa_id)]:raise ErrorConector('IDENTIDAD_TRABAJADOR_NO_AUTORIZADA')
  limits=dict(c.execute(text("SELECT name,setting::int FROM pg_settings WHERE name IN ('lock_timeout','statement_timeout')")).all())
  if any(not 0<limits.get(k,0)<=MAX_TIMEOUT_MS for k in ('lock_timeout','statement_timeout')):raise ErrorConector('LIMITES_DE_ESPERA_NO_CONFIGURADOS')
 @contextmanager
 def _tx(self,i):
  with self.engine.begin() as c:self._verificar(c,i);yield c
 @contextmanager
 def _read(self,i):
  with self.engine.connect().execution_options(isolation_level='REPEATABLE READ') as c:self._verificar(c,i);yield c
 def _where(self,i,envio):return dict(id=str(envio),tenant=i.tenant_id,empresa=i.empresa_id,ruc=i.ruc)
 def _row(self,c,i,envio,*,lock=False):
  r=c.execute(text(f'SELECT * FROM {self.table} WHERE id=:id AND tenant_id=:tenant AND empresa_id=:empresa AND ruc=:ruc'+(' FOR UPDATE' if lock else '')),self._where(i,envio)).mappings().one_or_none()
  if r is None:raise NoEncontrado('Envío no disponible en este ámbito')
  if (r['guia_id'],r['serie'],r['correlativo'])!=(i.guia_id,i.serie,i.correlativo):raise NoEncontrado('Envío no disponible en este ámbito')
  return dict(r)
 def _event(self,c,i,row,tipo):
  last=c.execute(text(f'SELECT hash_evento FROM {self.audit} WHERE envio_id=:id ORDER BY secuencia DESC LIMIT 1'),dict(id=row['id'])).scalar_one_or_none() or '0'*64
  payload=dict(envio=str(row['id']),tenant=i.tenant_id,empresa=i.empresa_id,actor=i.actor_id,operacion=str(row['operacion_id']),version=row['version'],estado=row['estado'],issue=row['issue'],tipo=tipo,
   guia=row['guia_id'],ruc=row['ruc'],serie=row['serie'],correlativo=row['correlativo'],hash_xml=row['hash_xml'],hash_zip=row['hash_zip'],
   at=c.exec_driver_sql('SELECT clock_timestamp()').scalar_one().isoformat(),recibo=row['recibo'])
  value=canonical(payload);digest=hashlib.sha256((last+value).encode()).hexdigest()
  c.execute(text(f'''INSERT INTO {self.audit}(envio_id,tenant_id,empresa_id,actor_id,payload,hash_anterior,hash_evento)
   VALUES(:id,:t,:e,:a,CAST(:p AS jsonb),:prev,:hash)'''),dict(id=row['id'],t=i.tenant_id,e=i.empresa_id,a=i.actor_id,p=value,prev=last,hash=digest))
 def obtener(self,i,envio):
  with self._read(i) as c:
   row=self._row(c,i,envio);self._events(c,i,row)
  integridad(i,bytes(row['xml']),bytes(row['zip']),row['hash_xml'],row['hash_zip']);return row
 def reclamar(self,i,envio,tipo):
  try:return self._reclamar(i,envio,tipo)
  except DBAPIError as error:
   # Guide cancelled, exit reverted or under review (trigger v7_reclamo_envio): nothing was claimed.
   if 'V7_ENVIO_RETENIDO' in str(error.orig):raise ErrorConector('ENVIO_RETENIDO') from None
   raise
 def _reclamar(self,i,envio,tipo):
  if tipo not in ('ENVIO','CONSULTA'):raise ErrorConector('Tipo de operación inválido')
  with self._tx(i) as c:
   row=self._row(c,i,envio,lock=True)
   if row['lease_id'] is not None:return None  # Even expired POST needs explicit recovery, NEVER resending.
   if tipo=='ENVIO' and row['estado']!=Estado.PENDIENTE_ENVIO:return None
   if tipo=='CONSULTA' and (not row['ticket'] or row['estado'] not in (Estado.ENVIADA_CON_TICKET,Estado.EN_PROCESAMIENTO,Estado.RESULTADO_DESCONOCIDO,Estado.ERROR_TRANSPORTE)):return None
   integridad(i,bytes(row['xml']),bytes(row['zip']),row['hash_xml'],row['hash_zip'])
   token=str(uuid.uuid4());state=Estado.RESULTADO_DESCONOCIDO if tipo=='ENVIO' else row['estado']
   c.execute(text(f'''UPDATE {self.table} SET estado=:s,lease_id=:token,lease_tipo=:tipo,lease_hasta=clock_timestamp()+(:seconds * interval '1 second'),
    version=version+1,intentos=intentos+1,actualizado_en=clock_timestamp() WHERE id=:id'''),dict(s=state,token=token,tipo=tipo,id=row['id'],seconds=self.lease_seconds))
   row=self._row(c,i,envio);self._event(c,i,row,tipo+'_INICIADO')
   return dict(token=token,version=row['version'],tipo=tipo)
 def error_autenticacion(self,i,envio,status):
  with self._tx(i) as c:
   row=self._row(c,i,envio,lock=True)
   if row['estado']!=Estado.PENDIENTE_ENVIO or row['lease_id'] is not None:return
   receipt=dict(http_status=status if type(status) is int else None,origen='SIMULADOR_LOCAL',aceptacion_sunat=False)
   if not row['simulado']:
    receipt.update({k:row['recibo'][k] for k in ('origen','perfil_sha256','firma_sha256','aprobacion_referencia')})
   c.execute(text(f'''UPDATE {self.table} SET issue='AUTH_PREENVIO_FALLIDA',recibo=CAST(:r AS jsonb),version=version+1,
    actualizado_en=clock_timestamp() WHERE id=:id'''),dict(id=row['id'],r=canonical(receipt)))
   row=self._row(c,i,envio);self._event(c,i,row,'AUTH_FALLIDA_SIN_ENVIO')
 def finalizar(self,i,envio,reclamo,estado,*,issue,recibo=None,cdr=None):
  allowed=(Estado.ENVIADA_CON_TICKET,Estado.EN_PROCESAMIENTO,Estado.RESULTADO_DESCONOCIDO,Estado.ERROR_TRANSPORTE,Estado.ERROR_VALIDACION)
  if estado not in allowed or not re.fullmatch('[A-Z0-9_]{1,64}',issue):raise ErrorConector('Transición/issue no permitidos')
  receipt=recibo or {}
  permitted={'ticket','fecha','origen','aceptacion_sunat','http_status','codigos_negocio','codigo_rest','cdr_sha256','codigo_cdr_observado','cdr_estado','cdr_procedencia'}
  if set(receipt)-permitted or receipt.get('origen')!='SIMULADOR_LOCAL' or receipt.get('aceptacion_sunat') is not False:raise ErrorConector('Recibo no es evidencia offline saneada')
  status=receipt.get('http_status')
  if status is not None and (type(status) is not int or not 100<=status<=599):raise ErrorConector('Estado HTTP no saneado')
  codes=receipt.get('codigos_negocio',[])
  if not isinstance(codes,list) or len(codes)>100 or any(not isinstance(code,str) or not re.fullmatch('[0-9]{1,8}',code) for code in codes):raise ErrorConector('Códigos no saneados')
  if 'codigo_cdr_observado' in receipt and not re.fullmatch('[0-9]{1,8}',receipt['codigo_cdr_observado']):raise ErrorConector('Código CDR no saneado')
  if 'cdr_sha256' in receipt and not re.fullmatch('[0-9a-f]{64}',receipt['cdr_sha256']):raise ErrorConector('Hash CDR inválido')
  if receipt.get('cdr_procedencia','SIMULADOR_LOCAL')!='SIMULADOR_LOCAL' or not re.fullmatch('[A-Z_]{1,40}',receipt.get('cdr_estado','X')):raise ErrorConector('Recibo no es evidencia offline saneada')
  if 'codigo_rest' in receipt and receipt['codigo_rest'] not in ('98','99','0'):raise ErrorConector('Código REST desconocido')
  if 'fecha' in receipt:
   if not isinstance(receipt['fecha'],str) or not re.fullmatch('[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}',receipt['fecha']):raise ErrorConector('Fecha no saneada')
   datetime.fromisoformat(receipt['fecha'])
  if len(canonical(receipt))>6000:raise ErrorConector('Recibo excesivo')
  ticket=str(uuid.UUID(receipt['ticket'])) if receipt.get('ticket') else None
  try:
   with self._tx(i) as c:
    row=self._row(c,i,envio,lock=True)
    if not row['simulado']:raise ErrorConector('RECIBO_OFFLINE_EN_FILA_OFICIAL')
    if str(row['lease_id'])!=reclamo['token'] or row['version']!=reclamo['version'] or row['lease_tipo']!=reclamo['tipo']:raise Conflicto('Trabajador obsoleto o sin reclamo')
    if reclamo['tipo']=='CONSULTA' and ticket is not None and ticket!=str(row['ticket']):raise Conflicto('Ticket de consulta discordante')
    if estado==Estado.ENVIADA_CON_TICKET and (reclamo['tipo']!='ENVIO' or not ticket or not receipt.get('fecha')):raise ErrorConector('Recepción incompleta')
    if row['ticket'] and ticket and ticket!=str(row['ticket']):raise Conflicto('Ticket inmutable')
    c.execute(text(f'''UPDATE {self.table} SET estado=:s,issue=:issue,ticket=COALESCE(:ticket,ticket),recibo=CAST(:r AS jsonb),
     cdr=COALESCE(:cdr,cdr),hash_cdr=COALESCE(:hc,hash_cdr),lease_id=NULL,lease_tipo=NULL,lease_hasta=NULL,
     version=version+1,actualizado_en=clock_timestamp() WHERE id=:id'''),
     dict(s=str(estado),issue=issue,ticket=ticket,r=canonical(receipt),cdr=cdr,hc=hashlib.sha256(cdr).hexdigest() if cdr is not None else None,id=row['id']))
    row=self._row(c,i,envio);self._event(c,i,row,reclamo['tipo']+'_RESULTADO');return row
  except IntegrityError:raise Conflicto('Ticket/estado/integridad en conflicto') from None
 def finalizar_oficial(self,i,envio,reclamo,*,politica,ticket_consultado=None,ticket_recibido=None,respuesta=None,error=None,transporte_simulado):
  """Same scoped worker/lease/audit transaction; caller cannot supply a fiscal verdict.

  Only a confirmed policy verifies exact CDR bytes. Local transports categorically
  cannot write official rows. Direct calls in disposable tests exercise storage,
  never establish actual SUNAT provenance.
  """
  if transporte_simulado is not False:raise ErrorConector('TRANSPORTE_SIMULADO_NO_ES_OFICIAL')
  politica.exigir(i)
  try:
   with self._tx(i) as c:
    row=self._row(c,i,envio,lock=True)
    if row['simulado'] or row['recibo'].get('perfil_sha256')!=politica.sha256:raise ErrorConector('PROCEDENCIA_OFICIAL_DISCORDANTE')
    self._events(c,i,row)
    if str(row['lease_id'])!=reclamo['token'] or row['version']!=reclamo['version'] or row['lease_tipo']!=reclamo['tipo']:raise Conflicto('Trabajador obsoleto o sin reclamo')
    receipt={k:row['recibo'][k] for k in ('origen','perfil_sha256','firma_sha256','aprobacion_referencia')}
    state,issue='RESULTADO_DESCONOCIDO','ENVIO_INCIERTO' if reclamo['tipo']=='ENVIO' else 'CONSULTA_INCIERTA'
    ticket=str(row['ticket']) if row['ticket'] else None
    raw=None;trusted=False;accepted=False
    if error is not None:
     receipt['http_status']=getattr(error,'status',None)
    elif reclamo['tipo']=='ENVIO' and ticket_recibido is not None:
     ticket=str(uuid.UUID(str(ticket_recibido.ticket)))
     if row['ticket'] and ticket!=str(row['ticket']):raise Conflicto('Ticket inmutable')
     datetime.fromisoformat(ticket_recibido.fecha_recepcion)
     receipt['fecha']=ticket_recibido.fecha_recepcion
     state,issue='ENVIADA_CON_TICKET','TICKET_RECIBIDO'
    elif reclamo['tipo']=='CONSULTA' and respuesta is not None:
     if not ticket or ticket!=str(uuid.UUID(str(ticket_consultado))):raise Conflicto('Ticket de consulta discordante')
     receipt['codigo_rest']=respuesta.codigo
     receipt['codigos_negocio']=list(respuesta.codigos_negocio)
     raw=respuesta.cdr_zip
     if raw is not None:
      report=politica.verificar(raw,i)
      receipt.update(cdr_sha256=report.sha256,codigo_cdr_observado=report.codigo,estado_cdr=report.estado)
      if report.confiable:
       state,issue=report.estado,'CDR_VERIFICADA'
       trusted=True;accepted=state in ('ACEPTADA','ACEPTADA_CON_OBSERVACIONES')
      else:issue='CDR_NO_CONFIABLE'
     elif respuesta.codigo=='98':state,issue='EN_PROCESAMIENTO','REST_98'
     elif respuesta.codigo=='99':state,issue='ERROR_TRANSPORTE','REST_99_NO_ES_RECHAZO_CDR'
     else:issue='CDR_AUSENTE'
    else:raise ErrorConector('RESULTADO_OFICIAL_INCOMPLETO')
    receipt.update(ticket=ticket,aceptacion_sunat=accepted,cdr_confiable=trusted)
    c.execute(text(f'''UPDATE {self.table} SET estado=:s,issue=:issue,ticket=COALESCE(:ticket,ticket),recibo=CAST(:r AS jsonb),
      cdr=COALESCE(:cdr,cdr),hash_cdr=COALESCE(:hc,hash_cdr),aceptacion_sunat=:a,cdr_confiable=:trusted,
      lease_id=NULL,lease_tipo=NULL,lease_hasta=NULL,version=version+1,actualizado_en=clock_timestamp() WHERE id=:id'''),
      dict(s=state,issue=issue,ticket=ticket,r=canonical(receipt),cdr=raw,hc=hashlib.sha256(raw).hexdigest() if raw is not None else None,a=accepted,trusted=trusted,id=row['id']))
    row=self._row(c,i,envio);self._event(c,i,row,reclamo['tipo']+'_RESULTADO');return row
  except IntegrityError:raise Conflicto('Ticket/estado/integridad en conflicto') from None
 def recuperar(self,i,envio):
  with self._tx(i) as c:
   row=self._row(c,i,envio,lock=True)
   now=c.exec_driver_sql('SELECT clock_timestamp()').scalar_one()
   if row['lease_id'] is None:return row
   if row['lease_hasta']>now:raise Conflicto('Reclamo todavía activo')
   # Fence the lost worker; no automatic POST, even if it appears to have crashed before sending.
   c.execute(text(f'''UPDATE {self.table} SET lease_id=NULL,lease_tipo=NULL,lease_hasta=NULL,estado='RESULTADO_DESCONOCIDO',
    issue='TRABAJADOR_INTERRUMPIDO',version=version+1,actualizado_en=clock_timestamp() WHERE id=:id'''),dict(id=row['id']))
   row=self._row(c,i,envio);self._event(c,i,row,'RECUPERAR_SIN_REENVIO');return row
 def _events(self,c,i,row):
  events=[dict(r) for r in c.execute(text(f'SELECT * FROM {self.audit} WHERE envio_id=:id ORDER BY secuencia'),dict(id=row['id'])).mappings()]
  previous='0'*64
  for version,event in enumerate(events):
   if event['hash_anterior']!=previous or hashlib.sha256((previous+canonical(event['payload'])).encode()).hexdigest()!=event['hash_evento']:raise ErrorConector('Cadena de auditoría alterada')
   if event['payload']['version']!=version:raise ErrorConector('Falta una versión auditada')
   previous=event['hash_evento']
  if not events:raise ErrorConector('Envío sin auditoría')
  last=events[-1]['payload']
  wanted=dict(envio=str(row['id']),tenant=row['tenant_id'],empresa=row['empresa_id'],operacion=str(row['operacion_id']),version=row['version'],estado=row['estado'],issue=row['issue'],
   guia=row['guia_id'],ruc=row['ruc'],serie=row['serie'],correlativo=row['correlativo'],hash_xml=row['hash_xml'],hash_zip=row['hash_zip'],recibo=row['recibo'])
  if any(last.get(key)!=value for key,value in wanted.items()):raise ErrorConector('Estado/recibo discordante con auditoría')
  return events
 def eventos(self,i,envio):
  with self._read(i) as c:return self._events(c,i,self._row(c,i,envio))
