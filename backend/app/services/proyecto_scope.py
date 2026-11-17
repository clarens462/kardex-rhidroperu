"""Project resource boundary for authenticated request sessions.

GLOBAL permission grants do not replace ownership/participation. This boundary
protects project-bearing ORM resources, not resources without project ownership.
Raw SQL/offline jobs remain explicit separate review surfaces.
"""
from fastapi import HTTPException
from sqlalchemy import event, inspect, or_, select
from sqlalchemy.orm import Session, with_loader_criteria

from app.database.base import Base
from app.models.proyecto import Proyecto
from app.models.usuario_proyecto import UsuarioProyecto

EMPRESARIAL_ROOTS = ('empresas_gestionadas','almacenes','productos','auditoria','proveedores',
    'areas_requerimiento','requerimientos','ordenes_compra','movimientos_financieros',
    'cargos','trabajadores','tipos_epp','activos_hse','checklists_hse',
    'unidades_medida_tenant','onboarding_inventario')


def proyectos_visibles(tenant_id: int, usuario_id: int, rol: str):
    p = Proyecto.__table__.c
    stmt = select(p.id).where(p.tenant_id == tenant_id)
    if rol != 'ADMIN':
        a = UsuarioProyecto.__table__.c
        stmt = stmt.where(p.id.in_(select(a.proyecto_id).where(
            a.tenant_id == tenant_id, a.usuario_id == usuario_id, a.activo.is_(True))))
    return stmt


def _fronteras(tenant_id: int, usuario_id: int, rol: str):
    """Derive child FK paths from the registered, existing resource model.

    A child must satisfy every protected parent reference (AND); multiple
    references never create an OR-based privilege expansion. No reverse
    ownership is inferred for warehouses/assets/products from an assignment.
    """
    visible = proyectos_visibles(tenant_id, usuario_id, rol)
    models = {mapper.local_table.name: mapper.class_ for mapper in Base.registry.mappers}
    criteria = {'proyectos': Proyecto.__table__.c.id.in_(visible)}
    # MT-02: root company ownership is independent from project participation.
    # Intersect every owned root/FK path, never choose whichever grants more.
    for name in (*EMPRESARIAL_ROOTS,'usuarios'):
        if name in models:
            criteria[name] = models[name].__table__.c.tenant_id == tenant_id
    # Physical lots belong to a company/warehouse, not to the participant set
    # of their origin movement. Filtering that origin would skip older FIFO
    # lots or change the historical maximum used to value returns.
    if 'lotes' in models:
        lot = models['lotes'].__table__.c
        criteria['lotes'] = (lot.almacen_id.in_(select(models['almacenes'].__table__.c.id).where(criteria['almacenes']))
            & lot.producto_id.in_(select(models['productos'].__table__.c.id).where(criteria['productos'])))
    for name, model in models.items():
        if name == 'usuarios_proyectos':
            continue  # Protected administrative service owns participation.
        if 'proyecto_id' in model.__table__.c:
            col = model.__table__.c.proyecto_id
            project_condition = or_(col.is_(None), col.in_(visible)) if col.nullable else col.in_(visible)
            criteria[name] = criteria[name] & project_condition if name in criteria else project_condition
    # MT-07: visiting a child once could omit a second parent discovered later
    # (financial details link both a payment and a quote detail). Resolve every
    # outward ownership path; cycles use only an intrinsic boundary and cannot
    # manufacture privileges. Physical roots stop at company ownership.
    from sqlalchemy import and_
    intrinsic=dict(criteria);memo={}
    terminal={'proyectos','usuarios','almacenes','productos','proveedores','auditoria','areas_requerimiento','lotes'}
    def resolve(name, visiting=frozenset()):
        if name=='usuarios_proyectos' or name not in models:return None
        if name in terminal:return intrinsic.get(name)
        key=(name,visiting)
        if key in memo:return memo[key]
        parts=[intrinsic[name]] if name in intrinsic else []
        for fk in sorted(models[name].__table__.foreign_keys,key=lambda f:(f.parent.name,str(f.column))):
            parent=fk.column.table.name
            condition=intrinsic.get(parent) if parent in visiting or parent==name else resolve(parent,visiting|{name})
            if condition is None:continue
            part=fk.parent.in_(select(fk.column).where(condition))
            parts.append(or_(fk.parent.is_(None),part) if fk.parent.nullable else part)
        memo[key]=and_(*parts) if parts else None
        return memo[key]
    criteria={name:condition for name in models if (condition:=resolve(name)) is not None}
    return models, criteria


