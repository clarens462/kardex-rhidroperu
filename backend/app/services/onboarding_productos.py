"""Two independently committed phases over the existing product/inventory model."""
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
import hashlib
import json
from uuid import uuid4
from fastapi import HTTPException
from sqlalchemy import func, select, text
from app.models.almacen import Almacen
from app.models.onboarding_inventario import OnboardingInventario, UnidadMedidaTenant
from app.models.producto import Producto
from app.models.movimiento import Movimiento
from app.models.lote import Lote
from app.models.stock import StockAlmacen
from app.models.inventario_fisico import InventarioFisico, OperacionPendienteInventario
from app.schemas.compra import CompraProductoCrear
from app.services.catalogos_compra import crear_producto_compra, _texto_limpio
from app.services.cantidades import validar_cantidad_por_unidad
from app.services.auditoria import registrar_auditoria
from app.services.onboarding_autorizacion import autorizar, permitido, contexto_producto
from app.services.onboarding_excel import leer_xlsx


def huella(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(',',':')).encode()).hexdigest()


def bloquear_tenant(db, tenant):
    db.execute(text('SELECT pg_advisory_xact_lock(hashtextextended(:key,0))'), {'key':f'M05:{tenant}'})


def unidades_validas(db):
    return sorted({u.strip().upper() for u in db.scalars(select(Producto.unidad).where(Producto.activo.is_(True))) if u.strip()} |
                  set(db.scalars(select(UnidadMedidaTenant.codigo).where(UnidadMedidaTenant.activo.is_(True)))))


def _impedimentos_catalogo(db, warehouses):
    """Read-only batch equivalent of impedimento_almacen's five existence checks.

    Keep the original locking/write path authoritative for APERTURA. The Core
    history checks and ORM-scoped operational checks retain their original scope.
    """
    ids = [w.id for w in warehouses]
    if not ids:
        return set()
    blocked = set()
    for model in (Movimiento, Lote):
        column = model.__table__.c.almacen_id
        blocked.update(db.scalars(select(column).where(column.in_(ids)).distinct()))
    blocked.update(db.scalars(select(StockAlmacen.almacen_id).where(
        StockAlmacen.almacen_id.in_(ids), (StockAlmacen.cantidad != 0) | (StockAlmacen.reservado != 0)).distinct()))
    blocked.update(db.scalars(select(InventarioFisico.almacen_id).where(
        InventarioFisico.almacen_id.in_(ids), InventarioFisico.estado.in_(('EN_CONTEO', 'EN_REVISION'))).distinct()))
    blocked.update(db.scalars(select(OperacionPendienteInventario.almacen_id).where(
        OperacionPendienteInventario.almacen_id.in_(ids), OperacionPendienteInventario.estado == 'PENDIENTE').distinct()))
    return blocked


def preparar_catalogos(db, usuario_id):
    actor = autorizar(db, usuario_id)
    warehouses = db.scalars(select(Almacen).where(Almacen.activo.is_(True)).order_by(Almacen.codigo)).all()
    blocked = _impedimentos_catalogo(db, warehouses)
    return dict(unidades=unidades_validas(db), almacenes=[dict(id=w.id,codigo=w.codigo,nombre=w.nombre,
        apertura=permitido(db, actor, 'stock.apertura.crear', w.id), disponible=not w.codigo.upper().startswith('HSE-') and w.id not in blocked) for w in warehouses],
        gestionar_unidades=permitido(db,actor,'catalogos.unidades.gestionar'), crear_productos=permitido(db,actor,'catalogos.productos.crear'))


def aprobar_unidad(db, usuario_id, codigo):
    actor = autorizar(db, usuario_id, 'catalogos.unidades.gestionar')
    code = _texto_limpio(codigo).upper()
    if not code or len(code)>30 or any(ord(c)<32 for c in code):
        raise HTTPException(422, 'Ingresa una unidad de 1 a 30 caracteres.')
    bloquear_tenant(db,actor.tenant_id)
    unit = db.scalar(select(UnidadMedidaTenant).where(UnidadMedidaTenant.codigo==code))
    if unit is None:
        unit = UnidadMedidaTenant(tenant_id=actor.tenant_id, usuario_id=actor.id, codigo=code, activo=True)
        db.add(unit)
        db.flush()
        registrar_auditoria(db,usuario_id=actor.id,accion='APROBAR_UNIDAD_INICIAL',entidad='UNIDAD_MEDIDA',entidad_id=unit.id,detalle=code)
    return dict(codigo=code)


