"""Only affected HSE/FIFO/annul dependencies; no rerun of the 481-check closure."""
import json,subprocess,uuid
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from epp_fixture_v10 import contexto,preparar,OUT,BASE,data
m,a9=contexto('epp-affected-regression');checks=[];c=None;done=False
def check(name,value):
    checks.append(dict(name=name,passed=bool(value)));print('PASS' if value else 'FAIL',name,flush=True);assert value,name
try:
    assert not m.raiz('a').exists() and not m.abierto(55481)
    assert m.instalar('a');check('fresh_a_e8_normal_installation',m.q('a','SELECT version_num FROM alembic_version')=='e8f9a0b1c2d3')
    c=a9.Cliente('a');c.arrancar();f=preparar(c,a9);h=a9.entrar(c.api,c.cfg['administrador']['usuario'],c.leer('admin.txt'))
    stock=lambda:Decimal(c.q(f"SELECT coalesce(sum(cantidad),0) FROM stock_almacen WHERE producto_id={f['product']['producto_id']}"))
    check('existing_epp_delivery_fifo_10_and_20_unchanged',stock()==0 and {Decimal(str(x['costo_unitario_real'])) for x in f['delivery']['detalles'][0]['fifo']}=={10,20})
    source=data(h.get(f"/api/epp/trabajadores/{f['workers'][0]['id']}/devoluciones"))['fuentes'][0]
    body=lambda:dict(entrega_detalle_id=source['entrega_detalle_id'],consumo_fifo_id=source['consumo_fifo_id'],cantidad=1,fecha=f['hoy'],motivo='Ensayo de regresión de custodia',condicion='USADO',clave=str(uuid.uuid4()))
    d=data(h.post('/api/epp/devoluciones',body()))
    for name,sql,expected in [('db_return_origin_immutable',f"UPDATE epp_devoluciones SET cantidad=2 WHERE id={d['id']}",'Origen de retorno inmutable'),('db_return_cannot_disappear',f"DELETE FROM epp_devoluciones WHERE id={d['id']}",'El retorno conserva su historial'),('db_no_apt_without_inspection',f"UPDATE epp_devoluciones SET estado='APTO' WHERE id={d['id']}",'Resultado sin inspección')]:
        try:c.q(sql);blocked=False
        except subprocess.CalledProcessError as error:blocked=expected in error.stderr
        check(name,blocked)
    with ThreadPoolExecutor(max_workers=2) as pool:
        register=pool.submit(lambda:h.post('/api/epp/devoluciones',body()));annul=pool.submit(lambda:h.post(f"/api/anulaciones/movimiento/{f['delivery']['movimiento_id']}?motivo=Prueba_concurrente_de_entrega"));r,a=register.result(),annul.result()
    check('return_vs_delivery_annul_serialized',r.status_code==201 and a.status_code==409 and stock()==0)
    last=r.json()['id']
    with ThreadPoolExecutor(max_workers=2) as pool:
        register=pool.submit(lambda:h.post('/api/epp/devoluciones',body()));annul=pool.submit(lambda:h.post(f'/api/epp/devoluciones/{last}/anular',dict(motivo='Prueba concurrente de saldo retornable')));r,a=register.result(),annul.result()
    check('return_vs_custody_annul_quantity_consistent',r.status_code in (201,422) and a.status_code==200 and stock()==0 and Decimal(c.q(f"SELECT coalesce(sum(cantidad),0) FROM epp_devoluciones WHERE consumo_fifo_id={source['consumo_fifo_id']} AND estado<>'ANULADO'"))<=2)
    blocked=h.post('/api/epp/entregas',dict(fecha=f['hoy'],trabajador_id=f['workers'][1]['id'],proyecto_id=f['project'],tipo_documento='FICHA_EPP',numero_documento='NO-INGRESO-POR-CUSTODIA',detalles=[dict(producto_epp_id=f['product']['producto_epp_id'],cantidad=1)]))
    check('unvalued_custody_cannot_supply_second_worker',blocked.status_code in (400,409) and stock()==0)
    data(h.post('/api/compras',dict(fecha=f['hoy'],proveedor_id=f['provider'],almacen_codigo=f['warehouse'],tipo_documento='FACTURA',numero_documento='COMPRA-REGRESION-15',detalles=[dict(producto_id=f['product']['producto_id'],cantidad=2,costo_unitario=15)])))
    delivered=data(h.post('/api/epp/entregas',dict(fecha=f['hoy'],trabajador_id=f['workers'][1]['id'],proyecto_id=f['project'],tipo_documento='FICHA_EPP',numero_documento='DOTACION-NORMAL-B',detalles=[dict(producto_epp_id=f['product']['producto_epp_id'],cantidad=2)])))
    check('ordinary_second_worker_delivery_still_uses_fifo',stock()==0 and Decimal(str(delivered['costo_total']))==30 and {Decimal(str(x['costo_unitario_real'])) for x in delivered['detalles'][0]['fifo']}=={15})
    # Existing HSE regression expects these ordinary fixture references, no full purchases setup.
    (c.raiz/'estado.json').write_text(json.dumps(dict(proveedor=f['provider'],proyecto=f['project'],producto=f['product']['producto_id'])),encoding='utf-8');c.parar();c=None
    with (OUT/'HSE_REGRESSION.log').open('w',encoding='utf-8') as log:result=subprocess.run([m.PY,str(m.H/'ab_v10.py'),'hse','a'],cwd=BASE,env=m.ENV0,stdout=log,stderr=subprocess.STDOUT,timeout=180)
    text=(OUT/'HSE_REGRESSION.log').read_text();check('existing_hse_regression_12_pass',result.returncode==0 and sum(x.startswith('PASS ') for x in text.splitlines())==12 and 'FAIL ' not in text)
    done=True
finally:
    if c:c.parar()
    (OUT/'REGRESSION.json').write_text(json.dumps(dict(completed=done,checks=checks,PASS=sum(x['passed'] for x in checks),FAIL=sum(not x['passed'] for x in checks),cleanup=m.detener_y_borrar('a')),indent=1),encoding='utf-8')
