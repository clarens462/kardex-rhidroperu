"""UAT-004: GRE simulada desde Entregas. Ensayo local en una instancia sintética autorizada (gre_simulada_guardia); nunca una emisión.

Reutiliza lo ya certificado: catálogo oficial 20 y validación del traslado de la GRE externa (08, 09 y 19 bloqueados), la simulación FIFO
en un savepoint revertido y, para la salida, la vía única POST /api/entregas (clave de idempotencia, FIFO, auditoría y anulación oficial).
Aquí no se descuenta stock. Sin red: todo corre dentro de sin_red(). Las respuestas las genera el simulador local y se rotulan como tales;
ninguna es una respuesta de SUNAT ni una CDR, y ningún estado de esta tabla es un estado tributario.
"""
import hashlib
import json
from datetime import datetime, timezone

from fastapi import HTTPException
from sqlalchemy import func, select, text

from app.models.almacen import Almacen
from app.models.empresa_gestionada import EmpresaGestionada
from app.models.gre_simulada import GreSimulada, GreSimuladaRespuesta
from app.models.proyecto import Proyecto
from app.services import politica_aprobacion
from app.services.auditoria import registrar_auditoria
from app.services.gre_simulada_guardia import auditar_rechazo, exigir_simulador, motivo_rechazo_simulador, simulador_habilitado
from app.services.proyecto_scope import contexto_operativo_verificado
from app.services.sin_red import sin_red

PREFIJO = 'ENSAYO-SIM-'
ESTADOS_TEXTO = {'SIMULADA_PREPARADA': 'Preparada (sin respuesta simulada)', 'SIMULADA_ACEPTADA': 'Aceptación simulada',
                 'SIMULADA_RECHAZADA': 'Rechazo simulado', 'SIMULADA_ERROR_TECNICO': 'Error técnico simulado'}
ESCENARIOS = {
    'ACEPTACION': ('SIMULADA_ACEPTADA', 'SIM-ACEPTA', 'Aceptación generada por el simulador local. No es una respuesta de SUNAT ni una CDR.'),
    'RECHAZO': ('SIMULADA_RECHAZADA', 'SIM-RECHAZA', 'Rechazo generado por el simulador local. Esta GRE simulada no sustenta ninguna salida.'),
    'ERROR_TECNICO': ('SIMULADA_ERROR_TECNICO', 'SIM-ERROR', 'Error técnico generado por el simulador local. No hubo envío; se puede reintentar sin duplicar.'),
}
ESCENARIOS_TEXTO = {'ACEPTACION': 'Aceptación simulada', 'RECHAZO': 'Rechazo simulado', 'ERROR_TECNICO': 'Error técnico simulado'}
FINALES = ('SIMULADA_ACEPTADA', 'SIMULADA_RECHAZADA')
PERMISO = 'movimientos.entregas.crear'


def numero(fila) -> str:
    return f'{PREFIJO}{fila.numero_ensayo:06d}'


def _actor(db, usuario, permiso=PERMISO):
    return contexto_operativo_verificado(db, usuario.id, usuario.rol, permiso_codigo=permiso)


def _lectura(db, usuario):
    from app.services.gre_externa import permiso_lectura
    permiso_lectura(db, usuario)
    return _actor(db, usuario, None)


def _fila(db, actor, id_, bloquear=False):
    if bloquear:
        if db.execute(text('SELECT id FROM gre_simuladas WHERE id=:g AND tenant_id=:t FOR UPDATE'), dict(g=id_, t=actor.tenant_id)).first() is None:
            raise HTTPException(404, 'GRE simulada no encontrada.')
    fila = db.scalar(select(GreSimulada).where(GreSimulada.id == id_, GreSimulada.tenant_id == actor.tenant_id).execution_options(populate_existing=True))
    if fila is None:
        raise HTTPException(404, 'GRE simulada no encontrada.')
    return fila