def configurar_scope_proyectos(db: Session, usuario, rol: str):
    """Bind once to a fresh authenticated session; never switch its principal."""
    identity = (int(usuario.tenant_id), int(usuario.id), rol)
    if 'project_principal' in db.info:
        if db.info['project_principal'] != identity:
            raise HTTPException(status_code=403, detail='No se puede cambiar el principal de la sesion.')
        handlers=db.info.get('project_scope_handlers')
        if handlers and event.contains(db,'do_orm_execute',handlers[0]) and event.contains(db,'before_flush',handlers[1]):
            return
    models, criteria = _fronteras(*identity)
    if any(inspect(obj).mapper.local_table.name in criteria
           and not (inspect(obj).mapper.local_table.name=='usuarios' and obj.id==identity[1] and obj.tenant_id==identity[0])
           for obj in db.identity_map.values()):
        raise HTTPException(status_code=403, detail='La sesion debe establecer su scope antes de cargar recursos.')
    db.info['project_principal'] = identity
    if db.get_bind().dialect.name == 'postgresql':
        from sqlalchemy import text
        db.execute(text("SELECT set_config('kardex.tenant_id',:tenant,true)"),{'tenant':str(identity[0])})

    def filtrar(execution):
        if execution.is_update and execution.bind_mapper is not None:
            table = execution.bind_mapper.local_table
            if table.name in criteria:
                protected = {fk.parent.key for fk in table.foreign_keys if fk.column.table.name in criteria}
                if 'tenant_id' in table.c:
                    protected.add('tenant_id')
                # Bulk updates bypass before_flush. Existing product bulk writes
                # only change ordinary flags; reference/owner changes must use
                # validated ORM objects. Pin/test this SQLAlchemy values adapter.
                values = getattr(execution.statement, '_values', None) or {}
                changed = {key if isinstance(key, str) else key.key for key in values}
                parameters = execution.parameters or ()
                if isinstance(parameters, dict): parameters = (parameters,)
                changed.update(key for row in parameters for key in row)
                if changed.intersection(protected):
                    raise HTTPException(status_code=403, detail='Las referencias protegidas requieren una escritura validada.')
        if execution.is_select or execution.is_update or execution.is_delete:
            execution.statement = execution.statement.options(*[
                with_loader_criteria(models[name], condition, include_aliases=True)
                for name, condition in criteria.items()])

    def validar_escritura(session, context, instances):
        visible = proyectos_visibles(*identity)
        for obj in session.new.union(session.dirty).union(session.deleted):
            obj_table = inspect(obj).mapper.local_table
            if obj_table.name in EMPRESARIAL_ROOTS:
                state = inspect(obj)
                if state.pending and obj.tenant_id is None:
                    obj.tenant_id = identity[0]
                if obj.tenant_id != identity[0] or (state.persistent and state.attrs.tenant_id.history.has_changes()):
                    raise HTTPException(status_code=403,detail='Recurso fuera de la empresa autorizada.')
            if isinstance(obj, Proyecto):
                state = inspect(obj)
                if obj.tenant_id != identity[0] or (state.persistent and state.attrs.tenant_id.history.has_changes()):
                    raise HTTPException(status_code=403, detail='Propiedad empresarial del proyecto invalida.')
                if state.persistent and session.scalar(select(Proyecto.__table__.c.id).where(
                        Proyecto.__table__.c.id == obj.id, Proyecto.__table__.c.id.in_(visible))) is None:
                    raise HTTPException(status_code=403, detail='Proyecto fuera del alcance autorizado.')
            elif not isinstance(obj, UsuarioProyecto):
                table = inspect(obj).mapper.local_table
                if table.name not in criteria:
                    continue
                for fk in table.foreign_keys:
                    parent = fk.column.table.name
                    if parent not in criteria:
                        continue
                    value = getattr(obj, fk.parent.key)
                    if value is None:
                        continue  # Original database NOT NULL/FKs still apply.
                    pending = [p for p in session.new if inspect(p).mapper.local_table.name == parent
                               and getattr(p, fk.column.key) == value]
                    if pending:
                        # Every pending protected parent is itself checked by
                        # this same flush; never infer access from an FK alone.
                        if parent == 'proyectos' and identity[2] != 'ADMIN':
                            raise HTTPException(status_code=403, detail='Proyecto fuera del alcance autorizado.')
                        continue
                    condition = criteria[parent]
                    if table.name == 'lotes' and fk.parent.key == 'movimiento_detalle_origen_id':
                        # Provenance must be own-company even when its original
                        # project is not assigned to the destination operator.
                        movement = models['movimientos'].__table__.c
                        condition = models[parent].__table__.c.movimiento_id.in_(
                            select(movement.id).where(movement.almacen_id.in_(
                                select(models['almacenes'].__table__.c.id).where(criteria['almacenes']))))
                    allowed = select(fk.column).where(fk.column == value, condition)
                    if session.scalar(allowed) is None:
                        raise HTTPException(status_code=403, detail='Referencia fuera del alcance de proyectos autorizado.')

    event.listen(db, 'do_orm_execute', filtrar)
    event.listen(db, 'before_flush', validar_escritura)
    db.info['project_scope_handlers']=(filtrar,validar_escritura)


