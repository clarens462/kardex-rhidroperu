"""GRE emitida en SUNAT SEE-SOL por un cliente sin GRE integrada. Kardex no emite, no numera y no consulta a SUNAT.

Un archivo adjunto nunca autoriza nada. La validez la atestigua una persona distinta de quien registró, tras consultar SUNAT con su
propio acceso, fuera de Kardex: aquí no se guardan credenciales SOL. Esa atestación humana NO equivale a una CDR auténtica.
El despacho real no se activa con ninguna configuración: requiere validación del responsable tributario y cambiar DESPACHO_REAL_AUTORIZADO.
En un entorno de ensayo, la salida queda rotulada como tal.
"""
import hashlib, os, re, uuid
from datetime import datetime, timezone
from pathlib import Path

from fastapi import HTTPException
from sqlalchemy import select

from app.core.storage import storage_root
from app.models.empresa_gestionada import EmpresaGestionada
from app.models.gre_externa import GreExterna, GreExternaDocumento, GreExternaEvento
from app.models.proyecto import Proyecto
from app.services.auditoria import registrar_auditoria
from app.services import gre_externa_documentos as documentos
from app.services import gre_externa_habilitacion as habilitacion
from app.services import gre_externa_catalogo as catalogo
from app.services.gre_catalogos import MODALIDADES, UNIDADES_PESO, documento_valido, ruc_valido
from app.services.instancia_ensayo import auditar_rechazo, ensayo_salida_habilitado
from app.services.proyecto_scope import contexto_operativo_verificado, modulo_contratado

MAX_BYTES = 10 * 1024 * 1024  # constancias de consulta; los documentos de la guía usan gre_externa_documentos.max_bytes()
PLACA = re.compile(r'^[A-Z0-9]{6,8}$'); LICENCIA = re.compile(r'^[A-Z0-9]{9,10}$'); UBIGEO = re.compile(r'^[0-9]{6}$')
MOTIVOS_BAJA = {'ANTES_INICIO_TRASLADO': 'NO_INICIADO', 'CAMBIO_DESTINATARIO': 'EN_CURSO'}  # RS 123-2022, art. 8.1 a) y b)
CAMPOS_NO_CONFORMIDAD = {'REMITENTE', 'TRANSPORTISTA', 'SERIE_NUMERO', 'BIENES'}  # RS 123-2022, art. 9.2
SERIE = re.compile(r'^[A-Z0-9]{4}$')
RESULTADOS = {'VALIDA': 'VERIFICADA_MANUAL', 'INCIERTA': 'INCIERTA', 'NO_ENCONTRADA': 'RECHAZADA'}
DESPACHO_REAL_AUTORIZADO = False
PENDIENTE_AUTORIZACION = 'El despacho con GRE emitida en SUNAT aún no está autorizado: requiere validación del responsable tributario. No salió stock.'


def modo_salida():
    """Modo documental de la salida, o None si no puede salir. En ensayo exige dos variables y queda rotulada."""
    if DESPACHO_REAL_AUTORIZADO:
        return 'GRE_EXTERNA'
    if os.environ.get('KARDEX_GRE_ENSAYO_SALIDA') == '1' and os.environ.get('KARDEX_GRE_EXTERNA_ENSAYO') == '1':
        return 'GRE_EXTERNA_ENSAYO'
    return None


def ensayo_habilitado(db):
    """Las variables no bastan: el ensayo solo corre en una instancia sintética comprobada por el servidor."""
    return modo_salida() == 'GRE_EXTERNA_ENSAYO' and ensayo_salida_habilitado(db)


def _actor(db, usuario, permiso):
    return contexto_operativo_verificado(db, usuario.id, usuario.rol, permiso_codigo=permiso)


def permiso_lectura(db, usuario):
    """Leen quien registra y quien verifica; nadie más."""
    from app.services.permission import contexto_permiso_catalogo, tiene_permiso
    for codigo in ('movimientos.entregas.crear', 'ordenes_compra.aprobar'):
        if tiene_permiso(db, usuario, codigo, **contexto_permiso_catalogo(db, usuario, codigo)):
            return codigo
    raise HTTPException(403, 'No tienes permiso para consultar estas guías.')


def _exigir_sin_gre_integrada(db, actor):
    if modulo_contratado(db, actor.tenant_id, 'gre'):
        raise HTTPException(409, 'Tu organización usa la GRE integrada: prepara la guía desde Kardex.')


def _fila(db, actor, id_, bloquear=False):
    q = select(GreExterna).where(GreExterna.id == id_, GreExterna.tenant_id == actor.tenant_id)
    fila = db.scalar(q.with_for_update() if bloquear else q)
    if fila is None:
        raise HTTPException(404, 'GRE externa no encontrada.')
    return fila


def _lineas(detalles):
    return sorted(([int(d['producto_id']), format(float(d['cantidad']), 'g')] for d in detalles), key=str)


def vista(f):
    return dict(id=f.id, numero=f'{f.serie}-{f.correlativo}', ruc_emisor=f.ruc_emisor, serie=f.serie, correlativo=f.correlativo, proyecto_id=f.proyecto_id, fecha_emision=f.fecha_emision.isoformat(), fecha_traslado=f.fecha_traslado.isoformat(), materiales=f.materiales, estado=f.estado, tiene_evidencia=f.evidencia_ruta is not None, consulta_resultado=f.consulta_resultado, consulta_observacion=f.consulta_observacion, consulta_fecha=f.consulta_fecha.isoformat() if f.consulta_fecha else None, emisor_contrastado=f.emisor_contrastado, traslado_contrastado=f.traslado_contrastado, registrado_por_id=f.registrado_por_id, verificado_por_id=f.verificado_por_id, verificado_en=f.verificado_en.isoformat() if f.verificado_en else None, movimiento_id=f.movimiento_id, tipo_verificacion='MANUAL_SEE_SOL', equivale_a_cdr=False, despacho_real_autorizado=DESPACHO_REAL_AUTORIZADO,
                datos_traslado_completos=f.datos_traslado_version in (1, 2), traslado=_vista_traslado(f), situacion_fiscal=f.situacion_fiscal,
                pendiente_regularizacion=f.pendiente_regularizacion, salida_aprobada_por_id=f.salida_aprobada_por_id,
                salida_aprobada_en=f.salida_aprobada_en.isoformat() if f.salida_aprobada_en else None)


