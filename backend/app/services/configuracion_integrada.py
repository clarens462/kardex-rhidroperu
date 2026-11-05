"""Warehouse-context adapters; all business writes use the existing M05/HSE services."""
from datetime import datetime, timedelta, timezone
from uuid import uuid4
from fastapi import HTTPException
from sqlalchemy import func, select, text
from app.models.almacen import Almacen
from app.models.producto import Producto
from app.models.cargo import Cargo
from app.models.trabajador import Trabajador
from app.models.importacion_trabajadores import ImportacionTrabajadores
from app.schemas.personal_matriz_epp import TrabajadorCrear
from app.services.onboarding_autorizacion import autorizar, contexto_producto
from app.services.onboarding_productos import bloquear_tenant, crear_lote_contenido, huella, unidades_validas
from app.services.onboarding_excel import leer_xlsx
from app.services.configuracion_excel import PRODUCT_HEADERS, WORKER_HEADERS, plantilla_profesional
from app.services.proyecto_scope import contexto_operativo_verificado, contexto_sesion_verificado
from app.services.permission import tiene_permiso, contexto_permiso_catalogo
from app.services.personal_matriz_epp import crear_trabajador
from app.services.auditoria import registrar_auditoria


def almacen_contexto(db, usuario_id, almacen_id):
    actor=autorizar(db,usuario_id)
    wh=db.scalar(select(Almacen).where(Almacen.id==almacen_id,Almacen.tenant_id==actor.tenant_id))
    if wh is None or not wh.activo:
        raise HTTPException(404,'Almacén activo no disponible para tu tenant.')
    return actor,wh


def plantilla_productos(db, usuario_id, almacen_id):
    actor,wh=almacen_contexto(db,usuario_id,almacen_id)
    tenant=db.scalar(text('SELECT nombre FROM tenants WHERE id=:id'),{'id':actor.tenant_id})
    return plantilla_profesional(tenant,almacen=wh,unidades=unidades_validas(db))[0]


def texto(value):
    return ' '.join(str(value).split()) if value is not None else ''


def lote_productos_contextual(db, usuario_id, almacen_id, filas, automaticos=False):
    actor,wh=almacen_contexto(db,usuario_id,almacen_id)
    bloquear_tenant(db,actor.tenant_id)
    products=list(db.scalars(select(Producto).where(Producto.tenant_id==actor.tenant_id)))
    if not filas:raise HTTPException(422,'El archivo no contiene productos para revisar.')
    codes={p.codigo.upper() for p in products};generated=[];errors=[];proposed={}
    contenido={'PRODUCTOS':[],'EXISTENCIAS_INICIALES':[]}
    for row in filas:
        values=row['datos'];number=row['fila'];code=values.get('CODIGO')
        if code in (None,'') and automaticos:
            signature=(texto(values.get('DESCRIPCION')).casefold(),texto(values.get('MARCA')).casefold(),texto(values.get('UNIDAD')).upper())
            matches=[p for p in products if (texto(p.descripcion).casefold(),texto(p.marca).casefold(),p.unidad.upper())==signature]
            if len(matches)>1 or any(not p.activo for p in matches):
                errors.append(dict(hoja='PRODUCTOS_INICIALES',fila=number,campo='CODIGO',mensaje='Identidad ambigua o producto inactivo. Selecciona expresamente el código correcto; no se vincula por nombre.',correccion='Escribe el código de un producto activo o revisa su identidad.'))
                code=''
            elif matches:
                p=matches[0];code=p.codigo
                values={**values,'DESCRIPCION':p.descripcion,'MARCA':p.marca,'UNIDAD':p.unidad}
            else:
                code=proposed.get(signature) or 'PRD-'+uuid4().hex[:16].upper()
                if signature in proposed:
                    contenido['PRODUCTOS'].append(dict(fila=number,datos=dict(CODIGO=code,DESCRIPCION=values.get('DESCRIPCION'),MARCA=values.get('MARCA'),UNIDAD=values.get('UNIDAD'))))
                    continue
                while code in codes:code='PRD-'+uuid4().hex[:16].upper()
                codes.add(code);generated.append(number);proposed[signature]=code
        contenido['PRODUCTOS'].append(dict(fila=number,datos=dict(CODIGO=code,DESCRIPCION=values.get('DESCRIPCION'),MARCA=values.get('MARCA'),UNIDAD=values.get('UNIDAD'))))
        if values.get('CANTIDAD_INICIAL') not in (None,''):
            contenido['EXISTENCIAS_INICIALES'].append(dict(fila=number,datos=dict(CODIGO_PRODUCTO=code,ALMACEN_CODIGO=wh.codigo,CANTIDAD=values['CANTIDAD_INICIAL'],COSTO_UNITARIO=values.get('COSTO_UNITARIO'),FECHA_APERTURA=values.get('FECHA_APERTURA'))))
    contenido['_M07']=dict(almacen=dict(id=wh.id,codigo=wh.codigo,nombre=wh.nombre),generados=generated,errores=errors)
    return crear_lote_contenido(db,actor,contenido)


