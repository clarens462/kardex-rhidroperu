"""Organizaciones clientes autónomas, con la aplicación completa (app.main), tokens reales y PostgreSQL desechable (run_e2e_gre.py).

Dos organizaciones A y B creadas por el operador con scripts/provisionar_organizacion.py. Se prueba: alta y rechazos del operador,
contraseña temporal obligatoria, administradores completos, cambio de rol con cierre de sesiones, permisos efectivos por área
(compras, proveedores, inventarios, requerimientos, almacenes, GRE operativa y configuración SUNAT), delegación sin escalada,
restablecimiento y bloqueo, y ataques entre organizaciones cambiando identificadores. Release Cloud DEMO: contraseña temporal que
vence y abre una sola sesión, restablecimiento del ADMIN por el operador, /api/estado sin detalles internos, límite de inicio de
sesión por IP y altas cruzadas de cuentas privilegiadas. Datos y secretos 100 % sintéticos.
"""
from datetime import date
from pathlib import Path
from types import SimpleNamespace
import asyncio, json, os, secrets, uuid
import pytest

pytestmark = pytest.mark.skipif(not os.environ.get('KARDEX_OFFICIAL_CLONE_URL'), reason='Use .kardex-ai/tools/gre_e2e/run_e2e_gre.py')
if os.environ.get('KARDEX_OFFICIAL_CLONE_URL'):
    os.environ['DATABASE_URL'] = os.environ['KARDEX_OFFICIAL_CLONE_URL']   # cualquier engine directo de la app apunta al clon

from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

RUC_A, RUC_B = '20999990046', '20999990054'


def _config(codigo, nombre, ruc, admin):
    return dict(operador='prueba', organizacion=dict(codigo=codigo, nombre=nombre, razon_social=nombre.upper() + ' S.A.C. (FICTICIA)', ruc=ruc,
                domicilio_fiscal='Av. Ficticia 1, Lima', direccion_documentos='Av. Ficticia 2, Lima'),
                administrador=dict(usuario=admin, nombre='Administrador ' + nombre),
                almacenes=[dict(codigo='ALM-GEN', nombre='Almacén General', direccion='Av. Ficticia 10', ubigeo='150101', rol_operativo='PRINCIPAL')],
                proyectos=[dict(nombre='Obra ' + nombre, direccion='Jr. Ficticio 20', ubigeo='150101')],
                areas_requerimiento=[dict(codigo='ALMACEN', nombre='Almacén', almacenes=['ALM-GEN'], catalogo='TODOS_ACTIVOS')],
                modulos=['gre', 'portal_proveedores', 'inventario_fisico', 'adjuntos'])


@pytest.fixture(scope='module')
def inst(tmp_path_factory):
    from migrations.installation_mode import database_identity
    su = create_engine(os.environ['KARDEX_OFFICIAL_CLONE_URL'], poolclass=NullPool)
    with su.begin() as c:
        assert c.exec_driver_sql('SELECT current_database()').scalar_one() == 'gre_official_clone'
        ident = [str(x) for x in database_identity(c)[:4]]
        clave_app = secrets.token_urlsafe(30); driver = c.connection.driver_connection
        from psycopg import sql
        driver.execute(sql.SQL('ALTER ROLE kardex_app PASSWORD {}').format(
            sql.Literal(driver.pgconn.encrypt_password(clave_app.encode(), b'kardex_app', b'scram-sha-256').decode())))
    os.environ['KARDEX_INSTALL_DATABASE_URL'] = os.environ['KARDEX_OFFICIAL_CLONE_URL']
    base = tmp_path_factory.mktemp('orgs'); claves = {}
    from scripts.provisionar_organizacion import main as provisionar
    esperado = ['--expected-db', ident[0], '--expected-host', ident[1], '--expected-port', ident[2], '--expected-server', ident[3]]
    for codigo, nombre, ruc, admin in (('CLIENTE_A', 'Cliente A', RUC_A, 'admin.a'), ('CLIENTE_B', 'Cliente B', RUC_B, 'admin.b')):
        (base / f'{codigo}.json').write_text(json.dumps(_config(codigo, nombre, ruc, admin)), encoding='utf-8')
        claves[admin] = 'Tmp-' + secrets.token_urlsafe(12); (base / f'{admin}.pwd').write_text(claves[admin], encoding='utf-8')
        provisionar(['crear', '--config', str(base / f'{codigo}.json'), '--clave-archivo', str(base / f'{admin}.pwd'), *esperado])
        assert not (base / f'{admin}.pwd').exists()   # la contraseña se borra al leerla
    app_engine = create_engine(su.url.set(username='kardex_app', password=clave_app), poolclass=NullPool)
    from app.main import app
    from app.database.connection import get_db
    from app.database.connection import SessionLocal
    fabrica = {k: v for k, v in SessionLocal.kw.items() if k != 'bind'}   # misma configuración que producción (autoflush=False)
    assert fabrica.get('autoflush') is False
    def sesion():
        with Session(bind=app_engine, **fabrica) as db: yield db
    app.dependency_overrides[get_db] = sesion
    yield SimpleNamespace(su=su, app=app, claves=claves, base=base, esperado=esperado, provisionar=provisionar, tokens={})
    app.dependency_overrides.clear(); app_engine.dispose(); su.dispose()


