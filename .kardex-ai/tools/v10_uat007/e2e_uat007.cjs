// UAT-007 E2E desde la interfaz real (Edge) contra la instancia DESECHABLE DEV_UAT007 (5270), restaurada a la sembrada. Datos ficticios; contraseñas por
// entorno (DPAPI), nunca impresas. Escritorio 1440: Configuración de entregas (lectura, teclado, confirmación, cancelación, historial), modo A (pendiente de
// aprobación, mensaje UAT-006, aprobación por el responsable, salida por otra persona), modo B (documento validado, sin aprobación, salida), rechazo, visor PDF,
// acceso denegado a otros roles. Móvil 375: configuración y entrega en modo B. Auditoría de scroll de UAT-003 en cada estado.
const { chromium } = require(process.env.PWC);
const fs = require('fs'), path = require('path');
const BASE = process.env.BASE, OUT = process.env.OUT, AUDITOR = fs.readFileSync(process.env.AUDITOR, 'utf8');
process.on('unhandledRejection', e => { if (!/TargetClosedError|has been closed/.test(String(e))) { console.error('UNHANDLED', e); process.exitCode = 1; } });
const R = []; fs.mkdirSync(path.join(OUT, 'capturas'), { recursive: true });
function ok(id, pass, info = '') { R.push({ id, pass: !!pass, info: String(info).slice(0, 500) }); console.log(pass ? 'PASS' : 'FAIL', id, info ? '· ' + String(info).slice(0, 220) : ''); }
async function caso(id, fn) { try { await fn(); } catch (e) { ok(id, false, 'EXCEPCION ' + e.message.split('\n')[0]); } }
const CLAVES = { 'admin.uat': process.env.PW_ADMIN, 'almacen.uat': process.env.PW_ALMACEN, 'consulta.uat': process.env.PW_CONSULTA };
const T = 60000;

