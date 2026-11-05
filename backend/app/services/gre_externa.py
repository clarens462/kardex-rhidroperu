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
from app.models.gre_externa import GreExterna
from app.models.proyecto import Proyecto
from app.services.auditoria import registrar_auditoria
from app.services.cotizacion import _detectar_archivo
from app.services.instancia_ensayo import auditar_rechazo, ensayo_salida_habilitado
from app.services.proyecto_scope import contexto_operativo_verificado, modulo_contratado

MAX_BYTES = 10 * 1024 * 1024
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
    return dict(id=f.id, numero=f'{f.serie}-{f.correlativo}', ruc_emisor=f.ruc_emisor, serie=f.serie, correlativo=f.correlativo, proyecto_id=f.proyecto_id, fecha_emision=f.fecha_emision.isoformat(), fecha_traslado=f.fecha_traslado.isoformat(), materiales=f.materiales, estado=f.estado, tiene_evidencia=f.evidencia_ruta is not None, consulta_resultado=f.consulta_resultado, consulta_observacion=f.consulta_observacion, consulta_fecha=f.consulta_fecha.isoformat() if f.consulta_fecha else None, emisor_contrastado=f.emisor_contrastado, traslado_contrastado=f.traslado_contrastado, registrado_por_id=f.registrado_por_id, verificado_por_id=f.verificado_por_id, verificado_en=f.verificado_en.isoformat() if f.verificado_en else None, movimiento_id=f.movimiento_id, tipo_verificacion='MANUAL_SEE_SOL', equivale_a_cdr=False, despacho_real_autorizado=DESPACHO_REAL_AUTORIZADO)


def vistas_lista(db, filas):
    """Lo que la pantalla de entregas necesita para mostrar la GRE antes de confirmar. Solo lectura, sobre filas ya filtradas por empresa y permiso."""
    from app.models.entrega_operacion import EntregaOperacion
    from app.models.producto import Producto
    from app.models.usuario import Usuario
    ensayo = ensayo_habilitado(db)
    ids_usuarios = {f.verificado_por_id for f in filas if f.verificado_por_id}; ids_productos = {int(m[0]) for f in filas for m in f.materiales}
    nombres = dict(db.execute(select(Usuario.id, Usuario.nombre).where(Usuario.id.in_(ids_usuarios))).all()) if ids_usuarios else {}
    productos = {p.id: p for p in db.scalars(select(Producto).where(Producto.id.in_(ids_productos)))} if ids_productos else {}
    con_operacion = set(db.scalars(select(EntregaOperacion.gre_externa_id).where(EntregaOperacion.gre_externa_id.in_([f.id for f in filas])))) if filas else set()
    def material(m):
        p = productos.get(int(m[0]))
        return dict(producto_id=int(m[0]), cantidad=m[1], codigo=p.codigo if p else None, descripcion=p.descripcion if p else None, unidad=p.unidad if p else None)
    return [dict(vista(f), verificado_por_nombre=nombres.get(f.verificado_por_id), materiales_detalle=[material(m) for m in f.materiales], salida_registrada=f.movimiento_id is not None or f.id in con_operacion, salida_ensayo_disponible=ensayo) for f in filas]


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
    fila = GreExterna(tenant_id=actor.tenant_id, empresa_id=empresa.id, proyecto_id=proyecto.id, ruc_emisor=datos.ruc_emisor, serie=serie, correlativo=datos.correlativo, fecha_emision=datos.fecha_emision, fecha_traslado=datos.fecha_traslado, materiales=_lineas([d.model_dump() for d in datos.detalles]), registrado_por_id=actor.id)
    db.add(fila); db.flush()
    registrar_auditoria(db=db, usuario_id=actor.id, accion='REGISTRAR_GRE_EXTERNA', entidad='GRE_EXTERNA', entidad_id=fila.id, detalle=f'{datos.ruc_emisor} {serie}-{datos.correlativo}')
    return fila


def _guardar(actor, fila, contenido, sufijo):
    mime, ext, _ = _detectar_archivo(contenido)
    carpeta = storage_root() / 'gre_externas' / str(actor.tenant_id) / str(fila.id); carpeta.mkdir(parents=True, exist_ok=True)
    ruta = carpeta / f'{sufijo}-{uuid.uuid4().hex}{ext}'; ruta.write_bytes(contenido)
    return str(ruta.relative_to(storage_root())).replace('\\', '/'), hashlib.sha256(contenido).hexdigest(), mime


async def _leer(archivo):
    contenido = await archivo.read(MAX_BYTES + 1)
    if not contenido or len(contenido) > MAX_BYTES:
        raise HTTPException(422, 'El archivo está vacío o supera 10 MB.')
    return contenido


async def adjuntar_evidencia(db, usuario, id_, archivo):
    actor = _actor(db, usuario, 'movimientos.entregas.crear'); fila = _fila(db, actor, id_, bloquear=True)
    if fila.estado not in ('PENDIENTE', 'INCIERTA'):
        raise HTTPException(409, 'Esta GRE ya no admite cambiar su documento.')
    fila.evidencia_ruta, fila.evidencia_sha256, fila.evidencia_mime = _guardar(actor, fila, await _leer(archivo), 'guia')
    registrar_auditoria(db=db, usuario_id=actor.id, accion='ADJUNTAR_EVIDENCIA_GRE_EXTERNA', entidad='GRE_EXTERNA', entidad_id=fila.id, detalle=fila.evidencia_sha256)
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
    contenido = await _leer(archivo)
    if hashlib.sha256(contenido).hexdigest() == fila.evidencia_sha256:
        raise HTTPException(422, 'La constancia de consulta no puede ser el mismo archivo de la guía.')
    fila.consulta_ruta, fila.consulta_sha256, fila.consulta_mime = _guardar(actor, fila, contenido, 'consulta')
    fila.consulta_resultado = resultado; fila.consulta_observacion = observacion.strip(); fila.estado = RESULTADOS[resultado]; fila.verificado_por_id = actor.id; fila.verificado_en = datetime.now(timezone.utc); fila.consulta_fecha = fecha_consulta; fila.emisor_contrastado = emisor_contrastado; fila.traslado_contrastado = traslado_contrastado
    registrar_auditoria(db=db, usuario_id=actor.id, accion='VERIFICAR_GRE_EXTERNA', entidad='GRE_EXTERNA', entidad_id=fila.id, detalle=f'{resultado}; registrado_por={fila.registrado_por_id}; verificado_por={actor.id}; consulta={fecha_consulta}; {fila.consulta_observacion}')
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
    from app.models.entrega_operacion import EntregaOperacion
    if fila.movimiento_id is not None or db.scalar(select(EntregaOperacion.id).where(EntregaOperacion.gre_externa_id == fila.id)) is not None:
        raise HTTPException(409, 'Esta GRE ya tiene una salida registrada o en cola. No se registró otra.')
    lineas = _lineas([d.model_dump() if hasattr(d, 'model_dump') else d for d in datos.detalles])
    if fila.proyecto_id != datos.proyecto_id or fila.fecha_traslado != datos.fecha or fila.materiales != lineas:
        raise HTTPException(409, 'La GRE no corresponde a este proyecto, fecha o materiales. No salió stock.')
    return fila