def llamar(inst, metodo, ruta, cuerpo=None, token=None, cabeceras=()):
    from test_gre_local_e2e import LocalLoop
    async def call():
        raw = b'' if cuerpo is None else json.dumps(cuerpo).encode(); mensajes = []
        async def receive(): return dict(type='http.request', body=raw, more_body=False)
        async def send(m): mensajes.append(m)
        headers = [(b'content-type', b'application/json'), (b'content-length', str(len(raw)).encode())] if cuerpo is not None else []
        if token: headers.append((b'authorization', b'Bearer ' + token.encode()))
        headers += [(k.lower().encode(), v.encode()) for k, v in cabeceras]
        await inst.app(dict(type='http', asgi={'version': '3.0'}, http_version='1.1', method=metodo, scheme='http', path=ruta, raw_path=ruta.encode(),
                            query_string=b'', root_path='', headers=headers, client=('127.0.0.1', 0), server=('asgi.local', 80)), receive, send)
        inicio = next(m for m in mensajes if m['type'] == 'http.response.start')
        contenido = b''.join(m.get('body', b'') for m in mensajes if m['type'] == 'http.response.body')
        try: datos = json.loads(contenido)
        except ValueError: datos = None
        return SimpleNamespace(s=inicio['status'], b=datos, h={k.decode().lower(): v.decode() for k, v in inicio['headers']})
    with asyncio.Runner(loop_factory=LocalLoop) as runner: return runner.run(call())


def entrar(inst, usuario, clave):
    r = llamar(inst, 'POST', '/api/auth/login', dict(username=usuario, password=clave))
    return r.b['access_token'] if r.s == 200 else r


def primer_ingreso(inst, usuario, temporal, t=None):
    """Ingreso con clave temporal (o la sesión que ya abrió: la clave temporal abre una sola): solo puede cambiarla."""
    t = t or entrar(inst, usuario, temporal); nueva = 'Nva-' + secrets.token_urlsafe(14)
    r = llamar(inst, 'POST', '/api/auth/cambiar-clave', dict(clave_actual=temporal, clave_nueva=nueva), t)
    assert r.s == 200, r.b
    inst.claves[usuario] = nueva
    return r.b['access_token']


def sql(inst, consulta, **p):
    with inst.su.connect() as c: return c.execute(text(consulta), p).all()


def uid(inst, username): return sql(inst, 'SELECT id FROM usuarios WHERE username=:u', u=username)[0][0]


# ---------------------------------------------------------------------------------------------------------------- operador
def test_operador_crea_organizaciones_aisladas_y_rechaza_duplicados(inst):
    filas = sql(inst, "SELECT t.codigo, u.username, u.rol, u.debe_cambiar_clave FROM tenants t JOIN usuarios u ON u.tenant_id=t.id ORDER BY t.id")
    assert [tuple(f) for f in filas] == [('CLIENTE_A', 'admin.a', 'ADMIN', True), ('CLIENTE_B', 'admin.b', 'ADMIN', True)]
    empresas = sql(inst, 'SELECT t.codigo, e.ruc, e.tipo FROM empresas_gestionadas e JOIN tenants t ON t.id=e.tenant_id ORDER BY e.id')
    assert [tuple(f) for f in empresas] == [('CLIENTE_A', RUC_A, 'PRINCIPAL'), ('CLIENTE_B', RUC_B, 'PRINCIPAL')]
    pw = inst.base / 'x.pwd'
    for cambio, error in ((dict(), 'ORGANIZACION_YA_EXISTE'), (dict(codigo='CLIENTE_C'), 'RUC_YA_REGISTRADO'),
                          (dict(codigo='CLIENTE_C', ruc='20999990062'), 'USUARIO_ADMIN_YA_EXISTE')):
        cfg = _config('CLIENTE_A', 'Cliente C', RUC_A, 'admin.a'); cfg['organizacion'].update(cambio)
        (inst.base / 'c.json').write_text(json.dumps(cfg), encoding='utf-8'); pw.write_text('Tmp-' + secrets.token_urlsafe(12))
        with pytest.raises(SystemExit, match=error):
            inst.provisionar(['crear', '--config', str(inst.base / 'c.json'), '--clave-archivo', str(pw), *inst.esperado])
    with pytest.raises(SystemExit, match='IDENTIDAD_DE_BASE_DISTINTA'):
        inst.provisionar(['listar', *inst.esperado[:-1], '0'])
    from scripts.install_clean import provision_installation   # el instalador normal sigue rechazando una segunda organización
    with inst.su.begin() as c, pytest.raises(RuntimeError, match='another organization'):
        provision_installation(c, codigo='CLIENTE_X', nombre='Otra')