def _lineas(detalles):
    from app.services.gre_externa import _lineas as lineas_externa  # misma normalización que la GRE externa
    return lineas_externa(detalles)


# ---------------------------------------------------------------- lectura
def capacidad(db, usuario) -> dict:
    """Solo dice si el simulador está disponible aquí; nunca la causa."""
    with sin_red():
        try:
            _lectura(db, usuario)
        except HTTPException:
            return dict(habilitado=False, puede_emitir=False, puede_aprobar=False)
        habilitado = simulador_habilitado(db)
        politica = politica_aprobacion.efectiva(db, usuario.tenant_id)[0] if habilitado else None
        return dict(habilitado=habilitado, puede_emitir=habilitado and _puede(db, usuario, PERMISO), puede_aprobar=habilitado and _es_aprobador(db, usuario),
                    politica_aprobacion=politica, despacho_real=False, sunat=False)


def _puede(db, usuario, permiso):
    try:
        _actor(db, usuario, permiso); return True
    except HTTPException:
        return False


def _es_aprobador(db, usuario):
    from app.services.permission import resolver_rol_efectivo
    return _puede(db, usuario, PERMISO) and resolver_rol_efectivo(db, usuario) == 'ADMIN'


def contexto(db, usuario) -> dict:
    """Datos para preparar la guía: empresas de la organización, almacén principal y catálogos oficiales locales."""
    from app.services import gre_externa_catalogo
    from app.services.almacen_operativo import almacen_por_rol
    from app.services.gre_catalogos import MODALIDADES, UNIDADES_PESO
    with sin_red():
        exigir_simulador(db, usuario.id, 'contexto')
        actor = _actor(db, usuario)
        empresas = db.scalars(select(EmpresaGestionada).where(EmpresaGestionada.tenant_id == actor.tenant_id, EmpresaGestionada.activo.is_(True)).order_by(EmpresaGestionada.nombre)).all()
        almacen = almacen_por_rol(db, 'PRINCIPAL')
        partida = None
        if almacen is not None and almacen.ubigeo:
            partida = dict(ubigeo=almacen.ubigeo, direccion=almacen.direccion, lugar=gre_externa_catalogo.ubigeo(almacen.ubigeo))
        return dict(empresas=[dict(id=e.id, nombre=e.nombre, razon_social=e.razon_social, ruc=e.ruc) for e in empresas if e.ruc],
                    almacen=dict(codigo=almacen.codigo, nombre=almacen.nombre, partida=partida) if almacen else None,
                    catalogo=gre_externa_catalogo.publico(), modalidades=[dict(codigo=k, nombre=v) for k, v in MODALIDADES.items()],
                    unidades_peso=[dict(codigo=k, nombre=v) for k, v in UNIDADES_PESO.items()], numeracion=f'{PREFIJO}NNNNNN')


def autocompletar(db, usuario, proyecto_id, detalles) -> dict:
    """UAT-005: propuesta desde los maestros. No reserva, no emite ni mueve stock; la emisión vuelve a comprobarlo todo."""
    from app.services import gre_simulada_autocompletado
    with sin_red():
        exigir_simulador(db, usuario.id, 'autocompletar')
        actor = _actor(db, usuario)
        return gre_simulada_autocompletado.autocompletar(db, actor, proyecto_id, [d.model_dump() for d in detalles])


def registrar_transporte(db, usuario, tipo, datos) -> dict:
    """UAT-005: alta de un conductor o vehículo en el maestro existente desde el formulario de la GRE simulada (instancia de ensayo autorizada)."""
    from app.services import gre_simulada_autocompletado as auto
    with sin_red():
        exigir_simulador(db, usuario.id, f'registrar {tipo}')
        actor = _actor(db, usuario)
        return auto.registrar_conductor(db, actor, datos) if tipo == 'conductor' else auto.registrar_vehiculo(db, actor, datos)


