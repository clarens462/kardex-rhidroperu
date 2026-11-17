"""GRE Remitente preparation inside Entregas (phase 4). No SUNAT emission: emitir() refuses until a verified emitter exists.

Inventory rule: stock leaves the central warehouse only through the existing registrar_entrega() (FIFO), called exactly once
per guide and only after SUNAT acceptance. Preparation simulates it in a rolled-back savepoint; nothing else touches stock.
"""
import hashlib
import json
from datetime import date
from decimal import Decimal

from fastapi import HTTPException
from sqlalchemy import func, select, text

from app.models.almacen import Almacen
from app.models.empresa_gestionada import EmpresaGestionada
from app.models.gre import Conductor, GuiaRemision, GuiaRemisionIntento, SerieGre, Vehiculo
from app.models.proyecto import Proyecto
from app.schemas.entrega import EntregaCrear
from app.services import gre_catalogos as cat
from app.services import ubigeo
from app.services.auditoria import registrar_auditoria
from app.services.onboarding_autorizacion import resolver_tenant
from app.services.permission import evaluar_permiso, resolver_rol_efectivo
from app.services.proyecto_scope import contexto_operativo_verificado, modulo_empresarial_habilitado
from app.services.almacen_operativo import ROLES_HSE, almacen_por_rol, codigo_rol, filtro_roles, rol_almacen, rol_de_codigo

EMISION_NO_CONFIGURADA = 'La emisión a SUNAT aún no está configurada: falta el emisor verificado (XML, firma, credenciales y manual oficial).'


# ---------------------------------------------------------------- authorization
def permitido(db, actor, code):
    if resolver_rol_efectivo(db, actor) not in ('ADMIN', 'ALMACEN') or not modulo_empresarial_habilitado(db, actor.tenant_id):
        return False
    decision = evaluar_permiso(db, actor, code, recurso_tipo='tenant', recurso_clave=actor.tenant_id, resolver_tenant_recurso=resolver_tenant)
    return decision.permitido and decision.scope_mode == 'RESTRICTED'


def capacidades(db, usuario_id):
    actor = contexto_operativo_verificado(db, usuario_id)
    return {code: permitido(db, actor, code) for code in ('gre.ver', 'gre.preparar', 'transporte.ver', 'transporte.gestionar')}


def exigir_entrega(db, actor, code):
    """registrar_entrega() trusts its caller for the delivery capability (the HTTP route enforces it); GRE enforces it too."""
    contexto_operativo_verificado(db, actor.id, permiso_codigo=code)


def autorizar(db, usuario_id, *codes):
    actor = contexto_operativo_verificado(db, usuario_id)
    if not any(permitido(db, actor, code) for code in codes):
        raise HTTPException(403, 'No tienes permiso para esta operación de guías o transporte.')
    return actor


# ---------------------------------------------------------------- transport masters
def _conductor(db, actor, conductor_id, activo=True):
    row = db.scalar(select(Conductor).where(Conductor.id == conductor_id, Conductor.tenant_id == actor.tenant_id))
    if row is None or (activo and not row.activo):
        raise HTTPException(422, 'Selecciona un conductor activo de tu empresa.')
    return row


def guardar_conductor(db, usuario_id, datos, conductor_id=None):
    actor = autorizar(db, usuario_id, 'transporte.gestionar')
    row = Conductor(tenant_id=actor.tenant_id) if conductor_id is None else db.scalar(
        select(Conductor).where(Conductor.id == conductor_id, Conductor.tenant_id == actor.tenant_id).with_for_update())
    if row is None:
        raise HTTPException(404, 'Conductor no encontrado.')
    for key, value in datos.model_dump().items():
        setattr(row, key, value)
    db.add(row)
    _flush_unico(db, 'Ya existe un conductor con ese documento.')
    registrar_auditoria(db=db, usuario_id=actor.id, accion='GUARDAR_CONDUCTOR', entidad='CONDUCTOR', entidad_id=row.id,
                        detalle=f'documento={row.tipo_documento}-{row.numero_documento}; activo={row.activo}')
    return row