def test_clave_temporal_obligatoria_y_cambio_propio(inst):
    t = entrar(inst, 'admin.a', inst.claves['admin.a'])
    r = llamar(inst, 'GET', '/api/usuarios', token=t)
    assert r.s == 403 and r.b['detail']['codigo'] == 'CAMBIO_DE_CLAVE_OBLIGATORIO'
    assert llamar(inst, 'GET', '/api/auth/me', token=t).b['debe_cambiar_clave'] is True
    assert llamar(inst, 'POST', '/api/auth/cambiar-clave', dict(clave_actual='mal-' + inst.claves['admin.a'], clave_nueva='OtraClave-123'), t).s == 400
    assert llamar(inst, 'POST', '/api/auth/cambiar-clave', dict(clave_actual=inst.claves['admin.a'], clave_nueva='xxadmin.axx-1'), t).s == 422   # contiene el usuario
    assert llamar(inst, 'POST', '/api/auth/cambiar-clave', dict(clave_actual=inst.claves['admin.a'], clave_nueva=inst.claves['admin.a']), t).s == 422
    assert entrar(inst, 'admin.a', inst.claves['admin.a']).s == 401                  # la clave temporal ya abrió su única sesión
    nueva = primer_ingreso(inst, 'admin.a', inst.claves['admin.a'], t)
    assert llamar(inst, 'GET', '/api/usuarios', token=t).s == 401                     # la sesión anterior quedó cerrada
    r = llamar(inst, 'GET', '/api/usuarios', token=nueva)
    assert r.s == 200 and {u['username'] for u in r.b} == {'admin.a'}               # solo su organización
    inst.tokens['admin.a'] = nueva; inst.tokens['admin.b'] = primer_ingreso(inst, 'admin.b', inst.claves['admin.b'])
    auditoria = sql(inst, "SELECT detalle FROM auditoria WHERE accion IN ('CAMBIAR_CLAVE','ALTA_ORGANIZACION_PLATAFORMA','INSTALACION_INICIAL')")
    assert auditoria and not any(inst.claves['admin.a'] in (d or '') or nueva in (d or '') for (d,) in auditoria)


def _crear(inst, token, username, rol, **extra):
    area = llamar(inst, 'GET', '/api/usuarios/areas-organizacionales', token=token).b[0]['id']
    temporal = 'Ini-' + secrets.token_urlsafe(12)
    r = llamar(inst, 'POST', '/api/usuarios', dict(username=username, nombre=username + ' (ficticio)', email=None, password=temporal, rol=rol,
                                                  area_organizacional_id=area, proveedor_id=extra.get('proveedor_id')), token)
    return r, temporal


def test_administradores_completos_y_coherentes(inst):
    tA = inst.tokens['admin.a']
    r, tmp = _crear(inst, tA, 'admin.a2', 'ADMIN'); assert r.s == 201 and r.b['debe_cambiar_clave'] is True
    t2 = primer_ingreso(inst, 'admin.a2', tmp)
    for ruta in ('/api/v2/roles', '/api/gre/configuracion/empresas', '/api/almacenes', '/api/empresas-gestionadas'):
        assert llamar(inst, 'GET', ruta, token=t2).s == 200, ruta                   # mismo alcance que el administrador inicial
    from app.services import cuentas
    from scripts import install_clean
    assert install_clean.ADMIN_TENANT_SCOPED == cuentas.ADMIN_PERSONALES_TENANT and install_clean.ADMIN_GLOBAL == cuentas.ADMIN_PERSONALES_GLOBAL
    # Un ADMIN incompleto (como los creados antes de este cambio) no crea administradores ni restablece a uno.
    with inst.su.begin() as c:
        rol_admin, area = c.execute(text("SELECT rol_id, area_organizacional_id FROM usuarios WHERE username='admin.a'")).one()
        c.execute(text("""INSERT INTO usuarios(username,nombre,password_hash,rol,rol_id,tenant_id,area_organizacional_id,activo,debe_cambiar_clave)
            SELECT 'admin.parcial','Admin parcial',password_hash,'ADMIN',:r,tenant_id,:a,TRUE,FALSE FROM usuarios WHERE username='admin.a'"""), dict(r=rol_admin, a=area))
    with inst.su.begin() as c:
        c.execute(text("UPDATE usuarios SET password_hash=(SELECT password_hash FROM usuarios WHERE username='admin.a') WHERE username='admin.parcial'"))
    tp = entrar(inst, 'admin.parcial', inst.claves['admin.a'])
    assert _crear(inst, tp, 'admin.a3', 'ADMIN')[0].s == 403
    assert llamar(inst, 'POST', f"/api/usuarios/{uid(inst, 'admin.a2')}/restablecer-clave", token=tp).s == 403
    inst.tokens['admin.a2'] = t2


def _cap(inst, t):
    return llamar(inst, 'GET', '/api/inventarios-fisicos/capacidades', token=t).b


