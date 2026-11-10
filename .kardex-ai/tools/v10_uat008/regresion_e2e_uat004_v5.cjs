// UAT-004 E2E (adaptado a UAT-005: solo cambia el llenado del formulario) desde la interfaz real (Edge) contra la instancia DESECHABLE DEV_UAT005 (5280). Datos ficticios; contraseñas por entorno (DPAPI), nunca impresas.
// Escritorio 1440: almacen.uat prepara la entrega, emite la GRE simulada, revisa el PDF, simula error y aceptación; admin.uat aprueba el ensayo;
// almacen.uat confirma la salida sintética, consulta el historial y anula. Luego rechazo simulado, permisos y recarga. Móvil 375: flujo completo.
const { chromium } = require(process.env.PWC);
const fs = require('fs'), path = require('path');
const BASE = process.env.BASE, OUT = process.env.OUT, AUDITOR = fs.readFileSync(process.env.AUDITOR, 'utf8');
process.on('unhandledRejection', e => { if (!/TargetClosedError|has been closed/.test(String(e))) { console.error('UNHANDLED', e); process.exitCode = 1; } });
process.on('uncaughtException', e => { if (!/TargetClosedError|has been closed/.test(String(e))) { console.error('UNCAUGHT', e); process.exit(1); } });
const R = []; fs.mkdirSync(path.join(OUT, 'capturas'), { recursive: true });
function ok(id, pass, info = '') { R.push({ id, pass: !!pass, info: String(info).slice(0, 500) }); console.log(pass ? 'PASS' : 'FAIL', id, info ? '· ' + String(info).slice(0, 220) : ''); }
async function caso(id, fn) { try { await fn(); } catch (e) { ok(id, false, 'EXCEPCION ' + e.message.split('\n')[0]); } }
const CLAVES = { 'admin.uat': process.env.PW_ADMIN, 'almacen.uat': process.env.PW_ALMACEN, 'consulta.uat': process.env.PW_CONSULTA };

