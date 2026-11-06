"""Real positive queue/annul regression after adding result validation; reuse the paid-six fixture."""
import uuid
from pathlib import Path
from decimal import Decimal
import partial_browser_v10

def check_queue(c,h,check,order,pay,product,initial_stock):
    def data(r):assert r.status_code in (200,201),(r.status_code,r.text[:400]);return r.json()
    stock=lambda:Decimal(c.q(f'SELECT coalesce(sum(cantidad),0) FROM stock_almacen WHERE producto_id={product}'))
    warehouse=next(x['codigo'] for x in c.cfg['almacenes'] if x['rol_operativo']=='PRINCIPAL')
    # An unrelated counted item makes the physical inventory nonempty; target receipt starts at zero.
    counted=data(h.post('/api/compras/catalogos/productos',dict(codigo='QUEUE-COUNT-FIXTURE',descripcion='Conteo sintético independiente',unidad='UND')))
    data(h.post('/api/compras',dict(fecha='2026-11-06',proveedor_id=order['proveedor_id'],almacen_codigo=warehouse,tipo_documento='FACTURA',numero_documento='QUEUE-COUNT-FIXTURE',detalles=[dict(producto_id=counted['id'],cantidad=1,costo_unitario=1)])))
    inv=data(h.post('/api/inventarios-fisicos',dict(almacen_codigo=warehouse,fecha_ajuste='2026-11-06',responsable_nombre='Ensayo sintético de resultado de cola')))
    data(h.post(f"/api/inventarios-fisicos/{inv['id']}/iniciar",{}))
    summary=data(h.get(f"/api/ordenes-compra/{order['id']}/pagos"));line=next(p for p in summary['pagos'] if p['id']==pay['id'])['detalles_pagados'][0]
    body=dict(fecha='2026-11-06',tipo_documento='FACTURA',numero_documento='QUEUE-RESULT-FINAL',observacion='Recepción parcial sintética',clave_idempotencia=str(uuid.uuid4()),detalles=[dict(pago_detalle_id=line['id'],cantidad=2)])
    queued=data(h.post(f"/api/compras/desde-pago/{pay['id']}",body));check('final_queue_no_early_stock',stock()==initial_stock and 'inventario_codigo' in queued)
    view=data(h.get(f"/api/inventarios-fisicos/{inv['id']}"));data(h.put(f"/api/inventarios-fisicos/{inv['id']}/conteos",dict(detalles=[dict(detalle_id=d['id'],conteo_fisico=d['stock_sistema']) for d in view['detalles']])));data(h.post(f"/api/inventarios-fisicos/{inv['id']}/analizar",{}));data(h.post(f"/api/inventarios-fisicos/{inv['id']}/cerrar",dict(fecha='2026-11-06')))
    movement=int(c.q(f"SELECT movimiento_id FROM recepciones_pago WHERE pendiente_id={queued['id']}"))
    check('final_queue_exact_result_applied_once',stock()==initial_stock+2 and c.q(f"SELECT estado FROM operaciones_pendientes_inventario WHERE id={queued['id']}")=='APLICADO' and [Decimal(v) for v in c.q(f'SELECT cantidad::text||chr(58)||costo_unitario::text FROM movimiento_detalles WHERE movimiento_id={movement}').split(':')]==[Decimal('2'),Decimal('4')])
    retry=h.post(f"/api/compras/desde-pago/{pay['id']}",body);check('final_queue_retry_no_double_stock',retry.status_code==200 and stock()==initial_stock+2)
    data(h.post(f'/api/anulaciones/movimiento/{movement}?motivo=Ensayo_sintetico_de_resultado'))
    check('final_queue_annul_restores_exact_stock',stock()==initial_stock and Decimal(c.q(f'SELECT coalesce(sum(cantidad_disponible),0) FROM lotes WHERE producto_id={product}'))==initial_stock)
    repeated=h.post(f'/api/anulaciones/movimiento/{movement}?motivo=Ensayo_sintetico_de_resultado');check('final_queue_annul_cannot_repeat',repeated.status_code==400 and stock()==initial_stock)
    retry=h.post(f"/api/compras/desde-pago/{pay['id']}",body);check('final_queue_annulled_retry_never_reapplies',retry.status_code==200 and stock()==initial_stock)

partial_browser_v10.run=check_queue
fixture=Path(__file__).with_name('partial_ui_standalone_v10.py');source=fixture.read_text(encoding='utf-8')
for old,new in [('PARTIAL_UI.json','PARTIAL_QUEUE_FINAL.json'),('PARTIAL_UI_ERROR.txt','PARTIAL_QUEUE_FINAL_ERROR.txt')]:
    assert source.count(old)==1,'FIXTURE_OUTPUT_ANCHOR_CHANGED';source=source.replace(old,new)
exec(compile(source,str(fixture),'exec'),{'__name__':'__main__','__file__':str(fixture)})
