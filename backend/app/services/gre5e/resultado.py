"""What the user is shown about one outbox row. Pure: derives a stage from persisted columns only, never from text.

A SUNAT verdict (ACEPTADA, ACEPTADA_CON_OBSERVACIONES, RECHAZADA) is shown as valid only for an official row whose CDR the
policy verified (cdr_confiable). A simulated row may show the verdict its synthetic CDR carries, always with
fuente=SIMULACION and valido_sunat=False. Nothing else is ever presented as accepted.
"""
VEREDICTOS=('ACEPTADA','ACEPTADA_CON_OBSERVACIONES','RECHAZADA')


def resumen_resultado(row):
 if row is None:return dict(etapa='SIN_PREPARAR',fuente=None,valido_sunat=False,codigo_cdr=None,codigos=[],tiene_cdr=False)
 recibo=row.get('recibo') or {};estado=row['estado'];issue=row.get('issue');simulado=row['simulado'] is not False
 base=dict(fuente='SIMULACION' if simulado else 'SUNAT',valido_sunat=False,codigo_cdr=recibo.get('codigo_cdr_observado'),
  codigos=[c for c in (recibo.get('codigos_negocio') or []) if isinstance(c,str)][:20],tiene_cdr=row.get('hash_cdr') is not None)
 if not simulado and row.get('cdr_confiable') is True and estado in VEREDICTOS+('EXCEPCION',):
  return dict(base,etapa=estado,valido_sunat=True)
 if simulado and base['tiene_cdr'] and recibo.get('cdr_estado') in VEREDICTOS:
  return dict(base,etapa=recibo['cdr_estado'])
 if estado=='PENDIENTE_ENVIO':etapa='ERROR_AUTENTICACION' if issue=='AUTH_PREENVIO_FALLIDA' else 'EN_COLA'
 elif estado=='ENVIADA_CON_TICKET':etapa='ENVIADA'
 elif estado=='EN_PROCESAMIENTO':etapa='PENDIENTE_SUNAT'
 elif estado=='ERROR_TRANSPORTE':etapa='ERROR_SUNAT' if issue=='REST_99_NO_ES_RECHAZO_CDR' else 'ERROR_TRANSPORTE'
 elif estado=='PREPARADA':etapa='PREPARADA'
 else:etapa='REQUIERE_REVISION'  # uncertain send, untrusted CDR, interrupted worker: reconcile, never resend blindly
 return dict(base,etapa=etapa)
