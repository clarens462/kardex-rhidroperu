// UAT-005 E2E desde la interfaz real (Edge) contra la instancia DESECHABLE DEV_UAT005 (5280). Datos ficticios; contraseñas por entorno (DPAPI), nunca impresas.
// Escritorio 1440: precarga desde maestros, matriz por motivo y modalidad, edición manual con confirmación, resumen, emisión, PDF, peso desconocido,
// varios destinos, cambio de proyecto, proyecto sin ubigeo, maestros de producto y proyecto, alta de conductor. Móvil 375: flujo completo.
// Capturas DESPUÉS del formulario (para comparar con ANTES) y auditoría de scroll de UAT-003 en cada estado.
const { chromium } = require(process.env.PWC);
const fs = require('fs'), path = require('path');
const BASE = process.env.BASE, OUT = process.env.OUT, AUDITOR = fs.readFileSync(process.env.AUDITOR, 'utf8');
process.on('unhandledRejection', e => { if (!/TargetClosedError|has been closed/.test(String(e))) { console.error('UNHANDLED', e); process.exitCode = 1; } });
const R = []; fs.mkdirSync(path.join(OUT, 'capturas'), { recursive: true });
function ok(id, pass, info = '') { R.push({ id, pass: !!pass, info: String(info).slice(0, 500) }); console.log(pass ? 'PASS' : 'FAIL', id, info ? '· ' + String(info).slice(0, 220) : ''); }
async function caso(id, fn) { try { await fn(); } catch (e) { ok(id, false, 'EXCEPCION ' + e.message.split('\n')[0]); } }
const CLAVES = { 'admin.uat': process.env.PW_ADMIN, 'almacen.uat': process.env.PW_ALMACEN };