def obtener_proyecto_autorizado(db: Session, usuario, rol: str, proyecto_id: int, *, bloquear=False):
    stmt = select(Proyecto).where(Proyecto.id == proyecto_id,
        Proyecto.id.in_(proyectos_visibles(usuario.tenant_id, usuario.id, rol)))
    if bloquear:
        stmt = stmt.with_for_update()
    project = db.scalar(stmt)
    if project is None:
        raise HTTPException(status_code=404, detail='Proyecto no encontrado.')
    return project


# Enable only tested vertical endpoints, and only with independent module
# entitlement AND operation capability. New companies inherit neither.
MT02_WAREHOUSE_ENDPOINTS = {
    ('app.api.stock','listar_almacenes_stock'):'stock.ver',
    ('app.api.stock','listar_stock'):'stock.ver',
    ('app.api.stock','obtener_stock'):'stock.ver',
    ('app.api.stock','actualizar_stock_minimo'):'stock.minimo.editar',
    ('app.api.compras','listar_almacenes_compra'):'catalogos.almacenes.ver',
    ('app.api.compras','listar_unidades_compra'):'catalogos.unidades.ver',
    ('app.api.compras','listar_productos_compra'):'compras.catalogos.productos.ver',
    ('app.api.compras','crear_producto_catalogo_compra'):'catalogos.productos.crear',
    ('app.api.compras','listar_proveedores_compra'):'cotizaciones.catalogos.proveedores.ver',
    ('app.api.compras','crear_proveedor_catalogo_compra'):'catalogos.proveedores.crear',
    ('app.api.compras','listar_historial_compras'):'historial.ver',
    ('app.api.compras','consultar_detalle_historial_compra'):'historial.ver',
    ('app.api.compras','crear_compra'):'compras.crear',
    ('app.api.compras','simular_compra'):'compras.simular',
    ('app.api.documentos_compra','consultar_documentos_compra'):'movimientos.documentos.ver',
    ('app.api.documentos_compra','subir_documento'):'movimientos.documentos.crear',
    ('app.api.documentos_compra','obtener_archivo_documento'):'documentos.archivo.ver',
    ('app.api.entregas','simular_entrega'):'movimientos.entregas.simular',
    ('app.api.entregas','crear_entrega'):'movimientos.entregas.crear',
    ('app.api.entregas','anular_entrega_registrada'):'movimientos.anular',
    ('app.api.devoluciones','simular_devolucion'):'devoluciones.simular',
    ('app.api.devoluciones','crear_devolucion'):'devoluciones.crear',
}


MT07_PURCHASING_ENDPOINTS = {
    ('app.api.compras', 'crear_compra_desde_cotizacion_pagada'):'compras.crear',
    ('app.api.compras', 'crear_compra_desde_pago_oc'):'compras.crear',
    ('app.api.cotizaciones', 'aprobar_para_pago'):'cotizaciones.aprobar_pago',
    ('app.api.cotizaciones', 'consultar_cotizacion'):'cotizaciones.ver',
    ('app.api.cotizaciones', 'crear_proveedor'):'cotizaciones.catalogos.proveedores.crear',
    ('app.api.cotizaciones', 'enviar_revision'):'requerimientos.cotizaciones.enviar_revision',
    ('app.api.cotizaciones', 'listar_cotizaciones'):'requerimientos.cotizaciones.ver',
    ('app.api.cotizaciones', 'listar_proveedores'):'cotizaciones.catalogos.proveedores.ver',
    ('app.api.cotizaciones', 'registrar_cotizacion'):'requerimientos.cotizaciones.crear',
    ('app.api.cotizaciones', 'subir_archivo'):'cotizaciones.archivo.crear',
    ('app.api.cotizaciones', 'ver_archivo'):'cotizaciones.archivo.ver',
    ('app.api.movimientos_financieros', 'consultar_movimiento'):'contabilidad.movimientos.ver',
    ('app.api.movimientos_financieros', 'consultar_pago_cotizacion'):'cotizaciones.pago.ver',
    ('app.api.movimientos_financieros', 'consultar_saldos'):'contabilidad.movimientos.saldos.ver',
    ('app.api.movimientos_financieros', 'listar_movimientos'):'contabilidad.movimientos.ver',
    ('app.api.movimientos_financieros', 'pagar_cotizacion'):'cotizaciones.pago.crear',
    ('app.api.movimientos_financieros', 'registrar_movimiento'):'contabilidad.movimientos.crear',
    ('app.api.movimientos_financieros', 'subir_evidencia'):'contabilidad.movimientos.evidencia.crear',
    ('app.api.movimientos_financieros', 'ver_evidencia'):'contabilidad.movimientos.evidencia.ver',
    ('app.api.ordenes_compra', 'aprobar_oc'):'ordenes_compra.aprobar',
    ('app.api.ordenes_compra', 'consultar_orden_compra'):'ordenes_compra.ver',
    ('app.api.ordenes_compra', 'crear_nueva_version_oc'):'ordenes_compra.nueva_version',
    ('app.api.ordenes_compra', 'crear_orden_compra'):'cotizaciones.orden_compra.crear',
    ('app.api.ordenes_compra', 'empresas_compradoras'):'cotizaciones.orden_compra.crear',
    ('app.api.ordenes_compra', 'descargar_pdf_orden_compra'):'ordenes_compra.pdf.ver',
    ('app.api.ordenes_compra', 'enviar_oc_aprobacion'):'ordenes_compra.enviar_aprobacion',
    ('app.api.ordenes_compra', 'enviar_oc_proveedor'):'ordenes_compra.enviar_proveedor',
    ('app.api.ordenes_compra', 'registrar_aceptacion_oc'):'ordenes_compra.aprobar',
    ('app.api.ordenes_compra', 'aceptacion_interna_disponible'):'ordenes_compra.ver',
    ('app.api.ordenes_compra', 'listar_ordenes_compra'):'cotizaciones.ordenes_compra.ver',
    ('app.api.pagos_orden_compra', 'consultar_pagos_orden_compra'):'ordenes_compra.pagos.ver',
    ('app.api.pagos_orden_compra', 'pagar_orden_compra'):'ordenes_compra.pagos.crear',
    ('app.api.portal_proveedor', 'consultar_mi_orden'):'__supplier_portal__',
    ('app.api.portal_proveedor', 'listar_mis_ordenes'):'__supplier_portal__',
    ('app.api.portal_proveedor', 'marcar_mi_orden_vista'):'__supplier_portal__',
    ('app.api.portal_proveedor', 'responder_mi_orden'):'__supplier_portal__',
    ('app.api.portal_proveedor', 'ver_pdf_mi_orden'):'__supplier_portal__',
}
MT02_WAREHOUSE_ENDPOINTS.update(MT07_PURCHASING_ENDPOINTS)


