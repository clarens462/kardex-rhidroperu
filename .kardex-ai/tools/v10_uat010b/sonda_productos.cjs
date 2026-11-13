// UAT-010B-UI-01, hallazgo separado: revisión de solo lectura de «Elegir productos» (DlgProductos, lista .ar-productos).
// Busca un área cuya pestaña Almacenes y productos ofrezca «Elegir productos», abre el diálogo y mide la lista con distintas alturas de ventana.
// Cierra con Cancelar: no guarda nada.
const { chromium } = require(process.env.PWC);
const fs = require('fs'), path = require('path');
const BASE = process.env.BASE, OUT = process.env.OUT;
fs.mkdirSync(OUT, { recursive: true });
const VIEWPORTS = [[1440, 900], [1366, 640], [1280, 720], [1024, 768], [1024, 600], [390, 844], [844, 390]];
const R = [];

(async () => {
  const browser = await chromium.launch({ executablePath: process.env.CHROMIUM_EXE, headless: true });
  try {
    let areaNombre = 'Logística y almacén';
    for (const [w, h] of VIEWPORTS) {
      const ctx = await browser.newContext({ viewport: { width: w, height: h }, hasTouch: w < 500, isMobile: w < 500 });
      const p = await ctx.newPage(); p.setDefaultTimeout(60000);
      // Solo en esta sesión: las respuestas GET muestran el catálogo como «Solo una lista» para que aparezca «Elegir productos». Ninguna escritura se intercepta ni se envía.
      await p.route('**/api/**', async route => { const q = route.request(); if (q.method() !== 'GET') return route.continue();
        try { const r = await route.fetch(); const b = await r.text(); await route.fulfill({ response: r, body: b.replace(/"catalogo_abierto":\s*true/g, '"catalogo_abierto":false') }); } catch { /* página cerrándose */ } });
      p.on('request', q => { if (q.method() !== 'GET' && q.url().includes('/api/') && !q.url().includes('/auth/')) console.log('ESCRITURA_NO_ESPERADA', q.method(), q.url()); });
      await p.goto(BASE + '/login'); await p.fill('input[name=username]', 'admin.uat'); await p.fill('input[type=password]', process.env.PW_ADMIN);
      await Promise.all([p.waitForURL(u => !u.pathname.startsWith('/login')), p.keyboard.press('Enter')]);
      await p.goto(BASE + '/maestros/areas'); await p.locator('.ar-lista table').waitFor();
      const nombres = areaNombre ? [areaNombre] : await p.locator('tr.fila strong').allInnerTexts();
      let boton;
      for (const nombre of nombres) {
        await p.locator('tr.fila', { has: p.locator('strong', { hasText: new RegExp(`^${nombre.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')}$`) }) }).first().click();
        const tab = p.getByRole('tab', { name: 'Almacenes y productos' }); if (!(await tab.waitFor({ timeout: 10000 }).then(() => true, () => false))) continue;
        await tab.click(); await p.waitForTimeout(500);
        const b = p.getByRole('button', { name: /Elegir productos/ }).first();
        if (await b.waitFor({ timeout: 10000 }).then(() => true, () => false)) { areaNombre = nombre; boton = b; break; }
      }
      if (!boton) { R.push({ viewport: `${w}x${h}`, encontrado: false }); console.log('SIN_BOTON', w, h); await p.unrouteAll({ behavior: 'ignoreErrors' }); await ctx.close(); break; }
      await boton.click();
      const d = p.locator('dialog.ar-dlg[open]'); await d.waitFor();
      await p.waitForFunction(() => document.querySelector('dialog[open] .ar-productos label') || document.querySelector('dialog[open] .ar-productos p'), null, { timeout: 15000 });
      const m = await d.evaluate(dlg => { const l = dlg.querySelector('.ar-productos'), cu = dlg.querySelector('.cu');
        return { dialogo: Math.round(dlg.getBoundingClientRect().height), cuerpo: { alto: cu.clientHeight, contenido: cu.scrollHeight }, lista: { alto: l.clientHeight, contenido: l.scrollHeight, filas: l.querySelectorAll('label').length } }; });
      const colapsada = m.lista.alto < Math.min(m.lista.contenido, 120);
      const fila = { viewport: `${w}x${h}`, area: areaNombre, ...m, colapsada };
      R.push(fila); console.log(colapsada ? 'COLAPSA' : 'OK', JSON.stringify(fila));
      await d.screenshot({ path: path.join(OUT, `PRODUCTOS_${w}x${h}.png`) });
      await d.getByRole('button', { name: 'Cancelar' }).click(); await d.waitFor({ state: 'detached' });
      await p.unrouteAll({ behavior: 'ignoreErrors' }); await ctx.close();
    }
  } finally { await browser.close(); }
  fs.writeFileSync(path.join(OUT, 'SONDA_PRODUCTOS.json'), JSON.stringify(R, null, 1));
})().catch(e => { console.error('ERROR', String(e).split('\n')[0]); process.exitCode = 1; });
