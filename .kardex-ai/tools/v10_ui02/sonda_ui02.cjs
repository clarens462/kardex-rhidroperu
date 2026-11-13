// DEV_UI02: sonda de «Elegir productos» (DlgProductos). Solo lectura: cierra con Cancelar o Escape y nunca pulsa «Guardar lista».
// Para cada resolución y tamaño de lista (búsqueda UI02-UNICO = 1, UI02-CINCO = 5, UI02-DIECIOCHO = 18, vacía = todos, más de 30) mide la lista, el
// cuerpo y el pie del diálogo; después búsqueda por código, descripción y marca, selección con ratón y teclado, lista larga, foco visible y Escape.
const { chromium } = require(process.env.PWC);
const fs = require('fs'), path = require('path');
const BASE = process.env.BASE, OUT = process.env.OUT, FASE = process.env.FASE || 'ANTES';
fs.mkdirSync(OUT, { recursive: true });
const VIEWPORTS = [[1440, 900], [1280, 800], [1024, 600], [844, 390], [390, 844]];
const LISTAS = [['1', 'UI02-UNICO'], ['5', 'UI02-CINCO'], ['18', 'UI02-DIECIOCHO'], ['todos', '']];
const R = [];
const ok = (id, pass, info = '') => { R.push({ id, pass: !!pass, info }); console.log(pass ? 'PASS' : 'FAIL', id, info ? '· ' + JSON.stringify(info).slice(0, 360) : ''); };

async function abrir(p) {
  await p.goto(BASE + '/maestros/areas'); await p.locator('.ar-lista table').waitFor();
  await p.locator('tr.fila', { has: p.locator('strong', { hasText: /^Logística y almacén$/ }) }).first().click();
  const tab = p.getByRole('tab', { name: 'Almacenes y productos' }); await tab.waitFor(); await tab.click();
  const b = p.getByRole('button', { name: /Elegir productos/ }).first(); await b.waitFor(); await b.click();
  const d = p.locator('dialog.ar-dlg[open]'); await d.waitFor();
  await p.waitForFunction(() => document.querySelector('dialog[open] .ar-productos label, dialog[open] .ar-productos p'));
  return d;
}
async function buscar(p, d, termino, filas) {
  await d.getByRole('searchbox', { name: 'Buscar producto' }).fill(termino);
  await p.waitForFunction(n => { const l = document.querySelectorAll('dialog[open] .ar-productos label').length; return n === null ? l > 30 : l === n; }, filas, { timeout: 15000 }).catch(() => {});
  await p.waitForTimeout(150);
}
const medir = d => d.evaluate(dlg => {
  const l = dlg.querySelector('.ar-productos'), cu = dlg.querySelector('.cu'), pie = dlg.querySelector('footer'), r = dlg.getBoundingClientRect(), s = getComputedStyle(l);
  return { dialogo: { alto: Math.round(r.height), dentro: r.top >= -1 && r.bottom <= innerHeight + 1 && r.left >= -1 && r.right <= innerWidth + 1 },
    cuerpo: { alto: cu.clientHeight, contenido: cu.scrollHeight, overflow: getComputedStyle(cu).overflowY },
    lista: { alto: l.clientHeight, contenido: l.scrollHeight, filas: l.querySelectorAll('label').length, flexShrink: s.flexShrink, maxHeight: s.maxHeight, overflow: s.overflowY },
    pie_visible: pie.getBoundingClientRect().bottom <= innerHeight + 1, desborde_h: document.documentElement.scrollWidth - innerWidth };
});

