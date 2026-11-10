"""UAT-005: datos permanentes de la GRE en los maestros existentes, para registrarlos una sola vez:
- peso bruto por unidad de stock de cada producto (KGM o TNE), con el que la GRE calcula el peso total;
- código de establecimiento anexo SUNAT de un proyecto, solo si esa ubicación está registrada como establecimiento.
Cada cambio se audita con el valor anterior. Las GRE ya emitidas no cambian: guardan su propia instantánea."""
from decimal import Decimal

from fastapi import HTTPException
from sqlalchemy import select

from app.models.producto import Producto
from app.models.proyecto import Proyecto
from app.services.auditoria import registrar_auditoria
from app.services.proyecto_scope import contexto_operativo_verificado

# UAT-008: condición fiscal del lugar de recepción. Solo un establecimiento propio lleva código SUNAT; una obra de cliente o un punto operativo,
# no (Kardex no asume que toda obra sea establecimiento anexo y nunca inventa códigos). Clasificación tributaria final: pendiente de especialista.
PROPIO = 'ESTABLECIMIENTO_PROPIO'
CLASIFICACIONES = {PROPIO: 'Establecimiento fiscal propio', 'OBRA_CLIENTE': 'Obra o ubicación de cliente', 'PUNTO_OPERATIVO': 'Punto operativo / recepción',
                   'OTRO': 'Otro punto físico'}


def _actor(db, usuario, permiso):
    return contexto_operativo_verificado(db, usuario.id, usuario.rol, permiso_codigo=permiso)


def _producto(db, actor, producto_id, bloquear=False):
    stmt = select(Producto).where(Producto.id == producto_id, Producto.tenant_id == actor.tenant_id)
    fila = db.scalar(stmt.with_for_update() if bloquear else stmt)
    if fila is None:
        raise HTTPException(404, 'Producto no encontrado.')
    return fila


def vista_peso(p) -> dict:
    return dict(producto_id=p.id, codigo=p.codigo, unidad=p.unidad, unidad_peso_bruto=p.unidad_peso_bruto,
                peso_bruto_unitario=format(p.peso_bruto_unitario.normalize(), 'f') if p.peso_bruto_unitario is not None else None)


def obtener_peso(db, usuario, producto_id) -> dict:
    return vista_peso(_producto(db, _actor(db, usuario, 'catalogos.productos.ver'), producto_id))


def guardar_peso(db, usuario, producto_id, peso: Decimal | None, unidad: str | None) -> dict:
    """Peso bruto de UNA unidad de stock del producto (la unidad en la que se entrega). Vacío = desconocido: la GRE pedirá el peso declarado."""
    actor = _actor(db, usuario, 'catalogos.productos.crear')
    p = _producto(db, actor, producto_id, bloquear=True)
    if (peso is None) != (unidad is None):
        raise HTTPException(422, 'Indica el peso y su unidad, o deja ambos vacíos.')
    anterior = vista_peso(p)
    p.peso_bruto_unitario, p.unidad_peso_bruto = peso, unidad
    db.flush()
    registrar_auditoria(db=db, usuario_id=actor.id, accion='ACTUALIZAR_PESO_BRUTO_PRODUCTO', entidad='PRODUCTO', entidad_id=p.id,
                        detalle=f'{p.codigo}; unidad_stock={p.unidad}; antes={anterior["peso_bruto_unitario"]} {anterior["unidad_peso_bruto"]}; '
                                f'ahora={vista_peso(p)["peso_bruto_unitario"]} {unidad}; no altera GRE emitidas')
    return vista_peso(p)


def guardar_establecimiento(db, usuario, proyecto_id, codigo: str | None):
    """Solo en una ubicación propia: una torre o frente que hereda la dirección del principal comparte su establecimiento."""
    actor = _actor(db, usuario, 'proyectos.editar')
    p = db.scalar(select(Proyecto).where(Proyecto.id == proyecto_id, Proyecto.tenant_id == actor.tenant_id).with_for_update())
    if p is None:
        raise HTTPException(404, 'Proyecto no encontrado.')
    if codigo is not None and p.ubigeo is None:
        raise HTTPException(422, 'Registra primero la dirección y el distrito propios de esta ubicación; el código de establecimiento corresponde a esa dirección.')
    if codigo is not None and p.clasificacion_ubicacion not in (None, PROPIO):
        raise HTTPException(422, f'«{p.nombre}» está clasificado como {CLASIFICACIONES[p.clasificacion_ubicacion].lower()}: no lleva código de establecimiento propio.')
    anterior, p.codigo_establecimiento_sunat = p.codigo_establecimiento_sunat, codigo
    db.flush()
    registrar_auditoria(db=db, usuario_id=actor.id, accion='ACTUALIZAR_ESTABLECIMIENTO_PROYECTO', entidad='PROYECTO', entidad_id=p.id,
                        detalle=f'antes={anterior}; ahora={codigo}; no altera GRE emitidas')
    return p


def guardar_recepcion(db, usuario, proyecto_id, clasificacion: str | None, codigo: str | None, punto: str | None):
    """UAT-008: condición fiscal, código de establecimiento (solo si es propio) y punto de recepción interno, en una sola operación auditada."""
    actor = _actor(db, usuario, 'proyectos.editar')
    p = db.scalar(select(Proyecto).where(Proyecto.id == proyecto_id, Proyecto.tenant_id == actor.tenant_id).with_for_update())
    if p is None:
        raise HTTPException(404, 'Proyecto no encontrado.')
    if codigo is not None and clasificacion != PROPIO:
        raise HTTPException(422, 'El código de establecimiento SUNAT solo se registra en un establecimiento fiscal propio. Una obra de cliente o un punto operativo no lo lleva.')
    if codigo is not None and p.ubigeo is None:
        raise HTTPException(422, 'Registra primero la dirección y el distrito propios de esta ubicación; el código de establecimiento corresponde a esa dirección.')
    punto = ' '.join((punto or '').split()) or None
    antes = (p.clasificacion_ubicacion, p.codigo_establecimiento_sunat, p.punto_recepcion)
    p.clasificacion_ubicacion, p.codigo_establecimiento_sunat, p.punto_recepcion = clasificacion, codigo, punto
    db.flush()
    registrar_auditoria(db=db, usuario_id=actor.id, accion='ACTUALIZAR_RECEPCION_PROYECTO', entidad='PROYECTO', entidad_id=p.id,
                        detalle=f'antes=({antes[0]}, {antes[1]}, {antes[2]}); ahora=({clasificacion}, {codigo}, {punto}); no altera GRE emitidas')
    return p