def _vista_traslado(f):
    if f.datos_traslado_version not in (1, 2):
        return None
    regla = catalogo.motivo(f.motivo_traslado)
    persona = lambda p: dict(tipo_documento=getattr(f, f'{p}_tipo_documento'), documento=getattr(f, f'{p}_documento'), nombre=getattr(f, f'{p}_nombre')) if getattr(f, f'{p}_documento') else None
    punto = lambda p: dict(ubigeo=getattr(f, f'{p}_ubigeo'), direccion=getattr(f, f'{p}_direccion'), establecimiento=getattr(f, f'{p}_establecimiento'),
                           lugar=catalogo.ubigeo(getattr(f, f'{p}_ubigeo'))) if getattr(f, f'{p}_ubigeo') else None
    return dict(motivo=f.motivo_traslado, motivo_nombre=regla['descripcion'] if regla else None, motivo_descripcion=f.motivo_descripcion, modalidad=f.modalidad_traslado,
                catalogo_version=f.catalogo_version, observaciones=observaciones_traslado(f), sustenta_salida=bool(regla and regla['salida']),
                destinatario=dict(tipo_documento=f.destinatario_tipo_documento, documento=f.destinatario_documento, nombre=f.destinatario_nombre),
                proveedor=persona('proveedor'), comprador=persona('comprador'), partida=punto('partida'), llegada=punto('llegada'),
                transportista=dict(ruc=f.transportista_ruc, razon_social=f.transportista_razon_social) if f.transportista_ruc else None,
                vehiculo_placa=f.vehiculo_placa, conductor=dict(tipo_documento=f.conductor_tipo_documento, documento=f.conductor_documento,
                nombre=f.conductor_nombre, licencia=f.conductor_licencia) if f.conductor_documento else None, vehiculo_m1_l=f.vehiculo_m1_l,
                peso_bruto=format(f.peso_bruto, 'f') if f.peso_bruto is not None else None, unidad_peso=f.unidad_peso, documentos_relacionados=f.documentos_relacionados)


def observaciones_traslado(f):
    """Hechos que no impiden registrar la guía (SUNAT la aceptó) pero que la persona debe ver. Los datos nunca se corrigen aquí."""
    regla, obs = catalogo.motivo(f.motivo_traslado), []
    if regla is None:
        return [f'El motivo {f.motivo_traslado} no existe en el catálogo vigente: esta guía no sustenta una salida.']
    if regla['proveedor'] == 'ESPERADO' and not f.proveedor_documento:
        obs.append('La guía no identifica al proveedor (SUNAT lo observa, código 4375).')
    if regla['comprador'] == 'ESPERADO' and not f.comprador_documento:
        obs.append('La guía no identifica al comprador (SUNAT lo observa, código 4378).')
    if not regla['salida']:
        obs.append(regla.get('nota_salida') or f'El motivo {f.motivo_traslado} no sustenta una salida de stock.')
    for nombre, codigo in (('partida', f.partida_ubigeo), ('llegada', f.llegada_ubigeo)):
        lugar = catalogo.ubigeo(codigo) if codigo else None
        if codigo and lugar is None:
            obs.append(f'Ubigeo de {nombre} {codigo} ausente del directorio INEI vigente: se conserva tal como se registró y no sustenta una salida.')
        elif lugar and lugar['observacion']:
            obs.append(f"Ubigeo de {nombre} {codigo}: {lugar['observacion']}.")
    return obs


def vistas_lista(db, filas):
    """Lo que la pantalla de entregas necesita para mostrar la GRE antes de confirmar. Solo lectura, sobre filas ya filtradas por empresa y permiso."""
    from app.models.entrega_operacion import EntregaOperacion
    from app.models.producto import Producto
    from app.models.usuario import Usuario
    ensayo = ensayo_habilitado(db)
    ids_usuarios = {f.verificado_por_id for f in filas if f.verificado_por_id}; ids_productos = {int(m[0]) for f in filas for m in f.materiales}
    nombres = dict(db.execute(select(Usuario.id, Usuario.nombre).where(Usuario.id.in_(ids_usuarios))).all()) if ids_usuarios else {}
    productos = {p.id: p for p in db.scalars(select(Producto).where(Producto.id.in_(ids_productos)))} if ids_productos else {}
    from app.models.inventario_fisico import OperacionPendienteInventario
    # Una salida en cola cancelada (p. ej. por la baja de la GRE) nunca descontó stock: no cuenta como salida registrada.
    con_operacion = set(db.scalars(select(EntregaOperacion.gre_externa_id).outerjoin(OperacionPendienteInventario, OperacionPendienteInventario.id == EntregaOperacion.operacion_pendiente_id)
                                   .where(EntregaOperacion.gre_externa_id.in_([f.id for f in filas]), (EntregaOperacion.movimiento_id.is_not(None)) | (OperacionPendienteInventario.estado.is_(None)) | (OperacionPendienteInventario.estado != 'CANCELADO')))) if filas else set()
    def material(m):
        p = productos.get(int(m[0]))
        return dict(producto_id=int(m[0]), cantidad=m[1], codigo=p.codigo if p else None, descripcion=p.descripcion if p else None, unidad=p.unidad if p else None)
    return [dict(vista(f), verificado_por_nombre=nombres.get(f.verificado_por_id), materiales_detalle=[material(m) for m in f.materiales], salida_registrada=f.movimiento_id is not None or f.id in con_operacion, salida_ensayo_disponible=ensayo) for f in filas]


