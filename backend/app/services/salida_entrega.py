"""GRE_DELIVERY_SUCCESSOR_V7: salida física de una entrega, sin guía interna.

La salida se confirma una sola vez. Cada solicitud trae una clave persistente y una justificación documental:
una GRE con validez para autorizarla o una excepción identificada. El stock solo cambia en registrar_entrega().
"""
import hashlib
import json
from decimal import Decimal

from fastapi import HTTPException
from sqlalchemy import select, text

from app.models.entrega_operacion import EntregaOperacion
from app.models.gre import GuiaRemision
from app.models.movimiento import Movimiento
from app.schemas.entrega import EntregaRespuesta
from app.schemas.inventario_fisico import OperacionPendienteInventarioRespuesta
from app.services.auditoria import registrar_auditoria
from app.services.almacen_operativo import ROLES_HSE, almacen_por_rol, codigo_rol, filtro_roles, rol_almacen, rol_de_codigo
from app.services.instancia_ensayo import auditar_rechazo, ensayo_salida_habilitado

ENVIO_RETENIBLE = ('PREPARADA', 'PENDIENTE_ENVIO')
# Motivos sin GRE aprobados por el responsable tributario. Ninguno todavía: fuera de ensayo se rechazan todos.
EXCEPCIONES_VALIDADAS = frozenset()
ESTADOS_ANTE_SUNAT = ('ENVIADA', 'RESPUESTA_INCIERTA', 'ACEPTADA')


def _ensayo_autorizado(db) -> bool:
    # Solo en una instancia sintética comprobada. Fuera de ella, una GRE necesita aceptación con CDR confiable.
    return ensayo_salida_habilitado(db)


def _cantidad(valor) -> str:
    return format(Decimal(str(valor)).normalize(), 'f')


def _materiales(detalles) -> list:
    pares = [(d['producto_id'], d['cantidad']) if isinstance(d, dict) else (d.producto_id, d.cantidad) for d in detalles]
    return sorted((int(p), _cantidad(c)) for p, c in pares)


def hash_operacion(datos) -> str:
    excepcion = datos.excepcion_gre
    externa = {'gre_externa': datos.gre_externa_id} if datos.gre_externa_id else {}
    if getattr(datos, 'gre_simulada_id', None):
        externa['gre_simulada'] = datos.gre_simulada_id
    contenido = dict(**externa, fecha=str(datos.fecha), proyecto_id=datos.proyecto_id, observacion=(datos.observacion or '').strip(), detalles=_materiales(datos.detalles),
                     guia_id=datos.guia_id, excepcion=[excepcion.codigo, excepcion.motivo.strip()] if excepcion else None)
    return hashlib.sha256(json.dumps(contenido, sort_keys=True).encode()).hexdigest()


def _buscar(db, tenant_id, clave):
    return db.scalar(select(EntregaOperacion).where(EntregaOperacion.tenant_id == tenant_id, EntregaOperacion.clave_idempotencia == clave).execution_options(populate_existing=True))


def _repetir(operacion, huella):
    if operacion.hash_operacion != huella:
        raise HTTPException(409, 'Esta clave ya se usó para otra operación. No se registró ninguna salida.')
    guardada = dict(operacion.respuesta)
    if guardada.pop('_tipo', 'ENTREGA') == 'PENDIENTE':
        return OperacionPendienteInventarioRespuesta.model_validate(guardada)
    return EntregaRespuesta.model_validate({**guardada, 'repetida': True})


def repetir_tras_conflicto(db, datos, usuario):
    """Otra petición con la misma clave ganó la carrera: se devuelve su resultado, sin otra salida."""
    operacion = _buscar(db, usuario.tenant_id, datos.clave_idempotencia)
    if operacion is None:
        raise HTTPException(409, 'No se pudo confirmar la operación. Consulta Movimientos antes de reintentar.')
    return _repetir(operacion, hash_operacion(datos))


