"""Client B without supplier portal: six-role equivalence and physical 4+2 UI receipt."""
import json,secrets,uuid
from decimal import Decimal
from partial_browser_v10 import run as browser

def run(a9,out,client=None):
    if client is None:
        return run(a9,out,'a') + run(a9,out,'b')
    checks=[];roles=[];c=a9.Cliente(client)
    def data(r):assert r.status_code in (200,201),(r.status_code,r.text[:500]);return r.json()
    def check(name,value):checks.append(dict(name=name,passed=bool(value)));print('PASS' if value else 'FAIL',name,flush=True);assert value,name
    try:
        c.arrancar();h=a9.entrar(c.api,c.cfg['administrador']['usuario'],c.leer('admin.txt'));company=next(x for x in data(h.get('/api/empresas-gestionadas')) if x['tipo']=='PRINCIPAL');project=data(h.get('/api/proyectos'))[0];warehouse=next(x['codigo'] for x in c.cfg['almacenes'] if x['rol_operativo']=='PRINCIPAL');area=c.cfg['areas_requerimiento'][0]['codigo']
        area='CIERRE_PARCIAL';configured=data(h.post('/api/almacenes/areas-requerimiento',dict(codigo=area,nombre='Área sintética de recepción física')));wid=int(c.q(f"SELECT id FROM almacenes WHERE codigo='{warehouse}'"));data(h.put(f"/api/almacenes/areas-requerimiento/{configured['id']}/almacenes/{wid}",dict(activo=True,catalogo_abierto=True)))
        product=data(h.post('/api/compras/catalogos/productos',dict(codigo='UI-FINAL-PARCIAL-6',descripcion='Material sintético para recepción parcial',unidad='UND')))['id'];base='2099500000';ruc=next(base+str(i) for i in range(10) if c.q(f"SELECT kardex_ruc_valido('{base}{i}')")=='t');provider=data(h.post('/api/compras/catalogos/proveedores',dict(razon_social='Proveedor parcial final sintético',ruc=ruc)))
        req=data(h.post('/api/requerimientos',dict(area_codigo=area,almacen_codigo=warehouse,fecha=a9.HOY,proyecto_id=project['id'],detalles=[dict(producto_id=product,cantidad=6)])));data(h.post(f"/api/requerimientos/{req['id']}/enviar",{}));quote=data(h.post(f"/api/requerimientos/{req['id']}/cotizaciones",dict(proveedor_id=provider['id'],numero='PARCIAL-UI-FINAL-6',fecha=a9.HOY,detalles=[dict(requerimiento_detalle_id=req['detalles'][0]['id'],cantidad=6,precio_unitario=4)])));data(h.multipart(f"/api/cotizaciones/{quote['id']}/archivo",{}));data(h.post(f"/api/requerimientos/{req['id']}/cotizaciones/enviar-revision",{}));data(h.post(f"/api/cotizaciones/{quote['id']}/aprobar-pago",{}));qd=quote['detalles'][0]['id']
        order=data(h.post(f"/api/cotizaciones/{quote['id']}/orden-compra",dict(empresa_compradora_id=company['id'],fecha_emision=a9.HOY,igv_porcentaje=18,datos_pdf={},detalles=[dict(cotizacion_detalle_id=qd,cantidad=6)])))
        for action in ('enviar-aprobacion','aprobar','enviar-proveedor'):data(h.post(f"/api/ordenes-compra/{order['id']}/{action}",{}))
        org=int(c.q('SELECT min(id) FROM areas_organizacionales'));pw=secrets.token_urlsafe(24)
        if 'portal_proveedores' in c.cfg['modulos']:
            contact=data(h.post('/api/usuarios',dict(username='prov.ui.final',nombre='Proveedor ensayo final',password=pw,rol='PROVEEDOR',area_organizacional_id=org,proveedor_id=provider['id'])));data(h.put(f"/api/proyectos/{project['id']}/usuarios/{contact['id']}",dict(activo=True)));hp=a9.entrar(c.api,'prov.ui.final',pw);data(hp.post(f"/api/proveedor/ordenes-compra/{order['id']}/responder",dict(accion='ACEPTAR',comentario='Aceptación sintética en portal contratado')))
        else:
            data(h.post(f"/api/ordenes-compra/{order['id']}/registrar-aceptacion",dict(comentario='Constancia sintética de aceptación del proveedor sin portal')))
        pay=data(h.multipart(f"/api/ordenes-compra/{order['id']}/pagos",dict(fecha=a9.HOY,medio_pago='SINTETICO',numero_operacion='PAGO-UNICO-FINAL-6',detalles_json=json.dumps([dict(cotizacion_detalle_id=qd,cantidad=6)]))))['movimiento'];summary=data(h.get(f"/api/ordenes-compra/{order['id']}/pagos"));line=summary['pagos'][0]['detalles_pagados'][0];org=int(c.q('SELECT min(id) FROM areas_organizacionales'));pw=secrets.token_urlsafe(24)
        stock=lambda:Decimal(c.q(f'SELECT coalesce(sum(cantidad),0) FROM stock_almacen WHERE producto_id={product}'))
        for role in ('ADMIN','ALMACEN','HSE','CONTABILIDAD','CONSULTA','PROVEEDOR'):
            name='cierre.final.'+role.lower();payload=dict(username=name,nombre='Ensayo seis roles '+role,password=pw,rol=role,area_organizacional_id=org)
            if role=='PROVEEDOR':payload['proveedor_id']=provider['id']
            user=data(h.post('/api/usuarios',payload));data(h.put(f"/api/proyectos/{project['id']}/usuarios/{user['id']}",dict(activo=True)));hr=a9.entrar(c.api,name,pw)
            legacy=hr.post(f"/api/compras/desde-pago/{pay['id']}",dict(fecha=a9.HOY));partial=hr.post(f"/api/compras/desde-pago/{pay['id']}",dict(fecha=a9.HOY,tipo_documento='FACTURA',numero_documento='VALIDACION-ROL',clave_idempotencia=str(uuid.uuid4()),detalles=[dict(pago_detalle_id=line['id'],cantidad=7)]))
            roles.append(dict(role=role,legacy=legacy.status_code,partial=partial.status_code));check('six_role_equivalence_'+role,legacy.status_code in (400,403,404) and partial.status_code in (403,404,422) and (legacy.status_code==403)==(partial.status_code==403))
            if role in ('HSE','CONTABILIDAD','CONSULTA','PROVEEDOR'):check('unauthorized_primary_receipt_'+role,partial.status_code==403)
        check('negative_roles_do_not_change_stock',stock()==0)
        if 'inventario_fisico' in c.cfg['modulos']:
            counted=data(h.post('/api/compras/catalogos/productos',dict(codigo='CONTEO-FIXTURE',descripcion='Unidad sintética para fotografía de inventario',unidad='UND')))
            data(h.post('/api/compras',dict(fecha=a9.HOY,proveedor_id=provider['id'],almacen_codigo=warehouse,tipo_documento='FACTURA',numero_documento='CONTEO-FIXTURE',detalles=[dict(producto_id=counted['id'],cantidad=1,costo_unitario=1)])))
        for field,altered in ([('cantidad','3'),('costo_unitario','999')] if 'inventario_fisico' in c.cfg['modulos'] else []):
            inv=data(h.post('/api/inventarios-fisicos',dict(almacen_codigo=warehouse,fecha_ajuste=a9.HOY,responsable_nombre='Ensayo de integridad de cola')));data(h.post(f"/api/inventarios-fisicos/{inv['id']}/iniciar",{}))
            queued=data(h.post(f"/api/compras/desde-pago/{pay['id']}",dict(fecha=a9.HOY,tipo_documento='FACTURA',numero_documento='COLA-INTEGRIDAD-'+field,observacion='Recepción parcial sintética para comprobar integridad',clave_idempotencia=str(uuid.uuid4()),detalles=[dict(pago_detalle_id=line['id'],cantidad=2)])))
            check('queue_fixture_no_stock_'+field,stock()==0 and 'inventario_codigo' in queued)
            # Deliberate corruption of this disposable fixture; never a supported business operation.
            c.q(f"UPDATE operaciones_pendientes_inventario SET payload=jsonb_set(payload::jsonb,'{{detalles,0,{field}}}','\"{altered}\"'::jsonb)::json WHERE id={queued['id']}")
            view=data(h.get(f"/api/inventarios-fisicos/{inv['id']}"));data(h.put(f"/api/inventarios-fisicos/{inv['id']}/conteos",dict(detalles=[dict(detalle_id=d['id'],conteo_fisico=d['stock_sistema']) for d in view['detalles']])));data(h.post(f"/api/inventarios-fisicos/{inv['id']}/analizar",{}))
            before=data(h.get(f"/api/inventarios-fisicos/{inv['id']}"))['estado'];rejected=h.post(f"/api/inventarios-fisicos/{inv['id']}/cerrar",dict(fecha=a9.HOY))
            check('tampered_queue_rollback_'+field,rejected.status_code==409 and stock()==0 and c.q(f"SELECT estado FROM operaciones_pendientes_inventario WHERE id={queued['id']}")=='PENDIENTE' and data(h.get(f"/api/inventarios-fisicos/{inv['id']}"))['estado']==before and c.q(f'SELECT count(*) FROM lotes WHERE producto_id={product}')=='0' and c.q(f"SELECT count(*) FROM recepciones_pago WHERE pendiente_id={queued['id']} AND movimiento_id IS NOT NULL")=='0')
            # Restore only the fault-injection fixture; this does not certify a cancellation UI.
            c.q(f"UPDATE operaciones_pendientes_inventario SET estado='CANCELADO' WHERE id={queued['id']} AND estado='PENDIENTE'")
            data(h.post(f"/api/inventarios-fisicos/{inv['id']}/cerrar",dict(fecha=a9.HOY)))
        if 'inventario_fisico' not in c.cfg['modulos']:
            check('non_contracted_inventory_remains_forbidden',h.post('/api/inventarios-fisicos',dict(almacen_codigo=warehouse,fecha_ajuste=a9.HOY,responsable_nombre='Ensayo de denegación')).status_code==403)
        browser(c,h,check,order,pay,product,stock())
        check('final_receipt_lots_match_stock',Decimal(c.q(f'SELECT coalesce(sum(cantidad_disponible),0) FROM lotes WHERE producto_id={product}'))==stock()==6)
        check('final_requirement_purchase_registered',data(h.get(f"/api/requerimientos/{req['id']}"))['estado_actual']=='COMPRA_REGISTRADA')
        (out/f'SIX_ROLE_PHYSICAL_RECEIPT_{client}.json').write_text(json.dumps(roles,indent=1),encoding='utf-8')
        (out/f'PHYSICAL_RECEIPT_FINAL_{client}.json').write_text(json.dumps(dict(completed=True,checks=checks),indent=1),encoding='utf-8')
        return checks
    finally:c.parar()