MT08_INVENTORY_ENDPOINTS = {
    ('app.api.ajustes', 'crear_ajuste_negativo'):'negativos.crear',
    ('app.api.ajustes', 'crear_ajuste_positivo'):'positivos.crear',
    ('app.api.ajustes', 'simular_ajuste_negativo'):'negativos.simular',
    ('app.api.ajustes', 'simular_ajuste_positivo'):'positivos.simular',
    ('app.api.inventarios_fisicos', 'analizar_inventario'):'inventarios_fisicos.analizar',
    ('app.api.inventarios_fisicos', 'cancelar_inventario'):'inventarios_fisicos.cancelar',
    ('app.api.inventarios_fisicos', 'cerrar_inventario'):'inventarios_fisicos.cerrar',
    ('app.api.inventarios_fisicos', 'crear_inventario'):'inventarios_fisicos.crear',
    ('app.api.inventarios_fisicos', 'guardar_conteos'):'inventarios_fisicos.conteos.editar',
    ('app.api.inventarios_fisicos', 'iniciar_inventario'):'inventarios_fisicos.iniciar',
    ('app.api.inventarios_fisicos', 'listar_inventarios'):'inventarios_fisicos.ver',
    ('app.api.inventarios_fisicos', 'obtener_inventario'):'inventarios_fisicos.ver',
    ('app.api.inventarios_fisicos', 'simular_cierre_inventario'):'inventarios_fisicos.cerrar.simular',
    ('app.api.inventarios_fisicos', 'volver_conteo'):'inventarios_fisicos.volver_conteo',
}
MT02_WAREHOUSE_ENDPOINTS.update(MT08_INVENTORY_ENDPOINTS)


MT09_REQUISITION_ENDPOINTS = {
    ('app.api.requerimientos', 'consultar_catalogos'):'catalogos.ver',
    ('app.api.requerimientos', 'consultar_productos_catalogo'):'catalogos.productos.ver',
    ('app.api.requerimientos', 'registrar_requerimiento'):'requerimientos.crear',
    ('app.api.requerimientos', 'consultar_requerimientos'):'requerimientos.ver',
    ('app.api.requerimientos', 'consultar_requerimiento'):'requerimientos.ver',
    ('app.api.requerimientos', 'enviar'):'requerimientos.enviar',
}
MT02_WAREHOUSE_ENDPOINTS.update(MT09_REQUISITION_ENDPOINTS)

# MT-10-S02: only the verified personnel/matrix/EPP catalogue vertical.
MT10_S02_ENDPOINTS = {('app.api.maestros_epp', 'consultar_productos_epp'): 'productos.ver', ('app.api.maestros_epp', 'consultar_tipos_epp'): 'tipos.ver', ('app.api.maestros_epp', 'modificar_producto_epp'): 'productos.editar', ('app.api.maestros_epp', 'modificar_tipo_epp'): 'tipos.editar', ('app.api.maestros_epp', 'registrar_producto_epp'): 'productos.crear', ('app.api.maestros_epp', 'registrar_tipo_epp'): 'tipos.crear', ('app.api.personal_matriz_epp', 'consultar_cargos'): 'cargos.ver', ('app.api.personal_matriz_epp', 'consultar_matrices'): 'matrices.ver', ('app.api.personal_matriz_epp', 'consultar_trabajadores'): 'trabajadores.ver', ('app.api.personal_matriz_epp', 'modificar_cargo'): 'cargos.editar', ('app.api.personal_matriz_epp', 'modificar_detalle_matriz'): 'matrices.detalles.editar', ('app.api.personal_matriz_epp', 'modificar_matriz'): 'matrices.editar', ('app.api.personal_matriz_epp', 'modificar_trabajador'): 'trabajadores.editar', ('app.api.personal_matriz_epp', 'registrar_cargo'): 'cargos.crear', ('app.api.personal_matriz_epp', 'registrar_detalle_matriz'): 'matrices.detalles.crear', ('app.api.personal_matriz_epp', 'registrar_matriz'): 'matrices.crear', ('app.api.personal_matriz_epp', 'registrar_trabajador'): 'trabajadores.crear'}
MT02_WAREHOUSE_ENDPOINTS.update(MT10_S02_ENDPOINTS)

