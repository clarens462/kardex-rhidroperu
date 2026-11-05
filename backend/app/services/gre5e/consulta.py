"""Read-only GRE guide listing for the verified tenant. Never writes; reuses guias_remision and the outbox as they are.

The preparation state of reserved guides is read through proyecto_scope.configurar_contexto_gre, one transaction per
issuing company, each ended with ROLLBACK (the scope is transaction-local, so it never mixes companies). Official
states ("Enviada", "Ticket", "Aceptada", "Rechazada") are only shown if they exist in the data; nothing here creates them.
"""
from datetime import date
from fastapi import HTTPException
from sqlalchemy import Integer, String, cast, func, or_, select, text
from app.models.empresa_gestionada import EmpresaGestionada
from app.models.gre import GuiaRemision, SerieGre
from app.services import gre
from app.services.proyecto_scope import configurar_contexto_gre

LIMITE_MAX = 100
TOPE = 2000
VISTA = {
    'BORRADOR': 'Borrador', 'VALIDADA': 'Validada', 'RESERVADA': 'Número reservado', 'PREPARADA': 'Preparada localmente',
    'PENDIENTE_ENVIO': 'Pendiente de envío', 'ENVIADA': 'Enviada oficialmente', 'TICKET': 'Ticket recibido',
    'ACEPTADA': 'Aceptada oficialmente', 'RECHAZADA': 'Rechazada oficialmente', 'IDENTIDAD_DISCORDANTE': 'Emisor discordante',
    'ANULADA': 'Anulada', 'RESULTADO_DESCONOCIDO': 'Resultado incierto',
    'TICKET_SIMULADO': 'Ticket de ensayo (sin envío oficial)',
    'ACEPTADA_CON_OBSERVACIONES': 'Aceptada con observaciones', 'EXCEPCION': 'Excepción verificada',
}
OUTBOX = {'PREPARADA': 'PREPARADA', 'PENDIENTE_ENVIO': 'PENDIENTE_ENVIO', 'ENVIADA_CON_TICKET': 'TICKET', 'EN_PROCESAMIENTO': 'TICKET',
          'RESULTADO_DESCONOCIDO': 'RESULTADO_DESCONOCIDO', 'ERROR_VALIDACION': 'PENDIENTE_ENVIO', 'ERROR_TRANSPORTE': 'RESULTADO_DESCONOCIDO'}
GUIA = {'BORRADOR': 'BORRADOR', 'VALIDADA': 'VALIDADA', 'CORRELATIVO_RESERVADO': 'RESERVADA', 'ENVIADA': 'ENVIADA',
        'RESPUESTA_INCIERTA': 'RESULTADO_DESCONOCIDO', 'ACEPTADA': 'ACEPTADA', 'RECHAZADA': 'RECHAZADA', 'ANULADA': 'ANULADA'}


def _estado_envio(db, usuario_id, filas):
    """{guia_id: outbox estado or None or 'IDENTIDAD_DISCORDANTE'} for reserved guides, company by company."""
    out = {}
    por_empresa = {}
    for f in filas:
        if f['correlativo'] is not None:
            por_empresa.setdefault(f['empresa_id'], []).append(f['id'])
    for ids in por_empresa.values():
        db.connection()  # (re)open the transaction: the previous company's scope ended with its ROLLBACK
        try:
            for gid in ids:
                try:
                    ctx = configurar_contexto_gre(db, usuario_id, gid, permiso_codigo='gre.ver')
                except HTTPException as error:
                    if error.status_code != 409:
                        raise
                    out[gid] = 'IDENTIDAD_DISCORDANTE'
                    continue
                row = db.execute(text('SELECT estado,simulado,aceptacion_sunat,cdr_confiable FROM gre_outbox_5e WHERE tenant_id=:t AND empresa_id=:e AND guia_id=:g'),
                                      {'t': ctx['tenant_id'], 'e': ctx['empresa_id'], 'g': gid}).mappings().one_or_none()
                out[gid] = dict(row) if row is not None else None
        finally:
            db.rollback()  # read-only: ends the transaction and with it the company-bound scope
    return out


