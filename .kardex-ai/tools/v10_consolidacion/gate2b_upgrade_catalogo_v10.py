"""Gate 2B (catálogos oficiales): actualización F9 -> A0 con GRE externas registradas por el código F9 (367737a). Fase 'fixture' (subproceso con
overlay mínimo del código F9): instalación F9, habilitación de ensayo, GRE con datos de traslado versión 1 (una con salida, una con un ubigeo
de formato válido pero inexistente que F9 aceptaba, una 04 sin establecimientos y una sin traslado). Fase principal (código actual):
alembic upgrade head y comprobación de que nada histórico cambia, de que nada se corrige y de que el catálogo bloquea lo que corresponde.
Ejecutar con certificacion_redirigir_v10.py y CERT_V10_OUT."""
import hashlib, importlib.util, io, json, os, secrets, subprocess, sys, tarfile, traceback, uuid
from pathlib import Path
from urllib.parse import quote

BASE = Path('D:/KardexIntegracionV10'); H = BASE / '.kardex-ai/tools/v10_consolidacion'; CERT = Path(os.environ['CERT_V10_OUT']); X = CERT / 'gate2b-upgrade-catalogo'; X.mkdir(parents=True, exist_ok=True)
REV = '367737a'; F9 = 'f9a0b1c2d3e4'; A0 = 'a0b1c2d3e4f5'; FASE = sys.argv[1] if len(sys.argv) > 1 else 'principal'
ARCHIVOS = ('backend/app/models/__init__.py', 'backend/app/models/gre_externa.py', 'backend/app/services/gre_externa.py', 'backend/app/services/gre_externa_documentos.py',
            'backend/app/api/gre_externa.py', 'backend/scripts/install_clean.py')
MAPA = {'app.models': 'backend/app/models/__init__.py', 'app.models.gre_externa': 'backend/app/models/gre_externa.py', 'app.services.gre_externa': 'backend/app/services/gre_externa.py',
        'app.services.gre_externa_documentos': 'backend/app/services/gre_externa_documentos.py', 'app.api.gre_externa': 'backend/app/api/gre_externa.py', 'install_clean': 'backend/scripts/install_clean.py'}
NUEVAS = ('proveedor_tipo_documento', 'proveedor_documento', 'proveedor_nombre', 'comprador_tipo_documento', 'comprador_documento', 'comprador_nombre',
          'partida_establecimiento', 'llegada_establecimiento', 'catalogo_version')
PDF = lambda t: b'%PDF-1.4\n' + t.encode() + b'\n%%EOF\n'


def overlay() -> Path:
    destino = X / f'legacy-{REV}'
    if not destino.exists():
        datos = subprocess.check_output(['git', '-C', str(BASE), 'archive', REV, '--', 'backend/migrations/versions', 'deploy/migrations', *ARCHIVOS])
        with tarfile.open(fileobj=io.BytesIO(datos)) as tar:
            for item in tar:
                if item.isfile():
                    ruta = destino / item.name; assert ruta.resolve().is_relative_to(destino.resolve()); ruta.parent.mkdir(parents=True, exist_ok=True); ruta.write_bytes(tar.extractfile(item).read())
    codigo = f'''# Solo activo en el PYTHONPATH explícito del fixture F9 desechable.
import importlib.abc, importlib.util, sys
from pathlib import Path
RAIZ = Path(__file__).parent; REAL = Path('D:/KardexIntegracionV10/backend')
MAPA = {MAPA!r}
class Congelado(importlib.abc.MetaPathFinder, importlib.abc.Loader):
    def find_spec(self, nombre, path=None, target=None):
        return importlib.util.spec_from_loader(nombre, self, is_package=nombre == 'app.models') if nombre in MAPA else None
    def create_module(self, spec): return None
    def exec_module(self, modulo):
        rel = MAPA[modulo.__name__]; modulo.__file__ = str(REAL.parent / rel)
        if modulo.__name__ == 'app.models': modulo.__path__ = [str(REAL / 'app/models')]
        exec(compile((RAIZ / rel).read_bytes(), modulo.__file__, 'exec'), modulo.__dict__)
sys.meta_path.insert(0, Congelado())
from alembic.config import Config
_init = Config.__init__
def _cfg(self, *a, **k):
    _init(self, *a, **k); self.set_main_option('version_locations', chr(10).join([str(RAIZ / 'backend/migrations/versions'), str(RAIZ / 'deploy/migrations')]))
Config.__init__ = _cfg
'''
    (destino / 'sitecustomize.py').write_text(codigo, encoding='utf-8')
    return destino