# MT-10-S03 bounded assets, assignments and checklist templates.
MT10_S03_ENDPOINTS = {('app.api.activos_hse', 'consultar_activos_hse'): 'activos.ver', ('app.api.activos_hse', 'registrar_activo_hse'): 'activos.crear', ('app.api.activos_hse', 'consultar_activo_hse'): 'activos.ver', ('app.api.activos_hse', 'modificar_activo_hse'): 'activos.editar', ('app.api.activos_hse', 'asignar_o_trasladar_activo'): 'activos.asignaciones.crear', ('app.api.activos_hse', 'cerrar_asignacion'): 'activos.cerrar_asignacion', ('app.api.activos_hse', 'consultar_historial_activo'): 'activos.historial.ver', ('app.api.checklists_hse', 'consultar_checklists'): 'checklists.ver', ('app.api.checklists_hse', 'registrar_checklist'): 'checklists.crear', ('app.api.checklists_hse', 'consultar_checklist'): 'checklists.ver', ('app.api.checklists_hse', 'modificar_checklist'): 'checklists.editar', ('app.api.checklists_hse', 'registrar_item'): 'checklists.items.crear', ('app.api.checklists_hse', 'modificar_item'): 'items.editar'}
MT02_WAREHOUSE_ENDPOINTS.update(MT10_S03_ENDPOINTS)

MT10_S04_ENDPOINTS = {('app.api.inspecciones_hse', 'crear_inspeccion'): 'inspecciones.crear', ('app.api.inspecciones_hse', 'consultar_inspeccion'): 'inspecciones.ver', ('app.api.inspecciones_hse', 'consultar_inspecciones_activo'): 'activos.inspecciones.ver', ('app.api.reposiciones_hse', 'crear_reposicion_hse'): 'reposiciones.crear', ('app.api.reposiciones_hse', 'consultar_estado_reposicion'): 'detalles.ver'}
MT02_WAREHOUSE_ENDPOINTS.update(MT10_S04_ENDPOINTS)

MT10_S05_ENDPOINTS = {('app.api.maar', 'consultar_maars'): 'maar.ver', ('app.api.maar', 'registrar_maar'): 'maar.crear', ('app.api.maar', 'consultar_maar'): 'maar.ver', ('app.api.maar', 'registrar_seguimiento'): 'maar.seguimientos.crear', ('app.api.maar', 'consultar_seguimientos'): 'maar.seguimientos.ver', ('app.api.maar', 'cerrar_reporte_maar'): 'maar.cerrar', ('app.api.maar', 'anular_reporte_maar'): 'maar.anular', ('app.api.evidencias_maar', 'subir_evidencia_maar'): 'maar.evidencias.crear', ('app.api.evidencias_maar', 'consultar_evidencias_maar'): 'maar.evidencias.ver', ('app.api.evidencias_maar', 'obtener_archivo_evidencia'): 'maar.evidencias.archivo.ver'}
MT02_WAREHOUSE_ENDPOINTS.update(MT10_S05_ENDPOINTS)

MT10_S06_ENDPOINTS = {('app.api.epp', 'crear_entrega_epp'): 'entregas.crear', ('app.api.epp', 'obtener_historial_epp'): 'trabajadores.historial.ver', ('app.api.epp', 'obtener_dotacion_epp'): 'trabajadores.dotacion.ver'}
MT10_S06_ENDPOINTS.update({('app.api.epp', 'consultar_devoluciones_epp'): 'trabajadores.historial.ver',
    ('app.api.epp', 'registrar_devolucion_epp'): 'entregas.crear',
    ('app.api.epp', 'inspeccionar_devolucion_epp'): 'inspecciones.crear',
    ('app.api.epp', 'configurar_reutilizacion_epp'): 'productos.editar',
    ('app.api.epp', 'anular_devolucion_epp'): 'movimientos.anular',
    ('app.api.epp', 'reincorporar_devolucion_epp'): 'reposiciones.crear'})
MT02_WAREHOUSE_ENDPOINTS.update(MT10_S06_ENDPOINTS)