def _traslado(t, ruc_emisor):
    """Columnas del traslado tal como figuran en la GRE emitida. Obligatorios, condicionales por modalidad (catálogo 18 y reglas del XSL
    oficial de la GRE remitente) y no aplicables se distinguen; nada se completa por inferencia. Sin bloque: registro sin datos de traslado,
    que nunca podrá aprobarse para una salida."""
    if t is None:
        return {}
    falla = lambda m: HTTPException(422, m)
    regla = catalogo.motivo(t.motivo)
    if regla is None:
        raise falla(f'El motivo {t.motivo} no existe en el catálogo 20 de SUNAT ({catalogo.VERSION}).')
    if not regla['registro']:
        raise falla(f"Motivo {t.motivo} ({regla['descripcion']}): {regla['bloqueo']}")
    if regla['requiere_descripcion'] and not (t.motivo_descripcion or '').strip():
        raise falla(f"El motivo {t.motivo} requiere su descripción, tal como figura en la guía.")
    if t.modalidad not in MODALIDADES:
        raise falla('Modalidad de traslado inválida (01 público, 02 privado).')
    d = t.destinatario
    if not documento_valido(d.tipo_documento, d.documento):
        raise falla('Documento del destinatario inválido.')
    propio = d.tipo_documento == '6' and d.documento == ruc_emisor
    if regla['destinatario_ruc'] and d.tipo_documento != '6':
        raise falla(f"En el motivo {t.motivo} ({regla['descripcion']}) el destinatario se identifica con RUC.")
    if regla['destinatario'] == 'DISTINTO' and propio:
        raise falla(f"En el motivo {t.motivo} ({regla['descripcion']}) el destinatario debe ser distinto del remitente.")
    if regla['destinatario'] == 'IGUAL' and not propio:
        raise falla(f"En el motivo {t.motivo} ({regla['descripcion']}) el destinatario es la misma empresa emisora.")
    partes = {}
    for nombre, persona in (('proveedor', t.proveedor), ('comprador', t.comprador)):
        if persona is None:
            continue
        if regla[nombre] == 'NO_APLICA':
            raise falla(f"El motivo {t.motivo} no lleva {nombre}: registra solo los datos que figuran en la guía para ese motivo.")
        if not documento_valido(persona.tipo_documento, persona.documento) or (nombre == 'proveedor' and regla.get('proveedor_tipos') and persona.tipo_documento not in regla['proveedor_tipos']):
            raise falla(f'Documento del {nombre} inválido para el motivo {t.motivo}.')
        if persona.tipo_documento == '6' and persona.documento == ruc_emisor and regla[nombre] == 'ESPERADO':
            raise falla(f'El {nombre} no puede ser el propio remitente.')
        if nombre == 'comprador' and regla['comprador'] == 'ESPERADO' and (persona.tipo_documento, persona.documento) == (d.tipo_documento, d.documento):
            raise falla('El comprador no puede ser el mismo destinatario.')
        partes.update({f'{nombre}_tipo_documento': persona.tipo_documento, f'{nombre}_documento': persona.documento, f'{nombre}_nombre': persona.nombre.strip()})
    if t.llegada is None and regla['llegada']:
        raise falla(f'El motivo {t.motivo} requiere el punto de llegada.')
    if regla['establecimientos'] and not (t.partida.establecimiento and t.llegada.establecimiento):
        raise falla(f"El motivo {t.motivo} ({regla['descripcion']}) requiere el código de establecimiento anexo de partida y de llegada.")
    if not regla['llegada'] and t.llegada is not None and t.llegada.establecimiento:
        raise falla(f'En el motivo {t.motivo} el punto de llegada no lleva código de establecimiento.')
    for punto in (p for p in (t.partida, t.llegada) if p is not None):
        if catalogo.ubigeo(punto.ubigeo) is None:
            raise falla(f'El ubigeo {punto.ubigeo} no existe en el directorio INEI vigente: escríbelo tal como figura en la guía (6 dígitos, con ceros iniciales).')
    if t.unidad_peso not in UNIDADES_PESO:
        raise falla('Unidad de peso inválida (KGM o TNE).')
    llegada = t.llegada
    columnas = dict(datos_traslado_version=2, catalogo_version=catalogo.VERSION, motivo_traslado=t.motivo, motivo_descripcion=(t.motivo_descripcion or '').strip() or None, modalidad_traslado=t.modalidad,
                    destinatario_tipo_documento=d.tipo_documento, destinatario_documento=d.documento, destinatario_nombre=d.nombre.strip(),
                    partida_ubigeo=t.partida.ubigeo, partida_direccion=t.partida.direccion.strip(), partida_establecimiento=t.partida.establecimiento,
                    llegada_ubigeo=llegada.ubigeo if llegada else None, llegada_direccion=llegada.direccion.strip() if llegada else None,
                    llegada_establecimiento=llegada.establecimiento if llegada else None,
                    peso_bruto=t.peso_bruto, unidad_peso=t.unidad_peso, vehiculo_m1_l=t.vehiculo_m1_l,
                    documentos_relacionados=[r.model_dump() for r in t.documentos_relacionados], **partes)
    for r in t.documentos_relacionados:
        if not catalogo.documento_admitido(r.tipo):
            raise falla(f'El tipo de documento relacionado {r.tipo} no se admite en esta versión (catálogo 61; los aduaneros acompañan a motivos bloqueados).')
        if not ruc_valido(r.ruc):
            raise falla('RUC inválido en un documento relacionado.')
        emisor = regla['docs_emisor'].get(r.tipo)
        if emisor == 'REMITENTE' and r.ruc != ruc_emisor:
            raise falla(f'En el motivo {t.motivo} el documento relacionado {r.tipo} debe estar emitido por el remitente.')
        if emisor == 'DESTINATARIO' and r.ruc != d.documento:
            raise falla(f'En el motivo {t.motivo} el documento relacionado {r.tipo} debe estar emitido por el destinatario.')
    if t.modalidad == '01':
        if t.vehiculo or t.conductor:
            raise falla('En transporte público los datos del vehículo y del conductor corresponden al transportista: no se registran aquí.')
        if t.transportista is None:
            if not t.vehiculo_m1_l:
                raise falla('El transporte público requiere el RUC y la razón social del transportista.')
        elif not ruc_valido(t.transportista.ruc):
            raise falla('RUC del transportista inválido.')
        else:
            columnas.update(transportista_ruc=t.transportista.ruc, transportista_razon_social=t.transportista.razon_social.strip())
    else:
        if t.transportista is not None:
            raise falla('En transporte privado no se registra transportista.')
        if t.vehiculo is None or t.conductor is None:
            if not t.vehiculo_m1_l:
                raise falla('El transporte privado requiere el vehículo y el conductor.')
        else:
            placa, c = t.vehiculo.placa.upper(), t.conductor
            if not PLACA.match(placa) or not LICENCIA.match(c.licencia.upper()) or not documento_valido(c.tipo_documento, c.documento):
                raise falla('Placa, licencia o documento del conductor inválidos.')
            columnas.update(vehiculo_placa=placa, conductor_tipo_documento=c.tipo_documento, conductor_documento=c.documento,
                            conductor_nombre=c.nombre.strip(), conductor_licencia=c.licencia.upper())
    return columnas


