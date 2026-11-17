// Alta SUNAT GRE por empresa DESDE EL NAVEGADOR contra la DEMO: dos empresas ficticias (1 = A, 2 = B), credenciales ficticias generadas
// aquí, certificados de prueba separados por empresa, series, verificación simulada (nunca SUNAT), rotación/revocación e aislamiento.
// Entorno: PWC, CHROMIUM_EXE, BASE, OUT, PW_ADMIN, PW_ALMACEN, PW_PROVEEDOR, CERT_1/2, PW_CERT_1/2. Capturas sin secretos (campos enmascarados).
const { chromium } = require(process.env.PWC);
const fs = require('fs'), path = require('path'), crypto = require('crypto');
const BASE = process.env.BASE, OUT = process.env.OUT, RUTA = '/administracion/empresas/sunat-gre', API = '/api/gre/configuracion/empresas';
const R = []; let n = 0;
const ok = (id, pass, info = '') => { R.push({ id, pass: !!pass, info: String(info).slice(0, 300) }); console.log(pass ? 'PASS' : 'FAIL', id, info ? '· ' + String(info).slice(0, 200) : ''); };
const foto = async (p, nombre) => p.screenshot({ path: path.join(OUT, `${String(++n).padStart(2, '0')}-${nombre}.png`), fullPage: true });
const ficticias = tag => ({ client_id: `demo-${tag}-${crypto.randomBytes(4).toString('hex')}`, client_secret: 'sec-' + crypto.randomBytes(12).toString('base64url'),
  usuario_sol: `DEMO${tag}${crypto.randomInt(10, 99)}`, clave_sol: 'clv-' + crypto.randomBytes(8).toString('base64url') });
const SECRETOS = [process.env.PW_CERT_1, process.env.PW_CERT_2].filter(Boolean);
const cuerpos = [];   // every API response body the browser received

async function entrar(ctx, usuario, clave) {
  const p = await ctx.newPage();
  p.on('response', async r => { if (r.url().includes('/api/')) { try { cuerpos.push(await r.text()); } catch { /* binary or aborted */ } } });
  await p.goto(BASE + '/login'); await p.fill('input[name=username]', usuario); await p.fill('input[type=password]', clave);
  await Promise.all([p.waitForURL(u => !u.pathname.startsWith('/login'), { timeout: 30000 }), p.keyboard.press('Enter')]);
  return p;
}
const paso = async (p, nombre) => { await p.getByRole('navigation', { name: 'Pasos de la configuración' }).getByRole('button', { name: new RegExp(nombre) }).click(); await p.waitForTimeout(200); };
const empresa = async (p, id) => {
  await p.getByLabel('Empresa', { exact: true }).selectOption(String(id));
  await p.waitForFunction(i => document.querySelector('.gcfg-datos')?.textContent.includes('Empresa ID' + i) || document.querySelector('.gcfg-panel h2'), String(id), { timeout: 30000 });
  await p.waitForLoadState('networkidle'); await p.waitForTimeout(800);
};
// Custody operations derive keys (DPAPI on Windows, the DEMO envelope on Linux; seconds): wait until the page has finished and shows its result message.
const aviso = async p => {
  await p.waitForFunction(() => ![...document.querySelectorAll('button')].some(b => /Guardando…|Verificando…/.test(b.textContent))
    && document.querySelector('.gcfg [role=status], .gcfg [role=alert]'), null, { timeout: 90000 }).catch(() => {});
  return (await p.locator('.gcfg [role=status], .gcfg [role=alert]').allInnerTexts()).join(' | ').replace(/\s+/g, ' ');
};
async function credenciales(p, c) {
  await paso(p, 'Credenciales');
  await p.getByLabel('Client ID').fill(c.client_id); await p.getByLabel('Client Secret').fill(c.client_secret);
  await p.getByLabel('Usuario SOL').fill(c.usuario_sol); await p.getByLabel('Clave SOL').fill(c.clave_sol);
  ok('campos_secretos_enmascarados', await p.getByLabel('Client Secret').getAttribute('type') === 'password' && await p.getByLabel('Clave SOL').getAttribute('type') === 'password');
  await p.getByRole('button', { name: 'Guardar credenciales' }).click();
  SECRETOS.push(c.client_secret, c.clave_sol);
  return aviso(p);
}
async function certificado(p, archivo, clave) {
  await paso(p, 'Certificado');
  await p.locator('input[type=file]').setInputFiles(archivo); await p.getByLabel('Contraseña del certificado').fill(clave);
  await p.getByRole('button', { name: /(Guardar|Renovar) certificado/ }).click();
  return aviso(p);
}
async function serie(p, s) {
  await paso(p, 'Series'); await p.getByLabel('Nueva serie').fill(s); await p.getByRole('button', { name: 'Agregar serie' }).click(); return aviso(p);
}
async function verificar(p, escenario) {
  await paso(p, 'Verificación'); await p.getByLabel('Respuesta simulada').selectOption(escenario);
  await p.getByLabel(/Confirmo que deseo verificar/).check(); await p.getByRole('button', { name: 'Verificar conexión con SUNAT' }).click(); return aviso(p);
}