def _comprobar_guia(db, guia, datos, usuario):
    from app.services.gre import exigir_cdr_confiable
    _exigir_sin_revision_historica(db, guia)
    if guia.movimiento_id is not None or guia.operacion_pendiente_id is not None:
        raise HTTPException(409, 'Esta GRE ya tiene una salida registrada. No se registró otra.')
    if guia.destino_tipo == 'ALMACEN':
        raise HTTPException(409, 'Un traslado entre almacenes no es una entrega a proyecto.')
    entrega = guia.entrega
    if entrega.get('proyecto_id') != datos.proyecto_id or str(entrega.get('fecha')) != str(datos.fecha) or _materiales(entrega['detalles']) != _materiales(datos.detalles):
        raise HTTPException(409, 'La GRE no corresponde a este proyecto, fecha o materiales. Prepárala de nuevo.')
    if guia.estado == 'ACEPTADA':
        exigir_cdr_confiable(db, guia)
        return 'GRE'
    if guia.estado in ('VALIDADA', 'CORRELATIVO_RESERVADO'):
        if _ensayo_autorizado(db):
            return 'GRE_ENSAYO'
        auditar_rechazo(db, usuario.id, f'guia={guia.id}')
    raise HTTPException(409, f'La GRE está en estado {guia.estado} y aún no autoriza la salida. No salió stock.')


def _modo_excepcion(db, codigo, usuario):
    if codigo in EXCEPCIONES_VALIDADAS:
        return 'EXCEPCION'
    if _ensayo_autorizado(db):
        return 'EXCEPCION_ENSAYO'
    auditar_rechazo(db, usuario.id, f'excepcion={codigo}')
    raise HTTPException(409, 'Este motivo de salida sin GRE está pendiente de validación tributaria. No salió stock.')


