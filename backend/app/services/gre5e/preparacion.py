"""Guide with reserved number -> XML -> (synthetic) signature -> local XSD/rules -> outbox PENDIENTE_ENVIO. No transmission.

Every step runs inside the caller's single request transaction under proyecto_scope.configurar_contexto_gre. A guide is
prepared once: a second request returns the persisted row (no regeneration, no duplicate). Nothing here touches stock,
FIFO, deliveries or returns, and nothing here can produce a ticket, a CDR or SUNAT acceptance.
"""
from datetime import datetime,timezone
from app.services.hora_peru import ahora_peru
from uuid import UUID
from fastapi import HTTPException
from sqlalchemy import select
from app.models.producto import Producto
from app.services import gre
from app.services.auditoria import registrar_auditoria
from app.services.gre_firma import ErrorFirma
from app.services.gre_xml import ErrorGreXml
from app.services.gre_xml_snapshot import generar_desde_guia
from app.services.gre5c.catalogues import Catalogos5C,ErrorCatalogo
from app.services.gre5c.validation import validar_xml
from app.services.proyecto_scope import configurar_contexto_gre
from .contracts import ErrorConector,Conflicto,Identidad
from . import demo,operacion_oficial
from .material import cargar
from .outbox_backend import OutboxPreparacion
from .packet import preparar_paquete
from .resultado import resumen_resultado


def _contexto(db,usuario_id,guia_id,permiso):
 db.connection()  # begin the request transaction: the GRE scope is transaction-local
 actor=gre.autorizar(db,usuario_id,permiso)
 # Lock order: the guide FOR UPDATE first (writers), then the scope's FOR SHARE; never a SHARE->UPDATE upgrade.
 row=gre._guia(db,actor,guia_id,bloquear=permiso=='gre.preparar')
 ctx=configurar_contexto_gre(db,usuario_id,guia_id,permiso_codigo=permiso)
 if row.correlativo is None or row.serie_id is None:return ctx,row,None
 serie=gre.numero(db,row).split('-')[0]
 return ctx,row,Identidad(ctx['tenant_id'],ctx['empresa_id'],guia_id,ctx['actor_id'],ctx['ruc'],serie,row.correlativo)

def _vista(row,eventos=()):
 if row is None:return dict(estado='SIN_PREPARAR',simulado=True,aceptacion_sunat=False,cdr_confiable=False,historial=[],resultado=resumen_resultado(None))
 return dict(envio_id=str(row['id']),estado=row['estado'],version=row['version'],intentos=row['intentos'],hash_xml=row['hash_xml'],hash_zip=row['hash_zip'],
  ticket=None if row['ticket'] is None else str(row['ticket']),simulado=row['simulado'],aceptacion_sunat=row['aceptacion_sunat'],cdr_confiable=row['cdr_confiable'],
  creado_en=row['creado_en'].isoformat(),actualizado_en=row['actualizado_en'].isoformat(),resultado=resumen_resultado(row),
  historial=[dict(tipo=e['payload']['tipo'],estado=e['payload']['estado'],version=e['payload']['version'],en=e['payload']['at']) for e in eventos])

