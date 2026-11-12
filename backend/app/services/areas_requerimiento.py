"""Configuración de áreas de requerimiento desde la aplicación: sin SQL. Solo un administrador con almacenes.editar. Nada se borra: se desactiva."""
import re

from fastapi import HTTPException
from sqlalchemy import select

from app.models.almacen import Almacen
from app.models.authorization import AreaOrganizacional
from app.models.producto import Producto
from app.models.requerimiento import AreaRequerimiento, AreaRequerimientoAlmacen, CatalogoRequerimientoProducto
from app.services.almacen import permitido
from app.services.auditoria import registrar_auditoria
from app.services.permission import resolver_rol_efectivo
from app.services.proyecto_scope import contexto_operativo_verificado, modulo_empresarial_habilitado


def puede_gestionar(db, actor):
    return resolver_rol_efectivo(db, actor) == 'ADMIN' and permitido(db, actor, 'almacenes.editar')


def _autorizar(db, usuario_id):
    actor = contexto_operativo_verificado(db, usuario_id)
    if not modulo_empresarial_habilitado(db, actor.tenant_id) or not puede_gestionar(db, actor):
        raise HTTPException(403, 'No tienes permiso para configurar áreas de requerimiento.')
    return actor


def _area(db, actor, area_id, bloquear=False):
    q = select(AreaRequerimiento).where(AreaRequerimiento.id == area_id, AreaRequerimiento.tenant_id == actor.tenant_id)
    fila = db.scalar(q.with_for_update() if bloquear else q)
    if fila is None:
        raise HTTPException(404, 'Área no encontrada.')
    return fila


def _almacen(db, actor, almacen_id):
    fila = db.scalar(select(Almacen).where(Almacen.id == almacen_id, Almacen.tenant_id == actor.tenant_id))
    if fila is None:
        raise HTTPException(404, 'Almacén no encontrado.')
    return fila


def _auditar(db, actor, accion, area_id, detalle):
    registrar_auditoria(db=db, usuario_id=actor.id, accion=accion, entidad='AREA_REQUERIMIENTO', entidad_id=area_id, detalle=detalle)


def listar(db, usuario_id):
    actor = _autorizar(db, usuario_id); salida = []
    for area in db.scalars(select(AreaRequerimiento).where(AreaRequerimiento.tenant_id == actor.tenant_id).order_by(AreaRequerimiento.nombre)).all():
        almacenes = []
        filas = db.execute(select(AreaRequerimientoAlmacen, Almacen).join(Almacen, Almacen.id == AreaRequerimientoAlmacen.almacen_id).where(AreaRequerimientoAlmacen.area_requerimiento_id == area.id).order_by(Almacen.codigo)).all()
        for asoc, alm in filas:
            productos = db.scalars(select(CatalogoRequerimientoProducto.producto_id).where(CatalogoRequerimientoProducto.area_requerimiento_id == area.id, CatalogoRequerimientoProducto.almacen_id == alm.id, CatalogoRequerimientoProducto.activo.is_(True))).all()
            almacenes.append(dict(almacen_id=alm.id, codigo=alm.codigo, nombre=alm.nombre, activo=asoc.activo, catalogo_abierto=asoc.catalogo_abierto, producto_ids=sorted(productos)))
        salida.append(dict(id=area.id, codigo=area.codigo, nombre=area.nombre, habilitada=area.habilitada, almacenes=almacenes,
                           area_organizacional_id=area.area_organizacional_id))
    return salida


def crear(db, usuario_id, codigo, nombre):
    actor = _autorizar(db, usuario_id); codigo = codigo.strip().upper()
    if not re.fullmatch(r'[A-Z0-9][A-Z0-9_-]{0,29}', codigo):
        raise HTTPException(422, 'El código admite letras, números, guion y guion bajo.')
    if db.scalar(select(AreaRequerimiento.id).where(AreaRequerimiento.tenant_id == actor.tenant_id, AreaRequerimiento.codigo == codigo)) is not None:
        raise HTTPException(409, 'Ya existe un área con ese código.')
    fila = AreaRequerimiento(tenant_id=actor.tenant_id, codigo=codigo, nombre=nombre.strip(), habilitada=True); db.add(fila); db.flush()
    _auditar(db, actor, 'CREAR_AREA_REQUERIMIENTO', fila.id, f'{codigo}: {fila.nombre}')
    return fila.id


