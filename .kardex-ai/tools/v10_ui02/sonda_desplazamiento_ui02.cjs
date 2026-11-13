// DEV_UI02: el desplazamiento no queda bloqueado. A 844×390, con todos los productos, la rueda sobre la lista la recorre y, al llegar a su final,
// sigue desplazando el cuerpo del diálogo hasta la paginación. Solo lectura: cierra con Escape.
const { chromium } = require(process.env.PWC);
const fs = require('fs'), path = require('path');
const BASE = process.env.BASE, OUT = process.env.OUT, FASE = process.env.FASE || 'ANTES';
fs.mkdirSync(OUT, { recursive: true });
(async () => {
  const browser = await chromium.launch({ executablePath: process.env.CHROMIUM_EXE, headless: true });
  const p = await (await browser.newContext({ viewport: { width: 844, height: 390 } })).newPage(); p.setDefaultTimeout(60000);
  await p.goto(BASE + '/login'); await p.fill('input[name=username]', 'admin.uat'); await p.fill('input[type=password]', process.env.PW_ADMIN);
  await Promise.all([p.waitForURL(u => !u.pathname.startsWith('/login')), p.keyboard.press('Enter')]);
  await p.goto(BASE + '/maestros/areas'); await p.locator('.ar-lista table').waitFor();
  await p.locator('tr.fila', { has: p.locator('strong', { hasText: /^Logística y almacén$/ }) }).first().click();
  const tab = p.getByRole('tab', { name: 'Almacenes y productos' }); await tab.waitFor(); await tab.click();
  const b = p.getByRole('button', { name: /Elegir productos/ }).first(); await b.waitFor(); await b.click();
  const d = p.locator('dialog.ar-dlg[open]'); await d.waitFor(); await p.waitForFunction(() => document.querySelectorAll('dialog[open] .ar-productos label').length > 30);
  const caja = await d.locator('.ar-productos').boundingBox(); await p.mouse.move(caja.x + caja.width / 2, caja.y + Math.min(caja.height / 2, 40));
  for (let i = 0; i < 40; i++) { await p.mouse.wheel(0, 120); await p.waitForTimeout(30); }
  const m = await d.evaluate(dlg => { const l = dlg.querySelector('.ar-productos'), cu = dlg.querySelector('.cu'), pg = dlg.querySelector('.ar-cambio').getBoundingClientRect(), c = cu.getBoundingClientRect();
    return { lista_al_final: Math.abs(l.scrollTop + l.clientHeight - l.scrollHeight) <= 2, cuerpo_scrollTop: cu.scrollTop, cuerpo_max: cu.scrollHeight - cu.clientHeight,
             paginacion_visible: pg.top >= c.top - 1 && pg.bottom <= c.bottom + 1 }; });
  await d.screenshot({ path: path.join(OUT, `${FASE}_844x390_tras_rueda.png`) });
  await p.keyboard.press('Escape'); await d.waitFor({ state: 'detached' });
  const ok = m.lista_al_final && (m.cuerpo_max === 0 || m.paginacion_visible);
  console.log(ok ? 'PASS' : 'FAIL', `DESPLAZAMIENTO_NO_BLOQUEADO_${FASE}`, JSON.stringify(m));
  fs.writeFileSync(path.join(OUT, `DESPLAZAMIENTO_${FASE}.json`), JSON.stringify({ ok, ...m }, null, 1));
  await browser.close();
})().catch(e => { console.error('ERROR', String(e).split('\n')[0]); process.exitCode = 1; });