MT11_INTERNAL_ENDPOINTS = {
    ('app.api.movimientos', 'listar_movimientos'): 'movimientos.ver',
    ('app.api.movimientos', 'listar_proveedores_movimiento'): 'inventario.catalogos.ver',
    ('app.api.movimientos', 'obtener_movimiento'): 'movimientos.ver',
    ('app.api.reportes', 'obtener_catalogos_reporte'): 'inventario.catalogos.ver',
    ('app.api.reportes', 'obtener_reporte_inventario'): 'inventario.ver',
    ('app.api.integridad', 'comprobar_integridad'): '__integrity_role__',
    ('app.api.control_documentario', 'consultar_control_documentario'): 'movimientos.documentos.ver',
    ('app.api.control_documentario', 'revisar_documentacion'): 'movimientos.revision.editar',
    ('app.api.auditoria', 'listar_auditoria'): 'auditoria.ver',
    ('app.api.anulaciones', 'anular_movimiento_api'): 'movimientos.anular',
}
MT02_WAREHOUSE_ENDPOINTS.update(MT11_INTERNAL_ENDPOINTS)

# Core project administration already has its independent V121 capability and
# ownership contract; it does not depend on the Warehouse module entitlement.
CORE_SERVICE_CAPABILITIES = {'empresas.crear', 'empresas.editar', 'empresas.estado.editar', 'proyectos.crear', 'proyectos.editar', 'proyectos.estado.editar',
                             'proyectos.asignaciones.gestionar'}


# Datos anteriores a los módulos por organización: la migración lo habilita una vez a la organización histórica.
MODULO_OPERACION_HISTORICA = 'operacion_historica'
# Cada módulo es independiente: habilitar uno no abre otro. Los permisos y el objeto se siguen comprobando en cada ruta.
MODULOS_POR_API = {'app.api.gre': 'gre', 'app.api.gre_configuracion': 'gre', 'app.api.adjuntos_operativos': 'adjuntos'}
MODULOS_POR_ENDPOINT = {('app.api.inventarios_fisicos', 'capacidades_inventario'): 'inventario_fisico'}
MODULO_POR_PERMISO = (('gre.', 'gre'), ('transporte.', 'gre'))


def modulo_habilitado(db, tenant_id, codigo):
    from sqlalchemy import text
    return db.execute(text('''SELECT EXISTS(SELECT 1 FROM tenant_modulos tm JOIN modulos m ON m.id=tm.modulo_id
        WHERE tm.tenant_id=:tenant AND tm.habilitado AND m.activo AND m.codigo=:codigo)'''),{'tenant':tenant_id,'codigo':codigo}).scalar_one() is True


def modulo_empresarial_habilitado(db, tenant_id):
    return modulo_habilitado(db, tenant_id, 'warehouse')


MODULO_SEPARACION = 'modulos_separados'


def modulo_contratado(db, tenant_id, codigo):
    # Una organización anterior a la separación mantiene estas secciones bajo su módulo de almacén.
    if modulo_habilitado(db, tenant_id, codigo):
        return True
    return not modulo_habilitado(db, tenant_id, MODULO_SEPARACION) and modulo_empresarial_habilitado(db, tenant_id)


def _seccion_endpoint(clave, code):
    if code == '__supplier_portal__':
        return 'portal_proveedores'
    if clave in MT08_INVENTORY_ENDPOINTS:
        return 'inventario_fisico'
    if clave in MT10_S02_ENDPOINTS or clave in MT10_S03_ENDPOINTS or clave in MT10_S04_ENDPOINTS or clave in MT10_S05_ENDPOINTS or clave in MT10_S06_ENDPOINTS:
        return 'hse'
    return None


def _seccion_permiso(permiso):
    if permiso == '__supplier_portal__':
        return 'portal_proveedores'
    # Solo los permisos exclusivos de la sección: los compartidos con almacén siguen bajo almacén.
    fuera = {v for k, v in MT02_WAREHOUSE_ENDPOINTS.items() if _seccion_endpoint(k, v) is None}
    for k, v in MT02_WAREHOUSE_ENDPOINTS.items():
        s = _seccion_endpoint(k, v)
        if v == permiso and s and permiso not in fuera:
            return s
    return None


def motivo_bloqueo_endpoint(db, usuario, endpoint):
    """Causa real de la denegación de endpoint_empresarial_habilitado. Solo cambia el texto del 403; no concede nada ni revela datos."""
    if not modulo_empresarial_habilitado(db, usuario.tenant_id):
        return 'El modulo requiere aislamiento empresarial antes de habilitarse para esta empresa.'
    nombre = (getattr(endpoint, '__module__', ''), getattr(endpoint, '__name__', ''))
    code = MT02_WAREHOUSE_ENDPOINTS.get(nombre)
    seccion = _seccion_endpoint(nombre, code) if code else None
    if code == 'stock.ver' and not (seccion and not modulo_contratado(db, usuario.tenant_id, seccion)):
        return 'No tienes permiso para consultar el stock de ningún almacén. Un administrador puede otorgártelo.'
    return 'Tu organización no tiene habilitado este módulo o tu usuario no tiene acceso. Consulta con un administrador.'