def test_permisos_por_area_efectivos_con_rol_y_capacidades(inst):
    tA = inst.tokens['admin.a']
    r, tmp = _crear(inst, tA, 'almacen.a1', 'ALMACEN'); assert r.s == 201
    t = primer_ingreso(inst, 'almacen.a1', tmp); a1 = r.b['id']
    # ALMACEN: compras, proveedores, inventarios y requerimientos; sin administración de usuarios ni GRE.
    prov = llamar(inst, 'POST', '/api/compras/catalogos/proveedores', dict(razon_social='Proveedor A1 (ficticio)', ruc='20999990070'), t)
    assert prov.s == 201
    assert llamar(inst, 'POST', '/api/compras/simular', {}, t).s == 422                # autorizado: falla solo la validación
    assert _cap(inst, t).get('inventarios_fisicos.crear') is True
    assert llamar(inst, 'GET', '/api/requerimientos', token=t).s == 200
    for metodo, ruta in (('GET', '/api/usuarios'), ('GET', '/api/gre/guias'), ('GET', '/api/almacenes'), ('POST', f'/api/usuarios/{a1}/restablecer-clave')):
        assert llamar(inst, metodo, ruta, token=t).s == 403, ruta
    # Capacidades delegadas: efectivas al instante y revocables.
    for codigos, esperado in ((['gre.ver', 'gre.preparar', 'almacenes.ver'], 200), ([], 403)):
        r = llamar(inst, 'PUT', f'/api/usuarios/{a1}/capacidades', dict(codigos=codigos), tA); assert r.s == 200, r.b
        assert {c['codigo'] for c in r.b['capacidades'] if c['asignada']} == set(codigos)
        assert llamar(inst, 'GET', '/api/gre/guias', token=t).s == esperado and llamar(inst, 'GET', '/api/almacenes', token=t).s == esperado
    # GRE operativa no da configuración SUNAT: credenciales y certificados siguen siendo del ADMIN.
    llamar(inst, 'PUT', f'/api/usuarios/{a1}/capacidades', dict(codigos=['gre.ver', 'gre.preparar']), tA)
    empresa = sql(inst, "SELECT e.id FROM empresas_gestionadas e JOIN tenants t ON t.id=e.tenant_id WHERE t.codigo='CLIENTE_A'")[0][0]
    assert llamar(inst, 'GET', f'/api/gre/configuracion/empresas/{empresa}', token=t).s == 200
    assert llamar(inst, 'POST', f'/api/gre/configuracion/empresas/{empresa}/credenciales',
                  dict(client_id='x', client_secret='y', usuario_sol='DEMO1', clave_sol='z'), t).s == 403
    assert llamar(inst, 'POST', f'/api/gre/configuracion/empresas/{empresa}/series', dict(serie='TZ01'), t).s == 403
    # Cambio de rol a CONSULTA: sesión cerrada, compras/proveedores/inventario retirados; las capacidades GRE se conservan.
    r = llamar(inst, 'PATCH', f'/api/usuarios/{a1}/rol', dict(rol='CONSULTA'), tA); assert r.s == 200 and r.b['rol'] == 'CONSULTA'
    assert llamar(inst, 'GET', '/api/requerimientos', token=t).s == 401
    t = entrar(inst, 'almacen.a1', inst.claves['almacen.a1'])
    assert llamar(inst, 'POST', '/api/compras/simular', {}, t).s == 403
    assert llamar(inst, 'POST', '/api/compras/catalogos/proveedores', dict(razon_social='Otro', ruc='20999990089'), t).s == 403
    assert _cap(inst, t).get('inventarios_fisicos.crear') is False and llamar(inst, 'GET', '/api/requerimientos', token=t).s == 200
    assert llamar(inst, 'PATCH', f'/api/usuarios/{a1}/rol', dict(rol='ALMACEN'), tA).s == 200
    inst.tokens['almacen.a1'] = entrar(inst, 'almacen.a1', inst.claves['almacen.a1']); inst.proveedor_a = prov.b['id']


def test_delegacion_sin_escalada(inst):
    tA, a1 = inst.tokens['admin.a'], uid(inst, 'almacen.a1')
    yo = uid(inst, 'admin.a')
    assert llamar(inst, 'PUT', f'/api/usuarios/{yo}/capacidades', dict(codigos=['gre.ver']), tA).s == 409
    assert llamar(inst, 'PATCH', f'/api/usuarios/{yo}/rol', dict(rol='CONSULTA'), tA).s == 409
    for codigos in (['usuarios.crear'], ['roles.editar'], ['gre.ver', 'gre.ver'], ['empresas.crear']):
        assert llamar(inst, 'PUT', f'/api/usuarios/{a1}/capacidades', dict(codigos=codigos), tA).s == 422, codigos
    t1 = inst.tokens['almacen.a1']   # un usuario sin usuarios.crear no delega ni promueve, ni a sí mismo
    assert llamar(inst, 'PUT', f'/api/usuarios/{a1}/capacidades', dict(codigos=['gre.ver']), t1).s == 403
    assert llamar(inst, 'PATCH', f'/api/usuarios/{a1}/rol', dict(rol='ADMIN'), t1).s == 403
    r, _ = _crear(inst, tA, 'proveedor.a1', 'PROVEEDOR', proveedor_id=inst.proveedor_a); assert r.s == 201
    assert llamar(inst, 'PUT', f"/api/usuarios/{r.b['id']}/capacidades", dict(codigos=['gre.ver']), tA).s == 409
    rol = llamar(inst, 'GET', '/api/v2/roles', token=tA).b['roles']; admin = next(x for x in rol if x['codigo'] == 'ADMIN')
    actual = llamar(inst, 'GET', f"/api/v2/roles/{admin['id']}/capacidades", token=tA).b
    r = llamar(inst, 'PUT', f"/api/v2/roles/{admin['id']}/capacidades",
               dict(codigos=['usuarios.crear'], esperado_actualizado_en=actual.get('actualizado_en'), motivo='escalada'), tA)
    assert r.s in (403, 422)
    for ruta in ('/api/tenants', '/api/organizaciones', '/api/plataforma/organizaciones'):
        assert llamar(inst, 'POST', ruta, dict(codigo='X'), tA).s in (404, 405)


