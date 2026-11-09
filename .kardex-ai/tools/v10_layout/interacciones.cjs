// UAT-003 interaction checks (real Edge): wheel, touchpad, touch gesture, keyboard, long forms/lists, wide tables,
// modals (scroll inside, header/actions reachable, background restored), route changes and back, UAT-002 viewer.
const { chromium } = require(process.env.PWC);
const fs = require('fs'), path = require('path');
process.on('unhandledRejection', e => { if (!/TargetClosedError|has been closed/.test(String(e))) { console.error('UNHANDLED', e); process.exitCode = 1; } });
const BASE = process.env.BASE, OUT = process.env.OUT, R = [];
const ok = (id, pass, info = '') => { R.push({ id, pass: !!pass, info: String(info).slice(0, 300) }); console.log(pass ? 'PASS' : 'FAIL', id, info ? '· ' + String(info).slice(0, 220) : ''); };
const caso = async (id, fn) => { try { await fn(); } catch (e) { ok(id, false, 'EXCEPCION ' + e.message.split('\n')[0]); } };
const asentar = async p => { await p.waitForLoadState('networkidle', { timeout: 15000 }).catch(() => {}); await p.waitForFunction(() => ![...document.querySelectorAll('.erp-state-loading')].some(e => e.offsetParent), null, { timeout: 15000 }).catch(() => {}); await p.waitForTimeout(500); };
const estado = p => p.evaluate(() => { const m = document.querySelector('.kx-main'), d = document.scrollingElement;
  return { main: m ? Math.round(m.scrollTop) : null, mainMax: m ? m.scrollHeight - m.clientHeight : null, doc: Math.round(d.scrollTop), docMax: d.scrollHeight - innerHeight, docW: d.scrollWidth - innerWidth, body: document.body.style.overflow }; });
async function sesion(browser, w, h, usuario = 'admin.uat', clave = process.env.PW_ADMIN) {
  const ctx = await browser.newContext({ viewport: { width: w, height: h }, hasTouch: w < 500 }); const p = await ctx.newPage();
  await p.goto(BASE + '/login'); await p.fill('input[name=username]', usuario); await p.fill('input[type=password]', clave);
  await Promise.all([p.waitForURL(u => !u.pathname.startsWith('/login'), { timeout: 30000 }), p.keyboard.press('Enter')]); return { ctx, p };
}
async function detalleOrden(p) { await p.goto(BASE + '/almacen/compras?seccion=ordenes'); await asentar(p); await p.getByRole('button', { name: 'Ver detalle' }).first().click(); await asentar(p); }
async function centroMain(p) { const r = await p.locator('.kx-main').boundingBox(); await p.mouse.move(r.x + r.width / 2, r.y + Math.min(r.height / 2, 300)); }