def guardar_vehiculo(db, usuario_id, datos, vehiculo_id=None):
    actor = autorizar(db, usuario_id, 'transporte.gestionar')
    if datos.conductor_habitual_id is not None:
        _conductor(db, actor, datos.conductor_habitual_id)
    row = Vehiculo(tenant_id=actor.tenant_id) if vehiculo_id is None else db.scalar(
        select(Vehiculo).where(Vehiculo.id == vehiculo_id, Vehiculo.tenant_id == actor.tenant_id).with_for_update())
    if row is None:
        raise HTTPException(404, 'Vehículo no encontrado.')
    for key, value in datos.model_dump().items():
        setattr(row, key, value)
    db.add(row)
    _flush_unico(db, 'Ya existe un vehículo con esa placa.')
    registrar_auditoria(db=db, usuario_id=actor.id, accion='GUARDAR_VEHICULO', entidad='VEHICULO', entidad_id=row.id,
                        detalle=f'placa={row.placa}; conductor={row.conductor_habitual_id}; activo={row.activo}')
    return row


def listar_transporte(db, usuario_id):
    actor = autorizar(db, usuario_id, 'transporte.ver', 'transporte.gestionar', 'gre.preparar')
    conductores = db.scalars(select(Conductor).where(Conductor.tenant_id == actor.tenant_id).order_by(Conductor.apellidos, Conductor.nombres)).all()
    vehiculos = db.scalars(select(Vehiculo).where(Vehiculo.tenant_id == actor.tenant_id).order_by(Vehiculo.placa)).all()
    return conductores, vehiculos


def guardar_serie(db, usuario_id, datos):
    actor = autorizar(db, usuario_id, 'gre.preparar')
    _empresa(db, actor, datos.empresa_id)
    row = SerieGre(tenant_id=actor.tenant_id, empresa_id=datos.empresa_id, serie=datos.serie)
    db.add(row)
    _flush_unico(db, 'Esa serie ya está registrada para la empresa.')
    return row


def listar_series(db, usuario_id):
    actor = autorizar(db, usuario_id, 'gre.ver', 'gre.preparar')
    return db.scalars(select(SerieGre).where(SerieGre.tenant_id == actor.tenant_id, SerieGre.activo.is_(True)).order_by(SerieGre.serie)).all()


def _flush_unico(db, mensaje):
    from sqlalchemy.exc import IntegrityError
    try:
        with db.begin_nested():
            db.flush()
    except IntegrityError as exc:
        raise HTTPException(409, mensaje) from exc


# ---------------------------------------------------------------- resolution from masters
def _empresa(db, actor, empresa_id):
    row = db.scalar(select(EmpresaGestionada).where(EmpresaGestionada.id == empresa_id, EmpresaGestionada.tenant_id == actor.tenant_id,
                                                    EmpresaGestionada.activo.is_(True)))
    if row is None:
        raise HTTPException(422, 'Selecciona una empresa activa de tu organización.')
    return row


def _punto_almacen(almacen, rol):
    if almacen.ubigeo is None:
        raise HTTPException(422, f'El almacén {almacen.codigo} no tiene ubicación registrada. Complétala en Maestros → Almacenes ({rol}).')
    return dict(fuente='ALMACEN', almacen_id=almacen.id, codigo=almacen.codigo, direccion=almacen.direccion, ubigeo=almacen.ubigeo,
                ubicacion=ubigeo.describir(almacen.ubigeo), codigo_establecimiento=almacen.codigo_establecimiento_sunat)