def preparar_envio(db,usuario_id,guia_id,operacion_id):
 operacion=str(UUID(str(operacion_id)))
 ctx,row,i=_contexto(db,usuario_id,guia_id,'gre.preparar')
 if i is None or row.estado!='CORRELATIVO_RESERVADO':raise HTTPException(409,'Reserva el número de la guía antes de preparar el envío.')
 outbox=OutboxPreparacion(db)
 existente=outbox.existente(i)
 if existente is not None:return _vista(existente,outbox.eventos(i,existente['id']))
 try:material=cargar()
 except ErrorConector as e:raise HTTPException(409,f'Preparación GRE no disponible en este entorno ({e}).') from None
 try:oficial=operacion_oficial.cargar()
 except ErrorConector as e:raise HTTPException(409,f'Configuración GRE oficial inválida ({e}).') from None
 # Official only for a guide the owner listed under an EMISION habilitacion in force; everything else stays DEMO/simulated.
 oficial=oficial if oficial is not None and oficial.autoriza_emision(i) else None
 catalogos=Catalogos5C();ahora=ahora_peru()
 unidades={}
 for linea in row.entrega['detalles']:
  p=db.scalar(select(Producto).where(Producto.id==linea['producto_id'],Producto.tenant_id==ctx['tenant_id']))
  if p is None:raise HTTPException(404,'Producto de la guía no encontrado.')
  try:unidades[p.unidad]=catalogos.unidad(p.unidad,tenant_id=ctx['tenant_id'],producto_id=p.id,aprobaciones=material.aprobaciones)
  except ErrorCatalogo as e:raise HTTPException(422,dict(mensaje='Unidad sin equivalencia SUNAT revisada.',errores=[dict(codigo='UNIDAD',descripcion=f'{p.codigo} ({p.unidad}): {e}')])) from None
 try:
  xml=generar_desde_guia(db,usuario_id,guia_id,emision=ahora,catalogos=catalogos.para_xml(),unidades_sunat=unidades).contenido
  if oficial is not None:firmante,certificado=operacion_oficial.firmante_oficial(oficial,i,ahora)
  else:firmante,certificado=material.firmante(tenant_id=ctx['tenant_id'],ruc=ctx['ruc'],ahora=ahora,empresa_id=ctx['empresa_id'])
  firmado=firmante.firmar(xml,tenant_id=ctx['tenant_id'],ruc=ctx['ruc'],ahora=ahora)
 except (ErrorGreXml,ErrorFirma) as e:raise HTTPException(422,dict(mensaje='La guía no supera la generación o firma del XML.',errores=[dict(codigo='XML',descripcion=str(e))])) from None
 except ErrorConector as e:raise HTTPException(409,f'Firma no disponible ({e}).') from None
 resultado=validar_xml(firmado,catalogos,bundle=material.bundle)
 if resultado.hallazgos or resultado.xsd!='PASS_XSD_SUNAT':
  raise HTTPException(422,dict(mensaje='El XML no supera la validación local (XSD SUNAT y reglas publicadas).',
   errores=[dict(codigo=h.codigo,descripcion=h.descripcion,ruta=h.ruta,fuente=h.fuente) for h in resultado.hallazgos][:100]))
 try:
  paquete=preparar_paquete(i,firmado,certificado,catalogos=catalogos,bundle=material.bundle)
  procedencia=None if oficial is None else dict(habilitacion=oficial.habilitacion,politica=oficial.politica,anclas_emisor=oficial.anclas_emisor)
  envio=outbox.preparar(i,paquete,operacion,configuracion_oficial=procedencia)
  envio=outbox.pendiente(i,envio['id'])
 except Conflicto as e:raise HTTPException(409,str(e)) from None
 except ErrorConector as e:raise HTTPException(422,dict(mensaje='El paquete no supera la verificación local.',errores=[dict(codigo='PAQUETE',descripcion=str(e))])) from None
 registrar_auditoria(db=db,usuario_id=ctx['actor_id'],accion='PREPARAR_ENVIO_GRE',entidad='GUIA_REMISION',entidad_id=guia_id,
  detalle=f'{i.documento} PENDIENTE_ENVIO {"OFICIAL" if oficial is not None else "SIMULADO"} (sin transmisión) hash_zip={envio["hash_zip"]}')
 return _vista(envio,outbox.eventos(i,envio['id']))

def _con_demo(vista,row,i):
 """DEMO server only, simulated rows only: offer the simulator and show the CDR check against the fictitious DEMO authority."""
 if demo.activo() and row is not None and row['simulado'] is True:
  vista['demo']=dict(simulador=True,escenarios=list(demo.ESCENARIOS),verificacion_cdr=demo.verificar(row,i),validez_tributaria=False)
 return vista

def estado_envio(db,usuario_id,guia_id):
 ctx,row,i=_contexto(db,usuario_id,guia_id,'gre.ver')
 if i is None:return _vista(None)
 outbox=OutboxPreparacion(db);envio=outbox.existente(i)
 return _con_demo(_vista(envio,outbox.eventos(i,envio['id']) if envio else ()),envio,i)

def xml_envio(db,usuario_id,guia_id):
 ctx,row,i=_contexto(db,usuario_id,guia_id,'gre.ver')
 envio=OutboxPreparacion(db).existente(i) if i else None
 if envio is None:raise HTTPException(404,'La guía aún no tiene un XML preparado.')
 envio=OutboxPreparacion(db).obtener(i,envio['id'])
 return ('SIMULADO-' if envio['simulado'] is not False else '')+i.nombre,bytes(envio['xml'])