def impedimento_almacen(db, almacen_id):
    # Warehouse already resolved within authenticated tenant. Core selects avoid
    # project-assignment filters concealing historical commercial operations.
    for model in (Movimiento,Lote):
        table = model.__table__.c
        if db.scalar(select(table.id).where(table.almacen_id==almacen_id).limit(1)) is not None:
            return 'El almacén tiene historial operativo y no admite una apertura inicial.'
    if db.scalar(select(StockAlmacen.id).where(StockAlmacen.almacen_id==almacen_id,
        (StockAlmacen.cantidad!=0)|(StockAlmacen.reservado!=0)).limit(1)) is not None:
        return 'El almacén ya tiene saldos o reservas.'
    if db.scalar(select(InventarioFisico.id).where(InventarioFisico.almacen_id==almacen_id,
        InventarioFisico.estado.in_(('EN_CONTEO','EN_REVISION'))).limit(1)) is not None:
        return 'El almacén tiene un inventario físico activo.'
    if db.scalar(select(OperacionPendienteInventario.id).where(OperacionPendienteInventario.almacen_id==almacen_id,
        OperacionPendienteInventario.estado=='PENDIENTE').limit(1)) is not None:
        return 'El almacén tiene operaciones pendientes.'
    return None


def normalizar_producto(values):
    for field in ('CODIGO','DESCRIPCION','UNIDAD'):
        if not isinstance(values.get(field),str):
            raise ValueError(f'{field}: usa texto; conserva ceros iniciales.')
    brand = values.get('MARCA')
    if brand is not None and not isinstance(brand,str):
        raise ValueError('MARCA: usa texto.')
    return CompraProductoCrear(codigo=_texto_limpio(values['CODIGO']).upper(),
        descripcion=_texto_limpio(values['DESCRIPCION']),unidad=_texto_limpio(values['UNIDAD']).upper(),
        marca=_texto_limpio(brand) if brand and brand.strip() else None)