def registrar(db, usuario, datos):
    actor = _actor(db, usuario, 'movimientos.entregas.crear'); _exigir_sin_gre_integrada(db, actor)
    serie = datos.serie.strip().upper()
    if not SERIE.match(serie):
        raise HTTPException(422, 'La serie debe tener 4 caracteres, tal como figura en la guía.')
    proyecto = db.scalar(select(Proyecto).where(Proyecto.id == datos.proyecto_id, Proyecto.tenant_id == actor.tenant_id))
    if proyecto is None:
        raise HTTPException(404, 'Proyecto no encontrado.')
    empresa = db.scalar(select(EmpresaGestionada).where(EmpresaGestionada.tenant_id == actor.tenant_id, EmpresaGestionada.ruc == datos.ruc_emisor, EmpresaGestionada.activo.is_(True)))
    if empresa is None:
        raise HTTPException(422, 'El RUC emisor no pertenece a una empresa de tu organización.')
    if proyecto.empresa_id is not None and proyecto.empresa_id != empresa.id:
        raise HTTPException(422, 'El RUC emisor no corresponde a la empresa de este proyecto.')
    if db.scalar(select(GreExterna.id).where(GreExterna.tenant_id == actor.tenant_id, GreExterna.ruc_emisor == datos.ruc_emisor, GreExterna.serie == serie, GreExterna.correlativo == datos.correlativo)) is not None:
        raise HTTPException(409, 'Esta GRE ya está registrada.')
    from app.services.hora_peru import hoy_peru
    habilitacion.exigir_emisor(db, actor.tenant_id, datos.ruc_emisor, hoy_peru())
    if datos.fecha_traslado < datos.fecha_emision:
        raise HTTPException(422, 'La fecha de inicio del traslado no puede ser anterior a la emisión de la guía.')
    traslado = _traslado(getattr(datos, 'traslado', None), datos.ruc_emisor)
    fila = GreExterna(tenant_id=actor.tenant_id, empresa_id=empresa.id, proyecto_id=proyecto.id, ruc_emisor=datos.ruc_emisor, serie=serie, correlativo=datos.correlativo, fecha_emision=datos.fecha_emision, fecha_traslado=datos.fecha_traslado, materiales=_lineas([d.model_dump() for d in datos.detalles]), registrado_por_id=actor.id, **traslado)
    db.add(fila); db.flush()
    registrar_auditoria(db=db, usuario_id=actor.id, accion='REGISTRAR_GRE_EXTERNA', entidad='GRE_EXTERNA', entidad_id=fila.id, detalle=f'{datos.ruc_emisor} {serie}-{datos.correlativo}')
    return fila


def _guardar(actor, fila, contenido, sufijo, formatos=('PDF', 'IMAGEN')):
    formato, mime, ext = documentos.detectar(contenido)
    if formato not in formatos:
        raise HTTPException(415, 'Este documento debe ser ' + ' o '.join(formatos) + '.')
    carpeta = storage_root() / 'gre_externas' / str(actor.tenant_id) / str(fila.id); carpeta.mkdir(parents=True, exist_ok=True)
    ruta = carpeta / f'{sufijo}-{uuid.uuid4().hex}{ext}'; ruta.write_bytes(contenido)
    return str(ruta.relative_to(storage_root())).replace('\\', '/'), hashlib.sha256(contenido).hexdigest(), mime


async def _leer(archivo, limite=None):
    limite = limite or documentos.max_bytes()
    contenido = await archivo.read(limite + 1)
    if not contenido or len(contenido) > limite:
        raise HTTPException(422, f'El archivo está vacío o supera {limite // (1024 * 1024)} MB.')
    return contenido


def _documento(db, actor, fila, tipo, contenido, formatos, cotejo=None):
    ruta, sha, mime = _guardar(actor, fila, contenido, tipo.lower(), formatos)
    doc = GreExternaDocumento(tenant_id=actor.tenant_id, gre_externa_id=fila.id, tipo=tipo, formato=documentos.detectar(contenido)[0], ruta=ruta, sha256=sha,
                              mime=mime, tamano_bytes=len(contenido), cotejo=cotejo, registrado_por_id=actor.id)
    db.add(doc); db.flush()
    return doc


def _productos(db, fila):
    from app.models.producto import Producto
    ids = [int(m[0]) for m in fila.materiales]
    return dict(db.execute(select(Producto.id, Producto.codigo).where(Producto.id.in_(ids), Producto.tenant_id == fila.tenant_id)).all()) if ids else {}


def ultima_guia(db, fila):
    return db.scalar(select(GreExternaDocumento).where(GreExternaDocumento.gre_externa_id == fila.id, GreExternaDocumento.tipo == 'GUIA').order_by(GreExternaDocumento.id.desc()).limit(1))


async def adjuntar_evidencia(db, usuario, id_, archivo):
    actor = _actor(db, usuario, 'movimientos.entregas.crear'); fila = _fila(db, actor, id_, bloquear=True)
    if fila.estado not in ('PENDIENTE', 'INCIERTA'):
        raise HTTPException(409, 'Esta GRE ya no admite cambiar su documento.')
    if fila.situacion_fiscal != 'VIGENTE':
        raise HTTPException(409, 'La GRE fue dada de baja: no admite documentos de guía.')
    contenido = await _leer(archivo); formato = documentos.detectar(contenido)[0]
    cotejo = documentos.cotejar(formato, contenido, documentos.registrado(fila, _productos(db, fila)))
    doc = _documento(db, actor, fila, 'GUIA', contenido, ('XML', 'PDF', 'IMAGEN'), cotejo)
    fila.evidencia_ruta, fila.evidencia_sha256, fila.evidencia_mime = doc.ruta, doc.sha256, doc.mime
    registrar_auditoria(db=db, usuario_id=actor.id, accion='ADJUNTAR_EVIDENCIA_GRE_EXTERNA', entidad='GRE_EXTERNA', entidad_id=fila.id,
                        detalle=f'{doc.sha256}; formato={doc.formato}; cotejo={cotejo["resultado"]}; discrepancias={",".join(cotejo["discrepancias"]) or "-"}; {documentos.NATURALEZA}')
    db.flush(); return fila