def editar(db, usuario_id, area_id, nombre, habilitada):
    actor = _autorizar(db, usuario_id); fila = _area(db, actor, area_id, bloquear=True)
    if habilitada and fila.area_organizacional_id is not None and db.scalar(select(AreaOrganizacional.activo).where(
            AreaOrganizacional.id == fila.area_organizacional_id, AreaOrganizacional.tenant_id == actor.tenant_id).with_for_update(read=True)) is not True:
        # UAT-010: un área de la empresa inactiva no vuelve a pedir materiales hasta reactivarla.
        raise HTTPException(409, 'El área de la empresa vinculada está inactiva: reactívala antes de habilitar sus requerimientos.')
    fila.nombre = nombre.strip(); fila.habilitada = habilitada; db.flush()
    _auditar(db, actor, 'EDITAR_AREA_REQUERIMIENTO', area_id, f'{fila.nombre}; habilitada={habilitada}')


def asociar(db, usuario_id, area_id, almacen_id, activo, catalogo_abierto):
    """Una asociación nueva nace restringida salvo elección expresa. Desactivar conserva la fila y los requerimientos históricos."""
    actor = _autorizar(db, usuario_id); _area(db, actor, area_id, bloquear=True); almacen = _almacen(db, actor, almacen_id)
    fila = db.scalar(select(AreaRequerimientoAlmacen).where(AreaRequerimientoAlmacen.area_requerimiento_id == area_id, AreaRequerimientoAlmacen.almacen_id == almacen_id))
    if fila is None:
        fila = AreaRequerimientoAlmacen(area_requerimiento_id=area_id, almacen_id=almacen_id, activo=activo, catalogo_abierto=catalogo_abierto); db.add(fila)
    else:
        fila.activo = activo; fila.catalogo_abierto = catalogo_abierto
    db.flush(); _auditar(db, actor, 'CONFIGURAR_AREA_ALMACEN', area_id, f'{almacen.codigo}; activo={activo}; catalogo_abierto={catalogo_abierto}')


def fijar_productos(db, usuario_id, area_id, almacen_id, producto_ids):
    actor = _autorizar(db, usuario_id); _area(db, actor, area_id, bloquear=True); almacen = _almacen(db, actor, almacen_id); ids = set(producto_ids)
    if db.scalar(select(AreaRequerimientoAlmacen.id).where(AreaRequerimientoAlmacen.area_requerimiento_id == area_id, AreaRequerimientoAlmacen.almacen_id == almacen_id)) is None:
        raise HTTPException(409, 'Asocia primero el almacén a esta área.')
    if ids and len(db.scalars(select(Producto.id).where(Producto.id.in_(ids), Producto.tenant_id == actor.tenant_id)).all()) != len(ids):
        raise HTTPException(404, 'Producto no encontrado.')
    filas = {f.producto_id: f for f in db.scalars(select(CatalogoRequerimientoProducto).where(CatalogoRequerimientoProducto.area_requerimiento_id == area_id, CatalogoRequerimientoProducto.almacen_id == almacen_id)).all()}
    for pid, f in filas.items():
        f.activo = pid in ids
    for pid in ids - set(filas):
        db.add(CatalogoRequerimientoProducto(area_requerimiento_id=area_id, almacen_id=almacen_id, producto_id=pid, activo=True))
    db.flush(); _auditar(db, actor, 'FIJAR_CATALOGO_AREA', area_id, f'{almacen.codigo}; productos={sorted(ids)}')