async function sesion(browser, usuario, viewport) {
  const ctx = await browser.newContext({ viewport, acceptDownloads: true, hasTouch: viewport.width < 500, isMobile: viewport.width < 500 });
  await ctx.addInitScript(AUDITOR);
  const p = await ctx.newPage(); p.__descargas = []; p.on('download', d => p.__descargas.push(d));
  p.__externas = []; p.on('request', q => { const u = new URL(q.url()); if (!['127.0.0.1', 'localhost'].includes(u.hostname) && !u.protocol.startsWith('blob') && !u.protocol.startsWith('data')) p.__externas.push(q.url()); });
  await p.goto(BASE + '/login'); await p.fill('input[name=username]', usuario); await p.fill('input[type=password]', CLAVES[usuario]);
  await Promise.all([p.waitForURL(u => !u.pathname.startsWith('/login'), { timeout: 30000 }), p.keyboard.press('Enter')]);
  return { ctx, p };
}
const captura = (p, nombre) => p.screenshot({ path: path.join(OUT, 'capturas', nombre + '.png') });
const panel = p => p.locator('.sim-panel');
const tarea = p => p.locator('dialog.erp-task-dialog[open]');
const visor = p => p.locator('dialog.erp-private-file-preview[open]');
async function api(p, metodo, ruta, cuerpo) {
  return p.evaluate(async ([metodo, ruta, cuerpo]) => { const t = localStorage.getItem('kardex_access_token');
    const x = await fetch(ruta, { method: metodo, headers: { Authorization: 'Bearer ' + t, 'Content-Type': 'application/json' }, body: cuerpo ? JSON.stringify(cuerpo) : undefined });
    const ct = x.headers.get('content-type') || ''; return { status: x.status, json: ct.includes('json') ? await x.json() : null }; }, [metodo, ruta, cuerpo]);
}
async function pdfBytes(p, id) {
  const b64 = await p.evaluate(async id => { const t = localStorage.getItem('kardex_access_token'); const x = await fetch(`/api/gre-simulada/${id}/pdf`, { headers: { Authorization: 'Bearer ' + t } });
    const blob = await x.blob(); return new Promise(r => { const f = new FileReader(); f.onload = () => r(String(f.result).split(',')[1]); f.readAsDataURL(blob); }); }, id);
  return Buffer.from(b64, 'base64');
}
async function stock(p, codigo) {
  const r = await api(p, 'GET', `/api/stock?buscar=${codigo}&almacen=ALM-GEN&solo_activos=true&pagina=1&limite=5`);
  const fila = (r.json.items || []).find(i => i.codigo === codigo); return fila ? Number(fila.cantidad) : 0;
}
async function auditar(p, id) {
  await p.waitForTimeout(400); const a = await p.evaluate(() => window.__auditarScroll());
  ok('SCROLL_' + id, a.hallazgos.length === 0, a.hallazgos.map(h => `${h.tipo}:${h.el}`).join(' ; ') || `verticales=${a.verticales.length}`);
}
async function elegir(p, etiqueta, texto, opcion) {
  const cb = p.getByRole('combobox', { name: etiqueta }); await cb.click(); await cb.fill(texto);
  await p.getByRole('option', { name: opcion }).first().click();
}
async function prepararEntrega(p, codigo, cantidad) {
  await p.goto(BASE + '/almacen/entregas'); await p.getByText('Entorno de prueba').waitFor({ timeout: 30000 });
  await elegir(p, 'Proyecto', 'Río', /Obra Ficticia Río Claro/);
  await elegir(p, 'Agregar material', codigo, new RegExp(codigo));
  const q = p.locator('.entregas-lineas input.q').first(); await q.fill(String(cantidad)); await q.blur();
}
async function emitir(p, { llegada = '', motivo08 = true } = {}) {
  // UAT-005: partida, llegada, destinatario, conductor y peso llegan de los maestros; el usuario elige motivo, modalidad y vehículo.
  await panel(p).getByRole('button', { name: 'Emitir GRE simulada' }).click();
  const d = tarea(p); await d.getByRole('heading', { name: 'Emitir GRE simulada' }).waitFor(); await d.getByLabel(/^Punto de partida/).waitFor({ timeout: 30000 });
  if (motivo08) ok('UI_MOTIVOS_08_09_19_BLOQUEADOS', await d.getByLabel(/^Motivo de traslado/).evaluate(s => ['08', '09', '19'].every(c => [...s.options].find(o => o.value === c)?.disabled)));
  await d.getByLabel(/^Motivo de traslado/).selectOption('13'); await d.getByLabel(/^Descripción del motivo/).fill('Traslado a obra propia (ensayo UAT-004)');
  await d.getByLabel(/^Modalidad de transporte/).selectOption('02');
  const v = await d.getByLabel(/^Vehículo/).locator('option', { hasText: 'ZZZ998' }).first().getAttribute('value'); await d.getByLabel(/^Vehículo/).selectOption(v);
  if (llegada) await d.getByLabel(/^Ubigeo de llegada/).fill(llegada);
  return d;
}
async function confirmar(d) {
  // UAT-008: la vista previa valida en el servidor al revisar; si rechaza, el error aparece antes de emitir y no hay botón de emitir.
  await d.getByRole('button', { name: 'Revisar resumen' }).click();
  const emitirBtn = d.getByRole('button', { name: 'Confirmar y emitir GRE simulada' });
  await emitirBtn.or(d.locator('.msg.me')).first().waitFor({ timeout: 60000 });
  if (await emitirBtn.isVisible().catch(() => false)) await emitirBtn.click();
}
// El navegador de este equipo tiene inyección web del antivirus (Kaspersky, como en UAT-001): esas peticiones son del entorno, no de Kardex.
// Se informan aparte; la prueba falla ante cualquier otro destino externo y, sobre todo, ante cualquier destino SUNAT.
function externas(vista, urls) {
  const antivirus = urls.filter(u => /\.kaspersky-labs\.com\//.test(u)), otras = urls.filter(u => !/\.kaspersky-labs\.com\//.test(u));
  ok('UI_CERO_PETICIONES_SUNAT_' + vista, !urls.some(u => /sunat/i.test(u)), 'ninguna petición a dominios SUNAT');
  ok('UI_SIN_OTRAS_PETICIONES_EXTERNAS_' + vista, otras.length === 0, `otras=${otras.slice(0, 3).join(' ')}; inyectadas por el antivirus local=${antivirus.length}`);
}
async function numeroActual(p) { return (await panel(p).locator('.sim-estado strong').textContent()).trim(); }
async function idActual(p) { return Number(new URL(p.url()).searchParams.get('gre_simulada')); }

(async () => {
  const browser = process.env.CHROMIUM_EXE ? await chromium.launch({ executablePath: process.env.CHROMIUM_EXE, headless: true }) : await chromium.launch({ channel: 'msedge', headless: true });  // UAT-007: Edge 157 no arranca con playwright 1.48
  // ------------------------------------------------------------------ ESCRITORIO 1440
  const { ctx: cA, p: a } = await sesion(browser, 'almacen.uat', { width: 1440, height: 900 });
  const { ctx: cB, p: b } = await sesion(browser, 'admin.uat', { width: 1440, height: 900 });
  let id = 0, numero = '', stock0 = 0;
  await caso('UI_PANEL_Y_AVISO', async () => {
    await a.goto(BASE + '/almacen/entregas'); await a.getByText('Entorno de prueba').waitFor({ timeout: 30000 });
    const etiqueta = await panel(a).getByText('Ensayo · simulación').count(), boton = panel(a).getByRole('button', { name: 'Emitir GRE simulada' });
    ok('UI_PANEL_Y_AVISO', etiqueta === 1 && await boton.isVisible(), 'el aviso de entorno y la etiqueta de ensayo están visibles');
    ok('UI_EMITIR_REQUIERE_ENTREGA', await boton.isDisabled() && /Para emitirla falta: el proyecto/.test(await panel(a).textContent()));
    const externa = await a.getByRole('heading', { name: 'GRE emitida en SUNAT' }).waitFor({ timeout: 15000 }).then(() => true, () => false);
    ok('UI_ALTERNATIVAS_DISTINGUIBLES', externa && await panel(a).getByRole('heading', { name: /GRE simulada/ }).count() === 1, 'GRE externa y GRE simulada en tarjetas separadas');
    await captura(a, '01_entregas_panel_1440'); await auditar(a, 'ENTREGAS_1440');
  });
  await caso('UI_PREPARAR_ENTREGA', async () => {
    stock0 = await stock(a, 'MAT-CEM'); await prepararEntrega(a, 'MAT-CEM', 10);
    ok('UI_PREPARAR_ENTREGA', await panel(a).getByRole('button', { name: 'Emitir GRE simulada' }).isEnabled(), `stock MAT-CEM=${stock0}`);
    ok('UI_EXCEPCION_SIGUE_DISPONIBLE', await a.getByLabel(/Motivo de salida sin GRE/).count() === 1, 'la salida sin GRE con excepción de ensayo sigue disponible');
    await captura(a, '02_entrega_preparada_1440');
  });
  await caso('UI_VALIDA_TRASLADO', async () => {
    const d = await emitir(a, { llegada: '999999' }); await captura(a, '03_dialogo_emitir_1440'); await auditar(a, 'DIALOGO_EMITIR_1440');
    await confirmar(d);
    await d.locator('.msg.me').waitFor({ timeout: 20000 }); const texto = await d.locator('.msg.me').textContent();
    ok('UI_VALIDA_TRASLADO', /No se generó la GRE simulada/.test(texto) && /999999/.test(texto) && await panel(a).locator('.sim-estado').count() === 0, texto.trim().slice(0, 160));
    await d.getByLabel(/^Ubigeo de llegada/).fill('150132'); await confirmar(d);
    await panel(a).locator('.sim-estado').waitFor({ timeout: 30000 }); numero = await numeroActual(a); id = await idActual(a);
    ok('UI_SIMULATED_ISSUANCE', /^ENSAYO-SIM-\d{6}$/.test(numero) && /Preparada/.test(await panel(a).textContent()) && id > 0, `${numero} id=${id}`);
    ok('UI_EMISION_NO_MUEVE_STOCK', await stock(a, 'MAT-CEM') === stock0);
    ok('UI_FORMULARIO_FIJADO', await a.locator('.entregas-lineas input.q').count() === 0, 'proyecto, fecha y materiales quedan fijados por la GRE simulada');
    await captura(a, '04_gre_emitida_1440'); await auditar(a, 'GRE_EMITIDA_1440');
  });
  await caso('UI_PDF_VISOR', async () => {
    const n = a.__descargas.length; await panel(a).getByRole('button', { name: 'Ver documento' }).click();
    await visor(a).locator('iframe.erp-preview-pdf').or(visor(a).getByText('Vista previa no disponible')).first().waitFor({ timeout: 20000 });  // sin visor PDF nativo: alternativa de UAT-002 await a.waitForTimeout(2500);
    ok('UI_PDF_EN_VISOR', a.__descargas.length === n && (await a.context().pages()).length === 1, 'se abre en el visor, sin descarga ni pestaña nueva');
    await captura(a, '05_visor_pdf_1440');
    const [dl] = await Promise.all([a.waitForEvent('download', { timeout: 15000 }), visor(a).getByRole('button', { name: 'Descargar' }).click()]);
    const descargado = fs.readFileSync(await dl.path()), api1 = await pdfBytes(a, id);
    ok('UI_PDF_DESCARGA_IGUAL', descargado.equals(api1) && descargado.subarray(0, 5).toString() === '%PDF-' && descargado.length > 2000, `${dl.suggestedFilename()} ${descargado.length} B`);
    fs.writeFileSync(path.join(OUT, `${numero}-SIMULADO.pdf`), descargado);
    await visor(a).getByRole('button', { name: 'Cerrar' }).click(); await visor(a).waitFor({ state: 'detached', timeout: 10000 }).catch(() => {});
  });
  await caso('UI_ERROR_SIMULADO', async () => {
    await panel(a).getByRole('button', { name: 'Simular error técnico' }).click(); await panel(a).getByText('Error técnico simulado.').waitFor({ timeout: 20000 });
    await a.getByRole('button', { name: 'Revisar y confirmar salida sintética' }).click();
    await a.getByText(/GRE pendiente de respuesta simulada: el último intento terminó en error técnico simulado/).first().waitFor({ timeout: 20000 });  // UAT-006: etapa real
    ok('UI_ERROR_SIMULADO', await stock(a, 'MAT-CEM') === stock0, 'el error técnico simulado no deja confirmar la salida ni mueve stock');
    await captura(a, '06_error_tecnico_simulado_1440');
  });
  await caso('UI_REINTENTO_ACEPTACION', async () => {
    await panel(a).getByRole('button', { name: 'Reintentar: simular aceptación' }).click(); await panel(a).locator('.sim-estado', { hasText: 'Aceptación simulada' }).waitFor({ timeout: 20000 });
    const g = (await api(a, 'GET', `/api/gre-simulada/${id}`)).json;
    ok('UI_REINTENTO_ACEPTACION', g.respuestas.length === 2 && g.respuestas.every(r => r.origen === 'SIMULADOR_LOCAL') && /administrador distinto/.test(await panel(a).textContent()), g.respuestas.map(r => r.escenario).join(','));
    await captura(a, '07_aceptacion_simulada_1440');
    await a.reload(); await panel(a).locator('.sim-estado').waitFor({ timeout: 30000 });
    ok('UI_RECARGA_CONSERVA_GRE', await numeroActual(a) === numero, 'la URL conserva la GRE simulada al recargar');
  });
  await caso('UI_APROBACION_ADMIN', async () => {
    await b.goto(BASE + '/almacen/entregas'); await b.getByText('Entorno de prueba').waitFor({ timeout: 30000 });
    await panel(b).getByRole('button', { name: 'Ver GRE simuladas' }).click(); const d = tarea(b); await d.getByRole('heading', { name: 'GRE simuladas' }).waitFor();
    await d.getByRole('button', { name: `Aprobar ensayo ${numero}` }).click(); await d.getByText(`Ensayo de ${numero} aprobado`).waitFor({ timeout: 20000 });
    ok('UI_APROBACION_ADMIN', true, 'admin.uat aprueba desde «Ver GRE simuladas»'); await captura(b, '08_aprobacion_admin_1440'); await auditar(b, 'HISTORIAL_1440');
    await d.getByRole('button', { name: 'Cerrar ventana' }).click();
  });
  await caso('UI_SALIDA_SINTETICA', async () => {
    await panel(a).getByRole('button', { name: 'Actualizar estado' }).click(); await panel(a).getByText(/^Aprobada internamente por /).waitFor({ timeout: 20000 });
    await a.getByRole('button', { name: 'Revisar y confirmar salida sintética' }).click();
    const conf = a.locator('dialog[open]', { hasText: 'Confirmar salida sintética' }); await conf.waitFor({ timeout: 20000 });
    ok('UI_CONFIRMACION_ROTULADA', /No es una GRE emitida ni una CDR/.test(await conf.textContent()) && /No es un despacho real/.test(await conf.textContent()));
    await captura(a, '09_confirmar_salida_sintetica_1440');
    await conf.getByRole('button', { name: 'Confirmar salida sintética' }).click(); await a.getByText('Entrega registrada.').waitFor({ timeout: 30000 });
    const g = (await api(a, 'GET', `/api/gre-simulada/${id}`)).json, s1 = await stock(a, 'MAT-CEM');
    ok('UI_SALIDA_SINTETICA', g.salida === 'SALIDA_CONFIRMADA' && s1 === stock0 - 10, `movimiento=${g.movimiento_id} stock ${stock0}->${s1}`);
    ok('UI_FIFO_VISIBLE', /Desglose FIFO/.test(await a.locator('main').textContent()));
    await captura(a, '10_salida_registrada_1440'); await auditar(a, 'SALIDA_REGISTRADA_1440');
    await panel(a).getByRole('button', { name: 'Ver GRE simuladas' }).click(); const d = tarea(a); await d.getByRole('heading', { name: 'GRE simuladas' }).waitFor();
    ok('UI_HISTORIAL', (await d.locator('tr', { hasText: numero }).textContent()).includes(`Movimiento #${g.movimiento_id}`)); await captura(a, '11_historial_1440');
    await d.getByRole('button', { name: 'Cerrar ventana' }).click();
  });
  await caso('UI_ANULACION', async () => {
    await a.getByRole('button', { name: 'Anular entrega' }).click(); await a.getByLabel(/Motivo de anulación/).fill('Anulación de ensayo UAT-004 desde la interfaz');
    await a.getByRole('button', { name: 'Confirmar anulación' }).click(); const conf = a.locator('dialog[open]', { hasText: 'Anular entrega' });
    await conf.getByRole('button', { name: 'Confirmar anulación' }).click(); await a.getByText('Salida revertida; stock restaurado.').waitFor({ timeout: 30000 });
    const g = (await api(a, 'GET', `/api/gre-simulada/${id}`)).json;
    ok('UI_ANULACION', await stock(a, 'MAT-CEM') === stock0 && g.salida === 'SALIDA_REVERTIDA' && /queda usada/.test(await a.locator('main').textContent()), 'stock restaurado; la GRE simulada queda usada');
    await captura(a, '12_anulada_1440');
  });
  await caso('UI_RECHAZO_SIMULADO', async () => {
    await a.getByRole('button', { name: 'Nueva entrega' }).click(); const s = await stock(a, 'MAT-GUA'); await prepararEntrega(a, 'MAT-GUA', 2);
    const d = await emitir(a, { motivo08: false }); await confirmar(d); await panel(a).locator('.sim-estado').waitFor({ timeout: 30000 });
    await panel(a).getByRole('button', { name: 'Simular rechazo' }).click(); await panel(a).locator('.sim-flujo', { hasText: 'GRE rechazada en simulación' }).waitFor({ timeout: 20000 });
    await a.getByRole('button', { name: 'Revisar y confirmar salida sintética' }).click(); await a.getByText(/GRE rechazada en simulación: no sustenta la salida/).waitFor({ timeout: 20000 });
    ok('UI_RECHAZO_SIMULADO', await stock(a, 'MAT-GUA') === s && await panel(a).getByRole('button', { name: /^Simular/ }).count() === 0, 'sin salida y sin nuevas respuestas');
    await captura(a, '13_rechazo_simulado_1440');
    await panel(a).getByRole('button', { name: 'Quitar esta GRE simulada' }).click();
    ok('UI_QUITAR_GRE_REABRE_FORMULARIO', await a.locator('.entregas-lineas input.q').count() === 1 && await a.getByLabel(/Motivo de salida sin GRE/).count() === 1);
  });
  await caso('UI_PERMISOS', async () => {
    const { ctx, p } = await sesion(browser, 'consulta.uat', { width: 1440, height: 900 }); await p.goto(BASE + '/almacen/entregas'); await p.waitForTimeout(3000);
    const r = await api(p, 'POST', '/api/gre-simulada', { clave_idempotencia: 'x'.repeat(20) });
    ok('UI_PERMISOS', await p.locator('.sim-panel').count() === 0 && await p.getByText('Entorno de prueba').count() === 0 && [403, 422].includes(r.status), `consulta.uat: sin panel; POST=${r.status}`);
    await ctx.close();
  });
  externas('1440', [...a.__externas, ...b.__externas]);
  await cA.close(); await cB.close();

  // ------------------------------------------------------------------ MÓVIL 375
  const { ctx: cM, p: m } = await sesion(browser, 'almacen.uat', { width: 375, height: 812 });
  await caso('MOVIL_FLUJO', async () => {
    const s0 = await stock(m, 'MAT-FIE'); await prepararEntrega(m, 'MAT-FIE', 3); await captura(m, '20_entrega_movil_375'); await auditar(m, 'ENTREGA_375');
    const d = await emitir(m, { motivo08: false }); await captura(m, '21_dialogo_emitir_375'); await auditar(m, 'DIALOGO_375');
    await confirmar(d); await panel(m).locator('.sim-estado').waitFor({ timeout: 30000 });
    const idM = await idActual(m), num = await numeroActual(m); await panel(m).scrollIntoViewIfNeeded(); await captura(m, '22_gre_emitida_375'); await auditar(m, 'GRE_375');
    await panel(m).getByRole('button', { name: 'Ver documento' }).click(); await visor(m).locator('iframe.erp-preview-pdf, .erp-preview-pdf-fallback, .erp-preview-meta').first().waitFor({ timeout: 20000 });
    await m.waitForTimeout(1500); await captura(m, '23_visor_375'); await visor(m).getByRole('button', { name: 'Cerrar' }).click();
    await panel(m).getByRole('button', { name: 'Simular aceptación' }).click(); await panel(m).locator('.sim-estado', { hasText: 'Aceptación simulada' }).waitFor({ timeout: 20000 });
    const { ctx: cx, p: adm } = await sesion(browser, 'admin.uat', { width: 375, height: 812 });
    await adm.goto(BASE + '/almacen/entregas'); await panel(adm).getByRole('button', { name: 'Ver GRE simuladas' }).click();
    await tarea(adm).getByRole('button', { name: `Aprobar ensayo ${num}` }).click(); await tarea(adm).getByText(`Ensayo de ${num} aprobado`).waitFor({ timeout: 20000 });
    await captura(adm, '24_aprobacion_375'); await auditar(adm, 'HISTORIAL_375'); await cx.close();
    await panel(m).getByRole('button', { name: 'Actualizar estado' }).click(); await panel(m).getByText(/^Aprobada internamente por /).waitFor({ timeout: 20000 }); await captura(m, '25_aprobada_375');
    await m.getByRole('button', { name: 'Revisar y confirmar salida sintética' }).click();
    const conf = m.locator('dialog[open]', { hasText: 'Confirmar salida sintética' }); await conf.waitFor({ timeout: 20000 }); await captura(m, '26_confirmar_375');
    await conf.getByRole('button', { name: 'Confirmar salida sintética' }).click(); await m.getByText('Entrega registrada.').waitFor({ timeout: 30000 });
    const g = (await api(m, 'GET', `/api/gre-simulada/${idM}`)).json; await captura(m, '27_registrada_375'); await auditar(m, 'REGISTRADA_375');
    const ancho = await m.evaluate(() => document.scrollingElement.scrollWidth <= innerWidth + 1);
    ok('MOBILE_UI', g.salida === 'SALIDA_CONFIRMADA' && await stock(m, 'MAT-FIE') === s0 - 3 && ancho, `${num} stock ${s0}->${s0 - 3} sin_scroll_horizontal=${ancho}`);
  });
  externas('375', m.__externas);
  await cM.close(); await browser.close();
  fs.writeFileSync(path.join(OUT, 'RESULTADOS_E2E.json'), JSON.stringify(R, null, 1));
  const f = R.filter(x => !x.pass); console.log('TOTAL', R.length, 'PASS', R.length - f.length, 'FAIL', f.length, f.map(x => x.id).join(','));
})();
