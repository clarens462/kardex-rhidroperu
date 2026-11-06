"""Real UI: one payment of six units, two physical receptions of four and two."""
import asyncio,importlib.util,json,subprocess,time,urllib.request
from decimal import Decimal
from pathlib import Path
OUT=Path('D:/KardexCierreFuncionalV10');BASE=Path('D:/KardexIntegracionV10')
def run(c,h,check,order,pay,product,initial_stock):
 spec=importlib.util.spec_from_file_location('partial_cdp',Path('D:/proyectos/kardex-rhidroperu/.kardex-ai/diagnostics/kardex-commercial-web-gre-v1/browser-v1/cdp.py'));cdp=importlib.util.module_from_spec(spec);spec.loader.exec_module(cdp)
 config=OUT/'vite.functional.mjs';config.write_text("export default {root:'D:/KardexIntegracionV10/frontend',preview:{host:'127.0.0.1',port:5291,strictPort:true,proxy:{'/api':'http://127.0.0.1:8041'}}};".replace('8041',str(c.api)),encoding='utf-8');log=(OUT/'VITE_PARTIAL.log').open('w');proc=subprocess.Popen(['node',str(BASE/'frontend/node_modules/vite/bin/vite.js'),'preview','--config',str(config)],cwd=BASE/'frontend',stdout=log,stderr=subprocess.STDOUT,creationflags=subprocess.CREATE_NO_WINDOW)
 (OUT/'PARTIAL_FRONTEND_RECEIPT.json').write_text(json.dumps(dict(pid=proc.pid,port=5291,purpose='partial-disposable-ui',api=8041,fixture=str(Path(__file__).resolve().parent/'partial_ui_focus_v10.py'))),encoding='utf-8')
 stock=lambda:Decimal(c.q(f'SELECT coalesce(sum(cantidad),0) FROM stock_almacen WHERE producto_id={product}'))
 quantity="[...document.querySelectorAll('dialog[open] input[type=number]')].find(e=>e.getClientRects().length>0)"
 async def test():
  b=cdp.Browser(OUT/'descargas_parcial');await b.start()
  try:
   p=await b.new_page();await p.viewport(1440,900,False);await p.goto('http://127.0.0.1:5291/login');await p.type("document.querySelector('#login-username')",c.cfg['administrador']['usuario']);await p.type("document.querySelector('#login-password')",c.leer('admin.txt'));await p.click("document.querySelector('button[type=submit]')");await p.wait("location.pathname!='/login'")
   await p.goto('http://127.0.0.1:5291/almacen/compras?seccion=ordenes');await p.click("[...document.querySelectorAll('.ordenes-compra-card tbody tr')].find(e=>e.innerText.includes("+json.dumps(order['codigo'])+")).querySelector('button')");await p.click(cdp.by_text('button','Recibir compra'));await p.wait('!!'+quantity)
   check('ui_accepted_quantity_not_assumed',await p.eval(quantity+".value===''") )
   await p.type("[...document.querySelectorAll('dialog[open] label')].find(e=>e.innerText.startsWith('Número de documento')).querySelector('input')",'F-PARCIAL-PRIMERA')
   await p.type(quantity,'7');await p.click(cdp.by_text('button','Confirmar recepción'));check('ui_excess_blocked',stock()==initial_stock and await p.eval(quantity+'.validity.rangeOverflow'))
   await p.type(quantity,'4');await p.type("document.querySelector('dialog[open] textarea')",'Faltan dos unidades del envío sintético')
   controls="[...document.querySelectorAll('dialog[open] button,dialog[open] input,dialog[open] textarea')].filter(e=>!e.disabled&&e.getClientRects().length>0)"
   await p.eval(controls+".at(-1).focus()")
   await p.send('Input.dispatchKeyEvent',dict(type='keyDown',key='Tab',code='Tab',windowsVirtualKeyCode=9,nativeVirtualKeyCode=9));await p.send('Input.dispatchKeyEvent',dict(type='keyUp',key='Tab',code='Tab',windowsVirtualKeyCode=9,nativeVirtualKeyCode=9))
   check('ui_keyboard_focus_contained',await p.eval('document.activeElement===('+controls+')[0]'))
   check('ui_keyboard_focus_visible',await p.eval("(()=>{const s=getComputedStyle(document.activeElement);return (s.outlineStyle!=='none'&&parseFloat(s.outlineWidth)>0)||s.boxShadow!=='none'})()"))
   await p.send('Input.dispatchKeyEvent',dict(type='keyDown',key='Escape',code='Escape',windowsVirtualKeyCode=27,nativeVirtualKeyCode=27));await p.send('Input.dispatchKeyEvent',dict(type='keyUp',key='Escape',code='Escape',windowsVirtualKeyCode=27,nativeVirtualKeyCode=27));await p.wait("document.querySelector('dialog[open]')?.innerText.includes('¿Cerrar esta operación?')");await p.click(cdp.by_text('button','Seguir editando'));check('ui_escape_preserves_dirty_data_and_stock',await p.eval(quantity+".value==='4'") and stock()==initial_stock)
   for w,hh in [(1440,900),(375,812)]:
    await p.viewport(w,hh,w==375);await p.eval(quantity+".scrollIntoView({block:'center'})");await p.screenshot(OUT/f'recepcion-parcial-{c.n}-{w}.png');check(f'ui_partial_no_overflow_{w}',not(await p.overflow())['over'])
    check(f'ui_modal_body_no_overflow_{w}',await p.eval("(()=>{const e=document.querySelector('dialog[open] .erp-dialog-body');return e.scrollWidth<=e.clientWidth+1})()"))
   await p.eval("[...document.querySelectorAll('dialog[open] button')].find(e=>e.innerText==='Confirmar recepción').scrollIntoView({block:'center'})");await p.screenshot(OUT/f'recepcion-parcial-{c.n}-375-confirmar.png')
   await p.click(cdp.by_text('button','Confirmar recepción'));await p.wait("!document.querySelector('dialog[open]') && document.querySelector('.ordenes-pagos')?.innerText.includes('stock actualizado')",timeout=25);check('ui_receives_four_not_six',stock()==initial_stock+4)
   await p.click(cdp.by_text('button','Recibir compra'));await p.wait('!!'+quantity);check('ui_remaining_two_visible',await p.eval(quantity+".max==='2.0000' || "+quantity+".max==='2'"));await p.type(quantity,'2');await p.type("[...document.querySelectorAll('dialog[open] label')].find(e=>e.innerText.startsWith('Número de documento')).querySelector('input')",'F-PARCIAL-SEGUNDA')
   await p.click(cdp.by_text('button','Confirmar recepción'));await p.wait("!document.querySelector('dialog[open]')",timeout=25);check('ui_final_stock_six_once',stock()==initial_stock+6)
   summary=h.get(f"/api/ordenes-compra/{order['id']}/pagos").json();actual=next(x for x in summary['pagos'] if x['id']==pay['id']);check('ui_two_receipts_one_payment',sum(r['estado']=='CONFIRMADO' for r in actual['recepciones'])==2 and actual['recepcion_completa'] and Decimal(actual['detalles_pagados'][0]['cantidad_pendiente'])==0);check('ui_financial_amount_unchanged',Decimal(summary['importe_pagado'])==Decimal('28.32') and Decimal(summary['saldo_pendiente'])==0)
   check('ui_partial_no_frontend_errors',not p.exceptions and all(status<500 for status,url in p.responses))
   await p.goto('http://127.0.0.1:5291/maestros/productos?modal=excel');await p.wait("!!document.querySelector('dialog[open] select,dialog[open] input[type=file]')")
   selector="[...document.querySelectorAll('dialog[open] select')].find(e=>[...e.options].some(o=>o.textContent.includes("+json.dumps(next(x['codigo'] for x in c.cfg['almacenes'] if x['rol_operativo']=='PRINCIPAL'))+")))"
   if await p.eval('!!'+selector):
    value=await p.eval("[...("+selector+").options].find(o=>o.textContent.includes("+json.dumps(next(x['codigo'] for x in c.cfg['almacenes'] if x['rol_operativo']=='PRINCIPAL'))+")).value")
    # This controlled selector unmounts on change; verify navigation instead of the detached element's value.
    await p.eval("(()=>{const el=("+selector+");Object.getOwnPropertyDescriptor(HTMLSelectElement.prototype,'value').set.call(el,"+json.dumps(value)+");el.dispatchEvent(new Event('change',{bubbles:true}))})()")
    await p.wait("new URLSearchParams(location.search).get('almacen')==="+json.dumps(value))
   await p.wait("[...document.querySelectorAll('dialog[open] button')].some(e=>e.textContent.trim()==='Seleccionar archivo')")
   await p.click("[...document.querySelectorAll('dialog[open] button')].find(e=>e.textContent.trim()==='Seleccionar archivo')")
   await p.wait("!!document.querySelector('dialog[open] input[type=file]')")
   for w,hh in [(1440,900),(375,812)]:
    await p.viewport(w,hh,w==375);await asyncio.sleep(.2);check(f'product_excel_dialog_no_overflow_{w}',await p.eval("(()=>{const e=document.querySelector('dialog[open] .erp-dialog-body');return e.scrollWidth<=e.clientWidth+1})()"));await p.screenshot(OUT/f'regresion-productos-excel-{c.n}-{w}.png')
   check('product_excel_preview_never_changes_stock',stock()==initial_stock+6)
  except BaseException as error:
   (OUT/'PARTIAL_BROWSER_ERROR.json').write_text(json.dumps(dict(error=str(error),text=await p.eval('document.body.innerText'),exceptions=p.exceptions),ensure_ascii=False,indent=1),encoding='utf-8');await p.screenshot(OUT/'parcial-error.png');raise
  finally:await b.close()
 try:
  for _ in range(60):
   try:
    with urllib.request.urlopen('http://127.0.0.1:5291',timeout=1):break
   except OSError:time.sleep(.2)
  asyncio.run(test())
 finally:subprocess.run(['taskkill','/PID',str(proc.pid),'/T','/F'],capture_output=True);proc.wait(timeout=20);log.close();(OUT/'PARTIAL_FRONTEND_RECEIPT.json').write_text(json.dumps(dict(pid=proc.pid,port=5291,stopped=proc.poll() is not None)),encoding='utf-8')