def importar_productos_contextual(db,usuario_id,almacen_id,archivo,automaticos):
    almacen_contexto(db,usuario_id,almacen_id)
    layout={'PRODUCTOS_INICIALES':PRODUCT_HEADERS,'CATALOGOS':['ALMACEN_CODIGO','ALMACEN_NOMBRE','UNIDAD'],'INSTRUCCIONES':['CAMPO','OBLIGATORIEDAD','INDICACION']}
    contenido=leer_xlsx(archivo,layout=layout,header_row=4,numeric_fields={('PRODUCTOS_INICIALES','CANTIDAD_INICIAL'),('PRODUCTOS_INICIALES','COSTO_UNITARIO')})
    return lote_productos_contextual(db,usuario_id,almacen_id,contenido['PRODUCTOS_INICIALES'],automaticos)


def actor_personal(db,usuario_id,code):
    return contexto_operativo_verificado(db,usuario_id,permiso_codigo=code)


def plantilla_trabajadores(db,usuario_id):
    actor=actor_personal(db,usuario_id,'trabajadores.crear')
    actor_personal(db,usuario_id,'cargos.ver')
    cargos=db.scalars(select(Cargo).where(Cargo.tenant_id==actor.tenant_id,Cargo.activo.is_(True)).order_by(Cargo.nombre)).all()
    tenant=db.scalar(text('SELECT nombre FROM tenants WHERE id=:id'),{'id':actor.tenant_id})
    return plantilla_profesional(tenant,cargos=cargos)[0]


def validar_trabajadores(db,actor,rows):
    cargos=list(db.scalars(select(Cargo).where(Cargo.tenant_id==actor.tenant_id,Cargo.activo.is_(True))))
    workers=list(db.scalars(select(Trabajador).where(Trabajador.tenant_id==actor.tenant_id)))
    output=[];errors=[];seen=set()
    for row in rows:
        number=row['fila'];v=row['datos'];field='NOMBRE_COMPLETO'
        try:
            if v.get('DOCUMENTO') is not None and not isinstance(v['DOCUMENTO'],str):
                field='DOCUMENTO';raise ValueError('Usa texto para conservar los ceros del documento.')
            field='CARGO';matches=[c for c in cargos if c.nombre.casefold()==texto(v.get('CARGO')).casefold()]
            if len(matches)!=1:raise ValueError('Cargo desconocido o inactivo. Créalo manualmente en Maestros → Cargos y vuelve a validar.')
            field='NOMBRE_COMPLETO'
            data=TrabajadorCrear(documento=texto(v.get('DOCUMENTO')) or None,nombre_completo=texto(v.get('NOMBRE_COMPLETO')),cargo_id=matches[0].id,
                area=texto(v.get('AREA')) or None,telefono=texto(v.get('TELEFONO')) or None,fecha_ingreso=v.get('FECHA_INGRESO') or None,observacion=texto(v.get('OBSERVACION')) or None)
            if any(ord(c)<32 for c in data.nombre_completo+(data.documento or '')):raise ValueError('No se admiten caracteres de control.')
            key=('documento',data.documento) if data.documento else ('sin_documento',data.nombre_completo.casefold())
            field='DOCUMENTO'
            if key in seen:raise ValueError('Identidad repetida o ambigua dentro del archivo. Revisa las filas.')
            seen.add(key)
            existing=next((w for w in workers if data.documento and w.documento==data.documento),None)
            if not data.documento and any(w.nombre_completo.casefold()==data.nombre_completo.casefold() for w in workers):
                raise ValueError('Sin documento existe un nombre coincidente. Resuelve la identidad manualmente; no se fusionan personas por nombre.')
            if existing and (not existing.activo or any(getattr(existing,k)!=value for k,value in data.model_dump().items())):
                raise ValueError('El documento ya existe con otra identidad, cargo o datos. No se modificará el registro histórico.')
            output.append(dict(fila=number,datos=data.model_dump(mode='json'),accion='EXISTENTE' if existing else 'CREAR',id=existing.id if existing else None,cargo=matches[0].nombre))
        except (ValueError,TypeError) as exc:
            if hasattr(exc,'errors') and exc.errors():field=str(exc.errors()[0]['loc'][0]).upper()
            errors.append(dict(hoja='TRABAJADORES',fila=number,campo=field,mensaje=str(exc)[:350],correccion='Corrige el Excel o registra el cargo manualmente; vuelve a validar.'))
    return dict(trabajadores=output,errores=errors)