def resolver(db, actor, datos):
    """Partida/llegada/destinatario/transporte resolved from the masters; never typed twice."""
    from app.services.proyecto import ubicacion_efectiva
    empresa = _empresa(db, actor, datos.empresa_id)
    # The XML issuer name must be the taxpayer's legal name (razón social), not a commercial name.
    remitente = dict(empresa_id=empresa.id, nombre=(empresa.razon_social or '').strip() or empresa.nombre, ruc=empresa.ruc)
    origen = db.scalar(select(Almacen).where(Almacen.tenant_id == actor.tenant_id, filtro_roles("PRINCIPAL")))
    if origen is None or not origen.activo:
        raise HTTPException(422, 'Tu empresa no tiene un almacén principal activo. Asígnalo en Maestros > Almacenes.')
    partida = _punto_almacen(origen, 'punto de partida')
    destino_almacen = None
    if datos.destino_tipo == 'PROYECTO':
        proyecto = db.scalar(select(Proyecto).where(Proyecto.id == datos.entrega.proyecto_id, Proyecto.tenant_id == actor.tenant_id))
        if proyecto is None or proyecto.estado != 'ACTIVO':
            raise HTTPException(422, 'Selecciona un proyecto activo de tu empresa.')
        efectiva = ubicacion_efectiva(db, proyecto)
        if efectiva is None:
            raise HTTPException(422, f'El proyecto «{proyecto.nombre}» no tiene ubicación propia ni heredada. Complétala en Maestros → Proyectos.')
        llegada = dict(fuente='PROYECTO', proyecto_id=proyecto.id, nombre=proyecto.nombre, direccion=efectiva['direccion'], ubigeo=efectiva['ubigeo'],
                       ubicacion=efectiva['ubicacion'], heredada_de=efectiva['origen_proyecto_id'] if efectiva['heredada'] else None,
                       codigo_establecimiento=None)
        destinatario = dict(remitente, fuente='EMPRESA_ACTIVA')
    elif datos.destino_tipo == 'ALMACEN':
        destino_almacen = db.scalar(select(Almacen).where(Almacen.id == datos.destino_almacen_id, Almacen.tenant_id == actor.tenant_id))
        if destino_almacen is None or not destino_almacen.activo or destino_almacen.id == origen.id:
            raise HTTPException(422, 'Selecciona un almacén receptor activo distinto del almacén de origen.')
        llegada = _punto_almacen(destino_almacen, 'punto de llegada')
        destinatario = dict(remitente, fuente='EMPRESA_ACTIVA')
    else:
        t = datos.tercero
        if not cat.documento_valido(t.tipo_documento, t.numero_documento):
            raise HTTPException(422, 'El documento del destinatario no es válido (revisa el RUC o DNI).')
        llegada = dict(fuente='TERCERO', direccion=t.direccion, ubigeo=t.ubigeo, ubicacion=ubigeo.describir(t.ubigeo), codigo_establecimiento=None)
        destinatario = dict(fuente='TERCERO', tipo_documento=t.tipo_documento, numero_documento=t.numero_documento, nombre=t.razon_social)
    motivo = cat.MOTIVOS[datos.motivo]
    if datos.destino_tipo not in motivo['destinos']:
        raise HTTPException(422, f'El motivo «{motivo["nombre"]}» no corresponde a este destino.')
    if motivo.get('requiere_establecimientos') and not (partida['codigo_establecimiento'] and llegada.get('codigo_establecimiento')):
        raise HTTPException(422, 'El traslado entre establecimientos requiere el código de establecimiento SUNAT del almacén de origen y del destino.')
    if datos.modalidad == '02':
        vehiculo = db.scalar(select(Vehiculo).where(Vehiculo.id == datos.vehiculo_id, Vehiculo.tenant_id == actor.tenant_id))
        if vehiculo is None or not vehiculo.activo:
            raise HTTPException(422, 'Selecciona un vehículo activo de tu empresa.')
        conductor_id = datos.conductor_id or vehiculo.conductor_habitual_id
        if conductor_id is None:
            raise HTTPException(422, f'El vehículo {vehiculo.placa} no tiene conductor habitual; selecciona un conductor.')
        conductor = _conductor(db, actor, conductor_id)
        transporte = dict(modalidad='02', vehiculo=dict(id=vehiculo.id, placa=vehiculo.placa),
                          conductor=dict(id=conductor.id, tipo_documento=conductor.tipo_documento, numero_documento=conductor.numero_documento,
                                         nombres=conductor.nombres, apellidos=conductor.apellidos, licencia=conductor.licencia))
    else:
        if not cat.ruc_valido(datos.transportista.ruc):
            raise HTTPException(422, 'El RUC del transportista no es válido.')
        transporte = dict(modalidad='01', transportista=dict(ruc=datos.transportista.ruc, razon_social=datos.transportista.razon_social, fuente='INGRESO_MANUAL'))
    return origen, destino_almacen, dict(remitente=remitente, partida=partida, llegada=llegada, destinatario=destinatario, transporte=transporte)


def _entrega_crear(datos_entrega, numero):
    return EntregaCrear(fecha=datos_entrega['fecha'], proyecto_id=datos_entrega['proyecto_id'], tipo_documento='GRE', numero_documento=numero,
                        observacion=datos_entrega.get('observacion'), detalles=datos_entrega['detalles'])


def _simular_stock(db, actor, origen, entrega, numero):
    """Reuse the official FIFO path in a savepoint that is always rolled back (same check as /entregas/simular)."""
    from app.services.entrega import registrar_entrega
    if entrega['proyecto_id'] is not None:
        sp = db.begin_nested()
        try:
            registrar_entrega(db=db, datos=_entrega_crear(entrega, numero), usuario_id=actor.id)
        finally:
            sp.rollback()
        return
    from app.models.stock import StockAlmacen
    for d in entrega['detalles']:
        disponible = db.scalar(select(StockAlmacen.cantidad - StockAlmacen.reservado).where(
            StockAlmacen.almacen_id == origen.id, StockAlmacen.producto_id == d['producto_id'])) or 0
        if Decimal(str(disponible)) < Decimal(str(d['cantidad'])):
            raise HTTPException(400, f'Stock insuficiente en {origen.codigo} para el producto {d["producto_id"]}.')


