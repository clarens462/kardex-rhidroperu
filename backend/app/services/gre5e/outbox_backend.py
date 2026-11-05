"""GRE outbox, BACKEND side: prepare a verified packet and mark it pending. Never transmits, never claims, never sends.

Successor of the held B2A candidate (preparar/pendiente/obtener/eventos). It writes NO session context: it runs on the
caller's ORM transaction, whose kardex.gre5e_* scope was set by proyecto_scope.configurar_contexto_gre for exactly this
tenant+empresa+guide; without that binding it refuses before any SQL. RLS (revision a7b3) is the database backstop.
"""
import json,uuid,hashlib
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from .contracts import Estado,ErrorConector,Conflicto,NoEncontrado
from .packet import integridad

def canonical(value):return json.dumps(value,sort_keys=True,separators=(',',':'),ensure_ascii=False)

class OutboxPreparacion:
 table='"public".gre_outbox_5e';audit='"public".gre_outbox_eventos_5e'
 def __init__(self,db):
  if db.get_bind().dialect.name!='postgresql':raise ErrorConector('Requiere PostgreSQL')
  self.db=db
 def _c(self,i):
  bound=self.db.info.get('gre_contexto')
  if bound is None or bound[0] is not self.db.get_transaction():raise ErrorConector('CONTEXTO_GRE_AUSENTE')
  ctx=bound[1]
  if (ctx['tenant_id'],ctx['empresa_id'],ctx['ruc'],ctx['guia_id'])!=(i.tenant_id,i.empresa_id,i.ruc,i.guia_id):raise ErrorConector('CONTEXTO_GRE_DISCORDANTE')
  return self.db.connection()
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
 def existente(self,i):
  """The outbox row of this guide, if any (idempotency anchor: UNIQUE(tenant_id, guia_id))."""
  c=self._c(i)
  envio=c.execute(text(f'SELECT id FROM {self.table} WHERE tenant_id=:t AND empresa_id=:e AND guia_id=:g'),dict(t=i.tenant_id,e=i.empresa_id,g=i.guia_id)).scalar_one_or_none()
  return None if envio is None else self._row(c,i,envio)
 def preparar(self,i,paquete,operacion,*,configuracion_oficial=None):
  paquete.comprobar()
  if paquete.identidad!=i:raise ErrorConector('Paquete ajeno')
  c=self._c(i);operacion=str(uuid.UUID(str(operacion)))
  procedencia=None
  if configuracion_oficial is not None:
   from .persistencia_oficial import procedencia_preparacion
   procedencia=procedencia_preparacion(i,paquete,**configuracion_oficial)
  p=dict(id=str(uuid.uuid4()),t=i.tenant_id,e=i.empresa_id,g=i.guia_id,a=i.actor_id,r=i.ruc,s=i.serie,n=i.correlativo,
   op=operacion,xml=paquete.xml,zip=paquete.zip,hx=paquete.hash_xml,hz=paquete.hash_zip)
  extra_columns=',simulado,recibo' if procedencia is not None else ''
  extra_values=',false,CAST(:procedencia AS jsonb)' if procedencia is not None else ''
  if procedencia is not None:p['procedencia']=canonical(procedencia)
  try:
   with self.db.begin_nested():
    inserted=c.execute(text(f'''INSERT INTO {self.table}(id,tenant_id,empresa_id,guia_id,actor_id,ruc,tipo,serie,correlativo,operacion_id,xml,zip,hash_xml,hash_zip{extra_columns})
     VALUES(:id,:t,:e,:g,:a,:r,'09',:s,:n,:op,:xml,:zip,:hx,:hz{extra_values}) ON CONFLICT DO NOTHING RETURNING id'''),p).scalar_one_or_none()
  except IntegrityError:raise Conflicto('Relación origen/identidad o integridad rechazada') from None
  if inserted:
   row=self._row(c,i,inserted,lock=True);self._event(c,i,row,'PREPARAR');return row
  row=self.existente(i)
  if row is not None and (row['simulado'] is not (procedencia is None) or
    (procedencia is not None and any(row['recibo'].get(k)!=v for k,v in procedencia.items()))):
   raise Conflicto('Procedencia de preparación inmutable')
  if row is None or (row['hash_xml'],row['hash_zip'],str(row['operacion_id']))!=(p['hx'],p['hz'],operacion):
   raise Conflicto('La guía ya tiene una preparación registrada con otros datos')
  return row
 def pendiente(self,i,envio):
  c=self._c(i);row=self._row(c,i,envio,lock=True)
  if row['estado']==Estado.PENDIENTE_ENVIO:return row
  if row['estado']!=Estado.PREPARADA:raise Conflicto('No se reabre un resultado incierto')
  c.execute(text(f"UPDATE {self.table} SET estado='PENDIENTE_ENVIO',version=version+1,actualizado_en=clock_timestamp() WHERE id=:id"),dict(id=row['id']))
  row=self._row(c,i,envio);self._event(c,i,row,'PENDIENTE');return row
 def obtener(self,i,envio):
  c=self._c(i);row=self._row(c,i,envio);self._events(c,i,row)
  integridad(i,bytes(row['xml']),bytes(row['zip']),row['hash_xml'],row['hash_zip']);return row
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
  c=self._c(i);return self._events(c,i,self._row(c,i,envio))