def solicitar_verificacion(db, usuario, id_):
    actor = _actor(db, usuario, 'movimientos.entregas.crear'); fila = _fila(db, actor, id_, bloquear=True)
    if fila.estado not in ('PENDIENTE', 'INCIERTA'):
        raise HTTPException(409, 'Esta GRE no está pendiente de solicitar verificación.')
    if fila.evidencia_ruta is None:
        raise HTTPException(409, 'Adjunta el documento de la GRE antes de solicitar su verificación.')
    fila.estado = 'PENDIENTE_VERIFICACION'
    registrar_auditoria(db=db, usuario_id=actor.id, accion='SOLICITAR_VERIFICACION_GRE_EXTERNA', entidad='GRE_EXTERNA', entidad_id=fila.id, detalle=None)
    db.flush(); return fila


async def verificar(db, usuario, id_, resultado, observacion, archivo, *, fecha_consulta, consulta_propia, emisor_contrastado, traslado_contrastado):
    """Atestación humana del resultado de la consulta en SUNAT. Nunca se deduce del archivo adjunto."""
    actor = _actor(db, usuario, 'ordenes_compra.aprobar'); fila = _fila(db, actor, id_, bloquear=True)
    if resultado not in RESULTADOS:
        raise HTTPException(422, 'Resultado de consulta no válido.')
    if fila.estado != 'PENDIENTE_VERIFICACION':
        raise HTTPException(409, 'Esta GRE no está en verificación.')
    if fila.registrado_por_id == actor.id:
        raise HTTPException(403, 'Quien registró la GRE no puede verificarla: debe hacerlo otra persona.')
    if len((observacion or '').strip()) < 10:
        raise HTTPException(422, 'Indica dónde, cuándo y con qué resultado consultaste la GRE en SUNAT.')
    from app.services.hora_peru import hoy_peru
    if fecha_consulta > hoy_peru() or fecha_consulta < fila.fecha_emision:
        raise HTTPException(422, 'La fecha de consulta no puede ser futura ni anterior a la emisión de la guía.')
    if not consulta_propia:
        raise HTTPException(422, 'Solo puede verificar quien efectuó la consulta en SUNAT.')
    if resultado == 'VALIDA' and not (emisor_contrastado and traslado_contrastado):
        raise HTTPException(422, 'Para darla por válida debes contrastar la identidad del emisor y los datos del traslado con lo que muestra SUNAT.')
    contenido = await _leer(archivo, MAX_BYTES)
    if hashlib.sha256(contenido).hexdigest() == fila.evidencia_sha256:
        raise HTTPException(422, 'La constancia de consulta no puede ser el mismo archivo de la guía.')
    guia = ultima_guia(db, fila)
    cotejo = guia.cotejo if guia is not None and guia.cotejo else None
    if resultado == 'VALIDA' and cotejo and cotejo['discrepancias']:
        raise HTTPException(422, 'El archivo de la guía discrepa de lo registrado (' + ', '.join(cotejo['discrepancias']) + '): no puede darse por válida. Registra el resultado como incierta o no encontrada.')
    revisados = cotejo['no_verificados'] if cotejo else ['TODOS (archivo sin cotejo)']
    doc = _documento(db, actor, fila, 'CONSTANCIA_CONSULTA', contenido, ('PDF', 'IMAGEN'))
    fila.consulta_ruta, fila.consulta_sha256, fila.consulta_mime = doc.ruta, doc.sha256, doc.mime
    fila.consulta_resultado = resultado; fila.consulta_observacion = observacion.strip(); fila.estado = RESULTADOS[resultado]; fila.verificado_por_id = actor.id; fila.verificado_en = datetime.now(timezone.utc); fila.consulta_fecha = fecha_consulta; fila.emisor_contrastado = emisor_contrastado; fila.traslado_contrastado = traslado_contrastado
    registrar_auditoria(db=db, usuario_id=actor.id, accion='VERIFICAR_GRE_EXTERNA', entidad='GRE_EXTERNA', entidad_id=fila.id, detalle=f'{resultado}; registrado_por={fila.registrado_por_id}; verificado_por={actor.id}; consulta={fecha_consulta}; revisados_manualmente={",".join(revisados) or "-"}; {fila.consulta_observacion}')
    db.flush(); return fila


def listar(db, usuario):
    actor = _actor(db, usuario, permiso_lectura(db, usuario))
    return db.scalars(select(GreExterna).where(GreExterna.tenant_id == actor.tenant_id).order_by(GreExterna.id.desc()).limit(200)).all()


def archivo_evidencia(db, usuario, id_, tipo):
    actor = _actor(db, usuario, permiso_lectura(db, usuario)); fila = _fila(db, actor, id_)
    rel, mime = (fila.evidencia_ruta, fila.evidencia_mime) if tipo == 'guia' else (fila.consulta_ruta, fila.consulta_mime)
    if rel is None:
        raise HTTPException(404, 'Sin archivo.')
    ruta = (storage_root() / rel).resolve()
    if not ruta.is_relative_to(Path(storage_root()).resolve()) or not ruta.is_file():
        raise HTTPException(404, 'Sin archivo.')
    return ruta, mime


