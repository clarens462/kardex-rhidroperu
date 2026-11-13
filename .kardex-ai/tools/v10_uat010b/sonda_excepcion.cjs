// UAT-010B-UI-01: sonda de solo lectura del selector de usuarios en «Agregar excepción» (LOGISTICA → Requerimientos).
// Abre el diálogo, escribe «je», mide la lista y captura; cierra con Cancelar sin otorgar nada. FASE=ANTES|DESPUES nombra las capturas.
const { chromium } = require(process.env.PWC);
const fs = require('fs'), path = require('path');
const BASE = process.env.BASE, OUT = process.env.OUT, FASE = process.env.FASE || 'ANTES';
fs.mkdirSync(OUT, { recursive: true });
const VIEWPORTS = [[1440, 900], [1280, 800], [1024, 768], [390, 844]];
const R = [];
function ok(id, pass, info = '') { R.push({ id, pass: !!pass, info }); console.log(pass ? 'PASS' : 'FAIL', id, info ? '· ' + JSON.stringify(info).slice(0, 400) : ''); }

(async () => {
  const browser = await chromium.launch({ executablePath: process.env.CHROMIUM_EXE, headless: true });
  try {
    for (const [w, h] of VIEWPORTS) {
      const ctx = await browser.newContext({ viewport: { width: w, height: h }, hasTouch: w < 500, isMobile: w < 500 });
      const p = await ctx.newPage(); p.setDefaultTimeout(60000);
      const errores = []; p.on('pageerror', e => errores.push(String(e).slice(0, 200)));
      await p.goto(BASE + '/login'); await p.fill('input[name=username]', 'admin.uat'); await p.fill('input[type=password]', process.env.PW_ADMIN);
      await Promise.all([p.waitForURL(u => !u.pathname.startsWith('/login')), p.keyboard.press('Enter')]);
      await p.goto(BASE + '/maestros/areas'); await p.locator('.ar-lista table').waitFor();
      await p.locator('tr.fila', { has: p.locator('strong', { hasText: /^Logística y almacén$/ }) }).click();
      await p.getByRole('tab', { name: 'Requerimientos' }).click();
      await p.getByRole('button', { name: 'Agregar excepción' }).click();
      const d = p.locator('dialog.ar-dlg[open]'); await d.waitFor();
      await d.locator('input[name=ar-exc]').first().waitFor();
      const buscador = d.getByRole('searchbox', { name: 'Buscar usuario' });
      await buscador.fill('je'); await p.waitForTimeout(300);
      const m = await d.evaluate(dlg => {
        const lista = dlg.querySelector('[role=radiogroup][aria-label=Usuario]'), cu = dlg.querySelector('.cu'), s = getComputedStyle(lista);
        const opciones = [...lista.querySelectorAll('label')].map(l => { const r = l.getBoundingClientRect(), lr = lista.getBoundingClientRect(); return { texto: l.innerText.split('\n')[0], alto: Math.round(r.height), visible: r.top >= lr.top - 1 && r.bottom <= lr.bottom + 1 }; });
        return { dialogo: Math.round(dlg.getBoundingClientRect().height), cuerpo: { alto: cu.clientHeight, contenido: cu.scrollHeight },
          lista: { alto: lista.clientHeight, contenido: lista.scrollHeight, minHeight: s.minHeight, maxHeight: s.maxHeight, overflow: s.overflowY, flexShrink: s.flexShrink, clase: lista.className },
          opciones };
      });
      const id = `${FASE}_${w}`;
      await d.screenshot({ path: path.join(OUT, `${id}_dialogo_je.png`) });
      const completa = m.lista.contenido <= m.lista.alto + 1 && m.opciones.length > 0 && m.opciones.every(o => o.visible);
      ok(`LISTA_COMPLETA_${id}`, completa, m);
      // Teclado y selección, sin enviar nada.
      await buscador.fill('jefe.uat'); await p.waitForTimeout(200);
      const n = await d.locator('input[name=ar-exc]').count();
      ok(`BUSCA_POR_USUARIO_${id}`, n === 1, { coincidencias: n });
      await buscador.fill('Jefe UAT'); await p.waitForTimeout(200);
      ok(`BUSCA_POR_NOMBRE_${id}`, (await d.locator('input[name=ar-exc]').count()) === 1);
      const otorgar = d.getByRole('button', { name: 'Otorgar excepción' });
      ok(`OTORGAR_DESHABILITADO_SIN_ELECCION_${id}`, await otorgar.isDisabled());
      await d.locator('label.ar-radio', { hasText: 'jefe.uat' }).click();
      ok(`OTORGAR_DESHABILITADO_SIN_MOTIVO_${id}`, await otorgar.isDisabled());
      await d.locator('#ar-exc-m').fill('Prueba');
      ok(`OTORGAR_HABILITADO_CON_TODO_${id}`, await otorgar.isEnabled());
      await d.screenshot({ path: path.join(OUT, `${id}_seleccionado.png`) });
      await buscador.fill('zzz-sin-usuario'); await p.waitForTimeout(200);
      ok(`ESTADO_VACIO_${id}`, await d.getByText('Sin usuarios que coincidan.').isVisible());
      await d.getByRole('button', { name: 'Cancelar' }).click(); await d.waitFor({ state: 'detached' });
      ok(`SIN_ERRORES_JS_${id}`, !errores.length, errores);
      await ctx.close();
    }
  } finally { await browser.close(); }
  fs.writeFileSync(path.join(OUT, `SONDA_${FASE}.json`), JSON.stringify({ fase: FASE, total: R.length, pass: R.filter(r => r.pass).length, resultados: R }, null, 1));
  console.log(`TOTAL ${R.filter(r => r.pass).length}/${R.length}`);
})().catch(e => { console.error('ERROR', String(e).split('\n')[0]); process.exitCode = 1; });