def registrar_salida(db, datos, usuario):
    """Sin commit. Devuelve el resultado original si la clave ya se procesó."""
    from app.services.cola_inventario import _bloquear_almacen, intentar_encolar_entrega
    from app.services.entrega import registrar_entrega
    from app.services.gre import _guia, autorizar
    if not datos.clave_idempotencia:
        raise HTTPException(422, 'Falta la clave de la operación.')
    if datos.gre_simulada_id:
        # UAT-004: la GRE simulada es la única justificación de su salida; nunca se combina con otra.
        if any((datos.guia_id, datos.excepcion_gre, datos.gre_externa_id)):
            raise HTTPException(422, 'La salida requiere una GRE o una excepción identificada.')
    elif sum(map(bool, (datos.guia_id, datos.excepcion_gre, datos.gre_externa_id))) != 1:
        raise HTTPException(422, 'La salida requiere una GRE o una excepción identificada.')
    huella = hash_operacion(datos)
    guia = None
    if datos.guia_id:
        autorizar(db, usuario.id, 'gre.preparar')
        guia = _guia(db, usuario, datos.guia_id, bloquear=True)
    # Este bloqueo serializa las peticiones concurrentes; el índice único queda como última defensa.
    _bloquear_almacen(db, codigo_rol(db, 'PRINCIPAL'))
    existente = _buscar(db, usuario.tenant_id, datos.clave_idempotencia)
    if existente is not None:
        return _repetir(existente, huella)
    excepcion = datos.excepcion_gre
    externa = simulada = None
    politica = version_politica = None
    if datos.gre_externa_id:
        from app.services.gre_externa import comprobar_para_salida
        from app.services.gre_externa import modo_salida
        externa = comprobar_para_salida(db, usuario, datos.gre_externa_id, datos); modo = modo_salida()
    elif datos.gre_simulada_id:
        # UAT-004: solo con aceptación simulada, aprobación de ensayo y la instancia sintética autorizada; siempre rotulada como ensayo.
        from app.services.gre_simulada import comprobar_para_salida as comprobar_simulada
        # UAT-007: la política de aprobación interna con la que se evaluó queda en la operación (no se reevalúa en la cola).
        simulada, politica, version_politica = comprobar_simulada(db, usuario, datos.gre_simulada_id, datos); modo = 'GRE_SIMULADA_ENSAYO'
    else:
        modo = _comprobar_guia(db, guia, datos, usuario) if guia else _modo_excepcion(db, excepcion.codigo, usuario)
    operacion = EntregaOperacion(tenant_id=usuario.tenant_id, clave_idempotencia=datos.clave_idempotencia, hash_operacion=huella, modo_documental=modo,
                                 guia_id=guia.id if guia else None, gre_externa_id=externa.id if externa else None,
                                 gre_simulada_id=simulada.id if simulada else None, excepcion_codigo=excepcion.codigo if excepcion else None,
                                 excepcion_motivo=excepcion.motivo.strip() if excepcion else None, usuario_id=usuario.id, respuesta={},
                                 politica_aprobacion=politica, politica_version=version_politica)
    pendiente = intentar_encolar_entrega(db=db, datos=datos, usuario_id=usuario.id)
    if pendiente is not None:
        operacion.operacion_pendiente_id = pendiente.id
        operacion.respuesta = {**pendiente.model_dump(mode='json'), '_tipo': 'PENDIENTE'}
        if guia:
            guia.operacion_pendiente_id = pendiente.id
        db.add(operacion)
        db.flush()
        return pendiente
    respuesta = registrar_entrega(db=db, datos=datos, usuario_id=usuario.id)
    operacion.movimiento_id = respuesta.movimiento_id
    operacion.respuesta = {**respuesta.model_dump(mode='json'), '_tipo': 'ENTREGA'}
    db.add(operacion)
    if guia:
        guia.movimiento_id = respuesta.movimiento_id
    if externa:
        externa.movimiento_id = respuesta.movimiento_id
    if simulada:
        simulada.movimiento_id = respuesta.movimiento_id
    db.flush()
    detalle = f'movimiento={respuesta.movimiento_id}; modo={modo}'
    if simulada:
        from app.services.gre_simulada import numero as numero_simulada
        detalle += f'; gre_simulada={simulada.id}; {numero_simulada(simulada)}; politica_aprobacion={politica}@v{version_politica}; salida de ensayo, no es despacho real'
    else:
        detalle += f'; guia={guia.id}' if guia else f'; gre_externa={externa.id}' if externa else f'; excepcion={excepcion.codigo}; motivo={excepcion.motivo.strip()}'
    registrar_auditoria(db=db, usuario_id=usuario.id, accion='CONFIRMAR_SALIDA_FISICA', entidad='MOVIMIENTO', entidad_id=respuesta.movimiento_id, detalle=detalle)
    return respuesta


def exigir_ensayo_en_cola(db, pendiente_id, usuario_id):
    """Antes de aplicar una salida en cola: la que entró como ensayo solo descuenta si la instancia sigue comprobada. Una copia restaurada no la aplica."""
    from app.services.gre_externa import ensayo_habilitado
    operacion = db.scalar(select(EntregaOperacion).where(EntregaOperacion.operacion_pendiente_id == pendiente_id))
    if operacion is None or not operacion.modo_documental.endswith('_ENSAYO'):
        return
    if operacion.modo_documental == 'GRE_SIMULADA_ENSAYO':
        from app.services.gre_simulada_guardia import simulador_habilitado
        habilitado = simulador_habilitado(db)
    else:
        habilitado = ensayo_habilitado(db) if operacion.modo_documental == 'GRE_EXTERNA_ENSAYO' else ensayo_salida_habilitado(db)
    if not habilitado:
        auditar_rechazo(db, usuario_id, f'cola={pendiente_id}')
        raise HTTPException(409, 'Hay una salida de ensayo en cola que este entorno no puede aplicar. No salió stock ni se cerró el inventario.')