def comprobar_para_salida(db, usuario, id_, datos):
    """Con la fila bloqueada. Devuelve la GRE solo si todo cuadra; la protección contra doble salida es su movimiento_id único."""
    _exigir_sin_gre_integrada(db, usuario)
    if modo_salida() is None:
        auditar_rechazo(db, usuario.id, f'gre_externa={id_}')
        raise HTTPException(409, PENDIENTE_AUTORIZACION)
    if not DESPACHO_REAL_AUTORIZADO and not ensayo_habilitado(db):
        auditar_rechazo(db, usuario.id, f'gre_externa={id_}')
        raise HTTPException(409, PENDIENTE_AUTORIZACION)
    fila = _fila(db, usuario, id_, bloquear=True)
    if fila.estado != 'VERIFICADA_MANUAL':
        raise HTTPException(409, f'La GRE está {fila.estado} y aún no autoriza la salida. No salió stock.')
    _exigir_operable(db, fila)
    if fila.salida_aprobada_por_id is None:
        raise HTTPException(409, 'La salida con esta GRE aún no fue aprobada por un responsable habilitado. No salió stock.')
    if fila.salida_aprobada_por_id == usuario.id:
        raise HTTPException(403, 'Quien aprobó la salida no puede ejecutarla: debe hacerlo otra persona. No salió stock.')
    from app.services.hora_peru import hoy_peru
    h = db.get(habilitacion.GreExternaHabilitacion, fila.salida_habilitacion_id)
    if h is None or habilitacion.motivo_invalidez(db, h, hoy_peru()) is not None:
        auditar_rechazo(db, usuario.id, f'gre_externa={id_}; habilitacion={fila.salida_habilitacion_id}')
        raise HTTPException(409, 'La habilitación con la que se aprobó esta salida ya no es válida (revocada, vencida o de otro entorno). No salió stock.')
    from app.models.entrega_operacion import EntregaOperacion
    if fila.movimiento_id is not None or db.scalar(select(EntregaOperacion.id).where(EntregaOperacion.gre_externa_id == fila.id)) is not None:
        raise HTTPException(409, 'Esta GRE ya tiene una salida registrada o en cola. No se registró otra.')
    lineas = _lineas([d.model_dump() if hasattr(d, 'model_dump') else d for d in datos.detalles])
    if fila.proyecto_id != datos.proyecto_id or fila.fecha_traslado != datos.fecha or fila.materiales != lineas:
        raise HTTPException(409, 'La GRE no corresponde a este proyecto, fecha o materiales. No salió stock.')
    return fila


def _exigir_operable(db, fila):
    """Condiciones fiscales y documentales comunes a la aprobación y a la salida."""
    from app.services.hora_peru import hoy_peru
    if fila.situacion_fiscal != 'VIGENTE':
        raise HTTPException(409, 'La GRE fue dada de baja en SUNAT: no sustenta ninguna salida. No salió stock.')
    if db.scalar(select(GreExternaEvento.id).where(GreExternaEvento.gre_externa_id == fila.id, GreExternaEvento.tipo == 'NO_CONFORMIDAD')) is not None:
        raise HTTPException(409, 'El destinatario comunicó su no conformidad con esta GRE: usa una nueva guía. No salió stock.')
    if fila.datos_traslado_version not in (1, 2):
        raise HTTPException(409, 'Esta GRE no tiene registrados los datos del traslado: no puede sustentar una salida. No salió stock.')
    # Se vuelve a comprobar contra el catálogo vigente (también las filas históricas); los datos registrados nunca se corrigen.
    regla = catalogo.motivo(fila.motivo_traslado)
    if regla is None or not regla['salida']:
        nota = (regla or {}).get('nota_salida') or f'El motivo {fila.motivo_traslado} no está habilitado para salidas.'
        raise HTTPException(409, f'{nota} No salió stock.')
    if fila.datos_traslado_version == 1 and regla['establecimientos']:
        raise HTTPException(409, f'Esta GRE se registró antes del catálogo oficial y no tiene los códigos de establecimiento que exige el motivo {fila.motivo_traslado}. No se completan aquí: regulariza con una nueva GRE. No salió stock.')
    for codigo in (c for c in (fila.partida_ubigeo, fila.llegada_ubigeo) if c):
        if catalogo.ubigeo(codigo) is None:
            raise HTTPException(409, f'El ubigeo {codigo} registrado en esta GRE no existe en el directorio INEI vigente. No se corrige automáticamente: regulariza con una nueva GRE. No salió stock.')
    empresa, _, motivo = habilitacion.entidad_emisora(db, fila.tenant_id, hoy_peru())
    if empresa is None or empresa.id != fila.empresa_id:
        raise HTTPException(409, 'No se puede determinar la empresa emisora o no es la de esta GRE. No salió stock.')


def aprobar_salida(db, usuario, id_):
    """Un responsable designado en la habilitación vigente aprueba que esta GRE sustente una salida. No mueve stock."""
    from app.services.hora_peru import hoy_peru
    actor = _actor(db, usuario, 'movimientos.entregas.crear'); fila = _fila(db, actor, id_, bloquear=True)
    if fila.estado != 'VERIFICADA_MANUAL':
        raise HTTPException(409, 'Solo se aprueba la salida de una GRE verificada por otra persona.')
    if fila.salida_aprobada_por_id is not None:
        raise HTTPException(409, 'La salida con esta GRE ya fue aprobada.')
    _exigir_operable(db, fila)
    if fila.registrado_por_id == actor.id:
        raise HTTPException(403, 'Quien registró la GRE no puede aprobar su salida.')
    modo = {'GRE_EXTERNA': 'REAL', 'GRE_EXTERNA_ENSAYO': 'ENSAYO'}.get(modo_salida())
    if modo is None or (modo == 'ENSAYO' and not ensayo_habilitado(db)):
        auditar_rechazo(db, actor.id, f'aprobar_salida gre_externa={id_}')
        raise HTTPException(409, PENDIENTE_AUTORIZACION)
    h = habilitacion.habilitacion_para_salida(db, actor.tenant_id, fila.empresa_id, modo, hoy_peru())
    if actor.id not in h.responsables:
        raise HTTPException(403, 'No figuras como responsable de salidas en la habilitación vigente de esta empresa.')
    fila.salida_aprobada_por_id, fila.salida_aprobada_en, fila.salida_habilitacion_id = actor.id, datetime.now(timezone.utc), h.id
    registrar_auditoria(db=db, usuario_id=actor.id, accion='APROBAR_SALIDA_GRE_EXTERNA', entidad='GRE_EXTERNA', entidad_id=fila.id,
                        detalle=f'habilitacion={h.id}; modo={modo}; empresa={fila.empresa_id}; ruc={h.ruc}; registrado_por={fila.registrado_por_id}')
    db.flush(); return fila