def endpoint_empresarial_habilitado(db, usuario, endpoint):
    from sqlalchemy import text
    from app.services.permission import almacenes_lectura_stock, contexto_permiso_catalogo, tiene_permiso
    nombre = (getattr(endpoint, '__module__', ''), getattr(endpoint, '__name__', ''))
    propio = MODULOS_POR_API.get(nombre[0]) or MODULOS_POR_ENDPOINT.get(nombre)
    if propio:
        # La ruta o su servicio comprueban después el permiso exacto y la pertenencia del recurso.
        return modulo_habilitado(db, usuario.tenant_id, propio)
    if getattr(endpoint, '__module__', '') in {'app.api.almacenes', 'app.api.configuracion_integrada', 'app.api.gre_externa', 'app.api.gre_simulada', 'app.api.maestros_gre', 'app.api.areas_organizacionales', 'app.api.politica_aprobacion'}:
        # Each handler independently checks the exact capability and resource (UAT-004 also requires the authorized trial instance; UAT-005 master data uses existing master permissions; UAT-007 policy requires ADMIN + tenant.perfil.editar; UAT-010 areas require areas.ver, or ADMIN + areas.gestionar to write).
        return modulo_empresarial_habilitado(db, usuario.tenant_id)
    if getattr(endpoint, '__module__', '') == 'app.api.onboarding_productos':
        from app.services.onboarding_autorizacion import permitido
        return modulo_empresarial_habilitado(db, usuario.tenant_id) and permitido(db, usuario, 'onboarding.ver')
    code = MT02_WAREHOUSE_ENDPOINTS.get((getattr(endpoint,'__module__',''),getattr(endpoint,'__name__','')))
    if code is None:
        return False
    seccion = _seccion_endpoint(nombre, code)
    if seccion and not modulo_contratado(db, usuario.tenant_id, seccion):
        return False
    enabled = modulo_empresarial_habilitado(db,usuario.tenant_id)
    if code == 'stock.ver':
        return enabled is True and bool(almacenes_lectura_stock(db, usuario))
    if code=='__supplier_portal__':
        from app.services.permission import resolver_rol_efectivo
        return enabled is True and resolver_rol_efectivo(db,usuario)=='PROVEEDOR'
    if code=='__integrity_role__':
        from app.services.permission import resolver_rol_efectivo
        return enabled is True and resolver_rol_efectivo(db,usuario) in {'ADMIN','ALMACEN'}
    return enabled is True and tiene_permiso(db,usuario,code,**contexto_permiso_catalogo(db,usuario,code))


def contexto_operativo_verificado(db, usuario_id: int, usuario_rol: str | None = None, *, permiso_codigo: str | None = None, recurso_tipo=None, recurso_clave=None, resolver_tenant_recurso=None):
    """Bind direct services; retain queued operation attribution within company.

    A bound processor may apply an earlier actor's operation using that actor's
    canonical business role, without rewriting attribution. Both identities
    must be valid and belong to the same company; no processor-role fallback.
    """
    from app.models.usuario import Usuario
    from app.services.permission import resolver_rol_efectivo
    principal=db.info.get('project_principal')
    if usuario_id is None:
        raise HTTPException(status_code=403,detail='Actor operativo no valido.')
    actor=db.get(Usuario,usuario_id,populate_existing=True)
    if actor is None:
        raise HTTPException(status_code=403,detail='Actor operativo no valido.')
    try:
        actor_role=resolver_rol_efectivo(db,actor)
        if usuario_rol is not None and actor_role!=usuario_rol.strip().upper():raise ValueError('ROLE_MISMATCH')
        if principal is None:
            configurar_scope_proyectos(db,actor,actor_role)
        else:
            processor=db.get(Usuario,principal[1],populate_existing=True)
            role=resolver_rol_efectivo(db,processor)
            if actor.tenant_id!=principal[0] or role!=principal[2]:
                raise ValueError('OPERATION_CONTEXT_MISMATCH')
            configurar_scope_proyectos(db,processor,role)
    except ValueError:
        raise HTTPException(status_code=403,detail='Contexto operativo empresarial invalido.')
    if permiso_codigo is not None:
        from app.services.permission import contexto_permiso_catalogo, tiene_permiso
        from sqlalchemy import text
        historica=modulo_habilitado(db,actor.tenant_id,MODULO_OPERACION_HISTORICA)
        modulo_propio=next((m for p,m in MODULO_POR_PERMISO if permiso_codigo.startswith(p)),None)
        # The approved supplier portal's capability remains its explicit
        # canonical role contract, not an invented catalogue permission/grant.
        contexto = (contexto_permiso_catalogo(db,actor,permiso_codigo)
                    if recurso_tipo is None and recurso_clave is None and resolver_tenant_recurso is None
                    else dict(recurso_tipo=recurso_tipo,recurso_clave=recurso_clave,
                              resolver_tenant_recurso=resolver_tenant_recurso))
        from app.services.autorizacion_v2 import decidir
        decision_v2 = None if permiso_codigo=='__supplier_portal__' else decidir(db,actor,permiso_codigo)
        allowed = actor_role=='PROVEEDOR' if permiso_codigo=='__supplier_portal__' else (
            actor_role!='PROVEEDOR' and (decision_v2 if decision_v2 is not None else tiene_permiso(db,actor,permiso_codigo,
                **contexto)))
        if (not allowed
            or (not historica and permiso_codigo not in CORE_SERVICE_CAPABILITIES and not (modulo_habilitado(db,actor.tenant_id,modulo_propio) if modulo_propio else (permiso_codigo in set(MT02_WAREHOUSE_ENDPOINTS.values())
                and modulo_empresarial_habilitado(db,actor.tenant_id)
                and (_seccion_permiso(permiso_codigo) is None or modulo_contratado(db,actor.tenant_id,_seccion_permiso(permiso_codigo))))))):
            raise HTTPException(status_code=403,detail='No tiene permisos para esta operacion interna.')
    return actor