def listar(db, usuario_id, *, buscar=None, estado=None, fecha_desde=None, fecha_hasta=None, empresa_id=None, proyecto_id=None, pagina=1, limite=25):
    if type(pagina) is not int or pagina < 1 or type(limite) is not int or not 1 <= limite <= LIMITE_MAX:
        raise HTTPException(422, 'Página o límite fuera de rango.')
    if estado is not None and estado not in VISTA:
        raise HTTPException(422, 'Estado de guía no reconocido.')
    if fecha_desde and fecha_hasta and fecha_desde > fecha_hasta:
        raise HTTPException(422, 'La fecha inicial no puede ser posterior a la final.')
    actor = gre.autorizar(db, usuario_id, 'gre.ver', 'gre.preparar')
    numero = func.concat(SerieGre.serie, '-', func.lpad(cast(GuiaRemision.correlativo, String), 8, '0'))
    q = (select(GuiaRemision.id, GuiaRemision.estado, GuiaRemision.empresa_id, EmpresaGestionada.nombre, GuiaRemision.correlativo, numero,
                GuiaRemision.destino_tipo, GuiaRemision.destinatario['nombre'].astext, GuiaRemision.fecha_inicio_traslado,
                GuiaRemision.entrega['proyecto_id'].astext, GuiaRemision.modalidad, GuiaRemision.creado_en)
         .join(EmpresaGestionada, (EmpresaGestionada.id == GuiaRemision.empresa_id) & (EmpresaGestionada.tenant_id == GuiaRemision.tenant_id))
         .outerjoin(SerieGre, (SerieGre.id == GuiaRemision.serie_id) & (SerieGre.tenant_id == GuiaRemision.tenant_id))
         .where(GuiaRemision.tenant_id == actor.tenant_id))
    if empresa_id is not None:
        q = q.where(GuiaRemision.empresa_id == empresa_id)
    if proyecto_id is not None:
        q = q.where(cast(GuiaRemision.entrega['proyecto_id'].astext, Integer) == proyecto_id)
    if fecha_desde:
        q = q.where(GuiaRemision.fecha_inicio_traslado >= fecha_desde)
    if fecha_hasta:
        q = q.where(GuiaRemision.fecha_inicio_traslado <= fecha_hasta)
    if buscar and buscar.strip():
        term = '%' + buscar.strip()[:40].replace('\\', '\\\\').replace('%', '\\%').replace('_', '\\_') + '%'
        q = q.where(or_(numero.ilike(term), GuiaRemision.destinatario['nombre'].astext.ilike(term)))
    rows = db.execute(q.order_by(GuiaRemision.id.desc()).limit(TOPE + 1)).all()
    if len(rows) > TOPE:
        raise HTTPException(422, f'La consulta supera {TOPE} guías. Acota los filtros (por ejemplo, el rango de fechas).')
    filas = [dict(id=r[0], estado_guia=r[1], empresa_id=r[2], empresa=r[3], correlativo=r[4], numero=r[5] if r[4] is not None else None,
                  destino_tipo=r[6], destinatario=r[7], fecha_inicio_traslado=r[8].isoformat() if isinstance(r[8], date) else r[8],
                  proyecto_id=int(r[9]) if r[9] and str(r[9]).isdigit() else None, modalidad=r[10], creado_en=r[11].isoformat()) for r in rows]
    envios = _estado_envio(db, usuario_id, filas)
    for f in filas:
        envio = envios.get(f['id'])
        f['estado_envio'] = envio['estado'] if isinstance(envio,dict) else envio
        clave = 'IDENTIDAD_DISCORDANTE' if envio == 'IDENTIDAD_DISCORDANTE' else GUIA.get(f['estado_guia'], 'BORRADOR')
        if isinstance(envio,dict):
            clave = OUTBOX.get(envio['estado'],'RESULTADO_DESCONOCIDO')
            if envio['simulado'] and clave=='TICKET':clave='TICKET_SIMULADO'
            if not envio['simulado'] and envio['cdr_confiable'] and envio['estado'] in ('ACEPTADA','ACEPTADA_CON_OBSERVACIONES','RECHAZADA','EXCEPCION'):
                clave=envio['estado']
        f['estado'] = clave
        f['estado_nombre'] = VISTA[clave]
        f['oficial'] = clave in ('ENVIADA', 'TICKET', 'ACEPTADA', 'ACEPTADA_CON_OBSERVACIONES', 'RECHAZADA', 'EXCEPCION')
        f.pop('correlativo')
    if estado:
        filas = [f for f in filas if f['estado'] == estado]
    total = len(filas)
    inicio = (pagina - 1) * limite
    return dict(items=filas[inicio:inicio + limite], total=total, pagina=pagina, limite=limite)