(async () => {
  const browser = await chromium.launch({ channel: 'msedge', headless: true });
  for (const [w, h] of [[1728, 900], [1440, 900], [1366, 768], [375, 812]].filter(([x]) => !process.env.SOLO_W || process.env.SOLO_W.split(',').includes(String(x)))) {
    const V = `${w}x${h}`, { ctx, p } = await sesion(browser, w, h);
    await caso(`WHEEL_ORDENES_${V}`, async () => {
      await detalleOrden(p); await centroMain(p);
      for (let i = 0; i < 12; i++) { await p.mouse.wheel(0, 400); await p.waitForTimeout(60); }
      await p.waitForTimeout(400); const e = await estado(p);
      const ultimo = await p.evaluate(() => { const els = [...document.querySelectorAll('.kx-main *')].filter(x => x.offsetParent && !x.children.length && x.getBoundingClientRect().height > 4); const r = els.at(-1).getBoundingClientRect(); return { bottom: Math.round(r.bottom), vh: innerHeight, mb: document.querySelector('.mb')?.offsetParent ? Math.round(document.querySelector('.mb').getBoundingClientRect().top) : innerHeight }; });
      ok(`WHEEL_ORDENES_${V}`, e.main > 0 && e.docMax <= 0 && e.doc === 0 && ultimo.bottom <= ultimo.mb + 1, `main=${e.main}/${e.mainMax} documento_desplazable=${e.docMax} ultimo_elemento_bottom=${ultimo.bottom} limite=${ultimo.mb}`);
      await p.screenshot({ path: path.join(OUT, `ordenes-detalle-final-${w}.png`) });
    });
    await caso(`TOUCHPAD_${V}`, async () => { // many small deltas, like a touchpad
      await p.evaluate(() => { document.querySelector('.kx-main').scrollTop = 0; }); await centroMain(p);
      for (let i = 0; i < 40; i++) { await p.mouse.wheel(0, 25); await p.waitForTimeout(16); }
      await p.waitForTimeout(300); const e = await estado(p); ok(`TOUCHPAD_${V}`, e.main >= 600 * 0.9 || e.main === e.mainMax, `main=${e.main} (esperado ~1000 o el final ${e.mainMax}) doc=${e.doc}`);
    });
    if (w < 500) await caso(`TOUCH_GESTURE_${V}`, async () => {
      await p.evaluate(() => { document.querySelector('.kx-main').scrollTop = 0; });
      // real touch events (synthesizeScrollGesture does not act in headless Edge)
      const cdp = await p.context().newCDPSession(p); const t = (type, y) => cdp.send('Input.dispatchTouchEvent', { type, touchPoints: type === 'touchEnd' ? [] : [{ x: 180, y }] });
      await t('touchStart', 600); for (let y = 590; y >= 200; y -= 15) { await t('touchMove', y); await p.waitForTimeout(8); } await t('touchEnd');
      await p.waitForTimeout(500); const e = await estado(p); ok(`TOUCH_GESTURE_${V}`, e.main > 200 && e.doc === 0 && e.docW <= 0, `main=${e.main} doc=${e.doc} horizontal_global=${e.docW}`);
    });
    await caso(`KEYBOARD_${V}`, async () => {
      await p.goto(BASE + '/almacen/movimientos'); await asentar(p);
      // start sequential navigation at the top of the document (as after loading the page)
      await p.evaluate(() => { document.activeElement?.blur?.(); document.body.tabIndex = -1; document.body.focus(); document.body.removeAttribute('tabindex'); });
      await p.keyboard.press('Tab'); const skip = await p.evaluate(() => document.activeElement?.textContent?.trim());
      if (skip !== 'Saltar al contenido') throw new Error(`primer Tab en "${skip}"`); // never press Enter on another control
      await p.keyboard.press('Enter');
      const foco = await p.evaluate(() => document.activeElement?.id); for (let i = 0; i < 3; i++) await p.keyboard.press('PageDown'); await p.waitForTimeout(400);
      const e1 = await estado(p); await p.keyboard.press('End'); await p.waitForTimeout(400); const e2 = await estado(p);
      // Tab to the last focusable control of the page: it must be scrolled into view
      await p.evaluate(() => { const c = [...document.querySelectorAll('.kx-main button, .kx-main a[href], .kx-main input, .kx-main select')].filter(x => x.offsetParent && !x.disabled).at(-1); c?.focus(); });
      const visible = await p.evaluate(() => { const r = document.activeElement.getBoundingClientRect(); const lim = document.querySelector('.mb')?.offsetParent ? document.querySelector('.mb').getBoundingClientRect().top : innerHeight; return r.top >= 0 && r.bottom <= lim + 1; });
      ok(`KEYBOARD_${V}`, skip === 'Saltar al contenido' && foco === 'main-content' && (e1.mainMax <= 0 || e1.main > 0) && (e2.mainMax <= 0 || e2.main >= e2.mainMax - 2) && visible, `skip="${skip}" foco=${foco} pagedown=${e1.main}/${e1.mainMax} end=${e2.main} ultimo_control_visible=${visible}`);
    });
    await caso(`LONG_FORM_${V}`, async () => {
      await p.goto(BASE + '/almacen/ajustes'); await asentar(p);
      await p.evaluate(() => { const m = document.querySelector('.kx-main'); m.scrollTop = m.scrollHeight; }); await p.waitForTimeout(300);
      const r = await p.evaluate(() => { const b = [...document.querySelectorAll('.kx-main button')].filter(x => x.offsetParent).at(-1); const rc = b.getBoundingClientRect(); const lim = document.querySelector('.mb')?.offsetParent ? document.querySelector('.mb').getBoundingClientRect().top : innerHeight; return { t: b.textContent.trim().slice(0, 30), bottom: Math.round(rc.bottom), lim: Math.round(lim), docW: document.scrollingElement.scrollWidth - innerWidth }; });
      const e = await estado(p); ok(`LONG_FORM_${V}`, r.bottom <= r.lim + 1 && e.docMax <= 0 && r.docW <= 0, `ultimo_boton="${r.t}" bottom=${r.bottom} limite=${r.lim} doc=${e.docMax}`);
      if (w === 1440 || w === 375) await p.screenshot({ path: path.join(OUT, `ajustes-final-${w}.png`) });
    });
    await caso(`LONG_LIST_${V}`, async () => {
      await p.goto(BASE + '/almacen/stock'); await asentar(p); await centroMain(p);
      for (let i = 0; i < 20; i++) await p.mouse.wheel(0, 500); await p.waitForTimeout(400); const e = await estado(p);
      ok(`LONG_LIST_${V}`, (e.mainMax <= 0 || e.main >= e.mainMax - 2) && e.docMax <= 0, `main=${e.main}/${e.mainMax} doc=${e.docMax}`);
    });
    await caso(`WIDE_TABLE_${V}`, async () => {
      await p.goto(BASE + '/documentos'); await asentar(p);
      const r = await p.evaluate(() => { const t = document.querySelector('.documentos-table-wrap'); return t ? { sw: t.scrollWidth, cw: t.clientWidth, docW: document.scrollingElement.scrollWidth - innerWidth, mainW: document.querySelector('.kx-main').scrollWidth - document.querySelector('.kx-main').clientWidth } : null; });
      if (!r) { ok(`WIDE_TABLE_${V}`, true, 'sin tabla (vista móvil en tarjetas)'); return; }
      await p.locator('.documentos-table-wrap').focus(); for (let i = 0; i < 8; i++) await p.keyboard.press('ArrowRight'); await p.waitForTimeout(300);
      const sl = await p.evaluate(() => document.querySelector('.documentos-table-wrap').scrollLeft);
      ok(`WIDE_TABLE_${V}`, r.docW <= 0 && r.mainW <= 0 && (r.sw <= r.cw || sl > 0), `tabla=${r.sw}/${r.cw} scroll_local_teclado=${sl} global_doc=${r.docW} global_main=${r.mainW}`);
    });
    await caso(`MODAL_${V}`, async () => {
      await p.goto(BASE + '/almacen/compras?seccion=historial'); await asentar(p);
      await p.evaluate(() => { const m = document.querySelector('.kx-main'); m.scrollTop = Math.min(250, m.scrollHeight); }); const antes = await estado(p);
      const boton = p.locator('.kx-main tr, .kx-main li, .kx-main article').filter({ has: p.getByRole('button') }).first().getByRole('button').first();
      await boton.click(); const dlg = p.locator('dialog[open]').first(); await dlg.waitFor(); await asentar(p);
      const g = await dlg.evaluate(d => { const r = d.getBoundingClientRect(), hd = d.querySelector('.erp-dialog-header')?.getBoundingClientRect(), b = d.querySelector('.erp-dialog-body'); const close = d.querySelector('.erp-dialog-header button, .erp-dialog-actions button')?.getBoundingClientRect();
        return { dentro: r.top >= -1 && r.bottom <= innerHeight + 1 && r.left >= -1 && r.right <= innerWidth + 1, header: hd ? hd.top >= -1 : true, cerrarVisible: close ? close.top >= 0 && close.bottom <= innerHeight : false, cuerpoScroll: b ? b.scrollHeight > b.clientHeight : false, cuerpoOverflow: b ? getComputedStyle(b).overflowY : '' }; });
      // the dialog body scrolls inside; the page behind does not move
      await p.mouse.move(w / 2, h / 2); await p.mouse.wheel(0, 800); await p.waitForTimeout(300);
      const durante = await estado(p);
      const bodyScroll = await dlg.evaluate(d => d.querySelector('.erp-dialog-body')?.scrollTop ?? 0);
      await p.keyboard.press('Escape'); await dlg.waitFor({ state: 'hidden', timeout: 5000 }).catch(() => {}); await p.waitForTimeout(300);
      const despues = await estado(p); const foco = await p.evaluate(() => document.activeElement?.tagName);
      await centroMain(p); await p.mouse.wheel(0, 300); await p.waitForTimeout(300); const rueda = await estado(p);
      ok(`MODAL_${V}`, g.dentro && g.header && g.cerrarVisible && durante.main === antes.main && durante.doc === 0 && (!g.cuerpoScroll || bodyScroll > 0) && despues.body === '' && despues.main === antes.main && (rueda.mainMax <= 0 || rueda.main > despues.main || rueda.main === rueda.mainMax) && foco === 'BUTTON',
        `modal_dentro=${g.dentro} cerrar_visible=${g.cerrarVisible} cuerpo_desplazable=${g.cuerpoScroll}/${bodyScroll} fondo_quieto=${durante.main === antes.main} body_overflow_tras_cerrar="${despues.body}" scroll_conservado=${despues.main}/${antes.main} rueda_tras_cerrar=${rueda.main} foco=${foco}`);
      if (w === 1440 || w === 375) { await boton.click(); await p.locator('dialog[open]').first().waitFor(); await asentar(p); await p.screenshot({ path: path.join(OUT, `modal-historial-${w}.png`) }); await p.keyboard.press('Escape'); }
    });
    await caso(`TASK_DIALOG_SCROLL_LOCK_${V}`, async () => {
      await p.goto(BASE + '/almacen/compras?seccion=historial'); await asentar(p);
      const ev = p.getByRole('button', { name: /Consultar evidencias de compras/ }); if (!(await ev.count())) { ok(`TASK_DIALOG_SCROLL_LOCK_${V}`, true, 'sin botón en esta vista'); return; }
      await ev.click(); await p.locator('dialog.erp-task-dialog[open]').waitFor(); const durante = await estado(p);
      await p.keyboard.press('Escape'); await p.waitForTimeout(400); const despues = await estado(p);
      await centroMain(p); await p.mouse.wheel(0, 300); await p.waitForTimeout(300); const r = await estado(p);
      ok(`TASK_DIALOG_SCROLL_LOCK_${V}`, durante.body === 'hidden' && despues.body === '' && (r.mainMax <= 0 || r.main > 0), `body_durante="${durante.body}" body_despues="${despues.body}" rueda_despues=${r.main}/${r.mainMax}`);
    });
    await caso(`ROUTE_CHANGE_AND_BACK_${V}`, async () => {
      await p.goto(BASE + '/almacen/movimientos'); await asentar(p);
      await p.evaluate(() => { const m = document.querySelector('.kx-main'); m.scrollTop = Math.min(900, m.scrollHeight - m.clientHeight); m.dispatchEvent(new Event('scroll')); }); await p.waitForTimeout(200);
      const origen = await estado(p);
      await p.evaluate(() => { const a = [...document.querySelectorAll('a[href="/almacen/stock"]')].find(x => x.offsetParent); a.click(); }); await asentar(p);
      const nueva = await estado(p);
      await p.goBack(); await asentar(p); await p.waitForTimeout(600); const vuelta = await estado(p);
      ok(`ROUTE_CHANGE_AND_BACK_${V}`, nueva.main === 0 && nueva.doc === 0 && (origen.main === 0 || Math.abs(vuelta.main - origen.main) <= 40), `origen=${origen.main} nueva_pantalla=${nueva.main} al_volver=${vuelta.main}`);
    });
    await caso(`VIEWER_UAT002_${V}`, async () => {
      await detalleOrden(p); await p.getByRole('button', { name: 'Ver PDF' }).click();
      const v = p.locator('dialog.erp-private-file-preview[open]'); await v.locator('iframe.erp-preview-pdf').waitFor({ timeout: 20000 });
      const g = await v.evaluate(d => { const r = d.getBoundingClientRect(), i = d.querySelector('iframe').getBoundingClientRect(); const bs = [...d.querySelectorAll('.erp-dialog-actions button')].map(b => { const x = b.getBoundingClientRect(); return x.top >= 0 && x.bottom <= innerHeight && x.right <= innerWidth && x.height >= 36; });
        return { dentro: r.top >= -1 && r.bottom <= innerHeight + 1 && r.right <= innerWidth + 1, iframeH: Math.round(i.height), botones: bs, docW: document.scrollingElement.scrollWidth - innerWidth }; });
      const durante = await estado(p);
      const [d] = await Promise.all([p.waitForEvent('download', { timeout: 15000 }), v.getByRole('button', { name: 'Descargar' }).click()]);
      const f = path.join(OUT, `pdf-${w}.pdf`); await d.saveAs(f); const pdf = fs.readFileSync(f).subarray(0, 5).toString();
      await v.getByRole('button', { name: 'Cerrar' }).click(); await p.waitForTimeout(300); const despues = await estado(p); const foco = await p.evaluate(() => document.activeElement?.textContent?.trim());
      ok(`VIEWER_UAT002_${V}`, g.dentro && g.iframeH > 300 && g.botones.every(Boolean) && g.botones.length === 2 && pdf === '%PDF-' && durante.body === 'hidden' && despues.body === '' && foco === 'Ver PDF' && g.docW <= 0,
        `visor_dentro=${g.dentro} alto_pdf=${g.iframeH} botones_ok=${g.botones} descarga=${pdf} body_restaurado="${despues.body}" foco="${foco}"`);
      if (w === 1440 || w === 375) { await p.getByRole('button', { name: 'Ver PDF' }).click(); await p.locator('dialog.erp-private-file-preview[open] iframe').waitFor(); await p.waitForTimeout(1500); await p.screenshot({ path: path.join(OUT, `visor-pdf-${w}.png`) }); await p.keyboard.press('Escape'); }
    });
    await ctx.close();
  }
  // UAT-001: OC PDF without Content-Disposition unless ?descargar=true (through the same proxy the app uses)
  await caso('UAT001_HEADERS', async () => {
    const { ctx, p } = await sesion(browser, 1440, 900);
    const h = await p.evaluate(async () => { const t = localStorage.getItem('kardex_access_token'); const a = await fetch('/api/ordenes-compra/1/pdf', { headers: { Authorization: 'Bearer ' + t } }); const b = await fetch('/api/ordenes-compra/1/pdf?descargar=true', { headers: { Authorization: 'Bearer ' + t } });
      return { a: a.headers.get('content-disposition'), b: b.headers.get('content-disposition'), firma: new TextDecoder().decode((await a.arrayBuffer()).slice(0, 5)) }; });
    ok('UAT001_HEADERS', h.a === null && /^attachment/.test(h.b || '') && h.firma === '%PDF-', JSON.stringify(h)); await ctx.close();
  });
  await caso('PORTAL_PROVEEDOR_375', async () => {
    const { ctx, p } = await sesion(browser, 375, 812, 'proveedor.uat', process.env.PW_PROVEEDOR); await p.goto(BASE + '/proveedor/ordenes'); await asentar(p);
    const e = await p.evaluate(() => ({ docW: document.scrollingElement.scrollWidth - innerWidth, scrollers: [...document.querySelectorAll('body *')].filter(x => /auto|scroll/.test(getComputedStyle(x).overflowY) && x.scrollHeight > x.clientHeight + 2 && !x.closest('dialog')).length }));
    ok('PORTAL_PROVEEDOR_375', e.docW <= 0 && e.scrollers === 0, `horizontal=${e.docW} regiones_verticales_internas=${e.scrollers} (el portal usa el scroll del documento)`); await ctx.close();
  });
  fs.writeFileSync(path.join(OUT, 'interacciones.json'), JSON.stringify(R, null, 1));
  console.log(`TOTAL ${R.length} PASS ${R.filter(x => x.pass).length} FAIL ${R.filter(x => !x.pass).length}`);
  await browser.close();
})().catch(e => { console.error('FATAL', e); process.exit(1); });