def completar_pendiente(db, pendiente_id, respuesta):
    """Al aplicar una operación en cola, enlaza su movimiento: la GRE no vuelve a descontar."""
    operacion = db.scalar(select(EntregaOperacion).where(EntregaOperacion.operacion_pendiente_id == pendiente_id))
    if operacion is None:
        return
    operacion.movimiento_id = respuesta.movimiento_id
    operacion.respuesta = {**respuesta.model_dump(mode='json'), '_tipo': 'ENTREGA'}
    if operacion.guia_id:
        guia = db.get(GuiaRemision, operacion.guia_id)
        if guia.movimiento_id not in (None, respuesta.movimiento_id):
            raise HTTPException(409, 'La GRE ya tiene otra salida registrada.')
        guia.movimiento_id = respuesta.movimiento_id
    if operacion.gre_externa_id:
        from app.models.gre_externa import GreExterna
        db.get(GreExterna, operacion.gre_externa_id).movimiento_id = respuesta.movimiento_id
    if operacion.gre_simulada_id:
        from app.models.gre_simulada import GreSimulada
        db.get(GreSimulada, operacion.gre_simulada_id).movimiento_id = respuesta.movimiento_id
    db.flush()


def _envio_en_cola(db, usuario_id, guia):
    """Envío de la GRE en la cola hacia SUNAT, o None."""
    from app.services.gre5e.contracts import ErrorConector
    from app.services.gre5e.preparacion import estado_envio
    try:
        envio = estado_envio(db, usuario_id, guia.id)
    except ErrorConector:
        raise HTTPException(409, 'En revisión: el envío de esta GRE no coincide con su auditoría. Nada se canceló.') from None
    return None if envio['estado'] == 'SIN_PREPARAR' else envio


def _exigir_envio_retenible(db, usuario_id, guia):
    """Con la guía bloqueada. Un envío sin tomar queda retenido por el trigger v7_reclamo_envio; uno tomado o incierto pudo salir."""
    envio = _envio_en_cola(db, usuario_id, guia)
    if envio is not None and (envio['estado'] not in ENVIO_RETENIBLE or envio.get('ticket')):
        raise HTTPException(409, 'En revisión: el envío de esta GRE pudo haber salido. Nada se canceló; primero hay que conciliar su resultado.')
    return envio


def _en_revision_historica(db, guia_id):
    return db.scalar(text('SELECT EXISTS(SELECT 1 FROM gre_revision_historica WHERE guia_id = :g)'), dict(g=guia_id))


def _exigir_sin_revision_historica(db, guia):
    if _en_revision_historica(db, guia.id):
        raise HTTPException(409, 'En revisión: GRE anterior a V7 sin vínculo comprobable con una salida. No se opera hasta revisarla.')


def exigir_anulacion_permitida(db, movimiento_id, usuario_id):
    """Anular revierte la salida física. No da de baja una GRE ante SUNAT: si ya está allí o camino de allí, la corrección es otra."""
    guia = db.scalar(select(GuiaRemision).where(GuiaRemision.movimiento_id == movimiento_id).with_for_update())
    if guia is None:
        return
    if guia.estado in ESTADOS_ANTE_SUNAT:
        raise HTTPException(409, 'La GRE de esta entrega ya está ante SUNAT. La salida no se anula desde aquí: registra una devolución y gestiona la corrección de la GRE.')
    _exigir_envio_retenible(db, usuario_id, guia)


def cancelar_guia(db, usuario_id, guia_id, motivo):
    """Cancela una GRE que no llegó a SUNAT. No mueve stock ni reemplaza una baja oficial."""
    from app.services.gre import _guia, autorizar
    actor = autorizar(db, usuario_id, 'gre.preparar')
    guia = _guia(db, actor, guia_id, bloquear=True)
    if guia.estado in ESTADOS_ANTE_SUNAT:
        raise HTTPException(409, 'Esta GRE ya está ante SUNAT: no se cancela desde Kardex.')
    if guia.estado not in ('BORRADOR', 'VALIDADA', 'CORRELATIVO_RESERVADO'):
        raise HTTPException(409, f'La GRE está en estado {guia.estado} y no se puede cancelar.')
    if guia.operacion_pendiente_id is not None:
        raise HTTPException(409, 'Esta GRE tiene una salida en cola de inventario.')
    _exigir_sin_revision_historica(db, guia)
    envio = _exigir_envio_retenible(db, actor.id, guia)
    if guia.movimiento_id is not None:
        estado = db.scalar(select(Movimiento.estado).where(Movimiento.id == guia.movimiento_id))
        if estado == 'CONFIRMADO':
            raise HTTPException(409, 'La salida física está confirmada: anula primero la entrega.')
    anterior = guia.estado
    guia.estado = 'ANULADA'
    db.flush()
    if envio is not None:
        motivo = f"{motivo}; envio_retenido={envio['envio_id']}"
    registrar_auditoria(db=db, usuario_id=actor.id, accion='CANCELAR_GRE_PREPARADA', entidad='GUIA_REMISION', entidad_id=guia.id, detalle=f'estado_anterior={anterior}; motivo={motivo}; no comunicado a SUNAT')
    return guia