def _flujo(fila, requiere, en_cola, aprobador) -> dict:
    """UAT-006/007: una sola etapa, derivada del estado persistido. La pantalla nunca pide un paso que ya consta como hecho."""
    aceptada, aprobada = fila.estado == 'SIMULADA_ACEPTADA', fila.aprobada_por_id is not None
    documento = {'SIMULADA_ACEPTADA': 'ACEPTACION_SIMULADA', 'SIMULADA_RECHAZADA': 'RECHAZO_SIMULADO'}.get(fila.estado, 'PENDIENTE')
    aprobacion = 'APROBADA' if aprobada else 'NO_REQUERIDA' if not requiere else 'PENDIENTE' if aceptada else 'EN_ESPERA'
    if fila.movimiento_id is not None:
        etapa = 'SALIDA_REGISTRADA'; texto = f'Salida sintética registrada (movimiento #{fila.movimiento_id}).'
    elif en_cola:
        etapa = 'SALIDA_EN_COLA'; texto = 'Salida sintética registrada en la cola de inventario: se aplicará al cerrar el conteo.'
    elif fila.estado == 'SIMULADA_RECHAZADA':
        etapa = 'RECHAZADA'; texto = 'GRE rechazada en simulación: no sustenta la salida. No saldrá stock con ella.'
    elif not aceptada:
        etapa = 'PENDIENTE_RESPUESTA'
        texto = ('GRE pendiente de respuesta simulada: el último intento terminó en error técnico simulado. Reintenta la respuesta.'
                 if fila.estado == 'SIMULADA_ERROR_TECNICO' else 'GRE pendiente de respuesta simulada. Aún no sustenta la salida.')
    elif requiere and not aprobada:
        etapa = 'PENDIENTE_APROBACION'; texto = 'GRE aceptada en simulación. Pendiente de aprobación del responsable.'
    elif aprobada:
        etapa = 'LISTA_PARA_SALIDA'; texto = f'GRE aceptada en simulación y aprobada internamente por {aprobador or "un responsable"}. Lista para salida de ensayo.'
    else:
        etapa = 'LISTA_PARA_SALIDA'; texto = 'Documento validado. Puede confirmar la salida de ensayo si dispone del permiso correspondiente.'
    return dict(etapa=etapa, texto=texto, documento=documento, aprobacion=aprobacion)