def _situacion_stock(db, fila, cancelar_cola, evento_txt):
    """Situación física al registrar el evento. Nunca repone stock: una cola aún no aplicada se cancela; una salida registrada se conserva."""
    from app.models.entrega_operacion import EntregaOperacion
    from app.models.inventario_fisico import OperacionPendienteInventario
    from app.models.movimiento import Movimiento
    operacion = db.scalar(select(EntregaOperacion).where(EntregaOperacion.gre_externa_id == fila.id).with_for_update())
    movimiento_id = fila.movimiento_id or (operacion.movimiento_id if operacion else None)
    if movimiento_id is not None:
        estado = db.scalar(select(Movimiento.estado).where(Movimiento.id == movimiento_id))
        return ('SALIDA_REGISTRADA', movimiento_id, None) if estado == 'CONFIRMADO' else ('SIN_SALIDA', movimiento_id, None)
    if operacion is not None and operacion.operacion_pendiente_id is not None:
        pendiente = db.scalar(select(OperacionPendienteInventario).where(OperacionPendienteInventario.id == operacion.operacion_pendiente_id).with_for_update())
        if pendiente is not None and pendiente.estado == 'APLICANDO':
            raise HTTPException(409, 'La salida con esta GRE se está aplicando en el cierre de inventario. Reintenta en unos minutos; no se registró nada.')
        if pendiente is not None and pendiente.estado in ('PENDIENTE', 'ERROR'):
            if not cancelar_cola:
                return 'SIN_SALIDA', None, pendiente.id
            pendiente.estado = 'CANCELADO'; pendiente.error_detalle = f'Cancelada: {evento_txt}. No salió stock.'
            return 'SALIDA_EN_COLA_CANCELADA', None, pendiente.id
        return 'SIN_SALIDA', None, pendiente.id if pendiente else None
    return 'SIN_SALIDA', None, None


def _validar_evento(fila, fecha_evento, motivo, responsable_externo):
    from app.services.hora_peru import hoy_peru
    if fecha_evento > hoy_peru() or fecha_evento < fila.fecha_emision:
        raise HTTPException(422, 'La fecha del evento no puede ser futura ni anterior a la emisión de la guía.')
    if len((motivo or '').strip()) < 10 or len((responsable_externo or '').strip()) < 3:
        raise HTTPException(422, 'Indica el detalle del evento (mínimo 10 caracteres) y quién lo efectuó o comunicó.')


async def registrar_baja(db, usuario, id_, *, motivo_codigo, fecha_evento, motivo, responsable_externo, archivo):
    """Registra una baja YA efectuada por el emisor en SUNAT Operaciones en Línea. Kardex no da de baja nada ante SUNAT."""
    actor = _actor(db, usuario, 'movimientos.entregas.crear'); fila = _fila(db, actor, id_, bloquear=True)
    if motivo_codigo not in MOTIVOS_BAJA:
        raise HTTPException(422, 'Motivo de baja no válido: antes del inicio del traslado o por cambio de destinatario.')
    if fila.situacion_fiscal == 'DADA_DE_BAJA':
        raise HTTPException(409, 'La baja de esta GRE ya está registrada.')
    _validar_evento(fila, fecha_evento, motivo, responsable_externo)
    contenido = await _leer(archivo)
    situacion, movimiento_id, pendiente_id = _situacion_stock(db, fila, True, f'baja de GRE externa {fila.serie}-{fila.correlativo}')
    doc = _documento(db, actor, fila, 'BAJA', contenido, ('PDF', 'IMAGEN', 'XML'))
    db.add(GreExternaEvento(tenant_id=actor.tenant_id, gre_externa_id=fila.id, tipo='BAJA', fecha_evento=fecha_evento, motivo_codigo=motivo_codigo, motivo=motivo.strip(),
                            responsable_externo=responsable_externo.strip(), estado_traslado=MOTIVOS_BAJA[motivo_codigo], situacion_stock=situacion,
                            movimiento_id=movimiento_id, operacion_pendiente_id=pendiente_id, documento_id=doc.id, registrado_por_id=actor.id))
    fila.situacion_fiscal = 'DADA_DE_BAJA'
    fila.pendiente_regularizacion = situacion == 'SALIDA_REGISTRADA'
    registrar_auditoria(db=db, usuario_id=actor.id, accion='REGISTRAR_BAJA_GRE_EXTERNA', entidad='GRE_EXTERNA', entidad_id=fila.id,
                        detalle=f'{motivo_codigo}; fecha={fecha_evento}; stock={situacion}; movimiento={movimiento_id}; cola={pendiente_id}; documento={doc.sha256}; efectuada_en_SOL_por={responsable_externo.strip()}')
    db.flush(); return fila


async def registrar_no_conformidad(db, usuario, id_, *, alcance, campos, fecha_evento, motivo, responsable_externo, archivo):
    """No conformidad comunicada por el destinatario en SOL (total o parcial). No es una baja: la GRE sigue vigente pero no sustenta salidas."""
    actor = _actor(db, usuario, 'movimientos.entregas.crear'); fila = _fila(db, actor, id_, bloquear=True)
    campos = sorted(set(campos or []))
    if alcance not in ('TOTAL', 'PARCIAL') or (alcance == 'PARCIAL' and (not campos or set(campos) - CAMPOS_NO_CONFORMIDAD)) or (alcance == 'TOTAL' and campos):
        raise HTTPException(422, 'Indica si la no conformidad es total o parcial y, si es parcial, qué datos discrepan (remitente, transportista, serie y número o bienes).')
    if db.scalar(select(GreExternaEvento.id).where(GreExternaEvento.gre_externa_id == fila.id, GreExternaEvento.tipo == 'NO_CONFORMIDAD')) is not None:
        raise HTTPException(409, 'La no conformidad de esta GRE ya está registrada.')
    _validar_evento(fila, fecha_evento, motivo, responsable_externo)
    contenido = await _leer(archivo)
    situacion, movimiento_id, pendiente_id = _situacion_stock(db, fila, False, '')
    doc = _documento(db, actor, fila, 'NO_CONFORMIDAD', contenido, ('PDF', 'IMAGEN', 'XML'))
    db.add(GreExternaEvento(tenant_id=actor.tenant_id, gre_externa_id=fila.id, tipo='NO_CONFORMIDAD', fecha_evento=fecha_evento, motivo_codigo=alcance, motivo=motivo.strip(),
                            responsable_externo=responsable_externo.strip(), alcance=alcance, campos=campos, estado_traslado='CULMINADO' if situacion == 'SALIDA_REGISTRADA' else 'NO_INICIADO',
                            situacion_stock=situacion, movimiento_id=movimiento_id, operacion_pendiente_id=pendiente_id, documento_id=doc.id, registrado_por_id=actor.id))
    fila.pendiente_regularizacion = True
    registrar_auditoria(db=db, usuario_id=actor.id, accion='REGISTRAR_NO_CONFORMIDAD_GRE_EXTERNA', entidad='GRE_EXTERNA', entidad_id=fila.id,
                        detalle=f'{alcance}; campos={",".join(campos) or "-"}; fecha={fecha_evento}; stock={situacion}; documento={doc.sha256}; comunicada_por={responsable_externo.strip()}')
    db.flush(); return fila


