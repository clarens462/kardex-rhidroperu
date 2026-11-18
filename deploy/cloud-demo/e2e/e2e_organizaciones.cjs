// Organizaciones clientes autónomas DESDE EL NAVEGADOR (DEMO aislada, datos ficticios). La organización B la crea antes el operador
// de la plataforma (scripts/alta_organizacion.sh / init_demo.py organizacion); aquí actúan sus administradores y usuarios.
//  FASE=1: administrador B (clave temporal → cambio obligatorio) crea al operador GRE de B y le delega GRE; administrador A crea al
//          almacenero A1, delega y revoca GRE, cambia su rol, le restablece la contraseña y lo desactiva. Deja en CRED_OUT las claves
//          nuevas (sintéticas) para la fase de GRE y la 2.
//  FASE=2: tras la GRE del operador B, el administrador A ataca recursos de B cambiando identificadores; ninguna organización ve la otra.
// Entorno: PWC, CHROMIUM_EXE, BASE, OUT, FASE, CRED_OUT, U_ADMIN_A, PW_ADMIN_A, U_ADMIN_B, PW_TMP_B.
const { chromium } = require(process.env.PWC);
const fs = require('fs'), path = require('path'), crypto = require('crypto');
const BASE = process.env.BASE, OUT = process.env.OUT, FASE = process.env.FASE || '1', CRED = process.env.CRED_OUT;
const R = []; let n = 0;
const ok = (id, pass, info = '') => { R.push({ id, pass: !!pass, info: String(info).slice(0, 400) }); console.log(pass ? 'PASS' : 'FAIL', id, info ? '· ' + String(info).slice(0, 250) : ''); };
const foto = async (p, nombre) => p.screenshot({ path: path.join(OUT, `${FASE}-${String(++n).padStart(2, '0')}-${nombre}.png`), fullPage: false });
const nueva = () => 'Nv-' + crypto.randomBytes(12).toString('base64url');
const api = (p, m, ruta, cuerpo) => p.evaluate(async ([m, ruta, cuerpo]) => {
  const r = await fetch(ruta, { method: m, headers: { 'Content-Type': 'application/json', Authorization: 'Bearer ' + localStorage.getItem('kardex_access_token') }, body: cuerpo ? JSON.stringify(cuerpo) : undefined });
  let b = null; try { b = await r.json(); } catch { /* sin cuerpo */ } return { s: r.status, b };
}, [m, ruta, cuerpo]);
const lista = x => Array.isArray(x) ? x : (x && x.items) || [];
const errores = []; let ultima = null;   // página activa, para dejar evidencia si algo falla
async function entrar(browser, u, pw) {
  const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 }, acceptDownloads: true }); const p = await ctx.newPage(); p.setDefaultTimeout(60000);
  p.on('pageerror', e => errores.push(e.message)); ultima = p;
  await p.goto(BASE + '/login'); await p.fill('input[name=username]', u); await p.fill('input[type=password]', pw); await p.keyboard.press('Enter');
  const bien = await p.waitForURL(x => !x.pathname.startsWith('/login'), { timeout: 20000 }).then(() => true).catch(() => false);
  return { ctx, p, bien };
}
async function cambioObligatorio(s, temporal, id) {
  const llego = await s.p.waitForURL(x => x.pathname === '/cambiar-clave', { timeout: 15000 }).then(() => true).catch(() => false);
  if (!llego) { await foto(s.p, id + '-sin-cambio-de-clave'); fs.writeFileSync(path.join(OUT, `${id}-pantalla.txt`), (await s.p.locator('body').innerText()).slice(0, 3000)); }
  ok(id + '_redirige_a_cambiar_clave', llego, s.p.url());
  const bloqueada = await api(s.p, 'GET', '/api/usuarios');
  ok(id + '_api_bloqueada_hasta_cambiar', bloqueada.s === 403 && bloqueada.b?.detail?.codigo === 'CAMBIO_DE_CLAVE_OBLIGATORIO', bloqueada.s);
  const clave = nueva();
  await s.p.getByLabel('Contraseña temporal').fill(temporal); await s.p.getByLabel(/^Nueva contraseña/).fill(clave);
  await s.p.getByLabel('Confirmar nueva contraseña').fill(clave); await s.p.getByRole('button', { name: 'Guardar contraseña' }).click();
  await s.p.waitForURL(x => x.pathname !== '/cambiar-clave', { timeout: 30000 }).catch(() => {});
  ok(id + '_clave_cambiada', new URL(s.p.url()).pathname !== '/cambiar-clave', s.p.url());
  return clave;
}
async function crearUsuario(p, { nombre, username, password, rol }) {
  await p.goto(BASE + '/administracion?tab=usuarios'); await p.waitForLoadState('networkidle');
  await p.getByRole('button', { name: 'Nuevo usuario' }).click();
  await p.getByLabel('Nombre completo').fill(nombre); await p.getByLabel('Nombre de usuario').fill(username);
  await p.getByLabel('Contraseña inicial').fill(password); await p.getByLabel('Rol de la cuenta').selectOption(rol);
  ok(`alta_${username}_exige_cambio_por_defecto`, await p.getByLabel('Exigir que la cambie en su primer ingreso').isChecked());
  const areas = lista((await api(p, 'GET', '/api/usuarios/areas-organizacionales')).b);
  const area = p.getByRole('combobox', { name: /Área organizacional/ }); await area.click(); await area.fill(areas[0].nombre.slice(0, 4));
  await p.getByRole('option', { name: new RegExp(areas[0].nombre) }).first().click();
  await p.getByRole('button', { name: 'Revisar alta de usuario' }).click(); await p.getByRole('button', { name: 'Confirmar usuario' }).click();
  await p.getByRole('status').filter({ hasText: `Usuario ${username} creado` }).waitFor({ timeout: 30000 });
  return lista((await api(p, 'GET', '/api/usuarios')).b).find(u => u.username === username);
}
const fila = (p, username) => p.locator('tr', { hasText: username }).first();
async function capacidadesPorFormulario(p, username, marcar) {
  await p.goto(BASE + '/administracion?tab=usuarios'); await p.waitForLoadState('networkidle');
  await fila(p, username).getByRole('button', { name: 'Permisos adicionales' }).click();
  await p.getByRole('dialog').getByRole('button', { name: 'Guardar cambios' }).waitFor();   // modal de permisos adicionales
  for (const [texto, valor] of Object.entries(marcar)) await p.getByRole('checkbox', { name: new RegExp(texto) }).setChecked(valor);
  await p.getByRole('dialog').getByRole('button', { name: 'Guardar cambios' }).click();
  await p.getByRole('status').filter({ hasText: 'Permisos adicionales de' }).waitFor({ timeout: 30000 });
}