def contexto(etiqueta, cabeza):
    driver = H / 'instalacion_limpia_v10.py'; sys.argv = [str(driver), etiqueta]
    spec = importlib.util.spec_from_file_location('g2bc_' + etiqueta.replace('-', '_'), driver); m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m); m.ENV0['KARDEX_CABEZA'] = cabeza; os.environ.update(m.ENV0)
    ns = {'__name__': 'g2bc_adapter'}; exec(compile((m.H / 'ab_v10.py').read_text(encoding='utf-8').split('accion = sys.argv[1]')[0], str(m.H / 'ab_v10.py'), 'exec'), ns)
    return m, ns['a9']


def columnas(m, tabla, excluir=()):
    return [x for x in m.q('a', f"SELECT string_agg(column_name, ',' ORDER BY ordinal_position) FROM information_schema.columns WHERE table_schema='public' AND table_name='{tabla}'").split(',') if x not in excluir]


def huella(m, tabla, cols, donde='TRUE'):
    return hashlib.sha256(m.q('a', f"SELECT coalesce(json_agg(x ORDER BY x::text),'[]'::json)::text FROM (SELECT {','.join(cols)} FROM {tabla} WHERE {donde}) x").encode()).hexdigest()


def fixture():
    m, a9 = contexto('gate2b-catalogo-legacy-f9', F9); c = None; listo = False
    try:
        assert not m.raiz('a').exists() and not m.abierto(55481); assert m.instalar('a'); assert m.q('a', 'SELECT version_num FROM alembic_version') == F9
        c = a9.Cliente('a'); tenant = c.q('SELECT id FROM tenants'); url = f"postgresql+psycopg://postgres:{c.leer('su.txt')}@127.0.0.1:{c.pg}/{c.db}"; BACK = BASE / 'backend'
        r = subprocess.run([sys.executable, 'scripts/modulos_organizacion.py', '--tenant-id', tenant, '--modulo', 'gre', '--expected-db', c.db, '--retirar', '--operador', 'gate2b', '--motivo', 'Fixture F9 GRE externa'], cwd=str(BACK), env=dict(c.entorno(), KARDEX_INSTALL_DATABASE_URL=url), capture_output=True, text=True, encoding='utf-8')
        assert r.returncode == 0, r.stderr[-300:]
        base = c.entorno; c.entorno = lambda **k: base(KARDEX_GRE_EXTERNA_ENSAYO='1', **k); c.arrancar(); h = a9.entrar(c.api, c.cfg['administrador']['usuario'], c.leer('admin.txt'))
        proyecto = h.get('/api/proyectos').json()[0]['id']; org = int(c.q('SELECT min(id) FROM areas_organizacionales')); clave = secrets.token_urlsafe(18); U = {}
        for nombre, rol in (('registra', 'ALMACEN'), ('jefe', 'ALMACEN'), ('conta', 'CONTABILIDAD')):
            u = h.post('/api/usuarios', dict(username=f'f9.{nombre}', nombre=f'F9 {nombre}', password=clave, rol=rol, area_organizacional_id=org)).json(); h.put(f'/api/proyectos/{proyecto}/usuarios/{u["id"]}', dict(activo=True))
            U[nombre] = a9.entrar(c.api, f'f9.{nombre}', clave)
        principal = next(x['codigo'] for x in c.cfg['almacenes'] if x['rol_operativo'] == 'PRINCIPAL'); ruc = c.cfg['organizacion']['ruc']; hoy = a9.HOY
        pref = '2099600001'; ruc_p = next(pref + str(i) for i in range(10) if c.q(f"SELECT kardex_ruc_valido('{pref}{i}')") == 't')
        prov = h.post('/api/compras/catalogos/proveedores', dict(razon_social='Proveedor F9', ruc=ruc_p)).json(); prod = h.post('/api/compras/catalogos/productos', dict(codigo='F9-01', descripcion='Material F9', unidad='UND')).json()
        assert h.post('/api/compras', dict(fecha=hoy, proveedor_id=prov['id'], almacen_codigo=principal, tipo_documento='FACTURA', numero_documento='F9-1', detalles=[dict(producto_id=prod['id'], cantidad=5, costo_unitario=3)])).status_code == 201
        (X / 'facultad.pdf').write_bytes(PDF('PODER SINTETICO F9'))
        env_cli = dict(c.entorno(), DATABASE_URL=url, JWT_SECRET_KEY=c.leer('jwt.txt'), KARDEX_STORAGE_ROOT=str(c.raiz / 'storage'), KARDEX_ENSAYO_RECIBO=str(c.raiz / 'recibo.json'))
        r = subprocess.run([sys.executable, 'scripts/habilitacion_gre_externa.py', 'otorgar', '--organizacion', c.cfg['organizacion']['codigo'], '--ruc', ruc, '--modo', 'ENSAYO', '--representante-nombre', 'Representante F9',
                            '--representante-documento', '40000001', '--representante-cargo', 'Gerente general (poder sintético)', '--facultad', str(X / 'facultad.pdf'), '--vigente-hasta', '2027-06-30', '--operador', 'Operador F9',
                            '--responsable', 'f9.jefe'], cwd=str(BACK), env=env_cli, capture_output=True, text=True, encoding='utf-8', timeout=120)
        assert r.returncode == 0, r.stderr[-300:]
        propio = dict(tipo_documento='6', documento=ruc, nombre=c.cfg['organizacion']['razon_social'])
        TR = dict(motivo='13', motivo_descripcion='Traslado a obra propia', modalidad='02', destinatario=propio, partida=dict(ubigeo='150101', direccion='Almacén F9'), llegada=dict(ubigeo='150132', direccion='Obra F9'),
                  peso_bruto='3.000', unidad_peso='KGM', vehiculo=dict(placa='ABC123'), conductor=dict(tipo_documento='1', documento='45678912', nombre='Conductor F9', licencia='Q45678912'))
        E = '/api/gre-externas'; ids = {}
        casos = dict(con_salida=TR, ubigeo_inexistente={**TR, 'partida': dict(ubigeo='999999', direccion='Partida con ubigeo inexistente')}, motivo04_sin_establecimientos={**TR, 'motivo': '04', 'motivo_descripcion': None}, sin_traslado=None)
        for n, (nombre, tr) in enumerate(casos.items(), 1):
            g = U['registra'].post(E, dict(ruc_emisor=ruc, serie='EF09', correlativo=n, fecha_emision=hoy, fecha_traslado=hoy, proyecto_id=proyecto, detalles=[dict(producto_id=prod['id'], cantidad=1)], **({'traslado': tr} if tr else {})))
            assert g.status_code == 201, g.text; ids[nombre] = gid = g.json()['id']
            assert U['registra'].multipart(f'{E}/{gid}/evidencia', {}, PDF(f'GUIA F9 {n}')).status_code == 200
            if tr:
                assert U['registra'].post(f'{E}/{gid}/solicitar-verificacion').status_code == 200
                assert U['conta'].multipart(f'{E}/{gid}/verificar', dict(resultado='VALIDA', observacion='Consulta F9 sintética: válida', fecha_consulta=hoy, consulta_propia='true', emisor_contrastado='true', traslado_contrastado='true'), PDF(f'CONSTANCIA F9 {n}')).status_code == 200
        assert c.q(f"SELECT datos_traslado_version FROM gre_externas WHERE id={ids['ubigeo_inexistente']}") == '1'
        assert U['jefe'].post(f"{E}/{ids['con_salida']}/aprobar-salida").status_code == 200
        r = h.post('/api/entregas', dict(fecha=hoy, proyecto_id=proyecto, detalles=[dict(producto_id=prod['id'], cantidad=1)], clave_idempotencia=str(uuid.uuid4()), gre_externa_id=ids['con_salida'])); assert r.status_code == 201, r.text
        cols = columnas(m, 'gre_externas')
        fx = dict(ids=ids, columnas_gre=cols, gre=huella(m, 'gre_externas', cols), documentos=huella(m, 'gre_externa_documentos', ('*',)), eventos=huella(m, 'gre_externa_eventos', ('*',)),
                  habilitaciones=huella(m, 'gre_externa_habilitaciones', ('*',)), operaciones=huella(m, 'entrega_operaciones', ('*',)), movimientos=huella(m, 'movimientos', ('*',)),
                  stock=huella(m, 'stock_almacen', ('id', 'almacen_id', 'producto_id', 'cantidad')), recibo=str(c.raiz / 'recibo.json'), clave=clave, producto=prod['id'], proyecto=proyecto)
        (X / 'FIXTURE_F9.json').write_text(json.dumps(fx, indent=1), encoding='utf-8'); listo = True; print('FIXTURE_F9_LISTO', flush=True)
    finally:
        if c: c.parar()
        if not listo: m.detener_y_borrar('a')