def contexto_sesion_verificado(db, usuario_rol: str | None = None, *, permiso_codigo: str | None = None):
    """Read services cannot manufacture a company from a client role/ID."""
    principal=db.info.get('project_principal')
    if principal is None:
        raise HTTPException(status_code=403,detail='Contexto empresarial verificado requerido.')
    return contexto_operativo_verificado(db,principal[1],usuario_rol,permiso_codigo=permiso_codigo)


GRE_CONTEXTO_PERMISOS = ('gre.preparar', 'gre.ver')


def configurar_contexto_gre(db, usuario_id: int, guia_id: int, *, permiso_codigo: str):
    """GRE outbox scope (kardex.gre5e_tenant/empresa) for ONE verified backend transaction; the only GRE context writer.

    Identity comes from the database (verified principal), never from headers, payload or token claims. The guide must
    belong to the actor's company, its issuing company must be active, of that company and with the remitente RUC.
    The scope is transaction-local (set_config(..., true)): it vanishes on COMMIT/ROLLBACK, so pooled connections
    never carry it over, and a transaction can never switch to another company. Worker logins are not affected: their
    isolation is the PostgreSQL login itself (gre5e_worker_scope).
    """
    from sqlalchemy import text
    from app.services.gre import permitido
    from app.services.gre_catalogos import ruc_valido
    if permiso_codigo not in GRE_CONTEXTO_PERMISOS or type(guia_id) is not int or guia_id <= 0:
        raise HTTPException(status_code=403, detail='Contexto GRE no permitido.')
    if db.get_bind().dialect.name != 'postgresql' or not db.in_transaction():
        raise HTTPException(status_code=403, detail='Contexto GRE requiere una transaccion PostgreSQL activa.')
    actor = contexto_operativo_verificado(db, usuario_id)
    if not permitido(db, actor, permiso_codigo):
        raise HTTPException(status_code=403, detail='No tienes permiso para esta operación de guías o transporte.')
    guia = db.execute(text("""SELECT g.empresa_id, g.destinatario->'remitente'->>'ruc' FROM guias_remision g
        WHERE g.id=:guia AND g.tenant_id=:tenant FOR SHARE"""), {'guia': guia_id, 'tenant': actor.tenant_id}).first()
    if guia is None:
        raise HTTPException(status_code=404, detail='Guía no encontrada.')
    empresa = db.execute(text('SELECT id, ruc FROM empresas_gestionadas WHERE id=:empresa AND tenant_id=:tenant AND activo FOR SHARE'),
                         {'empresa': guia[0], 'tenant': actor.tenant_id}).first()
    if empresa is None or not empresa[1] or not ruc_valido(empresa[1]) or empresa[1] != guia[1]:
        raise HTTPException(status_code=409, detail='La empresa remitente de la guía no está activa o su RUC no coincide.')
    contexto = dict(tenant_id=int(actor.tenant_id), empresa_id=int(empresa[0]), ruc=empresa[1], guia_id=guia_id, actor_id=int(actor.id))
    vigente = db.info.get('gre_contexto')
    if vigente is not None and vigente[0] is db.get_transaction() and (vigente[1]['tenant_id'], vigente[1]['empresa_id']) != (contexto['tenant_id'], contexto['empresa_id']):
        raise HTTPException(status_code=403, detail='No se puede cambiar el contexto GRE de la transacción.')
    if not db.info.get('gre_contexto_limpieza'):
        def limpiar(session, transaction):
            if transaction.parent is None:
                session.info.pop('gre_contexto', None)
        event.listen(db, 'after_transaction_end', limpiar)
        db.info['gre_contexto_limpieza'] = True
    db.execute(text("SELECT set_config('kardex.gre5e_tenant',:tenant,true), set_config('kardex.gre5e_empresa',:empresa,true)"),
               {'tenant': str(contexto['tenant_id']), 'empresa': str(contexto['empresa_id'])})
    db.info['gre_contexto'] = (db.get_transaction(), contexto)
    return contexto