def vista(db, fila, actual=None) -> dict:
    from app.models.entrega_operacion import EntregaOperacion
    from app.models.movimiento import Movimiento
    from app.models.producto import Producto
    from app.models.usuario import Usuario
    from app.services import gre_externa_catalogo
    from app.services.gre_catalogos import MODALIDADES
    ids = {i for i in (fila.emitida_por_id, fila.aprobada_por_id) if i}
    nombres = dict(db.execute(select(Usuario.id, Usuario.nombre).where(Usuario.id.in_(ids))).all()) if ids else {}
    productos = {p.id: p for p in db.scalars(select(Producto).where(Producto.id.in_([int(m[0]) for m in fila.materiales]))).all()}
    proyecto = db.get(Proyecto, fila.proyecto_id); almacen = db.get(Almacen, fila.almacen_id)
    estado_mov = db.scalar(select(Movimiento.estado).where(Movimiento.id == fila.movimiento_id)) if fila.movimiento_id else None
    respuestas = db.scalars(select(GreSimuladaRespuesta).where(GreSimuladaRespuesta.gre_simulada_id == fila.id).order_by(GreSimuladaRespuesta.id)).all()
    t = dict(fila.traslado); regla = gre_externa_catalogo.motivo(t['motivo'])
    t['motivo_nombre'] = regla['descripcion'] if regla else None; t['modalidad_nombre'] = MODALIDADES.get(t['modalidad'])
    for p in ('partida', 'llegada'):
        if t.get(p):
            t[p] = dict(t[p], lugar=gre_externa_catalogo.ubigeo(t[p]['ubigeo']))
    aceptada = fila.estado == 'SIMULADA_ACEPTADA'
    # UAT-007: la política que rige esta GRE es la más estricta entre su instantánea y la efectiva actual de la organización.
    actual = actual or politica_aprobacion.efectiva(db, fila.tenant_id)[0]
    requiere = politica_aprobacion.requiere_aprobacion(fila, actual)
    en_cola = fila.movimiento_id is None and db.scalar(select(EntregaOperacion.id).where(EntregaOperacion.gre_simulada_id == fila.id)) is not None
    libre = fila.movimiento_id is None and not en_cola
    instantanea = fila.politica_aprobacion or politica_aprobacion.OBLIGATORIA
    return dict(id=fila.id, numero=numero(fila), simulada=True, origen=fila.origen, validez_tributaria=False, emitida_por_sunat=False, autoriza_traslado_real=False,
                estado=fila.estado, estado_texto=ESTADOS_TEXTO[fila.estado], proyecto_id=fila.proyecto_id, proyecto_nombre=proyecto.nombre if proyecto else None,
                almacen_codigo=almacen.codigo if almacen else None, empresa_id=fila.empresa_id, remitente=fila.remitente,
                fecha_emision=fila.fecha_emision.isoformat(), fecha_traslado=fila.fecha_traslado.isoformat(), observacion=fila.observacion, traslado=t,
                materiales=fila.materiales, materiales_detalle=[dict(producto_id=int(m[0]), cantidad=m[1], codigo=getattr(productos.get(int(m[0])), 'codigo', None),
                                                                     descripcion=getattr(productos.get(int(m[0])), 'descripcion', None),
                                                                     unidad=getattr(productos.get(int(m[0])), 'unidad', None)) for m in fila.materiales],
                emitida_por_id=fila.emitida_por_id, emitida_por_nombre=nombres.get(fila.emitida_por_id),
                aprobada_por_id=fila.aprobada_por_id, aprobada_por_nombre=nombres.get(fila.aprobada_por_id), aprobada_en=fila.aprobada_en.isoformat() if fila.aprobada_en else None,
                movimiento_id=fila.movimiento_id, salida=None if fila.movimiento_id is None else ('SALIDA_CONFIRMADA' if estado_mov == 'CONFIRMADO' else 'SALIDA_REVERTIDA'),
                respuestas=[dict(id=x.id, escenario=x.escenario, escenario_texto=ESCENARIOS_TEXTO[x.escenario], estado_resultante=x.estado_resultante, codigo=x.codigo,
                                 mensaje=x.mensaje, origen=x.origen, creado_en=x.creado_en.isoformat()) for x in respuestas],
                reintentable=fila.estado in ('SIMULADA_PREPARADA', 'SIMULADA_ERROR_TECNICO'),
                aprobable=aceptada and requiere and fila.aprobada_por_id is None and libre,
                salida_disponible=aceptada and libre and (fila.aprobada_por_id is not None or not requiere),
                politica_aprobacion=instantanea, politica_aprobacion_texto=politica_aprobacion.TEXTOS[instantanea], politica_version=fila.politica_version,
                politica_anterior_a_uat007=fila.politica_aprobacion is None, politica_vigente=actual, requiere_aprobacion=requiere,
                flujo=_flujo(fila, requiere, en_cola, nombres.get(fila.aprobada_por_id)),
                leyendas=['DOCUMENTO SIMULADO — SIN VALIDEZ TRIBUTARIA', 'NO EMITIDO POR SUNAT', 'NO AUTORIZA TRASLADO REAL'], creado_en=fila.creado_en.isoformat())


def listar(db, usuario) -> list:
    with sin_red():
        actor = _lectura(db, usuario)
        exigir_simulador(db, actor.id, 'listar')
        filas = db.scalars(select(GreSimulada).where(GreSimulada.tenant_id == actor.tenant_id).order_by(GreSimulada.id.desc()).limit(100)).all()
        actual = politica_aprobacion.efectiva(db, actor.tenant_id)[0]
        return [vista(db, f, actual) for f in filas]