def validar(db, actor, contenido):
    units = unidades_validas(db)
    products = {p.codigo.upper(): p for p in db.scalars(select(Producto))}
    proposed = {}
    output = dict(productos=[],existencias=[],errores_productos=[],errores_existencias=[])
    seen = set()
    for row in contenido['PRODUCTOS']:
        try:
            p = normalizar_producto(row['datos'])
            if p.codigo in seen:
                raise ValueError('Código repetido en PRODUCTOS.')
            seen.add(p.codigo)
            if p.unidad not in units:
                raise ValueError('Unidad no autorizada. Apruébala desde Kardex y vuelve a validar.')
            existing = products.get(p.codigo)
            if existing and (not existing.activo or any(getattr(existing,k)!=v for k,v in p.model_dump().items())):
                raise ValueError('El código existente tiene otra identidad o está inactivo; no se modificará.')
            proposed[p.codigo] = p
            output['productos'].append(dict(fila=row['fila'],**p.model_dump(),accion='EXISTENTE' if existing else 'CREAR'))
        except (ValueError,HTTPException) as e:
            output['errores_productos'].append(dict(hoja='PRODUCTOS',fila=row['fila'],mensaje=str(getattr(e,'detail',e))[:500]))
    warehouses = {w.codigo.upper():w for w in db.scalars(select(Almacen).where(Almacen.activo.is_(True)))}
    pairs = set()
    dates = {}
    for row in contenido['EXISTENCIAS_INICIALES']:
        try:
            values = row['datos']
            if not isinstance(values.get('CODIGO_PRODUCTO'),str) or not isinstance(values.get('ALMACEN_CODIGO'),str):
                raise ValueError('Código de producto y almacén deben ser texto.')
            code = _texto_limpio(values['CODIGO_PRODUCTO']).upper()
            wh = warehouses.get(_texto_limpio(values['ALMACEN_CODIGO']).upper())
            p = proposed.get(code) or products.get(code)
            if p is None or (isinstance(p,Producto) and not p.activo):
                raise ValueError('Producto no disponible en el catálogo o en PRODUCTOS.')
            if wh is None or not permitido(db,actor,'stock.apertura.crear',wh.id):
                raise ValueError('Almacén no disponible o sin autorización de apertura.')
            if wh.codigo.upper().startswith('HSE-'):
                raise ValueError('La apertura HSE requiere su ficha especializada; este asistente habilita inventario general.')
            reason = impedimento_almacen(db,wh.id)
            if reason:
                raise ValueError(reason)
            pair = (code,wh.id)
            if pair in pairs:
                raise ValueError('Producto y almacén repetidos: consolida la cantidad en una sola fila.')
            pairs.add(pair)
            q = validar_cantidad_por_unidad(str(values.get('CANTIDAD')),p.unidad,codigo=code)
            cost = Decimal(str(values.get('COSTO_UNITARIO')))
            if not cost.is_finite() or cost<0 or cost.as_tuple().exponent < -6 or cost >= Decimal('1000000000000'):
                raise ValueError('Costo inválido: no negativo, máximo seis decimales y doce cifras enteras.')
            if q>=Decimal('100000000000000') or q*cost>=Decimal('100000000000000'):
                raise ValueError('Cantidad o importe supera la precisión del inventario.')
            day = date.fromisoformat(str(values.get('FECHA_APERTURA')))
            if day>date.today():
                raise ValueError('La fecha de apertura no puede ser futura.')
            if wh.id in dates and dates[wh.id]!=day:
                raise ValueError('Todas las filas de un almacén deben usar la misma fecha de apertura.')
            dates[wh.id]=day
            output['existencias'].append(dict(fila=row['fila'],codigo=code,unidad=p.unidad,almacen_id=wh.id,almacen_codigo=wh.codigo,
                cantidad=str(q),costo_unitario=str(cost),fecha=day.isoformat(),valor=str((q*cost).quantize(Decimal('0.0001'),rounding=ROUND_HALF_UP))))
        except (ValueError,InvalidOperation,HTTPException) as e:
            output['errores_existencias'].append(dict(hoja='EXISTENCIAS_INICIALES',fila=row['fila'],mensaje=str(getattr(e,'detail',e))[:500]))
    groups={}
    for row in output['existencias']:
        group=groups.setdefault(row['almacen_codigo'],dict(filas=0,valor=Decimal(0),cantidades={}))
        group['filas']+=1
        group['valor']+=Decimal(row['valor'])
        group['cantidades'][row['unidad']]=group['cantidades'].get(row['unidad'],Decimal(0))+Decimal(row['cantidad'])
    output['resumen']=[dict(almacen_codigo=code,filas=g['filas'],valor=str(g['valor']),
        cantidades=[dict(unidad=u,cantidad=str(q)) for u,q in sorted(g['cantidades'].items())]) for code,g in sorted(groups.items())]
    return output


def previsualizar(db,usuario_id,archivo):
    actor = autorizar(db,usuario_id)
    contenido = leer_xlsx(archivo)
    # CATALOGOS is informational and never an authorization source.
    contenido.pop('CATALOGOS',None)
    return crear_lote_contenido(db, actor, contenido, hashlib.sha256(archivo).hexdigest())


def crear_lote_contenido(db, actor, contenido, archivo_sha=None):
    batch = OnboardingInventario(id=str(uuid4()),tenant_id=actor.tenant_id,usuario_id=actor.id,
        estado='VALIDADO',sha256=archivo_sha or huella(contenido),contenido_hash=huella(contenido),contenido=contenido,
        resultado_productos=[],resultado_apertura=[],vence_en=datetime.now(timezone.utc)+timedelta(hours=24))
    db.add(batch)
    db.flush()
    return resumen(batch,validar(db,actor,contenido))


def obtener_lote(db,actor,identificador,bloquear=False):
    stmt = select(OnboardingInventario).where(OnboardingInventario.id==identificador,
        OnboardingInventario.tenant_id==actor.tenant_id,OnboardingInventario.usuario_id==actor.id)
    batch = db.scalar(stmt.with_for_update() if bloquear else stmt)
    if batch is None:
        raise HTTPException(404,'Lote no disponible para tu usuario y tenant.')
    if batch.vence_en<datetime.now(timezone.utc) and batch.estado!='COMPLETADO':
        raise HTTPException(410,'La validación caducó. Sube de nuevo el archivo; no se modificaron saldos.')
    if batch.contenido_hash!=huella(batch.contenido):
        raise HTTPException(409,'El contenido validado cambió; vuelve a cargar la plantilla.')
    return batch


