import hashlib,json,secrets,uuid
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from epp_fixture_v10 import preparar,data,OUT

def run(c,h,a9,check):
    f=preparar(c,a9,grupo=1);worker=f['workers'][0]['id'];url=f'/api/epp/trabajadores/{worker}/devoluciones';sources=data(h.get(url))['fuentes'];pe=f['product']['producto_epp_id'];pid=f['product']['producto_id']
    stock=lambda:Decimal(c.q(f'SELECT coalesce(sum(cantidad),0) FROM stock_almacen WHERE producto_id={pid}'))
    original=lambda:c.q(f"SELECT json_agg(row_to_json(c) ORDER BY c.id)::text FROM consumos_fifo c JOIN movimiento_detalles md ON md.id=c.movimiento_detalle_id WHERE md.movimiento_id={f['delivery']['movimiento_id']}")
    before=original();body=lambda source,qty=1:dict(entrega_detalle_id=source['entrega_detalle_id'],consumo_fifo_id=source['consumo_fifo_id'],cantidad=qty,fecha=f['hoy'],motivo='Retorno para reincorporación sintética',condicion='USADO',clave=str(uuid.uuid4()))
    rule=dict(permitido=True,condiciones_categoria='Categoría de ensayo admite reutilización tras inspección',condiciones_fabricante='Fabricante sintético autoriza reuso según REF-APROBADA-001');data(h.put(f'/api/epp/productos/{pe}/reutilizacion',rule))
    d=data(h.post('/api/epp/devoluciones',body(sources[0],2)));approve=lambda:dict(fecha=f['hoy'],clave=str(uuid.uuid4()),observacion='Autorización sintética al costo FIFO original aprobado')
    check('reintegration_requires_apt_inspection',h.post(f"/api/epp/devoluciones/{d['id']}/reincorporar",approve()).status_code==409 and stock()==0)
    inspect=dict(fecha=f['hoy'],resultado='APTO',observaciones='Equipo apto tras revisión sintética',destino='Custodia autorizada para reutilización')
    data(h.post(f"/api/epp/devoluciones/{d['id']}/inspeccion",inspect))
    tipo=int(c.q(f'SELECT tipo_epp_id FROM productos_epp WHERE id={pe}'));categoria=c.q(f'SELECT categoria FROM tipos_epp WHERE id={tipo}')
    data(h.patch(f'/api/epp/tipos/{tipo}',dict(categoria='Otra categoria de ensayo')))
    check('changed_category_cannot_reuse_old_approval',h.post(f"/api/epp/devoluciones/{d['id']}/reincorporar",approve()).status_code==409 and stock()==0)
    data(h.patch(f'/api/epp/tipos/{tipo}',dict(categoria=categoria)))
    inventory=data(h.post('/api/inventarios-fisicos',dict(almacen_codigo=f['warehouse'],fecha_ajuste=f['hoy'],responsable_nombre='Ensayo de bloqueo de reincorporación')));data(h.post(f"/api/inventarios-fisicos/{inventory['id']}/iniciar",{}))
    check('physical_inventory_blocks_reintegration_without_early_stock',h.post(f"/api/epp/devoluciones/{d['id']}/reincorporar",approve()).status_code==409 and stock()==0)
    data(h.post(f"/api/inventarios-fisicos/{inventory['id']}/cancelar",dict(motivo='Ensayo sintético de reincorporación controlada')))
    org=int(c.q('SELECT min(id) FROM areas_organizacionales'));password=secrets.token_urlsafe(24);user=data(h.post('/api/usuarios',dict(username='reuso.hse',nombre='Aprobador HSE sintético',password=password,rol='HSE',area_organizacional_id=org)));data(h.put(f"/api/proyectos/{f['project']}/usuarios/{user['id']}",dict(activo=True)));hs=a9.entrar(c.api,'reuso.hse',password)
    ap=approve();first=data(hs.post(f"/api/epp/devoluciones/{d['id']}/reincorporar",ap));entry=first['reincorporaciones'][-1]
    check('authorized_hse_reintegration_exact_original_cost',stock()==2 and first['estado']=='REINTEGRADO' and Decimal(entry['valoracion']['costo_unitario'])==10 and Decimal(entry['valoracion']['costo_total'])==20 and entry['aprobado_por']=='Aprobador HSE sintético')
    with ThreadPoolExecutor(max_workers=3) as pool:replays=list(pool.map(lambda _:hs.post(f"/api/epp/devoluciones/{d['id']}/reincorporar",ap),range(3)))
    check('concurrent_reintegration_retry_once',all(r.status_code==200 for r in replays) and stock()==2 and c.q(f"SELECT count(*) FROM epp_reincorporaciones WHERE devolucion_id={d['id']}")=='1')
    check('approval_key_payload_conflict',h.post(f"/api/epp/devoluciones/{d['id']}/reincorporar",{**ap,'observacion':'Otros datos'}).status_code==409)
    check('different_approval_key_cannot_duplicate_active_ingress',h.post(f"/api/epp/devoluciones/{d['id']}/reincorporar",approve()).status_code==409 and stock()==2)
    check('client_cannot_supply_recovered_cost',h.post(f"/api/epp/devoluciones/{d['id']}/reincorporar",{**approve(),'costo_unitario':0}).status_code==422)
    check('custody_cannot_be_annulled_with_active_ingress',h.post(f"/api/epp/devoluciones/{d['id']}/anular",dict(motivo='No se debe anular con ingreso vigente')).status_code==409 and stock()==2)
    # Revocation only in the authorized disposable negative fixture, no grants are broadened.
    permission=int(c.q("SELECT id FROM permisos WHERE codigo='reposiciones.crear'"));role_id=int(c.q(f"SELECT rol_id FROM usuarios WHERE id={user['id']}"));assert int(c.q(f'SELECT count(*) FROM asignaciones_permiso WHERE rol_id={role_id} AND permiso_id={permission}'))>0
    c.q(f'DELETE FROM asignaciones_permiso WHERE rol_id={role_id} AND permiso_id={permission}')
    check('independent_stock_approval_permission_required',hs.post(f"/api/epp/devoluciones/{d['id']}/reincorporar",approve()).status_code==403)
    mid=entry['movimiento_id'];data(h.post(f'/api/anulaciones/movimiento/{mid}?motivo=Reversion_sintetica_de_reincorporacion'))
    check('unused_ingress_annul_restores_custody_not_original_fifo',stock()==0 and next(x for x in data(h.get(url))['devoluciones'] if x['id']==d['id'])['estado']=='APTO' and original()==before)
    repeated=h.post(f'/api/anulaciones/movimiento/{mid}?motivo=Reversion_sintetica_de_reincorporacion');check('repeated_ingress_annul_cannot_reverse_twice',repeated.status_code==400 and stock()==0)
    data(h.post(f"/api/epp/devoluciones/{d['id']}/reincorporar",ap));check('annulled_approval_retry_never_reapplies',stock()==0)
    with ThreadPoolExecutor(max_workers=2) as pool:rs=list(pool.map(lambda b:h.post(f"/api/epp/devoluciones/{d['id']}/reincorporar",b),[approve(),approve()]))
    check('concurrent_new_approval_one_active_ingress',sum(r.status_code==200 for r in rs)==1 and sum(r.status_code==409 for r in rs)==1 and stock()==2)
    active=next(r for r in next(x for x in data(h.get(url))['devoluciones'] if x['id']==d['id'])['reincorporaciones'] if r['estado']=='CONFIRMADO')
    delivery=dict(fecha=f['hoy'],trabajador_id=f['workers'][1]['id'],proyecto_id=f['project'],tipo_documento='FICHA_EPP',numero_documento='EPP-RECUPERADO-B-API',detalles=[dict(producto_epp_id=pe,cantidad=2)])
    with ThreadPoolExecutor(max_workers=2) as pool:
        fd=pool.submit(lambda:h.post('/api/epp/entregas',delivery));fa=pool.submit(lambda:h.post(f"/api/anulaciones/movimiento/{active['movimiento_id']}?motivo=Ensayo_concurrente_con_FIFO"));rd,ra=fd.result(),fa.result()
    check('recovered_delivery_vs_annul_is_consistent',stock()==0 and ((rd.status_code==201 and ra.status_code==409) or (rd.status_code in (400,409) and ra.status_code==200)))
    if ra.status_code==200:
        current=data(h.post(f"/api/epp/devoluciones/{d['id']}/reincorporar",approve()));active=next(r for r in current['reincorporaciones'] if r['estado']=='CONFIRMADO');rd=h.post('/api/epp/entregas',delivery)
    delivered=data(rd);fifo=delivered['detalles'][0]['fifo'];check('worker_b_receives_recovered_lot_at_original_fifo_cost',stock()==0 and {r['lote_id'] for r in fifo}=={active['valoracion']['lote_recuperado_id']} and Decimal(str(delivered['costo_total']))==20)
    denied=h.post(f"/api/anulaciones/movimiento/{active['movimiento_id']}?motivo=No_anular_lote_ya_consumido");check('consumed_reintegration_annul_blocked',denied.status_code==409 and stock()==0)
    check('original_fifo_consumptions_never_erased_or_revalued',original()==before)
    check('approval_and_second_delivery_fully_audited',int(c.q(f"SELECT count(*) FROM auditoria WHERE accion='REINCORPORAR_EPP_AUTORIZADO' AND entidad_id={d['id']}"))>=2)
    # Shared generic reversal must retain ordinary warehouse behavior.
    p=data(h.post('/api/compras/catalogos/productos',dict(codigo='GENERAL-ANUL-REG',descripcion='Material general de regresión de anulación',unidad='UND')));warehouse=next(w['codigo'] for w in c.cfg['almacenes'] if w['rol_operativo']=='PRINCIPAL')
    data(h.post('/api/compras',dict(fecha=f['hoy'],proveedor_id=f['provider'],almacen_codigo=warehouse,tipo_documento='FACTURA',numero_documento='GEN-REG-8',detalles=[dict(producto_id=p['id'],cantidad=1,costo_unitario=8)])))
    dev=data(h.post('/api/devoluciones',dict(fecha=f['hoy'],proyecto_id=f['project'],tipo_documento='DEVOLUCION',numero_documento='GEN-REG-DEV',detalles=[dict(producto_id=p['id'],cantidad=1)])))
    data(h.post(f"/api/anulaciones/movimiento/{dev['movimiento_id']}?motivo=Regresion_devolucion_general"));check('ordinary_general_return_annulment_unchanged',Decimal(c.q(f"SELECT sum(cantidad) FROM stock_almacen WHERE producto_id={p['id']}"))==1)
    (OUT/'REINTEGRATION_API.json').write_text(json.dumps(dict(completed=True,fixture=f,return_id=d['id'],movement_id=active['movimiento_id'],recovered_lot_id=active['valoracion']['lote_recuperado_id']),indent=1),encoding='utf-8')