async function fase1(browser) {
  const cred = {};
  // Administrador B: clave temporal del operador de la plataforma → cambio obligatorio.
  const B = await entrar(browser, process.env.U_ADMIN_B, process.env.PW_TMP_B); ok('B1_login_admin_b', B.bien);
  cred.admin_b = await cambioObligatorio(B, process.env.PW_TMP_B, 'B1'); await foto(B.p, 'admin-b-dentro');
  const respB = await api(B.p, 'GET', '/api/usuarios'); if (respB.s !== 200) console.log('DIAG usuarios_b', respB.s, JSON.stringify(respB.b).slice(0, 300), (await B.p.evaluate(() => JSON.stringify(localStorage.getItem('kardex_usuario')))).slice(0, 400));
  const usuariosB = lista(respB.b).map(u => u.username);
  ok('B2_admin_b_solo_ve_su_organizacion', usuariosB.length === 1 && usuariosB[0] === process.env.U_ADMIN_B, usuariosB.join(','));
  const tmpOp = nueva(); const op = await crearUsuario(B.p, { nombre: 'Operador GRE B (ficticio)', username: 'operador.gre.b', password: tmpOp, rol: 'ALMACEN' });
  ok('B3_operador_gre_creado', !!op && op.debe_cambiar_clave === true);
  await capacidadesPorFormulario(B.p, 'operador.gre.b', { 'GRE: consultar': true, 'GRE: preparar': true, 'Transporte: consultar': true }); await foto(B.p, 'permisos-operador-b');
  const capOp = (await api(B.p, 'GET', `/api/usuarios/${op.id}/capacidades`)).b;
  ok('B4_permisos_gre_delegados', ['gre.ver', 'gre.preparar', 'transporte.ver'].every(c => capOp.capacidades.find(x => x.codigo === c)?.asignada), JSON.stringify(capOp.capacidades.filter(c => c.asignada).map(c => c.codigo)));
  // Maestros de B para su GRE (por su propia sesión): productos con stock, transporte, serie y obra del operador.
  const emp = lista((await api(B.p, 'GET', '/api/empresas-gestionadas')).b)[0];
  const prov = (await api(B.p, 'POST', '/api/compras/catalogos/proveedores', { razon_social: 'Proveedor de B (ficticio)', ruc: '20999990097' })).b;
  const prods = [];
  for (const [codigo, descripcion] of [['MAT-VAL', 'Válvula ficticia 1 pulg'], ['MAT-FIE', 'Fierro corrugado ficticio 1/2']])
    prods.push((await api(B.p, 'POST', '/api/compras/catalogos/productos', { codigo, descripcion, unidad: 'UND', marca: 'FICTICIA' })).b);
  const compra = await api(B.p, 'POST', '/api/compras', { fecha: new Date().toISOString().slice(0, 10), proveedor_id: prov.id, almacen_codigo: 'ALM-GEN', tipo_documento: 'FACTURA', numero_documento: 'F-B-0001',
    detalles: prods.map(p => ({ producto_id: p.id, cantidad: 50, costo_unitario: '10.00' })) });
  const cond = (await api(B.p, 'POST', '/api/gre/conductores', { tipo_documento: '1', numero_documento: '99000902', nombres: 'Carlos', apellidos: 'Conductor B', licencia: 'Q99000902' })).b;
  const veh = await api(B.p, 'POST', '/api/gre/vehiculos', { placa: 'ENS100', descripcion: 'Camión de B (ficticio)', conductor_habitual_id: cond.id });
  const serie = await api(B.p, 'POST', `/api/gre/configuracion/empresas/${emp.id}/series`, { serie: 'TB01' });
  const obra = lista((await api(B.p, 'GET', '/api/proyectos')).b)[0];
  const asig = await api(B.p, 'PUT', `/api/proyectos/${obra.id}/usuarios/${op.id}`, { activo: true });
  ok('B5_maestros_de_b', compra.s === 201 && veh.s === 201 && serie.s === 201 && asig.s === 200, `compra=${compra.s} vehiculo=${veh.s} serie=${serie.s} obra=${asig.s}`);
  // Operador GRE B: clave temporal → cambio; luego usa lo delegado (la GRE completa la recorre e2e_gre_demo.cjs con su cuenta).
  const O = await entrar(browser, 'operador.gre.b', tmpOp); cred.operador_b = await cambioObligatorio(O, tmpOp, 'B6');
  ok('B7_operador_usa_gre_delegada', (await api(O.p, 'GET', '/api/gre/guias')).s === 200);
  ok('B8_operador_sin_administracion', (await api(O.p, 'GET', '/api/usuarios')).s === 403 && (await api(O.p, 'POST', `/api/gre/configuracion/empresas/${emp.id}/series`, { serie: 'TB02' })).s === 403);
  cred.b = { obra: obra.nombre, llegada: obra.direccion, serie: 'TB01', razon: emp.razon_social || emp.nombre, empresa: emp.id };

  // Administrador A: almacenero A1, delegación efectiva y revocable, cambio de rol, restablecimiento y desactivación por la interfaz.
  const A = await entrar(browser, process.env.U_ADMIN_A, process.env.PW_ADMIN_A); ok('A1_login_admin_a', A.bien);
  const usuariosA = lista((await api(A.p, 'GET', '/api/usuarios')).b).map(u => u.username);
  ok('A2_admin_a_no_ve_usuarios_de_b', !usuariosA.includes(process.env.U_ADMIN_B) && !usuariosA.includes('operador.gre.b'), usuariosA.join(','));
  const tmpA1 = nueva(); const a1 = await crearUsuario(A.p, { nombre: 'Almacenero A1 (ficticio)', username: 'almacen.a1', password: tmpA1, rol: 'ALMACEN' });
  let S = await entrar(browser, 'almacen.a1', tmpA1); let claveA1 = await cambioObligatorio(S, tmpA1, 'A3');
  ok('A4_almacenero_sin_gre_ni_usuarios', (await api(S.p, 'GET', '/api/gre/guias')).s === 403 && (await api(S.p, 'GET', '/api/usuarios')).s === 403);
  await capacidadesPorFormulario(A.p, 'almacen.a1', { 'GRE: consultar': true });
  ok('A5_gre_delegada_efectiva', (await api(S.p, 'GET', '/api/gre/guias')).s === 200);
  await capacidadesPorFormulario(A.p, 'almacen.a1', { 'GRE: consultar': false });
  ok('A6_gre_revocada_efectiva', (await api(S.p, 'GET', '/api/gre/guias')).s === 403);
  ok('A7_almacen_compra_y_proveedores_por_rol', (await api(S.p, 'POST', '/api/compras/simular', {})).s === 422);
  await A.p.goto(BASE + '/administracion?tab=usuarios'); await A.p.waitForLoadState('networkidle');
  await fila(A.p, 'almacen.a1').getByRole('button', { name: 'Cambiar rol' }).click(); await A.p.getByLabel('Nuevo rol').selectOption('CONSULTA');
  await A.p.getByRole('button', { name: 'Revisar cambio de rol' }).click(); await A.p.getByRole('button', { name: 'Confirmar cambio de rol' }).click();
  await A.p.getByRole('status').filter({ hasText: 'rol Consulta' }).waitFor({ timeout: 30000 }); await foto(A.p, 'rol-cambiado');
  ok('A8_cambio_de_rol_cierra_sesion', (await api(S.p, 'GET', '/api/auth/me')).s === 401);
  S = await entrar(browser, 'almacen.a1', claveA1);
  ok('A9_consulta_sin_compras', (await api(S.p, 'POST', '/api/compras/simular', {})).s === 403 && (await api(S.p, 'POST', '/api/compras/catalogos/proveedores', { razon_social: 'X', ruc: '20999990100' })).s === 403);
  await fila(A.p, 'almacen.a1').getByRole('button', { name: 'Restablecer contraseña' }).click();
  await A.p.getByRole('dialog').getByRole('button', { name: 'Restablecer contraseña' }).click();
  const temporal = (await A.p.locator('[data-clave-temporal]').textContent({ timeout: 30000 })).trim(); await foto(A.p, 'clave-temporal');
  ok('A10_clave_temporal_mostrada_una_vez', temporal.length >= 16);
  await A.p.getByRole('button', { name: 'Ya la entregué, ocultar' }).click();
  ok('A10b_clave_temporal_oculta', await A.p.locator('[data-clave-temporal]').count() === 0);
  ok('A11_restablecer_cierra_sesion', (await api(S.p, 'GET', '/api/auth/me')).s === 401);
  ok('A12_clave_anterior_ya_no_vale', !(await entrar(browser, 'almacen.a1', claveA1)).bien);
  S = await entrar(browser, 'almacen.a1', temporal); claveA1 = await cambioObligatorio(S, temporal, 'A13');
  await fila(A.p, 'almacen.a1').getByRole('button', { name: 'Desactivar usuario' }).click(); await A.p.getByRole('button', { name: 'Confirmar desactivación' }).click();
  await A.p.getByRole('status').filter({ hasText: 'inactivo' }).waitFor({ timeout: 30000 });
  ok('A14_desactivado_sin_sesion_ni_ingreso', (await api(S.p, 'GET', '/api/auth/me')).s >= 401 && !(await entrar(browser, 'almacen.a1', claveA1)).bien);
  await fila(A.p, 'almacen.a1').getByRole('button', { name: 'Activar usuario' }).click(); await A.p.getByRole('button', { name: 'Confirmar activación' }).click();
  await A.p.getByRole('status').filter({ hasText: 'activo' }).waitFor({ timeout: 30000 });
  ok('A15_reactivado_ingresa', (await entrar(browser, 'almacen.a1', claveA1)).bien);
  ok('A16_admin_no_se_degrada_a_si_mismo', (await api(A.p, 'PATCH', `/api/usuarios/${(await api(A.p, 'GET', '/api/auth/me')).b.id}/rol`, { rol: 'CONSULTA' })).s === 409);
  fs.writeFileSync(CRED, JSON.stringify(cred));
}

