// UAT-005: capturas ANTES del formulario «Emitir GRE simulada» (código a9a32bd, sin autocompletado) en la instancia desechable DEV_UAT005.
// Solo abre el formulario: no emite nada. Escritorio 1440 y móvil 375. Contraseñas por entorno (DPAPI), nunca impresas.
const { chromium } = require(process.env.PWC);
const fs = require('fs'), path = require('path');
const BASE = process.env.BASE, OUT = process.env.OUT; fs.mkdirSync(OUT, { recursive: true });
async function elegir(p, etiqueta, texto, opcion) { const cb = p.getByRole('combobox', { name: etiqueta }); await cb.click(); await cb.fill(texto); await p.getByRole('option', { name: opcion }).first().click(); }
(async () => {
  const browser = await chromium.launch({ channel: 'msedge', headless: true });
  for (const [vista, viewport] of [['1440', { width: 1440, height: 900 }], ['375', { width: 375, height: 812 }]]) {
    const ctx = await browser.newContext({ viewport, hasTouch: viewport.width < 500, isMobile: viewport.width < 500 }); const p = await ctx.newPage();
    await p.goto(BASE + '/login'); await p.fill('input[name=username]', 'almacen.uat'); await p.fill('input[type=password]', process.env.PW_ALMACEN);
    await Promise.all([p.waitForURL(u => !u.pathname.startsWith('/login'), { timeout: 30000 }), p.keyboard.press('Enter')]);
    await p.goto(BASE + '/almacen/entregas'); await p.getByText('Entorno de prueba').waitFor({ timeout: 30000 });
    await elegir(p, 'Proyecto', 'Río', /Obra Ficticia Río Claro/); await elegir(p, 'Agregar material', 'MAT-CEM', /MAT-CEM/);
    const q = p.locator('.entregas-lineas input.q').first(); await q.fill('5'); await q.blur();
    await p.locator('.sim-panel').getByRole('button', { name: 'Emitir GRE simulada' }).click();
    const d = p.locator('dialog.erp-task-dialog[open]'); await d.getByLabel(/^Empresa emisora/).locator('option').nth(1).waitFor({ state: 'attached', timeout: 20000 });
    await p.waitForTimeout(800);
    const cuerpo = d.locator('.erp-dialog-body, .erp-task-dialog-body').first();
    const alto = await cuerpo.evaluate(e => e.scrollHeight).catch(() => 0), ventana = await cuerpo.evaluate(e => e.clientHeight).catch(() => 0);
    let i = 0;
    for (let y = 0; i < 8; y += Math.max(200, ventana - 80)) {
      await cuerpo.evaluate((e, y) => { e.scrollTop = y; }, y).catch(() => {}); await p.waitForTimeout(250);
      await p.screenshot({ path: path.join(OUT, `ANTES_${vista}_${String(++i).padStart(2, '0')}.png`) });
      if (y + ventana >= alto) break;
    }
    const campos = await d.locator('label, .erp-field-label').allTextContents();
    fs.writeFileSync(path.join(OUT, `ANTES_${vista}_campos.json`), JSON.stringify({ alto, ventana, capturas: i, campos: campos.map(c => c.trim()).filter(Boolean) }, null, 1));
    console.log('ANTES', vista, 'capturas', i, 'campos', campos.length);
    await ctx.close();
  }
  await browser.close();
})().catch(e => { console.error(e); process.exit(1); });