def test_restablecimiento_bloqueo_y_sesiones(inst):
    tA, a1 = inst.tokens['admin.a'], uid(inst, 'almacen.a1')
    vieja = inst.tokens['almacen.a1']
    r = llamar(inst, 'POST', f'/api/usuarios/{a1}/restablecer-clave', token=tA)
    assert r.s == 200 and r.h.get('cache-control') == 'no-store' and len(r.b['clave_temporal']) >= 16
    temporal = r.b['clave_temporal']
    assert llamar(inst, 'GET', '/api/requerimientos', token=vieja).s == 401
    assert entrar(inst, 'almacen.a1', inst.claves['almacen.a1']).s == 401          # la anterior ya no vale
    for _ in range(4):
        assert entrar(inst, 'almacen.a1', 'incorrecta-' + secrets.token_hex(4)).s == 401
    assert entrar(inst, 'almacen.a1', temporal).s == 429                            # 5.º fallo acumulado: bloqueada aun con la clave correcta
    assert llamar(inst, 'POST', '/api/auth/login', dict(username='no.existe', password='x' * 9)).s == 401   # sin pistas sobre otras cuentas
    r = llamar(inst, 'POST', f'/api/usuarios/{a1}/restablecer-clave', token=tA); temporal = r.b['clave_temporal']
    t = entrar(inst, 'almacen.a1', temporal); assert isinstance(t, str)
    assert llamar(inst, 'GET', '/api/requerimientos', token=t).s == 403
    inst.tokens['almacen.a1'] = primer_ingreso(inst, 'almacen.a1', temporal, t)
    eventos = sql(inst, "SELECT accion, detalle FROM auditoria WHERE accion IN ('RESTABLECER_CLAVE','BLOQUEO_POR_INTENTOS')")
    assert {e[0] for e in eventos} == {'RESTABLECER_CLAVE', 'BLOQUEO_POR_INTENTOS'} and not any(temporal in (e[1] or '') for e in eventos)
    # Desactivar cierra la sesión y nunca deja a la organización sin administrador.
    assert llamar(inst, 'PATCH', f'/api/usuarios/{a1}/estado', dict(activo=False), tA).s == 200
    assert llamar(inst, 'GET', '/api/requerimientos', token=inst.tokens['almacen.a1']).s in (401, 403)
    assert llamar(inst, 'PATCH', f'/api/usuarios/{a1}/estado', dict(activo=True), tA).s == 200
    tB = inst.tokens['admin.b']
    assert llamar(inst, 'PATCH', f"/api/usuarios/{uid(inst, 'admin.b')}/estado", dict(activo=False), tB).s == 409


def _datos_b(inst):
    tB = inst.tokens['admin.b']
    prov = llamar(inst, 'POST', '/api/compras/catalogos/proveedores', dict(razon_social='Proveedor B (ficticio)', ruc='20999990097'), tB).b
    prod = llamar(inst, 'POST', '/api/compras/catalogos/productos', dict(codigo='PRD-B1', descripcion='Producto B ficticio', unidad='UND', marca='FICTICIA'), tB).b
    compra = llamar(inst, 'POST', '/api/compras', dict(fecha=date.today().isoformat(), proveedor_id=prov['id'], almacen_codigo='ALM-GEN', tipo_documento='FACTURA',
                                                       numero_documento='F-B-' + uuid.uuid4().hex[:6], detalles=[dict(producto_id=prod['id'], cantidad=10, costo_unitario='5.00')]), tB)
    assert compra.s in (200, 201), compra.b
    empresa = sql(inst, "SELECT e.id FROM empresas_gestionadas e JOIN tenants t ON t.id=e.tenant_id WHERE t.codigo='CLIENTE_B'")[0][0]
    serie = llamar(inst, 'POST', f'/api/gre/configuracion/empresas/{empresa}/series', dict(serie='TB01'), tB)
    assert serie.s == 201, serie.b
    mov = sql(inst, "SELECT m.id FROM movimientos m JOIN almacenes a ON a.id=m.almacen_id JOIN tenants t ON t.id=a.tenant_id WHERE t.codigo='CLIENTE_B' ORDER BY m.id DESC")[0][0]
    serie_id = sql(inst, "SELECT id FROM series_gre WHERE empresa_id=:e AND serie='TB01'", e=empresa)[0][0]
    return SimpleNamespace(prov=prov['id'], prod=prod['id'], mov=mov, empresa=empresa, serie_id=serie_id, almacen=sql(inst,
        "SELECT a.id FROM almacenes a JOIN tenants t ON t.id=a.tenant_id WHERE t.codigo='CLIENTE_B'")[0][0],
        proyecto=sql(inst, "SELECT p.id FROM proyectos p JOIN tenants t ON t.id=p.tenant_id WHERE t.codigo='CLIENTE_B'")[0][0],
        rol_admin=sql(inst, "SELECT r.id FROM roles r JOIN tenants t ON t.id=r.tenant_id WHERE t.codigo='CLIENTE_B' AND r.codigo='ADMIN'")[0][0])