async def regularizar(db, usuario, id_, *, tipo, referencia_id, motivo, archivo):
    """Cierra una baja con salida registrada o una no conformidad con un proceso trazable: devolución, nueva GRE o tratamiento documentado.
    La hace otra persona con permiso de verificación; no repone stock por sí misma."""
    from app.models.movimiento import Movimiento
    from app.services.hora_peru import hoy_peru
    actor = _actor(db, usuario, 'ordenes_compra.aprobar'); fila = _fila(db, actor, id_, bloquear=True)
    if not fila.pendiente_regularizacion:
        raise HTTPException(409, 'Esta GRE no tiene una regularización pendiente.')
    origen = db.scalars(select(GreExternaEvento).where(GreExternaEvento.gre_externa_id == fila.id, GreExternaEvento.tipo.in_(('BAJA', 'NO_CONFORMIDAD')))).all()
    if any(e.registrado_por_id == actor.id for e in origen):
        raise HTTPException(403, 'Quien registró la baja o la no conformidad no puede regularizarla: debe hacerlo otra persona.')
    if tipo not in ('DEVOLUCION', 'NUEVA_GRE', 'DOCUMENTADA'):
        raise HTTPException(422, 'Tipo de regularización no válido.')
    if tipo == 'DEVOLUCION':
        from app.models.almacen import Almacen
        mov = db.scalar(select(Movimiento).join(Almacen, Almacen.id == Movimiento.almacen_id).where(Movimiento.id == referencia_id, Almacen.tenant_id == actor.tenant_id))
        if mov is None or mov.tipo != 'DEVOLUCION' or mov.estado != 'CONFIRMADO':
            raise HTTPException(422, 'Indica una devolución confirmada de tu organización.')
    elif tipo == 'NUEVA_GRE':
        otra = db.scalar(select(GreExterna).where(GreExterna.id == referencia_id, GreExterna.tenant_id == actor.tenant_id))
        if otra is None or otra.id == fila.id or otra.situacion_fiscal != 'VIGENTE':
            raise HTTPException(422, 'Indica otra GRE externa vigente de tu organización.')
    elif referencia_id is not None:
        raise HTTPException(422, 'Una regularización documentada no referencia otro registro.')
    _validar_evento(fila, hoy_peru(), motivo, actor.nombre or actor.username)
    contenido = await _leer(archivo)
    situacion, movimiento_id, pendiente_id = _situacion_stock(db, fila, False, '')
    doc = _documento(db, actor, fila, 'REGULARIZACION', contenido, ('PDF', 'IMAGEN', 'XML'))
    db.add(GreExternaEvento(tenant_id=actor.tenant_id, gre_externa_id=fila.id, tipo='REGULARIZACION', fecha_evento=hoy_peru(), motivo_codigo=tipo, motivo=motivo.strip(),
                            responsable_externo=(actor.nombre or actor.username), estado_traslado='CULMINADO' if situacion == 'SALIDA_REGISTRADA' else 'NO_INICIADO',
                            situacion_stock=situacion, movimiento_id=movimiento_id, operacion_pendiente_id=pendiente_id, referencia_tipo=tipo,
                            referencia_id=referencia_id, documento_id=doc.id, registrado_por_id=actor.id))
    fila.pendiente_regularizacion = False
    registrar_auditoria(db=db, usuario_id=actor.id, accion='REGULARIZAR_GRE_EXTERNA', entidad='GRE_EXTERNA', entidad_id=fila.id,
                        detalle=f'{tipo}; referencia={referencia_id}; stock={situacion}; documento={doc.sha256}')
    db.flush(); return fila


def historial(db, usuario, id_):
    """Documentos y eventos de una GRE, sin rutas internas."""
    actor = _actor(db, usuario, permiso_lectura(db, usuario)); fila = _fila(db, actor, id_)
    docs = db.scalars(select(GreExternaDocumento).where(GreExternaDocumento.gre_externa_id == fila.id).order_by(GreExternaDocumento.id)).all()
    eventos = db.scalars(select(GreExternaEvento).where(GreExternaEvento.gre_externa_id == fila.id).order_by(GreExternaEvento.id)).all()
    return dict(gre=vista(fila),
                documentos=[dict(id=d.id, tipo=d.tipo, formato=d.formato, sha256=d.sha256, tamano_bytes=d.tamano_bytes, origen=d.origen, cotejo=d.cotejo,
                                 registrado_por_id=d.registrado_por_id, creado_en=d.creado_en.isoformat()) for d in docs],
                eventos=[dict(id=e.id, tipo=e.tipo, fecha_evento=e.fecha_evento.isoformat(), motivo_codigo=e.motivo_codigo, motivo=e.motivo,
                              responsable_externo=e.responsable_externo, alcance=e.alcance, campos=e.campos, estado_traslado=e.estado_traslado,
                              situacion_stock=e.situacion_stock, movimiento_id=e.movimiento_id, referencia_tipo=e.referencia_tipo, referencia_id=e.referencia_id,
                              documento_id=e.documento_id, registrado_por_id=e.registrado_por_id, creado_en=e.creado_en.isoformat()) for e in eventos])


def archivo_documento(db, usuario, id_, documento_id):
    actor = _actor(db, usuario, permiso_lectura(db, usuario)); fila = _fila(db, actor, id_)
    doc = db.scalar(select(GreExternaDocumento).where(GreExternaDocumento.id == documento_id, GreExternaDocumento.gre_externa_id == fila.id, GreExternaDocumento.tenant_id == actor.tenant_id))
    if doc is None:
        raise HTTPException(404, 'Sin archivo.')
    ruta = (storage_root() / doc.ruta).resolve()
    if not ruta.is_relative_to(Path(storage_root()).resolve()) or not ruta.is_file():
        raise HTTPException(404, 'Sin archivo.')
    return ruta, doc.mime