def preparar_envio(db, usuario_id, guia_id, operacion_id):
    """Prepara el envío salvo que la salida de esta GRE ya esté revertida."""
    from app.services.gre import _guia, autorizar
    from app.services.gre5e import preparacion
    guia = _guia(db, autorizar(db, usuario_id, 'gre.preparar'), guia_id, bloquear=True)
    _exigir_sin_revision_historica(db, guia)
    if guia.movimiento_id is not None and db.scalar(select(Movimiento.estado).where(Movimiento.id == guia.movimiento_id)) != 'CONFIRMADO':
        raise HTTPException(409, 'La salida de esta GRE fue revertida: no se prepara su envío.')
    return preparacion.preparar_envio(db, usuario_id, guia_id, operacion_id)


def traslado(db, usuario_id, guia):
    """Documento y salida física son dos ejes: uno no implica al otro."""
    from app.services.gre import estado_envio
    from app.services.gre5e.contracts import ErrorConector
    discordante = False
    try:
        envio = estado_envio(db, usuario_id, guia.id)
    except HTTPException:
        envio = None
    except ErrorConector:
        envio, discordante = None, True
    leer = (lambda k: envio.get(k)) if isinstance(envio, dict) else (lambda k: getattr(envio, k, None))
    # Sin envío preparado no hay nada simulado todavía.
    simulado = envio is not None and leer('estado') not in (None, 'SIN_PREPARAR') and bool(leer('simulado'))
    revision = 'HISTORICA' if _en_revision_historica(db, guia.id) else None
    tomado = envio is not None and (leer('estado') not in (None, 'SIN_PREPARAR', *ENVIO_RETENIBLE) or bool(leer('ticket')))
    if discordante or (tomado and guia.estado != 'ACEPTADA'):
        revision = 'ENVIO'
    if guia.estado == 'ANULADA':
        documento = 'GRE_CANCELADA'
    elif guia.estado == 'RECHAZADA':
        documento = 'GRE_RECHAZADA'
    elif revision:
        documento = 'GRE_EN_REVISION'
    elif simulado:
        documento = 'GRE_SIMULADA'
    elif guia.estado == 'ACEPTADA' and envio is not None and leer('aceptacion_sunat'):
        documento = 'GRE_EMITIDA'
    elif guia.estado in ESTADOS_ANTE_SUNAT:
        documento = 'GRE_EN_ENVIO'
    else:
        documento = 'GRE_PREPARADA'
    if guia.movimiento_id is not None:
        estado = db.scalar(select(Movimiento.estado).where(Movimiento.id == guia.movimiento_id))
        salida = 'SALIDA_CONFIRMADA' if estado == 'CONFIRMADO' else 'SALIDA_REVERTIDA'
    elif guia.operacion_pendiente_id is not None:
        salida = 'SALIDA_EN_COLA'
    else:
        salida = 'EN_PREPARACION'
    retenido = envio is not None and leer('estado') in ENVIO_RETENIBLE and (guia.estado == 'ANULADA' or salida == 'SALIDA_REVERTIDA')
    return dict(documento=documento, salida=salida, revision=revision, envio_retenido=retenido)