(async () => {
  const browser = await chromium.launch({ executablePath: process.env.CHROMIUM_EXE, headless: true });
  try {
    for (const [w, h] of VIEWPORTS) {
      const ctx = await browser.newContext({ viewport: { width: w, height: h }, hasTouch: w < 500, isMobile: w < 500 });
      const p = await ctx.newPage(); p.setDefaultTimeout(60000); const err = []; p.on('pageerror', e => err.push(String(e).slice(0, 160)));
      await p.goto(BASE + '/login'); await p.fill('input[name=username]', 'admin.uat'); await p.fill('input[type=password]', process.env.PW_ADMIN);
      await Promise.all([p.waitForURL(u => !u.pathname.startsWith('/login')), p.keyboard.press('Enter')]);
      const d = await abrir(p), id = `${FASE}_${w}x${h}`;
      for (const [n, termino] of LISTAS) {
        await buscar(p, d, termino, n === 'todos' ? null : Number(n));
        const m = await medir(d);
        // Legible: la lista muestra todo su contenido o, si es larga, al menos 160 px (unas 5 filas) con desplazamiento propio.
        const legible = m.lista.alto >= Math.min(m.lista.contenido, 160) - 1;
        // El cuerpo del diálogo debe poder desplazarse hasta el final: la paginación queda alcanzable.
        await d.evaluate(dlg => { const cu = dlg.querySelector('.cu'); cu.scrollTop = cu.scrollHeight; });
        const paginacion = await d.evaluate(dlg => { const b = dlg.querySelector('.ar-cambio').getBoundingClientRect(), cu = dlg.querySelector('.cu').getBoundingClientRect(); return b.top >= cu.top - 1 && b.bottom <= cu.bottom + 1; });
        await d.evaluate(dlg => { dlg.querySelector('.cu').scrollTop = 0; });
        ok(`LISTA_${id}_${n}`, legible && m.dialogo.dentro && m.pie_visible && m.desborde_h <= 0 && paginacion, { ...m, paginacion_alcanzable: paginacion });
        if (n === '18' || n === 'todos') await d.screenshot({ path: path.join(OUT, `${id}_lista_${n}.png`) });
      }
      // Búsqueda por código, descripción y marca (la resuelve el servidor).
      const filas = async t => { await buscar(p, d, t, -1); await p.waitForTimeout(500); return d.locator('.ar-productos label').count(); };
      const cod = await filas('UI02-CINCO-03'), desc = await filas('Producto cinco de prueba'), marca = await filas('MARCACINCO');
      ok(`BUSQUEDA_${id}`, cod === 1 && desc === 5 && marca === 5, { codigo: cod, descripcion: desc, marca });
      const vacio = await filas('zzz-no-existe'); ok(`ESTADO_VACIO_${id}`, vacio === 0 && await d.getByText('Sin productos.').isVisible());
      // Selección con ratón y con teclado; lista larga: el último producto se alcanza y se marca.
      await buscar(p, d, '', null);
      const contador = () => d.locator('footer .izq').innerText();
      const c0 = await contador();
      await d.locator('.ar-productos label').first().click(); const c1 = await contador();
      await d.locator('.ar-productos input.ar-chk').nth(1).focus(); await p.keyboard.press('Space'); const c2 = await contador();
      const foco = await p.evaluate(() => { const e = document.activeElement, l = e?.closest('label'), s = getComputedStyle(e), sl = l ? getComputedStyle(l) : null;
        return { checkbox: e?.type === 'checkbox', outline: s.outlineStyle !== 'none' && s.outlineWidth !== '0px', label: sl ? sl.outlineStyle !== 'none' : false }; });
      const ultimo = d.locator('.ar-productos label').last(); await ultimo.scrollIntoViewIfNeeded(); await ultimo.click(); const c3 = await contador();
      ok(`SELECCION_RATON_TECLADO_${id}`, c0 !== c1 && c1 !== c2 && c2 !== c3 && foco.checkbox, { contadores: [c0, c1, c2, c3], foco });
      ok(`FOCO_VISIBLE_${id}`, foco.outline || foco.label, foco);
      await p.keyboard.press('Escape'); await d.waitFor({ state: 'detached' });
      ok(`ESCAPE_DEVUELVE_FOCO_${id}`, (await p.evaluate(() => document.activeElement?.textContent?.trim() || '')).startsWith('Elegir productos'));
      ok(`SIN_ERRORES_JS_${id}`, !err.length, err);
      await ctx.close();
    }
  } finally { await browser.close(); }
  fs.writeFileSync(path.join(OUT, `SONDA_UI02_${FASE}.json`), JSON.stringify({ fase: FASE, total: R.length, pass: R.filter(r => r.pass).length, resultados: R }, null, 1));
  console.log(`TOTAL ${R.filter(r => r.pass).length}/${R.length}`);
})().catch(e => { console.error('ERROR', String(e).split('\n')[0]); process.exitCode = 1; });