def test_A_no_alcanza_nada_de_B(inst):
    tA, b = inst.tokens['admin.a'], _datos_b(inst)
    usuario_b = uid(inst, 'admin.b'); a1 = uid(inst, 'almacen.a1')
    assert not {u['username'] for u in llamar(inst, 'GET', '/api/usuarios', token=tA).b} & {'admin.b'}
    ataques = [('PATCH', f'/api/usuarios/{usuario_b}/estado', dict(activo=False)), ('PATCH', f'/api/usuarios/{usuario_b}/rol', dict(rol='CONSULTA')),
               ('POST', f'/api/usuarios/{usuario_b}/restablecer-clave', None), ('GET', f'/api/usuarios/{usuario_b}/capacidades', None),
               ('PUT', f'/api/usuarios/{usuario_b}/capacidades', dict(codigos=[])), ('GET', f'/api/v2/roles/{b.rol_admin}', None),
               ('PUT', f'/api/proyectos/{b.proyecto}/usuarios/{a1}', dict(activo=True)), ('GET', f'/api/stock/{b.prod}', None),
               ('GET', f'/api/movimientos/{b.mov}', None), ('GET', f'/api/movimientos/{b.mov}/documentos', None),
               ('GET', f'/api/gre/configuracion/empresas/{b.empresa}', None),
               ('POST', f'/api/gre/configuracion/empresas/{b.empresa}/credenciales', dict(client_id='x', client_secret='y', usuario_sol='Z1', clave_sol='w')),
               ('POST', f'/api/gre/configuracion/empresas/{b.empresa}/series', dict(serie='TA99')),
               ('PATCH', f'/api/gre/configuracion/empresas/{b.empresa}/series/{b.serie_id}', dict(activo=False)),
               ('PATCH', f'/api/empresas-gestionadas/{b.empresa}', dict(nombre='Tomada')), ('GET', '/api/gre/guias/999999/envio/xml', None)]
    for metodo, ruta, cuerpo in ataques:
        r = llamar(inst, metodo, ruta, cuerpo, tA)
        assert r.s in (403, 404, 422), (metodo, ruta, r.s, r.b)
        assert r.s != 422 or metodo == 'PATCH' and 'empresas-gestionadas' in ruta, (metodo, ruta, r.b)
    listas = {ruta: json.dumps(llamar(inst, 'GET', ruta, token=tA).b) for ruta in
              ('/api/proyectos', '/api/compras/catalogos/productos', '/api/empresas-gestionadas', '/api/stock', '/api/gre/configuracion/empresas', '/api/v2/roles')}
    for ruta, cuerpo in listas.items():
        assert 'PRD-B1' not in cuerpo and RUC_B not in cuerpo and 'Cliente B' not in cuerpo, ruta
    # Proveedor de otra organización: no se puede vincular a un usuario (antes la FK simple lo permitía).
    r, _ = _crear(inst, tA, 'proveedor.cruzado', 'PROVEEDOR', proveedor_id=b.prov)
    assert r.s == 404 and not sql(inst, "SELECT 1 FROM usuarios WHERE username='proveedor.cruzado'")
    nada = sql(inst, "SELECT count(*) FROM usuarios u JOIN tenants t ON t.id=u.tenant_id WHERE t.codigo='CLIENTE_B' AND NOT u.activo")[0][0]
    assert nada == 0   # ningún usuario de B quedó desactivado por A


def test_suspension_de_organizacion_por_el_operador(inst):
    inst.provisionar(['estado', '--organizacion', 'CLIENTE_B', '--activa', 'no', '--motivo', 'prueba', *inst.esperado])
    assert llamar(inst, 'GET', '/api/usuarios', token=inst.tokens['admin.b']).s == 403
    assert llamar(inst, 'GET', '/api/usuarios', token=inst.tokens['admin.a']).s == 200   # A no se ve afectada
    inst.provisionar(['estado', '--organizacion', 'CLIENTE_B', '--activa', 'si', '--motivo', 'prueba', *inst.esperado])
    assert llamar(inst, 'GET', '/api/usuarios', token=inst.tokens['admin.b']).s == 200


def test_recibo_de_ensayo_multiorganizacion(inst, monkeypatch, tmp_path):
    from app.services import instancia_ensayo
    with Session(inst.su) as db:
        cluster, base, orgs = instancia_ensayo.identidad_conexion(db)
        clave = os.environ['JWT_SECRET_KEY']; ruta = tmp_path / 'recibo.json'; monkeypatch.setenv('KARDEX_ENSAYO_RECIBO', str(ruta))
        def recibo(**campos):
            r = dict(datos='SINTETICOS', desechable=True, system_identifier=cluster, database=base, **campos); r['firma'] = instancia_ensayo.firmar(r, clave)
            ruta.write_text(json.dumps(r)); return instancia_ensayo.motivo_rechazo(db)
        assert recibo(organizacion=None, organizaciones=sorted(orgs)) is None
        assert recibo(organizacion=None, organizaciones=['CLIENTE_A']) == 'ORGANIZACION_DISTINTA'      # una organización no listada lo invalida
        assert recibo(organizacion='CLIENTE_A') == 'ORGANIZACION_DISTINTA'                             # formato de una sola organización
        r = dict(datos='SINTETICOS', desechable=True, system_identifier=cluster, database=base, organizacion=None, organizaciones=sorted(orgs))
        r['firma'] = instancia_ensayo.firmar(dict(r, organizaciones=['CLIENTE_A']), clave); ruta.write_text(json.dumps(r))
        assert instancia_ensayo.motivo_rechazo(db) == 'RECIBO_SIN_FIRMA_VALIDA'                       # la lista va firmada


