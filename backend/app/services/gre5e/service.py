"""Offline orchestrator: persist uncertainty BEFORE I/O, never resend an uncertain POST."""
from uuid import UUID
from app.services.gre_cliente_offline import ErrorHttpSunat
from .contracts import Estado,ErrorConector,Conflicto
from .cdr import correlacionar_cdr
from .cdr_adaptador import interpretar_consulta
from .packet import digest

class ConectorOffline:
 modo='OFFLINE'
 def __init__(self,repo,cliente,autorizador,*,politica_cdr=None):
  if getattr(cliente,'modo',None)!='OFFLINE':raise ErrorConector('Cliente real prohibido')
  self.repo=repo;self.cliente=cliente;self.autorizador=autorizador
  self.politica_cdr=politica_cdr
 def _exigir_procedencia(self,identidad,row):
  if row.get('simulado') is False:
   if self.politica_cdr is None or getattr(self.cliente,'simulado',True) is not False:
    raise ErrorConector('FILA_OFICIAL_REQUIERE_TRANSPORTE_Y_POLITICA_OFICIALES')
   self.politica_cdr.exigir(identidad)
  elif getattr(self.cliente,'simulado',True) is False:
   raise ErrorConector('DEMO_NO_PUEDE_ENVIARSE_OFICIALMENTE')
 def _autorizar(self,identidad):self.autorizador.exigir(identidad,'gre.preparar')
 def obtener(self,identidad,envio_id):
  self._autorizar(identidad);return self.repo.obtener(identidad,envio_id)
 def recuperar(self,identidad,envio_id):
  self._autorizar(identidad);return self.repo.recuperar(identidad,envio_id)
 def preparar(self,identidad,paquete,operacion):
  self._autorizar(identidad)
  if paquete.identidad!=identidad:raise ErrorConector('Paquete fuera de contexto')
  paquete.comprobar();operacion=str(UUID(str(operacion)))
  return self.repo.preparar(identidad,paquete,operacion)
 def pendiente(self,identidad,envio_id):
  self._autorizar(identidad);return self.repo.pendiente(identidad,envio_id)
 def enviar(self,identidad,envio_id):
  self._autorizar(identidad)
  row=self.repo.obtener(identidad,envio_id)
  if row['estado']!=Estado.PENDIENTE_ENVIO:return row
  self._exigir_procedencia(identidad,row)
  # Authentication failure here cannot have dispatched a document; keep pending for explicit retry.
  try:self.cliente.autenticar(identidad)
  except Exception as error:
   self.repo.error_autenticacion(identidad,envio_id,getattr(error,'status',None))
   return self.repo.obtener(identidad,envio_id)
  claim=self.repo.reclamar(identidad,envio_id,'ENVIO')
  if claim is None:return self.repo.obtener(identidad,envio_id)
  try:
   ticket=self.cliente.enviar(identidad,row)
   if row.get('simulado') is False:
    self.repo.finalizar_oficial(identidad,envio_id,claim,politica=self.politica_cdr,ticket_recibido=ticket,transporte_simulado=self.cliente.simulado)
    return self.repo.obtener(identidad,envio_id)
   self.repo.finalizar(identidad,envio_id,claim,Estado.ENVIADA_CON_TICKET,issue='TICKET_SIMULADO',
    recibo=dict(ticket=ticket.ticket,fecha=ticket.fecha_recepcion,origen='SIMULADOR_LOCAL',aceptacion_sunat=False))
  except Conflicto as error:
   # Unique-ticket collision is recorded as uncertainty; a fenced worker's fallback CAS is rejected.
   self._fallo(identidad,envio_id,claim,error,'ENVIO_INCIERTO')
  except Exception as error:
   self._fallo(identidad,envio_id,claim,error,'ENVIO_INCIERTO')
  return self.repo.obtener(identidad,envio_id)
 def _fallo(self,identidad,envio_id,claim,error,issue):
  row=self.repo.obtener(identidad,envio_id)
  if row.get('simulado') is False:
   try:self.repo.finalizar_oficial(identidad,envio_id,claim,politica=self.politica_cdr,error=error,transporte_simulado=self.cliente.simulado)
   except Conflicto:pass
   return
  status=error.status if isinstance(error,ErrorHttpSunat) else None
  if status==404 and claim['tipo']=='CONSULTA':issue='TICKET_NO_LOCALIZADO'
  # Do not persist/log str(error), remote msg/exc, headers or credential objects.
  try:self.repo.finalizar(identidad,envio_id,claim,Estado.RESULTADO_DESCONOCIDO,issue=issue,
   recibo=dict(http_status=status,codigos_negocio=list(getattr(error,'codigos',())),origen='SIMULADOR_LOCAL',aceptacion_sunat=False))
  except Conflicto:pass  # Fencing won: preserve the newer state, do not retry this write.
 def consultar(self,identidad,envio_id):
  self._autorizar(identidad);row=self.repo.obtener(identidad,envio_id)
  self._exigir_procedencia(identidad,row)
  if not row['ticket']:raise ErrorConector('Sin ticket: revisión manual; no se reenvía a ciegas')
  claim=self.repo.reclamar(identidad,envio_id,'CONSULTA')
  if claim is None:return self.repo.obtener(identidad,envio_id)
  try:
   response=self.cliente.consultar(identidad,row['ticket'])
   if row.get('simulado') is False:
    self.repo.finalizar_oficial(identidad,envio_id,claim,politica=self.politica_cdr,ticket_consultado=row['ticket'],respuesta=response,transporte_simulado=self.cliente.simulado)
    return self.repo.obtener(identidad,envio_id)
   receipt=dict(ticket=str(row['ticket']),codigo_rest=response.codigo,codigos_negocio=list(response.codigos_negocio),origen='SIMULADOR_LOCAL',aceptacion_sunat=False)
   if response.cdr_zip is not None:
    receipt['cdr_sha256']=digest(response.cdr_zip)
    # El simulador nunca da procedencia oficial; una CDR hostil o ajena no se guarda.
    dictamen=interpretar_consulta(response,row,identidad,simulado=getattr(self.cliente,'simulado',True))
    receipt['cdr_estado']=dictamen.estado.value;receipt['cdr_procedencia']=dictamen.procedencia.value
    if dictamen.estado.value=='INVALIDA':raise ErrorConector('CDR_RECHAZADA: '+dictamen.motivo)
    vista=correlacionar_cdr(response.cdr_zip,identidad);receipt['codigo_cdr_observado']=vista.codigo_observado
    # Even correlated code0 is UNTRUSTED. No hook can mark a real guide ACEPTADA.
    state,issue=Estado.RESULTADO_DESCONOCIDO,'CDR_NO_CONFIABLE'
   elif response.codigo=='98':state,issue=Estado.EN_PROCESAMIENTO,'REST_98'
   elif response.codigo=='99':state,issue=Estado.ERROR_TRANSPORTE,'REST_99_NO_ES_RECHAZO_CDR'
   else:state,issue=Estado.RESULTADO_DESCONOCIDO,'CDR_AUSENTE'
   self.repo.finalizar(identidad,envio_id,claim,state,issue=issue,recibo=receipt,cdr=response.cdr_zip)
  except Conflicto as error:self._fallo(identidad,envio_id,claim,error,'CONSULTA_INCIERTA')
  except Exception as error:self._fallo(identidad,envio_id,claim,error,'CONSULTA_INCIERTA')
  return self.repo.obtener(identidad,envio_id)