def resumen(batch,validation=None):
    meta = batch.contenido.get('_M07', {})
    if validation is not None and meta:
        for row in validation['productos']:
            row['codigo_generado'] = row['fila'] in meta.get('generados', [])
        validation['errores_productos'].extend(meta.get('errores', []))
        for kind in ('errores_productos', 'errores_existencias'):
            for error in validation[kind]:
                error['hoja'] = 'PRODUCTOS_INICIALES'
                message=error['mensaje'].upper()
                fields=[('UNIDAD','UNIDAD'),('COSTO','COSTO_UNITARIO'),('CANTIDAD','CANTIDAD_INICIAL'),('FECHA','FECHA_APERTURA'),('ALMAC','ALMACÉN DE DESTINO'),('COD','CODIGO'),('MARCA','MARCA'),('DESCRIP','DESCRIPCION')]
                error.setdefault('campo',next((field for token,field in fields if token in message),'Producto' if kind=='errores_productos' else 'Existencias'))
                error.setdefault('correccion','Selecciona un almacén elegible con permiso de apertura o confirma solo el catálogo.' if 'ALMAC' in message else 'Corrige la fila y valida nuevamente; no se modificará ningún registro existente.')
    return dict(id=batch.id,estado=batch.estado,contenido_hash=batch.contenido_hash,vence_en=batch.vence_en.isoformat(),
        validacion=validation,productos=batch.resultado_productos,apertura=batch.resultado_apertura,
        contexto_almacen=meta.get('almacen'))


def consultar(db,usuario_id,identificador):
    actor = autorizar(db,usuario_id)
    batch = obtener_lote(db,actor,identificador)
    return resumen(batch,validar(db,actor,batch.contenido) if batch.estado!='COMPLETADO' else None)


def confirmar_productos(db,usuario_id,identificador,contenido_hash):
    actor = autorizar(db,usuario_id)
    autorizar(db,usuario_id,'catalogos.productos.crear')
    bloquear_tenant(db,actor.tenant_id)
    batch = obtener_lote(db,actor,identificador,True)
    if batch.contenido_hash!=contenido_hash:
        raise HTTPException(409,'Confirma el contenido que acabas de revisar.')
    if batch.estado!='VALIDADO':
        return resumen(batch)
    generated=batch.contenido.get('_M07',{}).get('generados',[])
    if generated:
        current=list(db.scalars(select(Producto)))
        for row in batch.contenido['PRODUCTOS']:
            if row['fila'] not in generated:continue
            try:proposed=normalizar_producto(row['datos'])
            except ValueError:continue
            if any(p.codigo!=proposed.codigo and p.descripcion.casefold()==proposed.descripcion.casefold()
                   and (p.marca or '').casefold()==(proposed.marca or '').casefold() and p.unidad==proposed.unidad for p in current):
                raise HTTPException(409,'El catálogo cambió desde la revisión. Vuelve a validar para resolver la identidad del código automático; no se duplicará el producto.')
    validation = validar(db,actor,batch.contenido)
    validation['errores_productos'].extend(batch.contenido.get('_M07', {}).get('errores', []))
    if validation['errores_productos']:
        raise HTTPException(422,validation['errores_productos'])
    results=[]
    for row in validation['productos']:
        p = db.scalar(select(Producto).where(func.upper(Producto.codigo)==row['codigo']).with_for_update())
        if p is None:
            p = crear_producto_compra(db,CompraProductoCrear(**{k:row[k] for k in ('codigo','descripcion','unidad','marca')}),
                actor.id,contexto_recurso=contexto_producto(actor))
        results.append(dict(fila=row['fila'],id=p.id,codigo=p.codigo,accion=row['accion']))
    batch.resultado_productos=results
    batch.estado='PRODUCTOS'
    registrar_auditoria(db,usuario_id=actor.id,accion='CONFIRMAR_PRODUCTOS_INICIALES',entidad='ONBOARDING_INVENTARIO',
        detalle=json.dumps(dict(lote=batch.id,hash=batch.contenido_hash,filas=results),ensure_ascii=False))
    db.flush()
    return resumen(batch,validation)