def vista_importacion(db,actor,batch):
    return dict(id=batch.id,estado=batch.estado,contenido_hash=batch.contenido_hash,vence_en=batch.vence_en.isoformat(),resultado=batch.resultado,
                validacion=validar_trabajadores(db,actor,batch.contenido) if batch.estado=='VALIDADO' else None)


def previsualizar_trabajadores(db,usuario_id,archivo):
    actor=actor_personal(db,usuario_id,'trabajadores.crear');actor_personal(db,usuario_id,'cargos.ver')
    layout={'TRABAJADORES':WORKER_HEADERS,'CARGOS':['CARGO','DESCRIPCION'],'INSTRUCCIONES':['CAMPO','OBLIGATORIEDAD','INDICACION']}
    rows=leer_xlsx(archivo,layout=layout,header_row=4,numeric_fields=set())['TRABAJADORES']
    if not rows:raise HTTPException(422,'El archivo no contiene trabajadores para revisar.')
    fingerprint=huella(rows)
    batch=db.scalar(select(ImportacionTrabajadores).where(ImportacionTrabajadores.tenant_id==actor.tenant_id,ImportacionTrabajadores.usuario_id==actor.id,ImportacionTrabajadores.contenido_hash==fingerprint).order_by(ImportacionTrabajadores.creado_en.desc()))
    if batch and (batch.estado=='CONFIRMADO' or batch.vence_en>datetime.now(timezone.utc)):return vista_importacion(db,actor,batch)
    batch=ImportacionTrabajadores(id=str(uuid4()),tenant_id=actor.tenant_id,usuario_id=actor.id,contenido_hash=fingerprint,contenido=rows,resultado=[],estado='VALIDADO',vence_en=datetime.now(timezone.utc)+timedelta(hours=24))
    db.add(batch);db.flush()
    return vista_importacion(db,actor,batch)


def obtener_importacion(db,usuario_id,id,bloquear=False):
    actor=actor_personal(db,usuario_id,'trabajadores.crear')
    stmt=select(ImportacionTrabajadores).where(ImportacionTrabajadores.id==id,ImportacionTrabajadores.tenant_id==actor.tenant_id,ImportacionTrabajadores.usuario_id==actor.id)
    batch=db.scalar(stmt.with_for_update() if bloquear else stmt)
    if not batch:raise HTTPException(404,'Importación no disponible para tu usuario y tenant.')
    if batch.estado!='CONFIRMADO' and batch.vence_en<datetime.now(timezone.utc):raise HTTPException(410,'La validación caducó; sube nuevamente el archivo.')
    return actor,batch


def confirmar_trabajadores(db,usuario_id,id,contenido_hash):
    actor,batch=obtener_importacion(db,usuario_id,id,True)
    if batch.contenido_hash!=contenido_hash or huella(batch.contenido)!=contenido_hash:raise HTTPException(409,'El contenido no coincide con la revisión.')
    if batch.estado=='CONFIRMADO':return vista_importacion(db,actor,batch)
    db.execute(text('SELECT pg_advisory_xact_lock(hashtextextended(:key,0))'),{'key':f'PERSONAL:{actor.tenant_id}'})
    result=validar_trabajadores(db,actor,batch.contenido)
    if result['errores']:raise HTTPException(422,result['errores'])
    out=[]
    for row in result['trabajadores']:
        worker=crear_trabajador(db,TrabajadorCrear(**row['datos']),actor.id) if row['accion']=='CREAR' else None
        out.append(dict(fila=row['fila'],id=worker.id if worker else row['id'],nombre_completo=row['datos']['nombre_completo'],cargo=row['cargo'],accion=row['accion']))
    batch.resultado=out;batch.estado='CONFIRMADO';db.flush()
    registrar_auditoria(db,usuario_id=actor.id,accion='IMPORTAR_TRABAJADORES',entidad='IMPORTACION_TRABAJADORES',detalle=f'Lote {batch.id}; filas {len(out)}')
    return vista_importacion(db,actor,batch)
