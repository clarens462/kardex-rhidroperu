"""Payment file upload and two partial receipts through the real UI, on own API only."""
import asyncio,importlib.util,json,subprocess,time,urllib.request
from decimal import Decimal
from pathlib import Path
OUT=Path('D:/KardexCierreFuncionalV10');BASE=Path('D:/KardexIntegracionV10')
def run(c,h,check,order,product,pago):
 spec=importlib.util.spec_from_file_location('receipt_cdp',Path('D:/proyectos/kardex-rhidroperu/.kardex-ai/diagnostics/kardex-commercial-web-gre-v1/browser-v1/cdp.py'));cdp=importlib.util.module_from_spec(spec);spec.loader.exec_module(cdp)
 config=OUT/'vite.functional.mjs';config.write_text("export default {root:'D:/KardexIntegracionV10/frontend',preview:{host:'127.0.0.1',port:5291,strictPort:true,proxy:{'/api':'http://127.0.0.1:8041'}}};",encoding='utf-8');log=(OUT/'VITE_RECEIPT.log').open('w');proc=subprocess.Popen(['node',str(BASE/'frontend/node_modules/vite/bin/vite.js'),'preview','--config',str(config)],cwd=BASE/'frontend',stdout=log,stderr=subprocess.STDOUT,creationflags=subprocess.CREATE_NO_WINDOW)
 (OUT/'RECEIPT_FRONTEND_RECEIPT.json').write_text(json.dumps(dict(pid=proc.pid,port=5291,purpose='receipt-disposable-ui',api=8041,fixture=str(OUT/'receipt_focus.py'))),encoding='utf-8')
 stock=lambda:Decimal(c.q(f"SELECT coalesce(sum(cantidad),0) FROM stock_almacen WHERE producto_id={product['id']}"))
 async def test():
  b=cdp.Browser(OUT/'descargas_recepcion');await b.start()
  try:
   p=await b.new_page();await p.viewport(1440,900,False);await p.goto('http://127.0.0.1:5291/login');await p.type("document.querySelector('#login-username')",c.cfg['administrador']['usuario']);await p.type("document.querySelector('#login-password')",c.leer('admin.txt'));await p.click("document.querySelector('button[type=submit]')");await p.wait("location.pathname!='/login'")
   await p.goto('http://127.0.0.1:5291/almacen/compras?seccion=ordenes');await p.click(cdp.by_text('button','Ver detalle'));await p.wait("!!document.querySelector('.ordenes-pagos input[type=file]')")
   await p.type("document.querySelector('.ordenes-pagos input[type=number]')",'4');await p.type("[...document.querySelectorAll('.ordenes-pagos label')].find(e=>e.innerText.startsWith('N.° de operación')).querySelector('input')",'REC-UI-PAGO-4')
   fake=c.raiz/'pago-sintetico.pdf';fake.write_bytes(b'%PDF-1.4\nSINTETICO')
   root=(await p.send('DOM.getDocument'))['root']['nodeId'];node=(await p.send('DOM.querySelector',dict(nodeId=root,selector='.ordenes-pagos input[type=file]')))['nodeId'];await p.send('DOM.setFileInputFiles',dict(nodeId=node,files=[str(fake)]))
   await p.click(cdp.by_text('button','Registrar pago'));await p.wait("document.querySelector('.ordenes-pagos')?.innerText.includes('Pago registrado.')",timeout=25)
   res=h.get(f"/api/ordenes-compra/{order['id']}/pagos").json();check('ui_payment_balance_zero_exact',Decimal(res['importe_pagado'])==Decimal('47.20') and Decimal(res['saldo_pendiente'])==0 and len(res['pagos'])==2)
   await p.click(cdp.by_text('button','Recibir compra'));await p.wait("!!document.querySelector('dialog[open] input[type=date]')")
   check('ui_receipt_shows_paid_six_units',await p.eval("document.querySelector('dialog[open]').innerText.includes('6 UND')"))
   await p.type("[...document.querySelectorAll('dialog[open] input[type=number]')].find(e=>e.getClientRects().length>0)",'6')
   for w,hh in [(1440,900),(375,812)]:
    await p.viewport(w,hh,w==375);await p.screenshot(OUT/f'recepcion-pago-{w}.png');check(f'ui_receipt_no_overflow_{w}',not(await p.overflow())['over'])
   await p.type("[...document.querySelectorAll('dialog[open] label')].find(e=>e.innerText.startsWith('Número de documento')).querySelector('input')",'F-SINT-REC-1');await p.click(cdp.by_text('button','Confirmar recepción'));await p.wait("!document.querySelector('dialog[open]') && document.querySelector('.ordenes-pagos')?.innerText.includes('stock actualizado')",timeout=25)
   check('ui_partial_receipt_stock_six',stock()==6)
   r=h.post(f"/api/compras/desde-pago/{pago['id']}",dict(fecha='2026-11-05',tipo_documento='FACTURA',numero_documento='F-SINT-REC-1'));check('receipt_retry_no_double_stock',r.status_code==409 and stock()==6)
   await p.click(cdp.by_text('button','Recibir compra'));await p.wait("!!document.querySelector('dialog[open] input[type=checkbox]')");check('ui_second_receipt_four_units',await p.eval("document.querySelector('dialog[open]').innerText.includes('4 UND')"))
   await p.type("[...document.querySelectorAll('dialog[open] input[type=number]')].find(e=>e.getClientRects().length>0)",'4')
   await p.click("document.querySelector('dialog[open] input[type=checkbox]')");await p.type("[...document.querySelectorAll('dialog[open] label')].find(e=>e.innerText.startsWith('Motivo del documento pendiente')).querySelector('input')",'Factura sintética pendiente del proveedor');await p.click(cdp.by_text('button','Confirmar recepción'));await p.wait("!document.querySelector('dialog[open]')",timeout=25)
   check('ui_second_receipt_stock_ten',stock()==10)
   final=h.get(f"/api/ordenes-compra/{order['id']}/pagos").json();check('both_payments_linked_to_distinct_receipts',len({x['recepciones'][0]['movimiento_id'] for x in final['pagos']})==2 and all(x['recepcion_completa'] for x in final['pagos']));check('no_frontend_exceptions_receipt',not p.exceptions)
  except BaseException as error:
   (OUT/'RECEIPT_BROWSER_ERROR.json').write_text(json.dumps(dict(error=str(error),text=await p.eval('document.body.innerText'),exceptions=p.exceptions),ensure_ascii=False,indent=1),encoding='utf-8');await p.screenshot(OUT/'recepcion-error.png');raise
  finally:await b.close()
 try:
  for _ in range(60):
   try:
    with urllib.request.urlopen('http://127.0.0.1:5291',timeout=1):break
   except OSError:time.sleep(.2)
  asyncio.run(test())
 finally:subprocess.run(['taskkill','/PID',str(proc.pid),'/T','/F'],capture_output=True);proc.wait(timeout=20);log.close();(OUT/'RECEIPT_FRONTEND_RECEIPT.json').write_text(json.dumps(dict(pid=proc.pid,port=5291,stopped=proc.poll() is not None)),encoding='utf-8')