def obtener(db, usuario, id_) -> dict:
    with sin_red():
        actor = _lectura(db, usuario)
        exigir_simulador(db, actor.id, f'consultar id={id_}')
        return vista(db, _fila(db, actor, id_))


def pdf(db, usuario, id_) -> tuple[str, bytes]:
    from app.services.gre_simulada_pdf import generar
    with sin_red():
        actor = _lectura(db, usuario)
        exigir_simulador(db, actor.id, f'pdf id={id_}')
        v = vista(db, _fila(db, actor, id_))
        return f"{v['numero']}-SIMULADO.pdf", generar(v)


# ---------------------------------------------------------------- escritura
def _hash(datos) -> str:
    contenido = datos.model_dump(mode='json', exclude={'clave_idempotencia'})
    return hashlib.sha256(json.dumps(contenido, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def _validar_stock(db, actor, datos):
    """Misma simulación FIFO que /entregas/simular, en un savepoint que siempre se revierte: aquí no sale stock."""
    from app.schemas.entrega import EntregaCrear
    from app.services.entrega import registrar_entrega
    sp = db.begin_nested()
    try:
        registrar_entrega(db=db, datos=EntregaCrear(fecha=datos.fecha_traslado, proyecto_id=datos.proyecto_id, observacion=None,
                                                    detalles=[d.model_dump() for d in datos.detalles]), usuario_id=actor.id)
    finally:
        sp.rollback()


def emitir(db, usuario, datos):
    """Prepara y «emite» localmente la GRE simulada. Devuelve (fila, nueva). Misma clave y mismos datos: la misma guía, sin duplicar."""
    from app.services import gre_externa_catalogo, gre_simulada_autocompletado
    from app.services.almacen_operativo import almacen_por_rol
    from app.services.gre_externa import _traslado
    from app.services.hora_peru import hoy_peru
    with sin_red():
        exigir_simulador(db, usuario.id, 'emitir')
        actor = _actor(db, usuario)
        db.execute(text('SELECT pg_advisory_xact_lock(hashtextextended(:k,0))'), dict(k=f'GRE_SIMULADA:{actor.tenant_id}'))
        huella = _hash(datos)
        existente = db.scalar(select(GreSimulada).where(GreSimulada.tenant_id == actor.tenant_id, GreSimulada.clave_idempotencia == datos.clave_idempotencia))
        if existente is not None:
            if existente.hash_contenido != huella:
                raise HTTPException(409, 'Esta solicitud ya se usó con otros datos. No se generó otra GRE simulada.')
            return existente, False
        proyecto = db.scalar(select(Proyecto).where(Proyecto.id == datos.proyecto_id, Proyecto.tenant_id == actor.tenant_id))
        if proyecto is None or proyecto.estado != 'ACTIVO':
            raise HTTPException(422, 'Selecciona un proyecto activo de tu empresa.')
        empresa = db.scalar(select(EmpresaGestionada).where(EmpresaGestionada.id == datos.empresa_id, EmpresaGestionada.tenant_id == actor.tenant_id,
                                                            EmpresaGestionada.activo.is_(True)))
        if empresa is None or not empresa.ruc:
            raise HTTPException(422, 'Selecciona una empresa activa de tu organización con RUC registrado.')
        if proyecto.empresa_id is not None and proyecto.empresa_id != empresa.id:
            raise HTTPException(422, 'La empresa emisora no corresponde a la empresa de este proyecto.')
        if datos.fecha_traslado < hoy_peru():
            raise HTTPException(422, 'La fecha de inicio del traslado no puede ser anterior a hoy.')
        # UAT-008: la condición fiscal del destino se evalúa antes que la validación oficial, para que el rechazo diga el motivo real
        # (p. ej. 04 hacia una obra de cliente) y no pida un código que ese lugar no puede tener. verificar() la vuelve a aplicar.
        regla_destino = gre_externa_catalogo.motivo(datos.traslado.motivo)
        if regla_destino is not None:
            gre_simulada_autocompletado.exigir_destino(datos.traslado, regla_destino, empresa,
                                                       gre_simulada_autocompletado._destino(db, actor, datos.traslado, datos.maestros, proyecto))
        columnas = _traslado(datos.traslado, empresa.ruc)  # catálogo 20 oficial: 08, 09 y 19 no se registran
        regla = gre_externa_catalogo.motivo(datos.traslado.motivo)
        if not regla['salida']:
            raise HTTPException(422, (regla.get('nota_salida') or f'El motivo {datos.traslado.motivo} no sustenta una salida de stock.') + ' No se generó la GRE simulada.')
        almacen = almacen_por_rol(db, 'PRINCIPAL')
        if almacen is None or not almacen.activo:
            raise HTTPException(422, 'Tu empresa no tiene un almacén principal activo.')
        # UAT-005: matriz por motivo y modalidad, y origen de cada dato releído de los maestros (instantánea inmutable con la guía).
        origen_datos = gre_simulada_autocompletado.verificar(db, actor, datos, empresa, proyecto, regla)
        _validar_stock(db, actor, datos)
        traslado = dict(motivo=columnas['motivo_traslado'], motivo_descripcion=columnas['motivo_descripcion'], modalidad=columnas['modalidad_traslado'],
                        catalogo_version=columnas['catalogo_version'],
                        destinatario=dict(tipo_documento=columnas['destinatario_tipo_documento'], documento=columnas['destinatario_documento'], nombre=columnas['destinatario_nombre']),
                        proveedor=dict(tipo_documento=columnas['proveedor_tipo_documento'], documento=columnas['proveedor_documento'], nombre=columnas['proveedor_nombre']) if columnas.get('proveedor_documento') else None,
                        comprador=dict(tipo_documento=columnas['comprador_tipo_documento'], documento=columnas['comprador_documento'], nombre=columnas['comprador_nombre']) if columnas.get('comprador_documento') else None,
                        partida=dict(ubigeo=columnas['partida_ubigeo'], direccion=columnas['partida_direccion'], establecimiento=columnas['partida_establecimiento']),
                        llegada=dict(ubigeo=columnas['llegada_ubigeo'], direccion=columnas['llegada_direccion'], establecimiento=columnas['llegada_establecimiento']) if columnas.get('llegada_ubigeo') else None,
                        peso_bruto=format(columnas['peso_bruto'], 'f'), unidad_peso=columnas['unidad_peso'], vehiculo_m1_l=columnas['vehiculo_m1_l'],
                        transportista=dict(ruc=columnas['transportista_ruc'], razon_social=columnas['transportista_razon_social']) if columnas.get('transportista_ruc') else None,
                        vehiculo_placa=columnas.get('vehiculo_placa'),
                        conductor=dict(tipo_documento=columnas['conductor_tipo_documento'], documento=columnas['conductor_documento'], nombre=columnas['conductor_nombre'],
                                       licencia=columnas['conductor_licencia']) if columnas.get('conductor_documento') else None,
                        documentos_relacionados=columnas['documentos_relacionados'], origen_datos=origen_datos)
        siguiente = (db.scalar(select(func.max(GreSimulada.numero_ensayo)).where(GreSimulada.tenant_id == actor.tenant_id)) or 0) + 1
        # UAT-007: instantánea de la política de aprobación interna efectiva al emitir (regla 1 de politica_aprobacion).
        politica, version_politica = politica_aprobacion.efectiva(db, actor.tenant_id)
        fila = GreSimulada(tenant_id=actor.tenant_id, empresa_id=empresa.id, proyecto_id=proyecto.id, almacen_id=almacen.id, numero_ensayo=siguiente,
                           clave_idempotencia=datos.clave_idempotencia, hash_contenido=huella, origen='SIMULADOR_LOCAL', estado='SIMULADA_PREPARADA',
                           fecha_emision=hoy_peru(), fecha_traslado=datos.fecha_traslado, materiales=_lineas([d.model_dump() for d in datos.detalles]),
                           traslado=traslado, remitente=dict(ruc=empresa.ruc, razon_social=empresa.razon_social, nombre=empresa.nombre),
                           observacion=(datos.observacion or '').strip() or None, emitida_por_id=actor.id,
                           politica_aprobacion=politica, politica_version=version_politica)
        db.add(fila); db.flush()
        registrar_auditoria(db=db, usuario_id=actor.id, accion='EMITIR_GRE_SIMULADA', entidad='GRE_SIMULADA', entidad_id=fila.id,
                            detalle=f'{numero(fila)}; origen=SIMULADOR_LOCAL; motivo={traslado["motivo"]}; proyecto={proyecto.id}; '
                                    f'politica_aprobacion={politica}@v{version_politica}; no enviada a SUNAT; sin validez tributaria')
        return fila, True


def vista_previa(db, usuario, datos) -> dict:
    """UAT-008: la guía tal como se emitiría. Corre la emisión completa (guardián, matriz, destino, maestros y simulación FIFO) dentro de un
    savepoint que siempre se revierte: no queda guía, número, auditoría ni movimiento. El número definitivo se asigna al emitir."""
    with sin_red():
        exigir_simulador(db, usuario.id, 'vista previa')
        sp = db.begin_nested()
        try:
            fila, nueva = emitir(db, usuario, datos)
            v = vista(db, fila)
        finally:
            sp.rollback()
        if nueva:
            v.update(id=None, numero=None, numero_previsto=numero(fila), creado_en=None)
        return dict(v, vista_previa=nueva)  # False: esa clave ya emitió una guía y se devuelve la emitida


def responder(db, usuario, id_, escenario, clave):
    """Registra una respuesta generada por el simulador local. La misma clave devuelve la misma respuesta; una respuesta final no cambia."""
    with sin_red():
        exigir_simulador(db, usuario.id, f'responder id={id_}')
        actor = _actor(db, usuario)
        fila = _fila(db, actor, id_, bloquear=True)
        previa = db.scalar(select(GreSimuladaRespuesta).where(GreSimuladaRespuesta.gre_simulada_id == fila.id, GreSimuladaRespuesta.clave_idempotencia == clave))
        if previa is not None:
            if previa.escenario != escenario:
                raise HTTPException(409, 'Esta solicitud ya se usó con otra respuesta simulada. No se registró otra.')
            return fila, False
        if fila.estado in FINALES:
            raise HTTPException(409, f'Esta GRE simulada ya tiene una respuesta final ({ESTADOS_TEXTO[fila.estado].lower()}). No se registró otra.')
        estado, codigo, mensaje = ESCENARIOS[escenario]
        db.add(GreSimuladaRespuesta(tenant_id=fila.tenant_id, gre_simulada_id=fila.id, clave_idempotencia=clave, escenario=escenario, estado_resultante=estado,
                                    codigo=codigo, mensaje=mensaje, origen='SIMULADOR_LOCAL', usuario_id=actor.id))
        anterior, fila.estado = fila.estado, estado
        db.flush()
        registrar_auditoria(db=db, usuario_id=actor.id, accion='SIMULAR_RESPUESTA_GRE', entidad='GRE_SIMULADA', entidad_id=fila.id,
                            detalle=f'{numero(fila)}; escenario={escenario}; estado_anterior={anterior}; estado={estado}; origen=SIMULADOR_LOCAL; generada localmente, sin contacto con SUNAT; no es CDR')
        return fila, True


def aprobar(db, usuario, id_):
    """Aprobación interna de ensayo: un administrador distinto de quien emitió. No mueve stock. Solo si la política la exige (UAT-007)."""
    from app.services.permission import resolver_rol_efectivo
    with sin_red():
        exigir_simulador(db, usuario.id, f'aprobar id={id_}')
        actor = _actor(db, usuario)
        if resolver_rol_efectivo(db, actor) != 'ADMIN':
            raise HTTPException(403, 'Solo un administrador aprueba el ensayo de salida.')
        fila = _fila(db, actor, id_, bloquear=True)
        if fila.estado != 'SIMULADA_ACEPTADA':
            raise HTTPException(409, f'Solo se aprueba una GRE simulada con aceptación simulada (está: {ESTADOS_TEXTO[fila.estado].lower()}).')
        if fila.aprobada_por_id is not None:
            raise HTTPException(409, 'El ensayo de esta GRE simulada ya fue aprobado.')
        if fila.emitida_por_id == actor.id:
            raise HTTPException(403, 'Quien emitió la GRE simulada no puede aprobar su ensayo: debe hacerlo otra persona.')
        politica, version_politica = politica_aprobacion.efectiva(db, actor.tenant_id)
        if not politica_aprobacion.requiere_aprobacion(fila, politica):
            raise HTTPException(409, 'La política de tu organización no exige aprobación interna para esta GRE simulada. No se registró ninguna aprobación.')
        fila.aprobada_por_id, fila.aprobada_en = actor.id, datetime.now(timezone.utc)
        db.flush()
        registrar_auditoria(db=db, usuario_id=actor.id, accion='APROBAR_ENSAYO_GRE_SIMULADA', entidad='GRE_SIMULADA', entidad_id=fila.id,
                            detalle=f'{numero(fila)}; emitida_por={fila.emitida_por_id}; politica_aprobacion={politica}@v{version_politica}; '
                                    f'origen=SIMULADOR_LOCAL; aprobación de ensayo, no autoriza traslado real')
        return fila


def comprobar_para_salida(db, usuario, id_, datos):
    """Desde salida_entrega.registrar_salida, con el almacén bloqueado. Devuelve (guía, política aplicada, versión) solo si todo cuadra;
    si no, no sale stock. La política solo decide si hace falta la aprobación interna: el resto de controles no depende de ella."""
    from app.models.entrega_operacion import EntregaOperacion
    with sin_red():
        motivo = motivo_rechazo_simulador(db)
        if motivo is not None:
            auditar_rechazo(db, usuario.id, f'gre_simulada salida id={id_}; causa={motivo}')
            raise HTTPException(409, 'La salida con GRE simulada solo funciona en una instancia de ensayo autorizada. No salió stock.')
        fila = _fila(db, usuario, id_, bloquear=True)
        if fila.estado != 'SIMULADA_ACEPTADA':
            raise HTTPException(409, f'La GRE simulada está en «{ESTADOS_TEXTO[fila.estado].lower()}»: no sustenta la salida. No salió stock.')
        politica, version_politica = politica_aprobacion.efectiva(db, fila.tenant_id)
        requiere = politica_aprobacion.requiere_aprobacion(fila, politica)
        if requiere:
            if fila.aprobada_por_id is None:
                raise HTTPException(409, 'GRE aceptada en simulación, pero pendiente de aprobación del responsable. No salió stock.')
            if fila.aprobada_por_id == usuario.id:
                raise HTTPException(403, 'Quien aprobó el ensayo no puede ejecutar la salida: debe hacerlo otra persona. No salió stock.')
        if fila.movimiento_id is not None or db.scalar(select(EntregaOperacion.id).where(EntregaOperacion.gre_simulada_id == fila.id)) is not None:
            raise HTTPException(409, 'Esta GRE simulada ya tiene una salida registrada o en cola. No se registró otra.')
        lineas = _lineas([d.model_dump() if hasattr(d, 'model_dump') else d for d in datos.detalles])
        if fila.proyecto_id != datos.proyecto_id or fila.fecha_traslado != datos.fecha or fila.materiales != lineas:
            raise HTTPException(409, 'La GRE simulada no corresponde a este proyecto, fecha o materiales. No salió stock.')
        aplicada = politica_aprobacion.OBLIGATORIA if requiere else politica_aprobacion.SIN_ADICIONAL
        return fila, aplicada, version_politica