def _hash(datos):
    payload = datos.model_dump(mode='json', exclude={'clave_idempotencia'})
    return hashlib.sha256(json.dumps(payload, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


# ---------------------------------------------------------------- lifecycle
def preparar(db, usuario_id, datos):
    actor = autorizar(db, usuario_id, 'gre.preparar')
    exigir_entrega(db, actor, 'movimientos.entregas.simular')
    db.execute(text('SELECT pg_advisory_xact_lock(hashtextextended(:k,0))'), {'k': f'GRE:{actor.tenant_id}:{datos.clave_idempotencia}'})
    digest = _hash(datos)
    existente = db.scalar(select(GuiaRemision).where(GuiaRemision.tenant_id == actor.tenant_id, GuiaRemision.clave_idempotencia == datos.clave_idempotencia))
    if existente is not None:
        if existente.hash_contenido != digest:
            raise HTTPException(409, 'Esta solicitud ya se usó con otros datos. Recarga la entrega antes de reintentar.')
        return existente, False
    from app.services.hora_peru import hoy_peru
    if datos.fecha_inicio_traslado < hoy_peru():
        raise HTTPException(422, 'La fecha de inicio del traslado no puede ser anterior a hoy.')
    origen, destino_almacen, puntos = resolver(db, actor, datos)
    entrega = datos.entrega.model_dump(mode='json')
    _simular_stock(db, actor, origen, entrega, 'SIMULACION-' + datos.clave_idempotencia[:40])
    row = GuiaRemision(tenant_id=actor.tenant_id, empresa_id=datos.empresa_id, clave_idempotencia=datos.clave_idempotencia, hash_contenido=digest,
                       estado='BORRADOR', origen_almacen_id=origen.id, destino_tipo=datos.destino_tipo,
                       destino_proyecto_id=datos.entrega.proyecto_id, destino_almacen_id=destino_almacen.id if destino_almacen else None,
                       entrega=entrega, partida=puntos['partida'], llegada=puntos['llegada'],
                       destinatario=dict(puntos['destinatario'], remitente=puntos['remitente']), transporte=puntos['transporte'],
                       motivo=datos.motivo, descripcion_motivo=datos.descripcion_motivo, modalidad=datos.modalidad,
                       fecha_inicio_traslado=datos.fecha_inicio_traslado, peso_bruto=datos.peso_bruto, unidad_peso=datos.unidad_peso,
                       creado_por_id=actor.id)
    db.add(row)
    db.flush()
    registrar_auditoria(db=db, usuario_id=actor.id, accion='PREPARAR_GRE', entidad='GUIA_REMISION', entidad_id=row.id,
                        detalle=f'destino={row.destino_tipo}; motivo={row.motivo}; modalidad={row.modalidad}; clave={row.clave_idempotencia}')
    return row, True


def _guia(db, actor, guia_id, bloquear=False):
    if bloquear:
        # Lock with a plain statement: after waiting, PostgreSQL re-checks only id/tenant (session scope criteria on an ORM
        # FOR UPDATE can stop matching during that re-check and turn a concurrent retry into a false 404).
        if db.execute(text('SELECT id FROM guias_remision WHERE id=:g AND tenant_id=:t FOR UPDATE'), {'g': guia_id, 't': actor.tenant_id}).first() is None:
            raise HTTPException(404, 'Guía no encontrada.')
    stmt = select(GuiaRemision).where(GuiaRemision.id == guia_id, GuiaRemision.tenant_id == actor.tenant_id)
    row = db.scalar(stmt.execution_options(populate_existing=True))
    if row is None:
        raise HTTPException(404, 'Guía no encontrada.')
    return row


def obtener(db, usuario_id, guia_id):
    actor = autorizar(db, usuario_id, 'gre.ver', 'gre.preparar')
    return _guia(db, actor, guia_id)


def bloqueos_emision(row):
    """Reasons a validated guide still cannot be emitted for real (shown to the user; never bypassed)."""
    out = []
    if not row.destinatario.get('remitente', {}).get('ruc'):
        out.append('Registra el RUC de la empresa remitente (el maestro de empresas aún no tiene ese dato).')
    if ubigeo.catalogo()[0]['estado'] != 'OFICIAL':
        out.append('El catálogo de ubigeos es provisional; valídalo contra INEI antes de emitir.')
    if cat.ESTADO_CATALOGOS != 'OFICIAL':
        out.append('Los catálogos SUNAT (motivo, modalidad, documentos) están pendientes de verificación oficial.')
    out.append(EMISION_NO_CONFIGURADA)
    return out


def validar(db, usuario_id, guia_id):
    actor = autorizar(db, usuario_id, 'gre.preparar')
    exigir_entrega(db, actor, 'movimientos.entregas.simular')
    row = _guia(db, actor, guia_id, bloquear=True)
    if row.estado not in ('BORRADOR', 'VALIDADA'):
        raise HTTPException(409, f'La guía está en estado {row.estado} y ya no se puede revalidar.')
    origen = db.get(Almacen, row.origen_almacen_id)
    _simular_stock(db, actor, origen, row.entrega, f'SIMULACION-GRE-{row.id}')
    if row.modalidad == '02':
        if not db.scalar(select(Vehiculo.activo).where(Vehiculo.id == row.transporte['vehiculo']['id'])):
            raise HTTPException(422, 'El vehículo de la guía ya no está activo.')
        _conductor(db, actor, row.transporte['conductor']['id'])
    row.estado = 'VALIDADA'
    row.actualizado_en = func.clock_timestamp()
    db.flush()
    return row


def reservar_correlativo(db, usuario_id, guia_id, serie_id):
    actor = autorizar(db, usuario_id, 'gre.preparar')
    row = _guia(db, actor, guia_id, bloquear=True)
    if row.correlativo is not None:
        return row  # idempotent: a number is reserved once and never reused
    if row.estado != 'VALIDADA':
        raise HTTPException(409, 'Valida la guía antes de reservar su correlativo.')
    serie = db.scalar(select(SerieGre).where(SerieGre.id == serie_id, SerieGre.tenant_id == actor.tenant_id,
                                             SerieGre.empresa_id == row.empresa_id, SerieGre.activo.is_(True)).with_for_update())
    if serie is None:
        raise HTTPException(422, 'Selecciona una serie GRE activa de la empresa remitente.')
    if serie.ultimo_correlativo >= 99999999:
        raise HTTPException(409, 'La serie alcanzó su correlativo máximo.')
    serie.ultimo_correlativo += 1
    row.serie_id, row.correlativo, row.estado = serie.id, serie.ultimo_correlativo, 'CORRELATIVO_RESERVADO'
    db.flush()
    registrar_auditoria(db=db, usuario_id=actor.id, accion='RESERVAR_CORRELATIVO_GRE', entidad='GUIA_REMISION', entidad_id=row.id,
                        detalle=f'{serie.serie}-{row.correlativo:08d}')
    return row


def numero(db, row):
    serie = db.get(SerieGre, row.serie_id) if row.serie_id else None
    return f'{serie.serie}-{row.correlativo:08d}' if serie else None


def emitir(db, usuario_id, guia_id):
    actor = autorizar(db, usuario_id, 'gre.preparar')
    _guia(db, actor, guia_id)
    raise HTTPException(409, EMISION_NO_CONFIGURADA)


TRANSICIONES = {('ENVIO', 'PENDIENTE'): 'ENVIADA', ('ENVIO', 'INCIERTO'): 'RESPUESTA_INCIERTA', ('CONSULTA', 'PENDIENTE'): 'ENVIADA',
                ('CONSULTA', 'INCIERTO'): 'RESPUESTA_INCIERTA', ('CONSULTA', 'ACEPTADA'): 'ACEPTADA', ('CONSULTA', 'RECHAZADA'): 'RECHAZADA',
                ('ENVIO', 'ERROR_LOCAL'): None, ('CONSULTA', 'ERROR_LOCAL'): None}


def preparar_envio(db, usuario_id, guia_id, operacion_id):
    """Offline outbox preparation up to PENDIENTE_ENVIO; never transmits (emitir() stays 409)."""
    autorizar(db, usuario_id, 'gre.preparar')
    from app.services.gre5e.preparacion import preparar_envio as preparar
    return preparar(db, usuario_id, guia_id, operacion_id)


def estado_envio(db, usuario_id, guia_id):
    autorizar(db, usuario_id, 'gre.ver', 'gre.preparar')
    from app.services.gre5e.preparacion import estado_envio as estado
    return estado(db, usuario_id, guia_id)


def xml_envio(db, usuario_id, guia_id):
    autorizar(db, usuario_id, 'gre.ver', 'gre.preparar')
    from app.services.gre5e.preparacion import xml_envio as xml
    return xml(db, usuario_id, guia_id)


def listar_guias(db, usuario_id, **filtros):
    """Read-only guide list of the verified tenant (see gre5e.consulta)."""
    autorizar(db, usuario_id, 'gre.ver', 'gre.preparar')
    from app.services.gre5e.consulta import listar
    return listar(db, usuario_id, **filtros)


def registrar_intento(db, guia, *, tipo, resultado, ticket=None, codigo=None, mensaje=None):
    """Internal hook for the future verified emitter: every attempt is persisted; an uncertain answer never frees the number."""
    if guia.correlativo is None:
        raise HTTPException(409, 'No se transmite una guía sin correlativo reservado.')
    if guia.estado in ('ACEPTADA', 'RECHAZADA', 'ANULADA'):
        raise HTTPException(409, f'La guía ya está en estado final {guia.estado}.')
    if resultado == 'ACEPTADA':
        exigir_cdr_confiable(db, guia)
    db.add(GuiaRemisionIntento(guia_id=guia.id, tenant_id=guia.tenant_id, tipo=tipo, resultado=resultado, ticket=ticket,
                               codigo_respuesta=codigo, mensaje=mensaje))
    nuevo = TRANSICIONES[(tipo, resultado)]
    if nuevo:
        guia.estado = nuevo
    db.flush()
    return guia


def confirmar_entrega(db, usuario_id, guia_id):
    """Stock leaves exactly once, through the existing delivery path, only for an accepted guide."""
    from app.services.cola_inventario import intentar_encolar_entrega
    from app.services.entrega import registrar_entrega
    actor = autorizar(db, usuario_id, 'gre.preparar')
    exigir_entrega(db, actor, 'movimientos.entregas.crear')
    row = _guia(db, actor, guia_id, bloquear=True)
    if row.movimiento_id is not None or row.operacion_pendiente_id is not None:
        return row, None  # already confirmed (or queued): never a second FIFO movement
    if row.estado != 'ACEPTADA':
        raise HTTPException(409, 'La entrega con GRE obligatoria solo se confirma cuando SUNAT acepta la guía.')
    exigir_cdr_confiable(db, row)
    if row.destino_tipo == 'ALMACEN' or row.entrega.get('proyecto_id') is None:
        raise HTTPException(409, 'El traslado entre almacenes aún no tiene un movimiento de transferencia definido; no se descuenta stock como consumo.')
    datos = _entrega_crear(row.entrega, numero(db, row))
    pendiente = intentar_encolar_entrega(db=db, datos=datos, usuario_id=actor.id)
    if pendiente is not None:
        row.operacion_pendiente_id = pendiente.id
        db.flush()
        return row, pendiente
    respuesta = registrar_entrega(db=db, datos=datos, usuario_id=actor.id)
    row.movimiento_id = respuesta.movimiento_id
    db.flush()
    registrar_auditoria(db=db, usuario_id=actor.id, accion='CONFIRMAR_ENTREGA_GRE', entidad='GUIA_REMISION', entidad_id=row.id,
                        detalle=f'movimiento={row.movimiento_id}; guia={numero(db, row)}')
    return row, respuesta


def exigir_cdr_confiable(db, guia):
    """Fail closed until the real CDR trust adapter and durable evidence are implemented.

    Neither an HTTP caller, a ticket, a code 0 nor a simulated result is proof.
    Test fixtures may replace this function only inside their isolated process.
    """
    # Mismo enlace de permiso, organización, empresa y guía que la descarga de la CDR. Ante cualquier duda, no sale stock.
    from app.services.gre5e.cdr_adaptador import autoriza_salida_fisica
    from app.services.gre5e.outbox_backend import OutboxPreparacion
    from app.services.gre5e.preparacion import _contexto
    try:
        _, _, identidad = _contexto(db, db.info['project_principal'][1], guia.id, 'gre.ver')
        if identidad is not None and autoriza_salida_fisica(OutboxPreparacion(db).existente(identidad), identidad):
            return
    except HTTPException:
        raise
    except Exception:
        pass
    raise HTTPException(409, 'Falta CDR SUNAT confiable vinculada al XML; confirmación bloqueada.')
