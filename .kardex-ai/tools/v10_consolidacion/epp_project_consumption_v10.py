"""Reproduce/verify warehouse-global FIFO detection without leaking an unassigned project."""
import json,secrets,sys,uuid
from decimal import Decimal
from epp_fixture_v10 import contexto,preparar,data,OUT
phase=sys.argv[1];assert phase in ('before','after');m,a9=contexto('epp-project-consumption');c=None;done=False
try:
    if phase=='before':
        assert not m.raiz('a').exists() and not m.abierto(55481);assert m.instalar('a')
    c=a9.Cliente('a');c.arrancar();h=a9.entrar(c.api,c.cfg['administrador']['usuario'],c.leer('admin.txt'))
    if phase=='before':
        f=preparar(c,a9);source=data(h.get(f"/api/epp/trabajadores/{f['workers'][0]['id']}/devoluciones"))['fuentes'][0]
        data(h.put(f"/api/epp/productos/{f['product']['producto_epp_id']}/reutilizacion",dict(permitido=True,condiciones_categoria='CategorÃƒÂ­a de ensayo entre proyectos',condiciones_fabricante='Fabricante sintÃƒÂ©tico admite reuso inspeccionado')))
        d=data(h.post('/api/epp/devoluciones',dict(entrega_detalle_id=source['entrega_detalle_id'],consumo_fifo_id=source['consumo_fifo_id'],cantidad=2,fecha=f['hoy'],motivo='Retorno sintÃƒÂ©tico entre proyectos',condicion='USADO',clave=str(uuid.uuid4()))))
        data(h.post(f"/api/epp/devoluciones/{d['id']}/inspeccion",dict(fecha=f['hoy'],resultado='APTO',observaciones='InspecciÃƒÂ³n apta para ensayo',destino='Custodia EPP autorizada')))
        approved=data(h.post(f"/api/epp/devoluciones/{d['id']}/reincorporar",dict(fecha=f['hoy'],clave=str(uuid.uuid4()),observacion='Ensayo entre proyectos')));entry=approved['reincorporaciones'][0]
        company=data(h.get('/api/empresas-gestionadas'))[0];project=data(h.post('/api/proyectos',dict(nombre='Proyecto oculto para responsable de origen',empresa_id=company['id'])))
        delivered=data(h.post('/api/epp/entregas',dict(fecha=f['hoy'],trabajador_id=f['workers'][1]['id'],proyecto_id=project['id'],tipo_documento='FICHA_EPP',numero_documento='FICHA-PROYECTO-OCULTO',detalles=[dict(producto_epp_id=f['product']['producto_epp_id'],cantidad=2)])))
        password=secrets.token_urlsafe(24);org=int(c.q('SELECT min(id) FROM areas_organizacionales'));u=data(h.post('/api/usuarios',dict(username='hse.origen',nombre='Responsable HSE de proyecto origen',password=password,rol='HSE',area_organizacional_id=org)));data(h.put(f"/api/proyectos/{f['project']}/usuarios/{u['id']}",dict(activo=True)))
        # The password stays only in the receipted disposable tree and is never packaged.
        (c.raiz/'hse_scope_password.txt').write_text(password,encoding='utf-8')
        state=dict(fixture=f,return_id=d['id'],entry=entry,hidden_project=project['id']);(OUT/'PROJECT_SCOPE_FIXTURE.json').write_text(json.dumps(state,indent=1),encoding='utf-8')
    else:state=json.loads((OUT/'PROJECT_SCOPE_FIXTURE.json').read_text())
    hs=a9.entrar(c.api,'hse.origen',(c.raiz/'hse_scope_password.txt').read_text());f=state['fixture']
    view=data(hs.get(f"/api/epp/trabajadores/{f['workers'][0]['id']}/devoluciones"));row=next(d for d in view['devoluciones'] if d['id']==state['return_id']);anulable=row['reincorporaciones'][0]['anulable']
    if phase=='before':
        (OUT/'PROJECT_SCOPE_BEFORE.json').write_text(json.dumps(dict(reproduced=anulable,anulable=anulable,consumed_in_unassigned_project=True,stock_consumed_by_second_delivery='0'),indent=1),encoding='utf-8');print('REPRODUCED HIDDEN_PROJECT_CONSUMPTION' if anulable else 'PREPARED FIXED_PROJECT_CONSUMPTION',flush=True)
    else:
        assert anulable is False,'HIDDEN_PROJECT_CONSUMPTION_STILL_IGNORED'
        blocked=h.post(f"/api/anulaciones/movimiento/{state['entry']['movimiento_id']}?motivo=No_revertir_lote_ya_consumido")
        assert blocked.status_code==409 and 'FIFO' in blocked.text
        assert 'FICHA-PROYECTO-OCULTO' not in json.dumps(view),'HIDDEN_PROJECT_DETAIL_LEAKED'
        assert Decimal(c.q(f"SELECT sum(cantidad) FROM stock_almacen WHERE producto_id={f['product']['producto_id']}"))==0
        mismatch=c.q("SELECT count(*) FROM (SELECT almacen_id,producto_id,sum(cantidad_disponible) qty FROM lotes GROUP BY almacen_id,producto_id) l FULL JOIN stock_almacen s USING(almacen_id,producto_id) WHERE coalesce(l.qty,0)<>coalesce(s.cantidad,0)")
        assert mismatch=='0','GLOBAL_LOTS_STOCK_MISMATCH'
        (OUT/'PROJECT_SCOPE_AFTER.json').write_text(json.dumps(dict(PASS=4,FAIL=0,anulable=False,hidden_project_details_exposed=False,reversal_status=blocked.status_code,global_lots_equal_stock=True,expected_total_stock='0'),indent=1),encoding='utf-8');print('PASS PROJECT_SCOPE_GLOBAL_FIFO_AND_EXACT_STOCK 4',flush=True)
    done=True
finally:
    if c:c.parar()
    if phase=='after' or not done:
        cleanup=m.detener_y_borrar('a');(OUT/'PROJECT_SCOPE_CLEANUP.json').write_text(json.dumps(dict(cleanup=cleanup)),encoding='utf-8')
    else:print('OWNED_PG_RETAINED_BY_RECEIPT_FOR_MINIMAL_FIX',flush=True)