def principal():
    checks = []; R = dict(head=subprocess.check_output(['git', '-C', str(BASE), 'rev-parse', 'HEAD'], text=True).strip(), checks=checks)
    def check(nombre, valor, det=None): checks.append(dict(name=nombre, passed=bool(valor), **({'detail': str(det)[:400]} if det is not None and not valor else {}))); print('PASS' if valor else 'FAIL', nombre, flush=True)
    m, a9 = contexto('gate2b-upgrade-catalogo', A0); c = None
    try:
        assert not m.raiz('a').exists() and not m.abierto(55481)
        r = subprocess.run([sys.executable, str(Path(__file__)), 'fixture'], cwd=str(BASE), env=dict(os.environ, PYTHONPATH=str(overlay())), capture_output=True, text=True, encoding='utf-8', timeout=1800)
        (X / 'FIXTURE.log').write_text(r.stdout + r.stderr, encoding='utf-8'); check('fixture_f9_con_codigo_del_gate2b', r.returncode == 0 and 'FIXTURE_F9_LISTO' in r.stdout, r.stderr[-400:])
        fx = json.loads((X / 'FIXTURE_F9.json').read_text(encoding='utf-8')); su = m.raiz('a') / 'su.txt'; ids = fx['ids']
        url = 'postgresql+psycopg://postgres:' + quote(su.read_text().strip(), safe='') + '@127.0.0.1:55481/kardex_cliente_a'
        env = dict(m.ENV0, DATABASE_URL=url, JWT_SECRET_KEY=(m.raiz('a') / 'jwt.txt').read_text().strip())
        r = subprocess.run([sys.executable, '-m', 'alembic', 'upgrade', 'head'], cwd=str(BASE / 'backend'), env=env, capture_output=True, text=True, encoding='utf-8', timeout=300)
        (X / 'UPGRADE_F9_A0.log').write_text(r.stdout + r.stderr, encoding='utf-8')
        check('upgrade_f9_a_a0', r.returncode == 0 and m.q('a', 'SELECT version_num FROM alembic_version') == A0, r.stderr[-400:])
        check('gre_f9_sin_cambios_en_columnas_existentes', huella(m, 'gre_externas', fx['columnas_gre']) == fx['gre'])
        check('documentos_eventos_y_habilitaciones_sin_cambios', huella(m, 'gre_externa_documentos', ('*',)) == fx['documentos'] and huella(m, 'gre_externa_eventos', ('*',)) == fx['eventos'] and huella(m, 'gre_externa_habilitaciones', ('*',)) == fx['habilitaciones'])
        check('salidas_movimientos_y_stock_sin_cambios', huella(m, 'entrega_operaciones', ('*',)) == fx['operaciones'] and huella(m, 'movimientos', ('*',)) == fx['movimientos'] and huella(m, 'stock_almacen', ('id', 'almacen_id', 'producto_id', 'cantidad')) == fx['stock'])
        check('columnas_nuevas_nulas_sin_inferencias', m.q('a', 'SELECT count(*) FROM gre_externas WHERE ' + ' OR '.join(f'{x} IS NOT NULL' for x in NUEVAS)) == '0'
              and m.q('a', "SELECT string_agg(DISTINCT coalesce(datos_traslado_version::text,'NULL'), ',' ORDER BY coalesce(datos_traslado_version::text,'NULL')) FROM gre_externas") == '1,NULL')
        check('regla_bd_v1_v2_validada', m.q('a', "SELECT count(*) FROM pg_constraint WHERE conname='ck_gre_externas_traslado' AND convalidated") == '1' and m.q('a', "SELECT count(*) FROM pg_constraint WHERE conname='ck_gre_externas_traslado_v1'") == '0')
        check('permisos_sin_cambio', m.q('a', 'SELECT count(*) FROM permisos') == '139')
        try:
            m.q('a', f"UPDATE gre_externas SET catalogo_version='GRE_EXT_CATALOGO_V1' WHERE id={ids['con_salida']}"); inmutable = False
        except RuntimeError as e:
            inmutable = 'GRE_EXTERNA_REGISTRO_INMUTABLE' in str(e)
        check('historicas_no_se_reclasifican_por_bd', inmutable)
        c = a9.Cliente('a'); base = c.entorno; c.entorno = lambda **k: base(KARDEX_GRE_EXTERNA_ENSAYO='1', KARDEX_ENSAYO_RECIBO=fx['recibo'], **k); c.arrancar()
        h = a9.entrar(c.api, c.cfg['administrador']['usuario'], c.leer('admin.txt')); hj = a9.entrar(c.api, 'f9.jefe', fx['clave']); hr = a9.entrar(c.api, 'f9.registra', fx['clave']); E = '/api/gre-externas'
        lista = {g['id']: g for g in h.get(E).json()}; t = lambda k: lista[ids[k]]['traslado']
        check('historica_valida_sin_observaciones_y_con_salida', lista[ids['con_salida']]['salida_registrada'] and t('con_salida')['observaciones'] == []
              and t('con_salida')['motivo_nombre'] == 'Otros no comprendidos en ningún código del presente catálogo' and t('con_salida')['partida']['lugar']['distrito'] == 'Lima', t('con_salida'))
        check('historica_ubigeo_inexistente_conservada_y_observada', t('ubigeo_inexistente')['partida']['ubigeo'] == '999999' and t('ubigeo_inexistente')['partida']['lugar'] is None
              and any('ausente del directorio INEI' in o for o in t('ubigeo_inexistente')['observaciones']), t('ubigeo_inexistente'))
        r = hj.post(f"{E}/{ids['ubigeo_inexistente']}/aprobar-salida")
        check('historica_ubigeo_inexistente_no_se_aprueba', r.status_code == 409 and '999999' in r.text and 'No se corrige' in r.text, (r.status_code, r.text[:200]))
        r = hj.post(f"{E}/{ids['motivo04_sin_establecimientos']}/aprobar-salida")
        check('historica_04_sin_establecimientos_no_se_aprueba', r.status_code == 409 and 'establecimiento' in r.text, (r.status_code, r.text[:200]))
        check('historica_sin_traslado_sigue_sin_aprobarse', hj.post(f"{E}/{ids['sin_traslado']}/aprobar-salida").status_code == 409)
        check('estado_sin_cambios_tras_intentos', huella(m, 'gre_externas', fx['columnas_gre']) == fx['gre'] and huella(m, 'stock_almacen', ('id', 'almacen_id', 'producto_id', 'cantidad')) == fx['stock'])
        ruc = c.cfg['organizacion']['ruc']; propio = dict(tipo_documento='6', documento=ruc, nombre=c.cfg['organizacion']['razon_social'])
        nuevo = dict(motivo='04', modalidad='02', destinatario=propio, partida=dict(ubigeo='010101', direccion='Almacén A0', establecimiento='0000'), llegada=dict(ubigeo='150132', direccion='Obra A0', establecimiento='0002'),
                     peso_bruto='1.000', unidad_peso='KGM', vehiculo=dict(placa='ABC123'), conductor=dict(tipo_documento='1', documento='45678912', nombre='Conductor A0', licencia='Q45678912'))
        r = hr.post(E, dict(ruc_emisor=ruc, serie='EA00', correlativo=1, fecha_emision=a9.HOY, fecha_traslado=a9.HOY, proyecto_id=fx['proyecto'], detalles=[dict(producto_id=fx['producto'], cantidad=1)], traslado=nuevo))
        check('registro_nuevo_v2_tras_upgrade', r.status_code == 201 and r.json()['traslado']['catalogo_version'] == 'GRE_EXT_CATALOGO_V1' and m.q('a', f"SELECT datos_traslado_version FROM gre_externas WHERE id={r.json()['id']}") == '2', r.text[:200])
        r = subprocess.run([sys.executable, 'scripts/verificar_adjuntos.py', '--salida', str(X / 'ADJUNTOS_TRAS_UPGRADE.json')], cwd=str(BASE / 'backend'), env=dict(c.entorno(), DATABASE_URL=url), capture_output=True, text=True, encoding='utf-8')
        check('adjuntos_integros_tras_upgrade', r.returncode == 0, (r.stdout[-200:], r.stderr[-200:]))
        R['completed'] = True
    except BaseException as e:
        R['completed'] = False; R['error'] = repr(e)[:600]; R['traza'] = traceback.format_exc()[-1500:]
    finally:
        if c: c.parar()
        R['limpieza'] = m.detener_y_borrar('a'); R.update(PASS=sum(x['passed'] for x in checks), FAIL=sum(not x['passed'] for x in checks))
        (X / 'GATE2B_UPGRADE_CATALOGO.json').write_text(json.dumps(R, ensure_ascii=False, indent=1), encoding='utf-8'); print('UPGRADE', R.get('completed'), R['PASS'], R['FAIL'], R['limpieza'], flush=True)


if __name__ == '__main__':
    fixture() if FASE == 'fixture' else principal()
