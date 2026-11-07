import json,secrets,uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import date,timedelta
from decimal import Decimal
from epp_fixture_v10 import data,historial_hashes,OUT

def run(c,h,a9,f,check):
    worker=f['workers'][0]['id'];url=f'/api/epp/trabajadores/{worker}/devoluciones';initial=historial_hashes(c)
    stock=lambda:Decimal(c.q(f"SELECT coalesce(sum(cantidad),0) FROM stock_almacen WHERE producto_id={f['product']['producto_id']}"))
    view=data(h.get(url));sources=view['fuentes'];check('original_two_fifo_lots_exposed',len(sources)==2 and {Decimal(str(x['costo_unitario_fifo'])) for x in sources}=={10,20})
    def body(source,qty=1,condition='BUENO'):
        return dict(entrega_detalle_id=source['entrega_detalle_id'],consumo_fifo_id=source['consumo_fifo_id'],cantidad=qty,fecha=f['hoy'],motivo='Retorno sintético de equipo asignado',condicion=condition,clave=str(uuid.uuid4()))
    b1=body(sources[0]);first=data(h.post('/api/epp/devoluciones',b1));check('partial_return_pending_without_stock',first['estado']=='PENDIENTE_INSPECCION' and stock()==0)
    again=data(h.post('/api/epp/devoluciones',b1));check('return_retry_same_id',again['id']==first['id'] and c.q('SELECT count(*) FROM epp_devoluciones')=='1')
    check('same_key_other_payload_conflict',h.post('/api/epp/devoluciones',{**b1,'cantidad':2}).status_code==409)
    check('excess_return_rejected',h.post('/api/epp/devoluciones',body(sources[1],3)).status_code==422)
    check('unknown_source_rejected',h.post('/api/epp/devoluciones',{**body(sources[0]),'consumo_fifo_id':999999}).status_code==404)
    check('tenant_and_cost_injection_rejected',h.post('/api/epp/devoluciones',{**body(sources[0]),'tenant_id':999,'costo_unitario':0}).status_code==422)
    check('negative_return_rejected',h.post('/api/epp/devoluciones',body(sources[0],-1)).status_code==422)
    check('future_return_rejected',h.post('/api/epp/devoluciones',{**body(sources[0]),'fecha':(date.today()+timedelta(days=1)).isoformat()}).status_code==422)
    same=body(sources[0]);
    with ThreadPoolExecutor(max_workers=3) as pool:responses=list(pool.map(lambda _:h.post('/api/epp/devoluciones',same),range(3)))
    check('concurrent_same_key_once',all(r.status_code in (200,201) for r in responses) and len({r.json()['id'] for r in responses})==1)
    bodies=[body(sources[1],condition='DANADO' if i==0 else 'USADO') for i in range(3)]
    with ThreadPoolExecutor(max_workers=3) as pool:responses=list(pool.map(lambda b:h.post('/api/epp/devoluciones',b),bodies))
    check('concurrent_distinct_keys_quantity_cap',sum(r.status_code==201 for r in responses)==2 and sum(r.status_code==422 for r in responses)==1)
    # Ensure one damaged unit independent of which concurrent request won.
    rows=data(h.get(url))['devoluciones'];damaged=next((d for d in rows if d['condicion']=='DANADO'),None)
    if damaged is None:
        victim=rows[0];data(h.post(f"/api/epp/devoluciones/{victim['id']}/anular",dict(motivo='Recrear fixture dañado de concurrencia')));damaged=data(h.post('/api/epp/devoluciones',body(sources[1],condition='DANADO')))
    view=data(h.get(url));check('complete_return_balance_zero',all(Decimal(str(s['saldo_lote']))==0 for s in view['fuentes']) and stock()==0)
    inspect=dict(fecha=f['hoy'],resultado='APTO',observaciones='Inspección sintética conforme',destino='Custodia controlada para revisión')
    check('no_category_manufacturer_rule_blocks_apt',h.post(f"/api/epp/devoluciones/{first['id']}/inspeccion",inspect).status_code==422)
    pe=f['product']['producto_epp_id'];rule=dict(permitido=True,condiciones_categoria='Categoría sintética reutilizable tras inspección',condiciones_fabricante='Instrucción del fabricante sintético REF-ENSAYO-001')
    data(h.put(f'/api/epp/productos/{pe}/reutilizacion',rule));apt=data(h.post(f"/api/epp/devoluciones/{first['id']}/inspeccion",inspect));check('authorized_apt_inspection_no_stock',apt['estado']=='APTO' and stock()==0 and apt['inspeccion']['politica']['permitido'])
    repeated=data(h.post(f"/api/epp/devoluciones/{first['id']}/inspeccion",inspect));check('inspection_retry_no_duplicate',repeated['id']==first['id'] and c.q(f"SELECT count(*) FROM epp_inspecciones_devolucion WHERE devolucion_id={first['id']}")=='1')
    check('inspection_cannot_be_overwritten',h.post(f"/api/epp/devoluciones/{first['id']}/inspeccion",{**inspect,'resultado':'NO_APTO'}).status_code==409)
    check('damaged_cannot_be_apt',h.post(f"/api/epp/devoluciones/{damaged['id']}/inspeccion",inspect).status_code==422)
    bad=data(h.post(f"/api/epp/devoluciones/{damaged['id']}/inspeccion",{**inspect,'resultado':'NO_APTO','destino':'Disposición final sintética controlada'}));check('damaged_inspection_no_stock',bad['estado']=='NO_APTO' and stock()==0)
    data(h.put(f'/api/epp/productos/{pe}/reutilizacion',{**rule,'permitido':False}));pending=next(d for d in data(h.get(url))['devoluciones'] if d['estado']=='PENDIENTE_INSPECCION')
    check('nonreusable_cannot_be_apt',h.post(f"/api/epp/devoluciones/{pending['id']}/inspeccion",inspect).status_code==422)
    data(h.post(f"/api/epp/devoluciones/{pending['id']}/inspeccion",{**inspect,'resultado':'NO_APTO','destino':'Custodia no reutilizable'}))
    check('inspection_retains_original_rule_snapshot',all(next(d for d in data(h.get(url))['devoluciones'] if d['id']==first['id'])['inspeccion']['politica'][k]==v for k,v in rule.items()))
    denied=h.post(f"/api/epp/devoluciones/{first['id']}/reincorporar",dict(fecha=f['hoy'],clave=str(uuid.uuid4()),observacion='Ensayo de regla deshabilitada'));check('disabled_reuse_rule_blocks_reintegration',denied.status_code==409 and stock()==0)
    blocked=h.post(f"/api/anulaciones/movimiento/{f['delivery']['movimiento_id']}?motivo=Ensayo_sintetico_de_anulacion");check('original_delivery_annul_blocked_by_returns',blocked.status_code==409 and 'devoluciones EPP' in blocked.text)
    org=int(c.q('SELECT min(id) FROM areas_organizacionales'));password=secrets.token_urlsafe(24);role_status=[]
    for role in ('ADMIN','HSE','ALMACEN','CONTABILIDAD','CONSULTA','PROVEEDOR'):
        username='retorno.'+role.lower();payload=dict(username=username,nombre='Responsable sintético '+role,password=password,rol=role,area_organizacional_id=org)
        if role=='PROVEEDOR':payload['proveedor_id']=f['provider']
        user=data(h.post('/api/usuarios',payload));data(h.put(f"/api/proyectos/{f['project']}/usuarios/{user['id']}",dict(activo=True)));hr=a9.entrar(c.api,username,password)
        read=hr.get(url);write=hr.post('/api/epp/devoluciones',body(sources[0],99));inspect_status=hr.post(f"/api/epp/devoluciones/{first['id']}/inspeccion",inspect)
        role_status.append(dict(rol=role,read=read.status_code,write=write.status_code,inspect=inspect_status.status_code));check('six_role_return_boundary_'+role,read.status_code==(200 if role in ('ADMIN','HSE') else 403) and write.status_code==(422 if role in ('ADMIN','HSE') else 403) and (inspect_status.status_code!=403 if role in ('ADMIN','HSE') else inspect_status.status_code==403))
        if role=='HSE':hse=hr;hse_id=user['id']
    (OUT/'ROLE_RESULTS.json').write_text(json.dumps(role_status,indent=1),encoding='utf-8')
    data(h.post(f"/api/epp/devoluciones/{first['id']}/anular",dict(motivo='Anulación sintética de custodia')));again=data(h.post(f"/api/epp/devoluciones/{first['id']}/anular",dict(motivo='Anulación sintética de custodia')));check('annul_return_idempotent_no_stock',again['estado']=='ANULADO' and stock()==0)
    own=data(hse.post('/api/epp/devoluciones',body(sources[0])));permission=int(c.q("SELECT id FROM permisos WHERE codigo='inspecciones.crear'"));role_id=int(c.q(f'SELECT rol_id FROM usuarios WHERE id={hse_id}'));grants=int(c.q(f'SELECT count(*) FROM asignaciones_permiso WHERE rol_id={role_id} AND permiso_id={permission}'));assert grants>0,'NEGATIVE_PERMISSION_FIXTURE_NOT_FOUND'
    c.q(f'DELETE FROM asignaciones_permiso WHERE rol_id={role_id} AND permiso_id={permission}')
    check('receiver_without_independent_inspection_permission_denied',hse.post(f"/api/epp/devoluciones/{own['id']}/inspeccion",{**inspect,'resultado':'NO_APTO'}).status_code==403)
    check('history_fifo_and_stock_unchanged',historial_hashes(c)==initial)
    check('return_audit_recorded',int(c.q("SELECT count(*) FROM auditoria WHERE accion='RECIBIR_DEVOLUCION_EPP'"))>=4)
    # Restore returnable balances through the supported annulment API for the UI fixture.
    for d in data(h.get(url))['devoluciones']:
        if d['estado']!='ANULADO':data(h.post(f"/api/epp/devoluciones/{d['id']}/anular",dict(motivo='Preparación de ensayo UI de custodia')))
    check('annulled_custody_restores_balance_not_stock',sum(Decimal(str(s['saldo_lote'])) for s in data(h.get(url))['fuentes'])==4 and stock()==0)