(async () => {
  fs.mkdirSync(OUT, { recursive: true }); const SERIES = {};
  const browser = await chromium.launch({ executablePath: process.env.CHROMIUM_EXE, headless: true });
  const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 } });
  const errores = [];
  const p = await entrar(ctx, process.env.U_ADMIN, process.env.PW_ADMIN); p.on('pageerror', e => errores.push(e.message));
  // 1. Menú y pantalla
  const grupo = p.locator('button.nvg', { hasText: 'Administración' }); if (await grupo.getAttribute('aria-expanded') !== 'true') await grupo.click();
  await p.getByRole('link', { name: 'Conexión SUNAT GRE' }).first().waitFor({ timeout: 20000 }).catch(() => {});   // entry appears once GRE capabilities load
  ok('01_menu_conexion_sunat_gre', await p.getByRole('link', { name: 'Conexión SUNAT GRE' }).count() >= 1);
  await p.getByRole('link', { name: 'Conexión SUNAT GRE' }).first().click(); await p.waitForURL(u => u.pathname === RUTA); await p.waitForLoadState('networkidle');
  ok('02_aviso_demo_visible', await p.getByText(/MODO DEMO/).count() === 1 && await p.getByText(/Nada se envía a SUNAT/).count() === 1);
  const opciones = await p.getByLabel('Empresa', { exact: true }).locator('option').allInnerTexts();
  ok('03_dos_empresas_demo', opciones.length === 2 && opciones.some(o => o.includes(process.env.RUC_A)) && opciones.some(o => o.includes(process.env.RUC_B)), opciones.join(' / '));
  // 2. Empresa A: identificación
  await empresa(p, process.env.EMP_A); await foto(p, 'A-paso1-empresa');
  const datos = (await p.locator('.gcfg-datos').first().innerText()).replace(/\s+/g, ' ');
  ok('04_A_identificacion', datos.includes('Tenant ID ' + process.env.TENANT) && datos.includes('Empresa ID ' + process.env.EMP_A), datos);
  ok('05_A_razon_social_legal', (await p.getByLabel(/Razón social legal/).inputValue()).includes(process.env.RAZON_A));
  await paso(p, 'Aplicación SUNAT'); await foto(p, 'A-paso2-instrucciones');
  ok('06_instrucciones_enlaces_oficiales', (await p.locator('.gcfg-panel a').evaluateAll(as => as.map(a => a.href))).every(h => /^https:\/\/(www|cpe)\.sunat\.gob\.pe\//.test(h)));
  // 3. Credenciales A (re-runnable: assertions are relative to the state before this run)
  const revisiones = async () => { await paso(p, 'Credenciales'); return p.locator('.gcfg-tabla tbody tr').evaluateAll(rs => rs.map(r => ({ id: r.querySelector('code')?.textContent, estado: r.children[1]?.textContent })) ); };
  const sufijo = () => crypto.randomBytes(2).toString('hex').toUpperCase().replace(/[^A-Z0-9]/g, '0').slice(0, 2);
  const antesA = await revisiones();
  ok('07_A_credenciales_guardadas', /cifradas/.test(await credenciales(p, ficticias('A'))));
  ok('08_formulario_vaciado', await p.getByLabel('Client Secret').inputValue() === '' && await p.getByLabel('Clave SOL').inputValue() === '');
  await foto(p, 'A-paso3-credenciales');
  const despuesA = await revisiones(), nuevaA = despuesA.find(r => !antesA.some(a => a.id === r.id));
  ok('09_A_revision_nueva_vigente', despuesA.length === antesA.length + 1 && nuevaA?.estado === 'Vigente', `${antesA.length}->${despuesA.length}`);
  // 4. Certificado: el de B no sirve para A; el de A sí
  ok('10_certificado_de_B_rechazado_en_A', /no es válido para el RUC/.test(await certificado(p, process.env.CERT_2, process.env.PW_CERT_2)));
  ok('11_contrasena_incorrecta_rechazada', /contraseña/i.test(await certificado(p, process.env.CERT_1, 'incorrecta-' + crypto.randomBytes(3).toString('hex'))));
  ok('12_A_certificado_guardado', /Certificado guardado/.test(await certificado(p, process.env.CERT_1, process.env.PW_CERT_1)));
  const cert = (await p.locator('.gcfg-datos').innerText()).replace(/\s+/g, ' ');
  ok('13_A_certificado_datos', /EMISOR SINTETICO DEMO/.test(cert) && cert.includes('Identificación ' + process.env.RUC_A) && /sintético de ensayo/.test(cert), cert);
  await foto(p, 'A-paso4-certificado');
  // 5. Series A (nombre nuevo en cada ejecución; registrar no consume números)
  const serieA = 'TA' + sufijo();
  SERIES.A = serieA; ok('14_A_serie_creada', new RegExp(serieA + ' registrada').test(await serie(p, serieA)));
  ok('15_A_serie_duplicada_rechazada', /ya está registrada/.test(await serie(p, serieA)));
  const filaSerie = (await p.locator('.gcfg-tabla tbody tr', { hasText: serieA }).innerText()).replace(/\s+/g, ' ');
  ok('15b_A_serie_sin_numeros_consumidos', new RegExp(`${serieA} 0 ${serieA}-1 0 Activa`).test(filaSerie), filaSerie);
  await foto(p, 'A-paso5-series');
  // 6. Verificación simulada
  ok('16_A_verificacion_rechazada_simulada', /Credenciales rechazadas/.test(await verificar(p, 'CREDENCIALES_RECHAZADAS')));
  ok('17_A_verificacion_correcta_simulada', /Simulación: Autenticación correcta/.test(await verificar(p, 'OK')));
  await foto(p, 'A-paso6-verificacion');
  // 7. Estado A
  await paso(p, 'Estado final'); await foto(p, 'A-paso7-estado');
  const estA = (await p.locator('.gcfg-estado').innerText()).replace(/\s+/g, ' ');
  ok('18_A_estado_completo_y_emision_deshabilitada', /Datos fiscales completos/.test(estA) && /Credenciales guardadas/.test(estA) && /verificada \(simulada\)/.test(estA)
     && /Certificado digital válido/.test(estA) && /Serie configurada/.test(estA) && /Emisión real: deshabilitada/.test(estA), estA);
  // 8. Empresa B: nada de A visible; configuración propia
  await empresa(p, process.env.EMP_B);
  const antesB = await revisiones(), idsA = new Set(despuesA.map(r => r.id));
  ok('19_B_sin_revisiones_de_A', !antesB.some(r => idsA.has(r.id)), `${antesB.length} revisiones B`);
  await paso(p, 'Certificado');
  const certB0 = await p.locator('.gcfg-datos').count() ? (await p.locator('.gcfg-datos').innerText()) : '';
  ok('20_B_sin_certificado_de_A', !certB0.replace(/\s+/g, ' ').includes('Identificación ' + process.env.RUC_A));
  ok('21_B_credenciales_guardadas', /cifradas/.test(await credenciales(p, ficticias('B'))));
  ok('22_B_certificado_guardado', /Certificado guardado/.test(await certificado(p, process.env.CERT_2, process.env.PW_CERT_2))
     && (await p.locator('.gcfg-datos').innerText()).replace(/\s+/g, ' ').includes('Identificación ' + process.env.RUC_B));
  const serieB = 'TB' + sufijo();
  SERIES.B = serieB; ok('23_B_serie_creada', new RegExp(serieB + ' registrada').test(await serie(p, serieB)));
  ok('24_B_verificacion_simulada', /Autenticación correcta/.test(await verificar(p, 'OK')));
  await paso(p, 'Estado final'); await foto(p, 'B-paso7-estado');
  const revB = await revisiones();
  // 9. Rotación y revocación en A sin efecto en B
  await empresa(p, process.env.EMP_A);
  const r0 = await revisiones(), vigente0 = r0.find(r => r.estado === 'Vigente').id;
  await credenciales(p, ficticias('A'));
  const r1 = await revisiones();
  ok('25_A_rotacion', r1.length === r0.length + 1 && r1.find(r => r.id === vigente0)?.estado === 'Disponible' && r1.filter(r => r.estado === 'Vigente').length === 1);
  const filaVieja = p.locator('.gcfg-tabla tbody tr', { hasText: vigente0 });
  await filaVieja.getByRole('button', { name: 'Revocar' }).click(); await filaVieja.getByRole('button', { name: 'Confirmar revocación' }).click(); await aviso(p);
  const r2 = await revisiones();
  ok('26_A_revision_anterior_revocada', r2.find(r => r.id === vigente0)?.estado === 'Revocada' && r2.filter(r => r.estado === 'Vigente').length === 1);
  await foto(p, 'A-rotacion-revocacion');
  await empresa(p, process.env.EMP_B);
  ok('27_B_intacta_tras_rotacion_de_A', JSON.stringify(await revisiones()) === JSON.stringify(revB));
  // 10. Manipulación de ids desde el navegador (mismo token) y sin almacenamiento persistente de secretos
  const sonda = await p.evaluate(async ([api, empA, empB]) => {
    const h = { Authorization: 'Bearer ' + localStorage.getItem('kardex_access_token'), 'Content-Type': 'application/json' };
    const r = [];
    for (const [m, u, b] of [['GET', `${api}/999`], ['POST', `${api}/999/credenciales`, { client_id: 'x', client_secret: 'y', usuario_sol: 'Z', clave_sol: 'w' }],
                             ['POST', `${api}/${empA}/credenciales`, { client_id: 'x', client_secret: 'y', usuario_sol: 'Z', clave_sol: 'w', tenant_id: 2, empresa_id: Number(empB) }]])
      r.push((await fetch(u, { method: m, headers: h, body: b ? JSON.stringify(b) : undefined })).status);
    return r;
  }, [API, process.env.EMP_A, process.env.EMP_B]);
  ok('28_ids_ajenos_y_alcance_en_cuerpo_rechazados', sonda[0] === 404 && sonda[1] === 404 && sonda[2] === 422, sonda.join(','));
  const almacen = await p.evaluate(() => JSON.stringify({ ...localStorage }) + JSON.stringify({ ...sessionStorage }));
  ok('29_nada_secreto_en_almacenamiento_del_navegador', !SECRETOS.some(s => almacen.includes(s)) && !/client_secret|clave_sol/.test(almacen));
  // 11. Operador GRE (solo lectura) y proveedor (sin acceso)
  if (process.env.PW_ALMACEN) {
    const ctx2 = await browser.newContext({ viewport: { width: 1440, height: 900 } });
    const q = await entrar(ctx2, process.env.U_ALMACEN, process.env.PW_ALMACEN);
    // Server decides: a user with gre.ver gets the read-only view; one without it gets no menu entry and a denial with no company data.
    const caps = await q.evaluate(async () => (await fetch('/api/gre/capacidades', { headers: { Authorization: 'Bearer ' + localStorage.getItem('kardex_access_token') } })).json());
    const g2 = q.locator('button.nvg', { hasText: 'Administración' }); if (await g2.count() && await g2.getAttribute('aria-expanded') !== 'true') await g2.click();
    await q.waitForLoadState('networkidle'); await q.waitForTimeout(1500);   // capabilities loaded before judging the menu
    const menu = await q.getByRole('link', { name: 'Conexión SUNAT GRE' }).count();
    await q.goto(BASE + RUTA); await q.waitForLoadState('networkidle'); await q.waitForTimeout(800);
    if (caps['gre.ver'] || caps['gre.preparar']) {
      const nota = await q.getByText(/Solo el administrador de la organización puede cambiar/).count(); await paso(q, 'Credenciales');
      ok('30_operador_ve_estado_sin_editar', nota === 1 && await q.getByRole('button', { name: 'Guardar credenciales' }).count() === 0 && await q.getByLabel('Client Secret').isDisabled(), `nota=${nota}`);
    } else {
      const negado = await q.getByText(/No tienes permiso/).count(), datos = await q.locator('.gcfg-cuerpo, .gcfg-datos').count();
      const opciones = await q.getByLabel('Empresa', { exact: true }).locator('option').count();
      ok('30_usuario_sin_permiso_gre_sin_menu_ni_datos', menu === 0 && negado === 1 && datos === 0 && opciones === 0, `menu=${menu} negado=${negado} datos=${datos} opciones=${opciones}`);
    }
    await foto(q, 'operador-solo-lectura'); await ctx2.close();
  } else ok('30_operador_ve_estado_sin_editar', false, 'sin PW_ALMACEN');
  if (process.env.PW_PROVEEDOR) {
    const ctx3 = await browser.newContext(); const q = await entrar(ctx3, process.env.U_PROVEEDOR, process.env.PW_PROVEEDOR);
    const st = await q.evaluate(async api => (await fetch(api, { headers: { Authorization: 'Bearer ' + localStorage.getItem('kardex_access_token') } })).status, API);
    ok('31_proveedor_sin_acceso_a_configuracion_fiscal', st === 403, String(st)); await ctx3.close();
  } else ok('31_proveedor_sin_acceso_a_configuracion_fiscal', false, 'sin PW_PROVEEDOR');
  // 12. Ningún secreto en respuestas de la API, ni errores de página
  ok('32_ningun_secreto_en_respuestas', cuerpos.length > 20 && !cuerpos.some(b => SECRETOS.some(s => b.includes(s))), `${cuerpos.length} respuestas`);
  fs.writeFileSync(path.join(OUT, 'series.json'), JSON.stringify(SERIES));
  ok('33_sin_errores_de_pagina', errores.length === 0, errores.join(' | '));
  await browser.close();
  fs.writeFileSync(path.join(OUT, 'resultado.json'), JSON.stringify({ total: R.length, pass: R.filter(r => r.pass).length, resultados: R }, null, 2));
  console.log(`RESUMEN ${R.filter(r => r.pass).length}/${R.length}`); process.exit(R.every(r => r.pass) ? 0 : 1);
})().catch(e => { console.error('ERROR', e.message.slice(0, 500)); process.exit(2); });