async function sesion(browser, usuario, viewport) {
  const ctx = await browser.newContext({ viewport, hasTouch: viewport.width < 500, isMobile: viewport.width < 500 });
  await ctx.addInitScript(AUDITOR);
  const p = await ctx.newPage();
  p.__externas = []; p.on('request', q => { const u = new URL(q.url()); if (!['127.0.0.1', 'localhost'].includes(u.hostname) && !u.protocol.startsWith('blob') && !u.protocol.startsWith('data')) p.__externas.push(q.url()); });
  await p.goto(BASE + '/login'); await p.fill('input[name=username]', usuario); await p.fill('input[type=password]', CLAVES[usuario]);
  await Promise.all([p.waitForURL(u => !u.pathname.startsWith('/login'), { timeout: 60000 }), p.keyboard.press('Enter')]);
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
async function prepararEntrega(p, proyecto, codigo, cantidad) {
  await p.goto(BASE + '/almacen/entregas'); await p.getByText('Entorno de prueba').waitFor({ timeout: 60000 });
  await elegir(p, 'Proyecto', proyecto.slice(0, 12), new RegExp(proyecto));
  await elegir(p, 'Agregar material', codigo, new RegExp(codigo));
  const q = p.locator('.entregas-lineas input.q').first(); await q.fill(String(cantidad)); await q.blur();
}
async function abrir(p) {
  await panel(p).getByRole('button', { name: 'Emitir GRE simulada' }).click();
  const d = tarea(p); await d.getByLabel(/^Punto de partida/).waitFor({ timeout: 60000 }); await p.waitForTimeout(400); return d;
}
const campo = (d, etiqueta) => d.locator('.sim-campo').filter({ has: d.page().getByLabel(etiqueta) });
const origen = async (d, etiqueta) => (await campo(d, etiqueta).locator('.sim-origen').textContent().catch(() => '')).trim();
const valor = (d, etiqueta) => d.getByLabel(etiqueta).inputValue();
async function opcion(d, etiqueta, texto) { const v = await d.getByLabel(etiqueta).locator('option', { hasText: texto }).first().getAttribute('value'); await d.getByLabel(etiqueta).selectOption(v); }
async function basico(d, { modalidad = '02', vehiculo = 'ZZZ998' } = {}) {
  await d.getByLabel(/^Motivo de traslado/).selectOption('13'); await d.getByLabel(/^Descripción del motivo/).fill('Traslado a obra propia (UAT-005)');
  await d.getByLabel(/^Modalidad de transporte/).selectOption(modalidad);
  if (vehiculo) await opcion(d, /^Vehículo/, vehiculo);
}
async function revisarYEmitir(p, d) {
  await d.getByRole('button', { name: 'Revisar resumen' }).click(); await d.getByRole('heading', { name: 'Revisa antes de emitir' }).waitFor({ timeout: 10000 });
  await d.getByRole('button', { name: 'Confirmar y emitir GRE simulada' }).click(); await panel(p).locator('.sim-estado').waitFor({ timeout: 60000 });
}
/** Capturas del formulario completo, desplazando el cuerpo del diálogo (mismo método que ANTES). */
async function serie(p, prefijo) {
  const cuerpo = tarea(p).locator('.erp-dialog-body').first();
  const alto = await cuerpo.evaluate(e => e.scrollHeight), ventana = await cuerpo.evaluate(e => e.clientHeight); let i = 0;
  for (let y = 0; i < 10; y += Math.max(200, ventana - 80)) {
    await cuerpo.evaluate((e, y) => { e.scrollTop = y; }, y); await p.waitForTimeout(250); await captura(p, `${prefijo}_${String(++i).padStart(2, '0')}`);
    if (y + ventana >= alto) break;
  }
  await cuerpo.evaluate(e => { e.scrollTop = 0; }); return { alto, capturas: i };
}
async function cerrarDialogo(p) {
  const d = tarea(p); await d.getByRole('button', { name: 'Cancelar' }).click();
  const salir = d.getByRole('button', { name: 'Cerrar sin continuar' }); if (await salir.isVisible().catch(() => false)) await salir.click();
  await d.waitFor({ state: 'detached', timeout: 10000 }).catch(() => {});
}
function externas(vista, urls) {
  const antivirus = urls.filter(u => /\.kaspersky-labs\.com\//.test(u)), otras = urls.filter(u => !/\.kaspersky-labs\.com\//.test(u));
  ok('UI_CERO_PETICIONES_SUNAT_' + vista, !urls.some(u => /sunat/i.test(u)), 'ninguna petición a dominios SUNAT');
  ok('UI_SIN_OTRAS_PETICIONES_EXTERNAS_' + vista, otras.length === 0, `otras=${otras.slice(0, 3).join(' ')}; inyectadas por el antivirus local=${antivirus.length}`);
}

(async () => {
  const browser = process.env.CHROMIUM_EXE ? await chromium.launch({ executablePath: process.env.CHROMIUM_EXE, headless: true }) : await chromium.launch({ channel: 'msedge', headless: true });  // UAT-007: Edge 157 no arranca con playwright 1.48
  const { ctx: cA, p: a } = await sesion(browser, 'almacen.uat', { width: 1440, height: 900 });
  const { ctx: cB, p: b } = await sesion(browser, 'admin.uat', { width: 1440, height: 900 });
  let d, stock0 = 0, idGre = 0;
  await caso('UI_PRECARGA_ORIGEN_DESTINO', async () => {
    stock0 = await stock(a, 'MAT-CEM'); await prepararEntrega(a, 'Obra Ficticia Río Claro', 'MAT-CEM', 5); d = await abrir(a);
    const partida = await d.getByLabel(/^Punto de partida/).locator('option:checked').textContent(), llegada = await d.getByLabel(/^Punto de recepción/).locator('option:checked').textContent();
    ok('WAREHOUSE_ORIGIN_UI', /ALM-GEN/.test(partida) && await valor(d, /^Ubigeo de partida/) === '150101' && await valor(d, /^Dirección de partida/) === 'Av. Ficticia de Prueba 110' && await origen(d, /^Punto de partida/) === 'Desde almacén', partida);
    ok('PROJECT_DESTINATION_UI', /Río Claro/.test(llegada) && await valor(d, /^Ubigeo de llegada/) === '150132' && await valor(d, /^Dirección de llegada/) === 'Jr. Ficticio 200' && await origen(d, /^Punto de recepción/) === 'Desde proyecto', llegada);
    ok('EMPRESA_DESDE_PROYECTO_UI', await origen(d, /^Empresa emisora/) === 'Desde proyecto');
    ok('UI_PESO_TRAS_MOTIVO', await d.getByLabel(/^Peso bruto total/).count() === 0, 'el peso se revisa después de elegir motivo y transporte');
    ok('UI_CAMPOS_SEGUN_MOTIVO', await d.getByLabel(/^Documento del destinatario/).count() === 0 && await d.getByLabel(/^Vehículo/).count() === 0, 'sin motivo ni modalidad no se piden destinatario ni transporte');
    await captura(a, 'DESPUES_1440_00_precarga'); await auditar(a, 'DIALOGO_PRECARGA_1440');
  });
  await caso('UI_MOTIVO_13_SIN_ESTABLECIMIENTOS', async () => {
    await d.getByLabel(/^Motivo de traslado/).selectOption('13');
    ok('CONDITIONAL_REQUIRED_FIELDS_13', await d.getByLabel(/^Código de establecimiento/).count() === 0 && await d.getByLabel(/^Descripción del motivo/).count() === 1, 'motivo 13: pide la descripción y no pide establecimientos');
    ok('WEIGHT_AUTOCALCULATION_UI', await valor(d, /^Peso bruto total/) === '213.750' && await d.getByLabel(/^Peso bruto total/).getAttribute('readonly') !== null && await origen(d, /^Peso bruto total/) === 'Desde productos', 'MAT-CEM 5 × 42.75 kg');
    ok('DESTINATARIO_DESDE_EMPRESA_UI', await valor(d, /^Documento del destinatario/) === '20999999906' && await origen(d, /^Documento del destinatario/) === 'Desde empresa emisora');
  });
  await caso('UI_MOTIVO_04_ESTABLECIMIENTOS', async () => {
    await d.getByLabel(/^Motivo de traslado/).selectOption('04');
    const p = d.getByLabel(/^Código de establecimiento de partida/), l = d.getByLabel(/^Código de establecimiento de llegada/);
    ok('FISCAL_ESTABLISHMENT_MAPPING_UI', await p.inputValue() === '0001' && await l.inputValue() === '0002' && await p.getAttribute('required') !== null
       && await origen(d, /^Código de establecimiento de partida/) === 'Desde almacén' && await origen(d, /^Código de establecimiento de llegada/) === 'Desde proyecto', 'motivo 04: 0001 desde ALM-GEN y 0002 desde la obra');
    await d.getByLabel(/^Código de establecimiento de partida/).scrollIntoViewIfNeeded(); await captura(a, 'DESPUES_1440_02_motivo04_establecimientos');
    await d.getByLabel(/^Motivo de traslado/).selectOption('13');
    ok('CONDITIONAL_REQUIRED_FIELDS_VUELTA', await d.getByLabel(/^Código de establecimiento/).count() === 0);
  });
  await caso('UI_TRANSPORTE_PRIVADO', async () => {
    await d.getByLabel(/^Descripción del motivo/).fill('Traslado a obra propia (UAT-005)'); await d.getByLabel(/^Modalidad de transporte/).selectOption('02');
    ok('UI_SIN_ASIGNACION_AUTOMATICA', await d.getByLabel(/^Vehículo/).inputValue() === '' && await d.getByLabel(/^Conductor/).inputValue() === '', 'Kardex no elige vehículo ni conductor por su cuenta');
    await opcion(d, /^Vehículo/, 'ZZZ998');
    ok('VEHICLE_MASTER_REUSE_UI', await valor(d, /^Placa del vehículo/) === 'ZZZ998' && await origen(d, /^Vehículo/) === 'Desde maestro de transporte');
    ok('DRIVER_MASTER_REUSE_UI', /Carlos Ficticio Ramos/.test(await d.getByLabel(/^Conductor/).locator('option:checked').textContent()) && await valor(d, /^Licencia de conducir/) === 'Q99000911'
       && await valor(d, /^Apellidos del conductor/) === 'Ficticio Ramos' && await origen(d, /^Conductor/) === 'Desde maestro de transporte', 'conductor habitual del vehículo elegido');
    await d.getByLabel(/^Vehículo/).scrollIntoViewIfNeeded(); await captura(a, 'DESPUES_1440_03_transporte_privado');
  });
  await caso('UI_TRANSPORTE_PUBLICO', async () => {
    await d.getByLabel(/^Modalidad de transporte/).selectOption('01');
    ok('TRANSPORT_MODE_RULES_UI', await d.getByLabel(/^Vehículo/).count() === 0 && await d.getByLabel(/^Transportista/).count() === 1 && /lo informa|los informa/.test(await d.locator('.sim-seccion', { hasText: '4. Transporte' }).textContent()));
    await opcion(d, /^Transportista/, 'Transportes Ficticios');
    ok('TRANSPORTISTA_DESDE_PROVEEDORES_UI', /^20999999930|^\d{11}$/.test(await valor(d, /^RUC del transportista/)) && await origen(d, /^Transportista/) === 'Desde proveedores de transporte');
    await d.getByLabel(/^Transportista/).scrollIntoViewIfNeeded(); await captura(a, 'DESPUES_1440_04_transporte_publico');
    await d.getByLabel(/^Modalidad de transporte/).selectOption('02');
    await d.getByLabel(/^Indicador|El traslado se hace en un vehículo/).check();
    ok('M1L_SIN_VEHICULO_UI', await d.getByLabel(/^Vehículo/).count() === 0, 'con M1 o L no se piden vehículo ni conductor');
    await d.getByLabel(/El traslado se hace en un vehículo/).uncheck();
  });
  await caso('UI_EDICION_MANUAL', async () => {
    const dir = d.getByLabel(/^Dirección de partida/); await dir.fill('Av. Ficticia de Prueba 110 - puerta 2');
    ok('MANUAL_CORRECTIONS_ORIGEN', await origen(d, /^Punto de partida/) === 'Ingresado manualmente');
    await opcion(d, /^Punto de partida/, 'ALM-PAT');
    const aviso = d.getByRole('alertdialog'); await aviso.waitFor({ timeout: 5000 });
    ok('MANUAL_CORRECTIONS_CONFIRMA', /reemplazaría la dirección de partida que editaste/.test(await aviso.textContent()) && await dir.inputValue() === 'Av. Ficticia de Prueba 110 - puerta 2');
    await captura(a, 'DESPUES_1440_05_confirmar_reemplazo');
    await aviso.getByRole('button', { name: 'Conservar lo que escribí' }).click();
    ok('MANUAL_CORRECTIONS_CONSERVA', await dir.inputValue() === 'Av. Ficticia de Prueba 110 - puerta 2' && /ALM-PAT/.test(await d.getByLabel(/^Punto de partida/).locator('option:checked').textContent()));
    await opcion(d, /^Punto de partida/, 'ALM-GEN'); await d.getByRole('alertdialog').getByRole('button', { name: 'Reemplazar con los datos del maestro' }).click();
    ok('MANUAL_CORRECTIONS_REEMPLAZA', await dir.inputValue() === 'Av. Ficticia de Prueba 110' && await origen(d, /^Punto de partida/) === 'Desde almacén');
  });
  await caso('UI_ALMACEN_SIN_ESTABLECIMIENTO', async () => {
    await opcion(d, /^Punto de partida/, 'ALM-PAT'); await d.getByLabel(/^Motivo de traslado/).selectOption('04');
    const texto = await d.locator('.sim-falta').allTextContents();
    ok('ALMACEN_SIN_CODIGO_AVISA', await d.getByLabel(/^Código de establecimiento de partida/).inputValue() === '' && texto.some(t => /código de establecimiento SUNAT de ALM-PAT/.test(t))
       && await valor(d, /^Dirección de partida/) === 'Av. Ficticia de Prueba 130', 'no inventa 0000: avisa qué falta y en qué maestro');
    await d.getByLabel(/^Código de establecimiento de partida/).scrollIntoViewIfNeeded(); await captura(a, 'DESPUES_1440_06_almacen_sin_codigo');
    await opcion(d, /^Punto de partida/, 'ALM-GEN'); await d.getByLabel(/^Motivo de traslado/).selectOption('13');
  });
  await caso('UI_RESUMEN_Y_EMISION', async () => {
    await d.getByRole('button', { name: 'Revisar resumen' }).click(); await d.getByRole('heading', { name: 'Revisa antes de emitir' }).waitFor({ timeout: 10000 });
    const r = await d.locator('.sim-resumen').textContent();
    ok('UI_RESUMEN_CON_ORIGEN', ['Desde almacén', 'Desde proyecto', 'Desde empresa emisora', 'Desde maestro de transporte', 'Desde productos'].every(x => r.includes(x)) && /No se consigna \(solo lo exige el motivo 04\)/.test(r), r.slice(0, 200));
    await captura(a, 'DESPUES_1440_07_resumen'); await auditar(a, 'RESUMEN_1440');
    await d.getByRole('button', { name: 'Confirmar y emitir GRE simulada' }).click(); await panel(a).locator('.sim-estado').waitFor({ timeout: 60000 });
    idGre = Number(new URL(a.url()).searchParams.get('gre_simulada')); const g = (await api(a, 'GET', `/api/gre-simulada/${idGre}`)).json, f = g.traslado.origen_datos.campos;
    ok('UI_SIMULATED_ISSUANCE', /^ENSAYO-SIM-\d{6}$/.test(g.numero) && f.partida.fuente === 'ALMACEN' && f.llegada.fuente === 'PROYECTO' && f.conductor.fuente === 'MAESTRO_TRANSPORTE' && f.peso.fuente === 'PRODUCTOS', g.numero);
    ok('UI_EMISION_NO_MUEVE_STOCK', await stock(a, 'MAT-CEM') === stock0); await captura(a, 'DESPUES_1440_08_gre_emitida');
  });
  await caso('UI_PDF_VISOR', async () => {
    await panel(a).getByRole('button', { name: 'Ver documento' }).click(); await visor(a).locator('iframe.erp-preview-pdf').or(visor(a).getByText('Vista previa no disponible')).first().waitFor({ timeout: 60000 });  // sin visor PDF nativo: alternativa de UAT-002 await a.waitForTimeout(2000);
    ok('UI_PDF_EN_VISOR', (await a.context().pages()).length === 1); await captura(a, 'DESPUES_1440_09_visor_pdf');
    await visor(a).getByRole('button', { name: 'Cerrar' }).click(); await visor(a).waitFor({ state: 'detached', timeout: 10000 }).catch(() => {});
    await panel(a).getByRole('button', { name: 'Simular aceptación' }).click(); await panel(a).locator('.sim-estado', { hasText: 'Aceptación simulada' }).waitFor({ timeout: 60000 });
    ok('UI_ACEPTACION_SIMULADA', true);
  });
  await caso('UI_PESO_DESCONOCIDO_Y_RECHAZO', async () => {
    await prepararEntrega(a, 'Obra Ficticia Río Claro', 'MAT-CLA', 3); d = await abrir(a); await basico(d);
    ok('UI_PESO_DESCONOCIDO', await valor(d, /^Peso bruto total/) === '' && (await d.locator('.sim-falta').allTextContents()).some(t => /peso bruto por unidad de MAT-CLA \(KG\)/.test(t)), 'pide el peso: no lo deduce de la unidad KG');
    await d.getByLabel(/^Peso bruto total/).fill('3.300');
    await d.getByRole('button', { name: 'Revisar resumen' }).click();
    ok('UI_PESO_EXIGE_CONFIRMACION', /Confirma el peso bruto declarado/.test(await d.locator('.msg.me').textContent()));
    await d.getByLabel(/^Peso bruto total/).scrollIntoViewIfNeeded(); await captura(a, 'DESPUES_1440_10_peso_desconocido');
    await d.getByLabel(/Confirmo el peso bruto declarado/).check(); await revisarYEmitir(a, d);
    const g = (await api(a, 'GET', `/api/gre-simulada/${Number(new URL(a.url()).searchParams.get('gre_simulada'))}`)).json;
    ok('UI_PESO_MANUAL_TRAZADO', g.traslado.origen_datos.campos.peso.fuente === 'MANUAL' && g.traslado.origen_datos.campos.peso.confirmado_por_id > 0);
    const s = await stock(a, 'MAT-CLA');
    await panel(a).getByRole('button', { name: 'Simular rechazo' }).click(); await panel(a).locator('.sim-flujo', { hasText: 'GRE rechazada en simulación' }).waitFor({ timeout: 60000 });
    await a.getByRole('button', { name: 'Revisar y confirmar salida sintética' }).click(); await a.getByText(/GRE rechazada en simulación: no sustenta la salida/).waitFor({ timeout: 60000 });
    ok('UI_RECHAZO_BLOQUEA', await stock(a, 'MAT-CLA') === s); await captura(a, 'DESPUES_1440_11_rechazo');
  });
  await caso('UI_VARIOS_DESTINOS', async () => {
    await prepararEntrega(a, 'Obra Ficticia Cerro Azul', 'MAT-CEM', 1); d = await abrir(a);
    const opciones = await d.getByLabel(/^Punto de recepción/).locator('option').allTextContents();
    await opcion(d, /^Punto de recepción/, 'Frente Norte');
    ok('PROJECT_MULTIPLE_DESTINATIONS_UI', opciones.length === 3 && await valor(d, /^Dirección de llegada/) === 'Jr. Ficticio 310 (frente norte)' && await origen(d, /^Punto de recepción/) === 'Desde proyecto', opciones.join(' | '));
    await captura(a, 'DESPUES_1440_12_varios_destinos'); await cerrarDialogo(a);
  });
  await caso('UI_CAMBIO_DE_PROYECTO', async () => {
    await elegir(a, 'Proyecto', 'Obra Ficticia Sin', /Obra Ficticia Sin Ubicación/); await a.waitForTimeout(500); d = await abrir(a);
    const faltas = await d.locator('.sim-falta').allTextContents();
    ok('PROJECT_WITHOUT_UBIGEO_UI', await valor(d, /^Ubigeo de llegada/) === '' && faltas.some(t => /dirección y ubigeo de «Obra Ficticia Sin Ubicación»/.test(t)), faltas.join(' | ').slice(0, 200));
    ok('PROJECT_CHANGE_UI', /Sin Ubicación/.test(await d.getByLabel(/^Punto de recepción/).locator('option:checked').textContent()), 'al cambiar de proyecto se recalcula solo el destino');
    await captura(a, 'DESPUES_1440_13_proyecto_sin_ubigeo'); await cerrarDialogo(a);
  });
  await caso('UI_MAESTRO_PESO_PRODUCTO', async () => {
    await b.goto(BASE + '/maestros/productos'); await b.getByLabel(/Buscar por código/).fill('MAT-CLA'); await b.getByRole('button', { name: 'Buscar' }).click();
    await b.getByRole('button', { name: 'Ver detalle de MAT-CLA' }).click(); await b.getByRole('button', { name: 'Registrar peso bruto' }).click();
    await b.getByLabel(/^Peso bruto de 1 KG/).fill('1.05'); await b.getByRole('button', { name: 'Guardar', exact: true }).click(); await b.getByText('Peso bruto guardado.').waitFor({ timeout: 15000 });
    ok('MAESTRO_PESO_PRODUCTO_UI', await b.getByText('1.05 kg por KG').count() === 1); await captura(b, 'DESPUES_1440_14_maestro_peso_producto'); await auditar(b, 'MAESTRO_PRODUCTOS_1440');
    await prepararEntrega(a, 'Obra Ficticia Río Claro', 'MAT-CLA', 3); d = await abrir(a); await basico(d);
    ok('PESO_CONFIGURADO_UNA_VEZ', await valor(d, /^Peso bruto total/) === '3.150' && await origen(d, /^Peso bruto total/) === 'Desde productos', 'tras registrarlo en el maestro, la GRE lo calcula sola');
  });
  await caso('UI_REGISTRAR_CONDUCTOR', async () => {
    await basico(d, { vehiculo: 'ZZZ997' }); await d.getByLabel(/^Conductor/).selectOption('MANUAL');
    await d.getByLabel(/^Documento del conductor/).fill('99000921'); await d.getByLabel(/^Nombres del conductor/).fill('Rosa'); await d.getByLabel(/^Apellidos del conductor/).fill('Ficticia Vega');
    await d.getByLabel(/^Licencia de conducir/).fill('Q99000921'); await d.getByRole('button', { name: 'Guardar conductor en el maestro' }).click();
    await d.getByText('Conductor Rosa Ficticia Vega guardado en el maestro de transporte.').waitFor({ timeout: 15000 });
    ok('DRIVER_REGISTERED_ONCE', await origen(d, /^Conductor/) === 'Desde maestro de transporte'); await captura(a, 'DESPUES_1440_15_conductor_registrado');
    await cerrarDialogo(a);
  });
  await caso('UI_MAESTRO_ESTABLECIMIENTO_PROYECTO', async () => {
    await b.goto(BASE + '/maestros/proyectos'); const editar = b.getByRole('button', { name: 'Editar proyecto Cerro Azul · Frente Norte' });
    if (!await editar.isVisible().catch(() => false)) await b.getByRole('button', { name: 'Expandir Obra Ficticia Cerro Azul' }).click().catch(() => {});
    await editar.click(); const e = b.locator('dialog.proyectos-editor[open]'); await e.getByLabel(/^Condición fiscal del lugar/).selectOption('ESTABLECIMIENTO_PROPIO'); await e.getByLabel(/^Código de establecimiento SUNAT/).fill('0005');  // UAT-008: el código solo en un establecimiento propio
    await captura(b, 'DESPUES_1440_16_maestro_establecimiento_proyecto');
    await e.getByRole('button', { name: 'Revisar y guardar' }).click(); await b.getByRole('button', { name: 'Confirmar cambios' }).click(); await b.getByText('Proyecto guardado correctamente.').waitFor({ timeout: 15000 });
    const p = (await api(b, 'GET', '/api/proyectos')).json; const fila = (p.items || p).find(x => x.nombre === 'Cerro Azul · Frente Norte');
    ok('MAESTRO_ESTABLECIMIENTO_PROYECTO_UI', fila && fila.codigo_establecimiento_sunat === '0005', JSON.stringify(fila && fila.codigo_establecimiento_sunat));
  });
  externas('1440', [...a.__externas, ...b.__externas]);
  await cA.close(); await cB.close();

  // ------------------------------------------------------------------ MÓVIL 375
  const { ctx: cM, p: m } = await sesion(browser, 'almacen.uat', { width: 375, height: 812 });
  await caso('MOVIL_FLUJO', async () => {
    const s0 = await stock(m, 'MAT-FIE'); await prepararEntrega(m, 'Obra Ficticia Río Claro', 'MAT-FIE', 10); const dm = await abrir(m);
    await auditar(m, 'DIALOGO_375'); await basico(dm); await auditar(m, 'DIALOGO_COMPLETO_375');
    ok('MOBILE_PRECARGA', await valor(dm, /^Peso bruto total/) === '89.000' && await origen(dm, /^Punto de partida/) === 'Desde almacén', 'MAT-FIE en UND con peso en toneladas: 10 × 0.0089 t = 89 kg');
    const s = await serie(m, 'DESPUES_375'); ok('MOBILE_CAPTURAS', s.capturas > 0, `alto=${s.alto}`);
    await dm.getByRole('button', { name: 'Revisar resumen' }).click(); await dm.getByRole('heading', { name: 'Revisa antes de emitir' }).waitFor({ timeout: 10000 });
    await captura(m, 'DESPUES_375_resumen'); await auditar(m, 'RESUMEN_375');
    await dm.getByRole('button', { name: 'Confirmar y emitir GRE simulada' }).click(); await panel(m).locator('.sim-estado').waitFor({ timeout: 60000 });
    await panel(m).scrollIntoViewIfNeeded(); await captura(m, 'DESPUES_375_gre_emitida');
    const ancho = await m.evaluate(() => document.scrollingElement.scrollWidth <= innerWidth + 1);
    ok('MOBILE_UI', ancho && await stock(m, 'MAT-FIE') === s0, `sin_scroll_horizontal=${ancho}`);
  });
  externas('375', m.__externas);
  await cM.close();

  // ------------------------------------------------------------------ DESPUÉS: el formulario completo a 1440 (mismo método que ANTES)
  const { ctx: cD, p: x } = await sesion(browser, 'almacen.uat', { width: 1440, height: 900 });
  await caso('DESPUES_SERIE_1440', async () => {
    await prepararEntrega(x, 'Obra Ficticia Río Claro', 'MAT-CEM', 5); const dd = await abrir(x); await basico(dd);
    const s = await serie(x, 'DESPUES_1440'); ok('DESKTOP_CAPTURAS', s.capturas > 0, `alto=${s.alto}`); await auditar(x, 'DIALOGO_COMPLETO_1440');
  });
  await cD.close(); await browser.close();
  fs.writeFileSync(path.join(OUT, 'RESULTADOS_E2E_UAT005.json'), JSON.stringify(R, null, 1));
  const f = R.filter(x => !x.pass); console.log('TOTAL', R.length, 'PASS', R.length - f.length, 'FAIL', f.length, f.map(x => x.id).join(','));
})();