# ---------------------------------------------------------------------------------------------------------------- release Cloud DEMO
def test_clave_temporal_vence_y_abre_una_sola_sesion(inst):
    tA, a1 = inst.tokens['admin.a'], uid(inst, 'almacen.a1')
    vence = lambda: sql(inst, "SELECT extract(epoch FROM clave_temporal_vence - now()) FROM usuarios WHERE id=:u", u=a1)[0][0]
    temporal = llamar(inst, 'POST', f'/api/usuarios/{a1}/restablecer-clave', token=tA).b['clave_temporal']
    assert 23 * 3600 < vence() <= 24 * 3600                                            # KARDEX_CLAVE_TEMPORAL_HORAS = 24 por defecto
    t1 = entrar(inst, 'almacen.a1', temporal); assert isinstance(t1, str)
    segundo = entrar(inst, 'almacen.a1', temporal)                                     # uso único: no abre una segunda sesión
    assert segundo.s == 401 and 'venció o ya fue usada' in segundo.b['detail']
    assert sql(inst, "SELECT intentos_fallidos FROM usuarios WHERE id=:u", u=a1)[0][0] == 0   # no es un fallo de contraseña
    # Vencida sin usar: tampoco entra; un restablecimiento nuevo emite otra.
    temporal = llamar(inst, 'POST', f'/api/usuarios/{a1}/restablecer-clave', token=tA).b['clave_temporal']
    assert llamar(inst, 'POST', '/api/auth/cambiar-clave', dict(clave_actual=temporal, clave_nueva='Otra-' + secrets.token_hex(8)), t1).s == 401
    with inst.su.begin() as c:
        c.execute(text("UPDATE usuarios SET clave_temporal_vence = now() - interval '1 minute' WHERE id=:u"), dict(u=a1))
    assert entrar(inst, 'almacen.a1', temporal).s == 401
    temporal = llamar(inst, 'POST', f'/api/usuarios/{a1}/restablecer-clave', token=tA).b['clave_temporal']
    inst.tokens['almacen.a1'] = primer_ingreso(inst, 'almacen.a1', temporal)
    assert sql(inst, "SELECT debe_cambiar_clave, clave_temporal_vence FROM usuarios WHERE id=:u", u=a1)[0] == (False, None)
    assert entrar(inst, 'almacen.a1', temporal).s == 401                                # tras el cambio la temporal ya no vale
    # Alta con cambio obligatorio: la contraseña inicial también vence.
    r, _ = _crear(inst, tA, 'consulta.a9', 'CONSULTA'); assert r.s == 201
    assert 23 * 3600 < sql(inst, "SELECT extract(epoch FROM clave_temporal_vence - now()) FROM usuarios WHERE id=:u", u=r.b['id'])[0][0] <= 24 * 3600


def test_operador_restablece_al_admin_de_una_organizacion(inst):
    pw = inst.base / 'op.pwd'; pw.write_text('Tmp-' + secrets.token_urlsafe(12), encoding='utf-8'); temporal = pw.read_text(encoding='utf-8')
    with pytest.raises(SystemExit, match='ADMIN_NO_ENCONTRADO'):                       # nunca a la cuenta de otra organización
        inst.provisionar(['restablecer', '--organizacion', 'CLIENTE_A', '--usuario', 'admin.b', '--clave-archivo', str(pw), '--motivo', 'x', *inst.esperado])
    pw.write_text(temporal, encoding='utf-8')
    with pytest.raises(SystemExit, match='ADMIN_NO_ENCONTRADO'):                       # ni a un usuario que no es ADMIN
        inst.provisionar(['restablecer', '--organizacion', 'CLIENTE_A', '--usuario', 'almacen.a1', '--clave-archivo', str(pw), '--motivo', 'x', *inst.esperado])
    pw.write_text(temporal, encoding='utf-8'); vieja = inst.tokens['admin.b']
    inst.provisionar(['restablecer', '--organizacion', 'CLIENTE_B', '--usuario', 'admin.b', '--clave-archivo', str(pw), '--motivo', 'olvido',
                      '--vigencia-horas', '48', *inst.esperado])
    assert not pw.exists()
    assert llamar(inst, 'GET', '/api/usuarios', token=vieja).s == 401                   # sesiones cerradas
    assert 47 * 3600 < sql(inst, "SELECT extract(epoch FROM clave_temporal_vence - now()) FROM usuarios WHERE username='admin.b'")[0][0] <= 48 * 3600
    inst.tokens['admin.b'] = primer_ingreso(inst, 'admin.b', temporal)
    ev = sql(inst, "SELECT detalle FROM auditoria WHERE accion='RESTABLECER_CLAVE_PLATAFORMA'")
    assert len(ev) == 1 and temporal not in ev[0][0]


def test_estado_publico_sin_detalles_internos(inst):
    r = llamar(inst, 'GET', '/api/estado')
    assert r.s == 200 and r.b == {'estado': 'ok', 'base_datos': 'conectada'}
    assert 'kardex_app' not in json.dumps(r.b) and 'postgres' not in json.dumps(r.b)