async function sesion(browser, usuario, viewport) {
  const ctx = await browser.newContext({ viewport, hasTouch: viewport.width < 500, isMobile: viewport.width < 500 });
  await ctx.addInitScript(AUDITOR);
  const p = await ctx.newPage(); p.setDefaultTimeout(T);
  p.__externas = []; p.on('request', q => { const u = new URL(q.url()); if (!['127.0.0.1', 'localhost'].includes(u.hostname) && !u.protocol.startsWith('blob') && !u.protocol.startsWith('data')) p.__externas.push(q.url()); });
  await p.goto(BASE + '/login'); await p.fill('input[name=username]', usuario); await p.fill('input[type=password]', CLAVES[usuario]);
  await Promise.all([p.waitForURL(u => !u.pathname.startsWith('/login'), { timeout: T }), p.keyboard.press('Enter')]);
  return { ctx, p };
}
const captura = (p, nombre) => p.screenshot({ path: path.join(OUT, 'capturas', nombre + '.png'), fullPage: false });
const panel = p => p.locator('.sim-panel');
const tarea = p => p.locator('dialog.erp-task-dialog[open]');
const visor = p => p.locator('dialog.erp-private-file-preview[open]');
async function api(p, metodo, ruta, cuerpo) {
  return p.evaluate(async ([metodo, ruta, cuerpo]) => { const t = localStorage.getItem('kardex_access_token');
    const x = await fetch(ruta, { method: metodo, headers: { Authorization: 'Bearer ' + t, 'Content-Type': 'application/json' }, body: cuerpo ? JSON.stringify(cuerpo) : undefined });
    const ct = x.headers.get('content-type') || ''; return { status: x.status, json: ct.includes('json') ? await x.json() : null }; }, [metodo, ruta, cuerpo]);
}
async function stock(p, codigo) {
  const r = await api(p, 'GET', `/api/stock?buscar=${codigo}&almacen=ALM-GEN&solo_activos=true&pagina=1&limite=5`);
  const fila = (r.json.items || []).find(i => i.codigo === codigo); return fila ? Number(fila.cantidad) : 0;
}
async function auditar(p, id) {
  await p.waitForTimeout(400); const a = await p.evaluate(() => window.__auditarScroll());
  const ancho = await p.evaluate(() => document.documentElement.scrollWidth - innerWidth);
  ok('SCROLL_' + id, a.hallazgos.length === 0 && ancho <= 0, (a.hallazgos.map(h => `${h.tipo}:${h.el}`).join(' ; ') || `verticales=${a.verticales.length}`) + ` desborde_horizontal=${ancho}`);
}
async function elegir(p, etiqueta, texto, opcion) {
  const cb = p.getByRole('combobox', { name: etiqueta }); await cb.click(); await cb.fill(texto);
  await p.getByRole('option', { name: opcion }).first().click();
}
async function prepararEntrega(p, codigo, cantidad) {
  await p.goto(BASE + '/almacen/entregas'); await p.getByText('Entorno de prueba').waitFor({ timeout: T });
  await elegir(p, 'Proyecto', 'Obra Ficticia', /Obra Ficticia Río Claro/);
  await elegir(p, 'Agregar material', codigo, new RegExp(codigo));
  const q = p.locator('.entregas-lineas input.q').first(); await q.fill(String(cantidad)); await q.blur();
}
async function opcion(d, etiqueta, texto) { const v = await d.getByLabel(etiqueta).locator('option', { hasText: texto }).first().getAttribute('value'); await d.getByLabel(etiqueta).selectOption(v); }
async function emitirYAceptar(p, escenario = 'Simular aceptación') {
  await panel(p).getByRole('button', { name: 'Emitir GRE simulada' }).click();
  const d = tarea(p); await d.getByLabel(/^Punto de partida/).waitFor({ timeout: T }); await p.waitForTimeout(400);
  await opcion(d, /^Punto de partida/, 'ALM-GEN'); await d.getByLabel(/^Motivo de traslado/).selectOption('13');
  await d.getByLabel(/^Descripción del motivo/).fill('Traslado a obra propia (UAT-007)'); await d.getByLabel(/^Modalidad de transporte/).selectOption('02'); await opcion(d, /^Vehículo/, 'ZZZ998');
  await d.getByRole('button', { name: 'Revisar resumen' }).click(); await d.getByRole('heading', { name: 'Revisa antes de emitir' }).waitFor({ timeout: T });
  await d.getByRole('button', { name: 'Confirmar y emitir GRE simulada' }).click(); await panel(p).locator('.sim-estado').waitFor({ timeout: T });
  await panel(p).getByRole('button', { name: escenario }).click();
  await panel(p).locator('.sim-estado', { hasText: escenario === 'Simular aceptación' ? 'Aceptación simulada' : 'Rechazo simulado' }).waitFor({ timeout: T });
  return Number(new URL(p.url()).searchParams.get('gre_simulada'));
}
const flujo = p => panel(p).locator('.sim-flujo');
const NO_FALTA = /necesita aceptación simulada y aprobación|aún necesita/;
function externas(vista, urls) {
  const antivirus = urls.filter(u => /\.kaspersky-labs\.com\//.test(u)), otras = urls.filter(u => !/\.kaspersky-labs\.com\//.test(u));
  ok('UI_CERO_PETICIONES_SUNAT_' + vista, !urls.some(u => /sunat/i.test(u)), 'ninguna petición a dominios SUNAT');
  ok('UI_SIN_OTRAS_PETICIONES_EXTERNAS_' + vista, otras.length === 0, `otras=${otras.slice(0, 3).join(' ')}; inyectadas por el antivirus local=${antivirus.length}`);
}
async function irConfig(p) { await p.goto(BASE + '/administracion/entregas'); await p.getByRole('heading', { name: 'Política actual' }).waitFor({ timeout: T }); }
async function cambiarPolitica(p, texto, motivo, { teclado = false, cancelarPrimero = false } = {}) {
  const radio = p.getByRole('radio', { name: new RegExp(texto) });
  if (teclado) { await radio.focus(); await p.keyboard.press('Space'); } else await radio.check();
  await p.getByLabel(/^Responsable de configuración/).selectOption({ label: 'Administrador UAT' }).catch(async () => {
    const v = await p.getByLabel(/^Responsable de configuración/).locator('option').nth(1).getAttribute('value'); await p.getByLabel(/^Responsable de configuración/).selectOption(v); });
  await p.getByLabel(/^Motivo del cambio/).fill(motivo);
  if (teclado) { await p.getByRole('button', { name: 'Revisar y confirmar cambio' }).focus(); await p.keyboard.press('Enter'); } else await p.getByRole('button', { name: 'Revisar y confirmar cambio' }).click();
  const conf = p.locator('dialog[open]', { hasText: 'Confirmar cambio de política' }); await conf.waitFor({ timeout: T });
  if (cancelarPrimero) {
    await p.keyboard.press('Escape'); await conf.waitFor({ state: 'detached', timeout: T }).catch(() => {});
    if (teclado) { await p.getByRole('button', { name: 'Revisar y confirmar cambio' }).focus(); await p.keyboard.press('Enter'); } else await p.getByRole('button', { name: 'Revisar y confirmar cambio' }).click();
    await conf.waitFor({ timeout: T });
  }
  return conf;
}

(async () => {
  // Edge 157 ya no arranca en modo headless antiguo con playwright-core 1.48 (se cierra al iniciar): se usa el Chromium headless shell ya instalado si se indica.
  const browser = process.env.CHROMIUM_EXE ? await chromium.launch({ executablePath: process.env.CHROMIUM_EXE, headless: true }) : await chromium.launch({ channel: 'msedge', headless: true });
  console.log('NAVEGADOR', browser.version());
  const { ctx: cA, p: a } = await sesion(browser, 'almacen.uat', { width: 1440, height: 900 });
  const { ctx: cB, p: b } = await sesion(browser, 'admin.uat', { width: 1440, height: 900 });
  let numeroA = '', idA = 0;

  await caso('UI_CONFIG_PREDETERMINADA', async () => {
    await irConfig(b); const t = await b.locator('.cfg-entregas').textContent();
    ok('ADMIN_CONFIGURATION_LECTURA', /Aprobación obligatoria/.test(t) && /Predeterminada \(sin cambios registrados\)/.test(t) && /Sin cambios registrados: rige la aprobación obligatoria predeterminada/.test(t)
       && /No es la aceptación de SUNAT/.test(t), t.slice(0, 160));
    ok('ADMIN_MENU_ENTRADA', await b.getByRole('link', { name: 'Configuración de entregas' }).count() > 0);
    await captura(b, 'CFG_1440_01_predeterminada'); await auditar(b, 'CONFIG_1440');
  });

  await caso('UI_MODO_A', async () => {
    const s0 = await stock(a, 'MAT-CEM'); await prepararEntrega(a, 'MAT-CEM', 1); idA = await emitirYAceptar(a);
    numeroA = (await panel(a).locator('.sim-estado strong').textContent()).trim();
    const f = await flujo(a).textContent();
    ok('UI_A_PENDIENTE_APROBACION', /Pendiente de aprobación interna/.test(f) && /GRE aceptada en simulación\. Pendiente de aprobación del responsable\./.test(f) && !NO_FALTA.test(f), f);
    ok('UI_A_PASO_APROBACION_PENDIENTE', /Pendiente de aprobación del responsable: un administrador distinto/.test(await panel(a).textContent()));
    await captura(a, 'ENT_1440_A1_pendiente_aprobacion'); await auditar(a, 'ENTREGA_A_1440');
    await a.getByRole('button', { name: 'Revisar y confirmar salida sintética' }).click();
    const err = a.locator('.msg.me', { hasText: numeroA }); await err.waitFor({ timeout: T }); const e = await err.textContent();
    ok('UAT_006_MENSAJE_ROJO_REAL', /GRE aceptada en simulación\. Pendiente de aprobación del responsable\./.test(e) && !/aceptación simulada y aprobación/.test(e), e);
    ok('UI_A_SIN_SALIDA', await stock(a, 'MAT-CEM') === s0); await captura(a, 'ENT_1440_A2_mensaje_rojo_corregido');
    await b.goto(BASE + '/almacen/entregas'); await b.getByText('Entorno de prueba').waitFor({ timeout: T });
    await panel(b).getByRole('button', { name: 'Ver GRE simuladas' }).click();
    await tarea(b).getByRole('button', { name: `Aprobar ensayo ${numeroA}` }).click(); await tarea(b).getByText(`Ensayo de ${numeroA} aprobado internamente`).waitFor({ timeout: T });
    await captura(b, 'ENT_1440_A3_aprobacion_responsable'); await tarea(b).getByRole('button', { name: /Cerrar|Cancelar/ }).first().click().catch(() => {});
    await panel(a).getByRole('button', { name: 'Actualizar estado' }).click(); await flujo(a).filter({ hasText: 'Lista para salida de ensayo' }).waitFor({ timeout: T });
    const f2 = await flujo(a).textContent();
    ok('UI_A_APROBADA_LISTA', /aprobada internamente por/.test(f2) && !NO_FALTA.test(f2) && !/Pendiente de aprobación/.test(f2), f2);
    await captura(a, 'ENT_1440_A4_aprobada_lista');
    await a.getByRole('button', { name: 'Revisar y confirmar salida sintética' }).click();
    const conf = a.locator('dialog[open]', { hasText: 'Confirmar salida sintética' }); await conf.waitFor({ timeout: T });
    ok('UI_A_CONFIRMACION_CON_APROBACION', /aprobación interna de /.test(await conf.textContent()));
    await conf.getByRole('button', { name: 'Confirmar salida sintética' }).click(); await a.getByText('Entrega registrada.').waitFor({ timeout: T });
    await flujo(a).filter({ hasText: 'Salida sintética registrada' }).waitFor({ timeout: T });
    ok('UI_A_SALIDA_UNA_VEZ', await stock(a, 'MAT-CEM') === s0 - 1); await captura(a, 'ENT_1440_A5_salida_registrada');
  });

  await caso('UI_CAMBIO_POLITICA_TECLADO', async () => {
    await irConfig(b);
    const conf = await cambiarPolitica(b, 'Sin aprobación interna adicional', 'Ensayo del modo sin aprobación adicional (E2E)', { teclado: true, cancelarPrimero: true });
    const t = await conf.textContent();
    ok('UI_CONFIRMACION_EXPLICITA', /Política actual.*Aprobación obligatoria/.test(t) && /Nueva política.*Sin aprobación interna adicional/.test(t) && /No modifica aprobaciones registradas ni aprueba operaciones pendientes/.test(t)
       && /No autoriza despachos reales/.test(t), t.slice(0, 200));
    ok('UI_ESCAPE_CANCELA_SIN_CAMBIOS', (await api(b, 'GET', '/api/configuracion/entregas/politica-aprobacion')).json.version === 0);
    await captura(b, 'CFG_1440_02_confirmacion');
    await conf.getByRole('button', { name: 'Confirmar cambio de política' }).focus(); await b.keyboard.press('Enter');
    await b.getByText(/Política actualizada: Sin aprobación interna adicional \(solo ensayo\) \(versión 1\)/).waitFor({ timeout: T });
    const t2 = await b.locator('.cfg-entregas').textContent();
    ok('ADMIN_CONFIGURATION_CAMBIO', /Ensayo del modo sin aprobación adicional \(E2E\)/.test(t2) && /v1/.test(t2) && /Aprobación obligatoria → Sin aprobación interna adicional/.test(t2), t2.slice(0, 200));
    await captura(b, 'CFG_1440_03_politica_cambiada_historial'); await auditar(b, 'CONFIG_CAMBIADA_1440');
  });

  await caso('UI_MODO_B', async () => {
    const s0 = await stock(a, 'MAT-CEM'); await prepararEntrega(a, 'MAT-CEM', 1); await emitirYAceptar(a);
    const f = await flujo(a).textContent(), t = await panel(a).textContent();
    ok('UI_B_DOCUMENTO_VALIDADO', /Documento validado\. Puede confirmar la salida de ensayo si dispone del permiso correspondiente\./.test(f) && !NO_FALTA.test(f), f);
    ok('UI_B_APROBACION_NO_REQUERIDA', /Aprobación interna: no requerida/.test(t) && /no exige aprobación adicional en este ensayo/.test(t) && await panel(a).getByRole('button', { name: 'Aprobar ensayo' }).count() === 0);
    await captura(a, 'ENT_1440_B1_documento_validado'); await auditar(a, 'ENTREGA_B_1440');
    await panel(a).getByRole('button', { name: 'Ver documento' }).click();
    // Con visor PDF nativo se muestra el iframe; sin él (Chromium headless shell) el visor de UAT-002 muestra su alternativa diseñada.
    const nativo = await a.evaluate(() => navigator.pdfViewerEnabled !== false);
    await (nativo ? visor(a).locator('iframe.erp-preview-pdf') : visor(a).getByText('Vista previa no disponible')).waitFor({ timeout: T }); await a.waitForTimeout(1500);
    const idB = Number(new URL(a.url()).searchParams.get('gre_simulada'));
    const pdf = await a.evaluate(async id => { const r = await fetch(`/api/gre-simulada/${id}/pdf`, { headers: { Authorization: 'Bearer ' + localStorage.getItem('kardex_access_token') } });
      const b = new Uint8Array(await r.arrayBuffer()); return { s: r.status, t: r.headers.get('content-type'), sim: r.headers.get('x-kardex-simulado'), cab: String.fromCharCode(...b.slice(0, 5)) }; }, idB);
    ok('UI_VISOR_DOCUMENTAL', (await a.context().pages()).length === 1 && pdf.s === 200 && pdf.cab === '%PDF-' && pdf.sim === 'true', `visor_nativo=${nativo} ${JSON.stringify(pdf)}`);
    await captura(a, 'ENT_1440_B2_visor_pdf');
    await visor(a).getByRole('button', { name: 'Cerrar' }).click(); await visor(a).waitFor({ state: 'detached', timeout: T }).catch(() => {});
    await a.getByRole('button', { name: 'Revisar y confirmar salida sintética' }).click();
    const conf = a.locator('dialog[open]', { hasText: 'Confirmar salida sintética' }); await conf.waitFor({ timeout: T });
    ok('UI_B_CONFIRMACION_SIN_APROBACION', /no exige aprobación interna adicional en este ensayo/.test(await conf.textContent()) && /No es un despacho real/.test(await conf.textContent()));
    await conf.getByRole('button', { name: 'Confirmar salida sintética' }).click(); await a.getByText('Entrega registrada.').waitFor({ timeout: T });
    await flujo(a).filter({ hasText: 'Salida sintética registrada' }).waitFor({ timeout: T });
    ok('UI_B_SALIDA_UNA_VEZ', await stock(a, 'MAT-CEM') === s0 - 1); await captura(a, 'ENT_1440_B3_salida_registrada');
  });

  await caso('UI_RECHAZO', async () => {
    await prepararEntrega(a, 'MAT-CEM', 1); await emitirYAceptar(a, 'Simular rechazo');
    const f = await flujo(a).textContent();
    ok('UI_RECHAZO_MENSAJE', /GRE rechazada en simulación/.test(f) && /no sustenta la salida/.test(f) && !/Documento validado|Lista para salida/.test(f), f);
    await captura(a, 'ENT_1440_C1_rechazo');
  });

  await caso('UI_SIN_PERMISO', async () => {
    const { ctx, p } = await sesion(browser, 'consulta.uat', { width: 1440, height: 900 });
    await p.goto(BASE + '/administracion/entregas'); await p.waitForTimeout(3000);
    ok('PERMISSION_UI_CONSULTA', await p.getByRole('heading', { name: 'Política actual' }).count() === 0 && await p.getByRole('link', { name: 'Configuración de entregas' }).count() === 0);
    ok('PERMISSION_API_CONSULTA', (await api(p, 'GET', '/api/configuracion/entregas/politica-aprobacion')).status === 403);
    await irConfig(a).catch(() => {}); ok('PERMISSION_UI_ALMACEN', await a.getByRole('heading', { name: 'Política actual' }).count() === 0);
    externas('CONSULTA', p.__externas); await ctx.close();
  });
  externas('1440_ALMACEN', a.__externas); externas('1440_ADMIN', b.__externas);
  await cA.close(); await cB.close();

  const { ctx: cM, p: m } = await sesion(browser, 'admin.uat', { width: 375, height: 812 });
  await caso('UI_MOVIL_CONFIG', async () => {
    await irConfig(m); await captura(m, 'CFG_375_01_politica_actual'); await auditar(m, 'CONFIG_375');
    await m.getByRole('heading', { name: 'Historial de modificaciones' }).scrollIntoViewIfNeeded(); await captura(m, 'CFG_375_02_historial');
    await m.getByRole('heading', { name: 'Cambiar política' }).scrollIntoViewIfNeeded(); await captura(m, 'CFG_375_03_formulario');
    ok('MOBILE_CONFIG_SIN_DESBORDE', await m.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
  });
  const { ctx: cN, p: n } = await sesion(browser, 'almacen.uat', { width: 375, height: 812 });
  await caso('UI_MOVIL_ENTREGA_B', async () => {
    await prepararEntrega(n, 'MAT-CEM', 1); await emitirYAceptar(n);
    await flujo(n).scrollIntoViewIfNeeded(); await captura(n, 'ENT_375_B1_documento_validado'); await auditar(n, 'ENTREGA_B_375');
    ok('MOBILE_MENSAJE_B', /Documento validado/.test(await flujo(n).textContent()));
  });
  externas('375', [...m.__externas, ...n.__externas]); await cM.close(); await cN.close(); await browser.close();
  fs.writeFileSync(path.join(OUT, 'E2E_UAT007.json'), JSON.stringify(R, null, 1));
  const f = R.filter(r => !r.pass); console.log('TOTAL', R.length, 'PASS', R.length - f.length, 'FAIL', f.length, f.map(r => r.id).join(','));
})();