async function fase2(browser) {
  const cred = JSON.parse(fs.readFileSync(CRED, 'utf-8'));
  const B = await entrar(browser, process.env.U_ADMIN_B, cred.admin_b); const A = await entrar(browser, process.env.U_ADMIN_A, process.env.PW_ADMIN_A);
  const O = await entrar(browser, 'operador.gre.b', cred.operador_b);
  const guias = lista((await api(O.p, 'GET', '/api/gre/guias')).b); const guia = guias[0];
  ok('C1_operador_b_ve_su_gre', !!guia && (await api(O.p, 'GET', `/api/gre/guias/${guia.id}/envio/xml`)).s === 200, guias.length);
  const uB = lista((await api(B.p, 'GET', '/api/usuarios')).b), opB = uB.find(u => u.username === 'operador.gre.b');
  const rolesB = lista((await api(B.p, 'GET', '/api/v2/roles')).b?.roles); const obraB = lista((await api(B.p, 'GET', '/api/proyectos')).b)[0];
  const prodB = lista((await api(B.p, 'GET', '/api/compras/catalogos/productos')).b).find(x => x.codigo === 'MAT-VAL');
  const meA = (await api(A.p, 'GET', '/api/auth/me')).b;
  const ataques = [['GET', `/api/usuarios/${opB.id}/capacidades`], ['PUT', `/api/usuarios/${opB.id}/capacidades`, { codigos: [] }], ['PATCH', `/api/usuarios/${opB.id}/estado`, { activo: false }],
    ['PATCH', `/api/usuarios/${opB.id}/rol`, { rol: 'CONSULTA' }], ['POST', `/api/usuarios/${opB.id}/restablecer-clave`], ['GET', `/api/v2/roles/${rolesB[0].id}`],
    ['PUT', `/api/proyectos/${obraB.id}/usuarios/${meA.id}`, { activo: true }], ['GET', `/api/stock/${prodB?.id || 999999}`],
    ['GET', `/api/gre/configuracion/empresas/${cred.b.empresa}`], ['POST', `/api/gre/configuracion/empresas/${cred.b.empresa}/credenciales`, { client_id: 'x', client_secret: 'y', usuario_sol: 'Z1', clave_sol: 'w' }],
    ['POST', `/api/gre/configuracion/empresas/${cred.b.empresa}/series`, { serie: 'TA77' }], ['GET', `/api/gre/guias/${guia.id}`], ['GET', `/api/gre/guias/${guia.id}/envio`],
    ['GET', `/api/gre/guias/${guia.id}/envio/xml`], ['GET', `/api/gre/guias/${guia.id}/envio/cdr`], ['POST', `/api/gre/guias/${guia.id}/envio/simular`, { escenario: 'ACEPTADA' }]];
  const resultados = [];
  for (const [m, ruta, cuerpo] of ataques) resultados.push([m, ruta, (await api(A.p, m, ruta, cuerpo)).s]);
  ok('C2_A_no_alcanza_recursos_de_B', resultados.every(([, , s]) => s === 403 || s === 404), JSON.stringify(resultados.filter(([, , s]) => s !== 403 && s !== 404)));
  const visto = JSON.stringify(await Promise.all(['/api/usuarios', '/api/proyectos', '/api/compras/catalogos/productos', '/api/empresas-gestionadas', '/api/gre/guias', '/api/stock'].map(r => api(A.p, 'GET', r))));
  ok('C3_listas_de_A_sin_datos_de_B', !visto.includes('operador.gre.b') && !visto.includes(cred.b.obra) && !visto.includes(cred.b.razon) && !visto.includes(`"${cred.b.serie}-`));
  ok('C4_B_intacto', (await api(B.p, 'GET', `/api/usuarios/${opB.id}/capacidades`)).b?.capacidades?.filter(c => c.asignada).length === 3 && lista((await api(B.p, 'GET', '/api/usuarios')).b).every(u => u.activo));
  const vistoB = JSON.stringify((await api(B.p, 'GET', '/api/usuarios')).b); ok('C5_B_no_ve_usuarios_de_A', !vistoB.includes('almacen.a1') && !vistoB.includes(process.env.U_ADMIN_A));
}

(async () => {
  fs.mkdirSync(OUT, { recursive: true });
  const browser = await chromium.launch({ executablePath: process.env.CHROMIUM_EXE, headless: true });
  if (FASE === '1') await fase1(browser); else await fase2(browser);
  ok(`sin_errores_js_fase${FASE}`, errores.length === 0, errores.join(' | '));
  fs.writeFileSync(path.join(OUT, `RESULTADOS-${FASE}.json`), JSON.stringify(R, null, 1));
  await browser.close();
  process.exitCode = R.every(r => r.pass) ? 0 : 1;
})().catch(async e => {
  console.error('EXCEPCION', e.message.split('\n')[0]);
  if (ultima) {
    try { await ultima.screenshot({ path: path.join(OUT, `${FASE}-error.png`) }); fs.writeFileSync(path.join(OUT, `${FASE}-error.txt`), ultima.url() + '\n' + (await ultima.locator('body').innerText()).slice(0, 3000)); }
    catch { /* sin página */ }
  }
  process.exit(2);
});