def test_limite_de_inicio_de_sesion_por_ip(inst, monkeypatch):
    from app.core import limite_solicitudes as lim
    monkeypatch.setenv('KARDEX_LOGIN_LIMITE_IP', '1'); monkeypatch.setenv('KARDEX_IP_CLIENTE_CABECERA', 'X-Kardex-Ip-Cliente')
    monkeypatch.setattr(lim, 'MAX_FALLOS_IP', 3); lim.reiniciar()
    ip = [('X-Kardex-Ip-Cliente', '203.0.113.7')]
    try:
        for usuario in ('consulta.a9', 'admin.b', 'no.existe'):                         # una clave contra varias cuentas: el bloqueo por cuenta no lo ve
            assert llamar(inst, 'POST', '/api/auth/login', dict(username=usuario, password='Prueba-' + secrets.token_hex(4)), cabeceras=ip).s == 401
        r = llamar(inst, 'POST', '/api/auth/login', dict(username='admin.a', password=inst.claves['admin.a']), cabeceras=ip)
        assert r.s == 429 and r.h.get('retry-after')                                    # la IP queda frenada aun con una clave correcta
        otra = [('X-Kardex-Ip-Cliente', '198.51.100.20')]
        assert llamar(inst, 'POST', '/api/auth/login', dict(username='admin.a', password=inst.claves['admin.a']), cabeceras=otra).s == 200
        assert sql(inst, "SELECT max(intentos_fallidos) FROM usuarios WHERE username IN ('consulta.a9','admin.b')")[0][0] == 1
    finally:
        lim.reiniciar()
    monkeypatch.delenv('KARDEX_LOGIN_LIMITE_IP')                                        # sin la variable: como antes (solo bloqueo por cuenta)
    for _ in range(4):
        assert llamar(inst, 'POST', '/api/auth/login', dict(username='no.existe', password='x' * 9), cabeceras=ip).s == 401


def test_admin_no_crea_cuentas_privilegiadas_en_otra_organizacion(inst):
    tA = inst.tokens['admin.a']
    tenant_b, area_b = sql(inst, "SELECT t.id, a.id FROM tenants t JOIN areas_organizacionales a ON a.tenant_id=t.id WHERE t.codigo='CLIENTE_B' ORDER BY a.id LIMIT 1")[0]
    area_a = llamar(inst, 'GET', '/api/usuarios/areas-organizacionales', token=tA).b[0]['id']
    base = dict(nombre='Intruso (ficticio)', email=None, password='Ini-' + secrets.token_urlsafe(12), rol='ADMIN', proveedor_id=None)
    r = llamar(inst, 'POST', '/api/usuarios', dict(base, username='intruso.b1', area_organizacional_id=area_b), tA)
    assert r.s in (403, 404, 422), r.b                                                  # área de B: rechazada
    r = llamar(inst, 'POST', '/api/usuarios', dict(base, username='intruso.b2', area_organizacional_id=area_a, tenant_id=tenant_b), tA)
    if r.s == 201:                                                                      # el tenant del cuerpo se ignora: queda en A
        assert sql(inst, "SELECT t.codigo FROM usuarios u JOIN tenants t ON t.id=u.tenant_id WHERE u.username='intruso.b2'")[0][0] == 'CLIENTE_A'
    else:
        assert r.s in (403, 422), r.b
    for rol in ('SUPERADMIN', 'PLATAFORMA', 'OWNER'):
        assert llamar(inst, 'POST', '/api/usuarios', dict(base, username='intruso.' + rol.lower(), rol=rol, area_organizacional_id=area_a), tA).s in (403, 404, 422)
    assert not sql(inst, "SELECT 1 FROM usuarios u JOIN tenants t ON t.id=u.tenant_id WHERE t.codigo='CLIENTE_B' AND u.username LIKE 'intruso.%'")


def test_admin_consulta_responsabilidades_de_sus_roles_sin_configurarlas(inst):
    """Responsabilidades de un rol: la consulta exige roles.ver (paquete del administrador); configurarlas sigue sin permiso."""
    tA, tB = inst.tokens['admin.a'], inst.tokens['admin.b']
    roles_a = llamar(inst, 'GET', '/api/v2/roles', token=tA).b['roles']; roles_b = llamar(inst, 'GET', '/api/v2/roles', token=tB).b['roles']
    for r in roles_a:
        c = llamar(inst, 'GET', f"/api/v2/roles/{r['id']}/capacidades", token=tA)
        assert c.s == 200 and c.b['solo_lectura'] is True and c.b['alcance']['tipo'] == 'tenant', (r['codigo'], c.s)
    almacen = next(r for r in roles_a if r['codigo'] == 'ALMACEN')
    c = llamar(inst, 'GET', f"/api/v2/roles/{almacen['id']}/capacidades", token=tA).b
    put = llamar(inst, 'PUT', f"/api/v2/roles/{almacen['id']}/capacidades",
                 dict(codigos=c['asignadas'][:-1], esperado_actualizado_en=c['actualizado_en'], motivo='intento de configuración'), tA)
    assert put.s == 403                                                                  # roles.capacidades.gestionar no existe: solo lectura
    assert llamar(inst, 'GET', '/api/v2/roles/catalogo/capacidades', token=tA).s == 200
    for r in roles_b:                                                                    # nunca los roles de otra organización
        assert llamar(inst, 'GET', f"/api/v2/roles/{r['id']}/capacidades", token=tA).s == 404
    assert llamar(inst, 'GET', f"/api/v2/roles/{almacen['id']}/capacidades", token=inst.tokens['almacen.a1']).s == 403   # sin roles.ver
