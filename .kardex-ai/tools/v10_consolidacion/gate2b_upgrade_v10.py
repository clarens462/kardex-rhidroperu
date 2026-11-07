"""Gate 2B: compatibilidad de la migración F9 con GRE externas históricas. Fase 'fixture' (en subproceso con un overlay mínimo del código de
5f7d4d6): instalación E8, GRE externas registradas, con evidencia, verificadas y con salida de ensayo según el contrato anterior. Fase principal
(código actual): alembic upgrade head y verificación de que nada histórico cambia, de la copia de evidencias y de los bloqueos nuevos.
Ejecutar con certificacion_redirigir_v10.py y CERT_V10_OUT."""
import hashlib, importlib.util, io, json, os, secrets, subprocess, sys, tarfile, traceback, uuid
from pathlib import Path
from urllib.parse import quote

BASE = Path('D:/KardexIntegracionV10'); H = BASE / '.kardex-ai/tools/v10_consolidacion'; CERT = Path(os.environ['CERT_V10_OUT']); X = CERT / 'gate2b-upgrade'; X.mkdir(parents=True, exist_ok=True)
REV = '5f7d4d6'; FASE = sys.argv[1] if len(sys.argv) > 1 else 'principal'
ARCHIVOS = ('backend/app/models/__init__.py', 'backend/app/models/gre_externa.py', 'backend/app/services/gre_externa.py', 'backend/app/api/gre_externa.py', 'backend/scripts/install_clean.py')
COLUMNAS_HISTORICAS = ('id', 'tenant_id', 'empresa_id', 'proyecto_id', 'ruc_emisor', 'serie', 'correlativo', 'fecha_emision', 'fecha_traslado', 'materiales', 'estado', 'consulta_fecha',
                       'emisor_contrastado', 'traslado_contrastado', 'evidencia_ruta', 'evidencia_sha256', 'evidencia_mime', 'consulta_ruta', 'consulta_sha256', 'consulta_mime',
                       'consulta_resultado', 'consulta_observacion', 'registrado_por_id', 'verificado_por_id', 'verificado_en', 'movimiento_id', 'creado_en', 'actualizado_en')


def overlay() -> Path:
    destino = X / f'legacy-{REV}'
    if not destino.exists():
        datos = subprocess.check_output(['git', '-C', str(BASE), 'archive', REV, '--', 'backend/migrations/versions', 'deploy/migrations', *ARCHIVOS])
        with tarfile.open(fileobj=io.BytesIO(datos)) as tar:
            for item in tar:
                if item.isfile():
                    ruta = destino / item.name; assert ruta.resolve().is_relative_to(destino.resolve()); ruta.parent.mkdir(parents=True, exist_ok=True); ruta.write_bytes(tar.extractfile(item).read())
    codigo = '''# Solo activo en el PYTHONPATH explícito del fixture histórico desechable.
import importlib.abc, importlib.util, sys
from pathlib import Path
RAIZ = Path(__file__).parent; REAL = Path('D:/KardexIntegracionV10/backend')
MAPA = {'app.models': 'backend/app/models/__init__.py', 'app.models.gre_externa': 'backend/app/models/gre_externa.py', 'app.services.gre_externa': 'backend/app/services/gre_externa.py',
        'app.api.gre_externa': 'backend/app/api/gre_externa.py', 'install_clean': 'backend/scripts/install_clean.py'}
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
    spec = importlib.util.spec_from_file_location('g2bu_' + etiqueta.replace('-', '_'), driver); m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m); m.ENV0['KARDEX_CABEZA'] = cabeza; os.environ.update(m.ENV0)
    ns = {'__name__': 'g2bu_adapter'}; exec(compile((m.H / 'ab_v10.py').read_text(encoding='utf-8').split('accion = sys.argv[1]')[0], str(m.H / 'ab_v10.py'), 'exec'), ns)
    return m, ns['a9']


def huella(m, tabla, columnas, donde='TRUE'):
    return hashlib.sha256(m.q('a', f"SELECT coalesce(json_agg(x ORDER BY x::text),'[]'::json)::text FROM (SELECT {','.join(columnas)} FROM {tabla} WHERE {donde}) x").encode()).hexdigest()


def fixture():
    m, a9 = contexto('gate2b-legacy-e8', 'e8f9a0b1c2d3'); c = None; listo = False
    try:
        assert not m.raiz('a').exists() and not m.abierto(55481); assert m.instalar('a'); assert m.q('a', 'SELECT version_num FROM alembic_version') == 'e8f9a0b1c2d3'
        c = a9.Cliente('a'); tenant = c.q('SELECT id FROM tenants'); url = f"postgresql+psycopg://postgres:{c.leer('su.txt')}@127.0.0.1:{c.pg}/{c.db}"
        r = subprocess.run([sys.executable, 'scripts/modulos_organizacion.py', '--tenant-id', tenant, '--modulo', 'gre', '--expected-db', c.db, '--retirar', '--operador', 'gate2b', '--motivo', 'Fixture histórico GRE externa'], cwd=str(BASE / 'backend'), env=dict(c.entorno(), KARDEX_INSTALL_DATABASE_URL=url), capture_output=True, text=True, encoding='utf-8')
        assert r.returncode == 0, r.stderr[-300:]
        base = c.entorno; c.entorno = lambda **k: base(KARDEX_GRE_EXTERNA_ENSAYO='1', **k); c.arrancar(); h = a9.entrar(c.api, c.cfg['administrador']['usuario'], c.leer('admin.txt'))
        proyecto = h.get('/api/proyectos').json()[0]['id']; org = int(c.q('SELECT min(id) FROM areas_organizacionales')); clave = secrets.token_urlsafe(18)
        u = h.post('/api/usuarios', dict(username='hist.almacen', nombre='Histórico almacén', password=clave, rol='ALMACEN', area_organizacional_id=org)).json(); h.put(f'/api/proyectos/{proyecto}/usuarios/{u["id"]}', dict(activo=True)); ha = a9.entrar(c.api, 'hist.almacen', clave)
        principal = next(x['codigo'] for x in c.cfg['almacenes'] if x['rol_operativo'] == 'PRINCIPAL'); ruc = c.cfg['organizacion']['ruc']; hoy = a9.HOY
        pref = '20996' + '00001'; ruc_p = next(pref[:10] + str(i) for i in range(10) if c.q(f"SELECT kardex_ruc_valido('{pref[:10]}{i}')") == 't')
        prov = h.post('/api/compras/catalogos/proveedores', dict(razon_social='Proveedor histórico', ruc=ruc_p)).json(); prod = h.post('/api/compras/catalogos/productos', dict(codigo='HIST-01', descripcion='Material histórico', unidad='UND')).json()
        assert h.post('/api/compras', dict(fecha=hoy, proveedor_id=prov['id'], almacen_codigo=principal, tipo_documento='FACTURA', numero_documento='HIST-1', detalles=[dict(producto_id=prod['id'], cantidad=5, costo_unitario=3)])).status_code == 201
        E = '/api/gre-externas'; ids = []
        for n in (1, 2, 3):
            g = ha.post(E, dict(ruc_emisor=ruc, serie='EH01', correlativo=n, fecha_emision=hoy, fecha_traslado=hoy, proyecto_id=proyecto, detalles=[dict(producto_id=prod['id'], cantidad=1)])); assert g.status_code == 201, g.text; ids.append(g.json()['id'])
            assert ha.multipart(f'{E}/{ids[-1]}/evidencia', {}, b'%PDF-1.4\nGUIA HISTORICA ' + str(n).encode()).status_code == 200
        for g in ids[:2]:
            assert ha.post(f'{E}/{g}/solicitar-verificacion').status_code == 200
            assert h.multipart(f'{E}/{g}/verificar', dict(resultado='VALIDA', observacion='Consulta histórica sintética: válida', fecha_consulta=hoy, consulta_propia='true', emisor_contrastado='true', traslado_contrastado='true'), b'%PDF-1.4\nCONSTANCIA HISTORICA ' + str(g).encode()).status_code == 200
        r = ha.post('/api/entregas', dict(fecha=hoy, proyecto_id=proyecto, detalles=[dict(producto_id=prod['id'], cantidad=1)], clave_idempotencia=str(uuid.uuid4()), gre_externa_id=ids[0])); assert r.status_code == 201, r.text
        fx = dict(ids=ids, producto=prod['id'], gre=huella(m, 'gre_externas', COLUMNAS_HISTORICAS), operaciones=huella(m, 'entrega_operaciones', ('*',)), movimientos=huella(m, 'movimientos', ('*',)),
                  stock=huella(m, 'stock_almacen', ('id', 'almacen_id', 'producto_id', 'cantidad')), evidencias=int(c.q('SELECT count(*) FROM gre_externas WHERE evidencia_ruta IS NOT NULL')),
                  constancias=int(c.q('SELECT count(*) FROM gre_externas WHERE consulta_ruta IS NOT NULL AND verificado_por_id IS NOT NULL')), recibo=str(c.raiz / 'recibo.json'))
        (X / 'FIXTURE_E8.json').write_text(json.dumps(fx, indent=1), encoding='utf-8'); listo = True; print('FIXTURE_E8_LISTO', flush=True)
    finally:
        if c: c.parar()
        if not listo: m.detener_y_borrar('a')


def principal():
    checks = []; R = dict(head=subprocess.check_output(['git', '-C', str(BASE), 'rev-parse', 'HEAD'], text=True).strip(), checks=checks)
    def check(nombre, valor, det=None): checks.append(dict(name=nombre, passed=bool(valor), **({'detail': str(det)[:400]} if det is not None and not valor else {}))); print('PASS' if valor else 'FAIL', nombre, flush=True)
    m, a9 = contexto('gate2b-upgrade', 'f9a0b1c2d3e4'); c = None
    try:
        assert not m.raiz('a').exists() and not m.abierto(55481)
        r = subprocess.run([sys.executable, str(Path(__file__)), 'fixture'], cwd=str(BASE), env=dict(os.environ, PYTHONPATH=str(overlay())), capture_output=True, text=True, encoding='utf-8', timeout=1800)
        (X / 'FIXTURE.log').write_text(r.stdout + r.stderr, encoding='utf-8'); check('fixture_e8_historico_con_codigo_anterior', r.returncode == 0 and 'FIXTURE_E8_LISTO' in r.stdout, r.stderr[-400:])
        fx = json.loads((X / 'FIXTURE_E8.json').read_text(encoding='utf-8')); su = m.raiz('a') / 'su.txt'
        env = dict(m.ENV0, DATABASE_URL='postgresql+psycopg://postgres:' + quote(su.read_text().strip(), safe='') + '@127.0.0.1:55481/kardex_cliente_a', JWT_SECRET_KEY=(m.raiz('a') / 'jwt.txt').read_text().strip())
        r = subprocess.run([sys.executable, '-m', 'alembic', 'upgrade', 'head'], cwd=str(BASE / 'backend'), env=env, capture_output=True, text=True, encoding='utf-8', timeout=300)
        (X / 'UPGRADE_E8_F9.log').write_text(r.stdout + r.stderr, encoding='utf-8')
        check('upgrade_e8_a_f9', r.returncode == 0 and m.q('a', 'SELECT version_num FROM alembic_version') == 'f9a0b1c2d3e4', r.stderr[-400:])
        check('gre_historicas_sin_cambios', huella(m, 'gre_externas', COLUMNAS_HISTORICAS) == fx['gre'])
        check('salidas_movimientos_y_stock_sin_cambios', huella(m, 'entrega_operaciones', ('*',)) == fx['operaciones'] and huella(m, 'movimientos', ('*',)) == fx['movimientos'] and huella(m, 'stock_almacen', ('id', 'almacen_id', 'producto_id', 'cantidad')) == fx['stock'])
        check('evidencias_copiadas_como_historicas', m.q('a', "SELECT count(*) FROM gre_externa_documentos WHERE origen='HISTORICO' AND cotejo IS NULL AND tamano_bytes IS NULL") == str(fx['evidencias'] + fx['constancias'])
              and m.q('a', "SELECT count(*) FROM gre_externa_documentos d JOIN gre_externas g ON g.id=d.gre_externa_id WHERE (d.tipo='GUIA' AND (d.ruta,d.sha256)<>(g.evidencia_ruta,g.evidencia_sha256)) OR (d.tipo='CONSTANCIA_CONSULTA' AND (d.ruta,d.sha256)<>(g.consulta_ruta,g.consulta_sha256))") == '0')
        check('columnas_nuevas_sin_inferencias', m.q('a', "SELECT count(*) FROM gre_externas WHERE datos_traslado_version IS NOT NULL OR situacion_fiscal<>'VIGENTE' OR salida_aprobada_por_id IS NOT NULL OR motivo_traslado IS NOT NULL") == '0')
        check('permisos_sin_cambio_y_fk_validadas', m.q('a', 'SELECT count(*) FROM permisos') == '139' and m.q('a', "SELECT count(*) FROM pg_constraint WHERE contype='f' AND NOT convalidated AND connamespace='public'::regnamespace") == '0')
        try:
            m.q('a', f"UPDATE gre_externas SET serie='ZZ99' WHERE id={fx['ids'][0]}"); inmutable = False
        except RuntimeError as e:
            inmutable = 'GRE_EXTERNA_REGISTRO_INMUTABLE' in str(e)
        check('registro_historico_protegido_por_trigger', inmutable)
        c = a9.Cliente('a'); base = c.entorno; c.entorno = lambda **k: base(KARDEX_GRE_EXTERNA_ENSAYO='1', KARDEX_ENSAYO_RECIBO=fx['recibo'], **k); c.arrancar(); h = a9.entrar(c.api, c.cfg['administrador']['usuario'], c.leer('admin.txt'))
        E = '/api/gre-externas'; lista = h.get(E).json(); hist = h.get(f"{E}/{fx['ids'][0]}/historial").json()
        check('historicas_visibles_sin_datos_traslado', len(lista) == 3 and all(g['datos_traslado_completos'] is False and g['situacion_fiscal'] == 'VIGENTE' for g in lista) and next(g for g in lista if g['id'] == fx['ids'][0])['salida_registrada'])
        check('historial_muestra_documentos_historicos', {d['origen'] for d in hist['documentos']} == {'HISTORICO'} and len(hist['documentos']) == 2)
        check('historica_sin_traslado_no_se_aprueba', h.post(f"{E}/{fx['ids'][1]}/aprobar-salida").status_code == 409)
        r = h.multipart(f"{E}/{fx['ids'][2]}/evidencia", {}, b'%PDF-1.4\nNUEVA VERSION HISTORICA\n%%EOF\n')
        check('historica_admite_nueva_evidencia_con_cotejo_no_verificado', r.status_code == 200 and h.get(f"{E}/{fx['ids'][2]}/historial").json()['documentos'][-1]['cotejo']['resultado'] == 'NO_VERIFICADO', r.text[:200])
        url = 'postgresql+psycopg://postgres:' + quote(su.read_text().strip(), safe='') + '@127.0.0.1:55481/kardex_cliente_a'
        r = subprocess.run([sys.executable, 'scripts/verificar_adjuntos.py', '--salida', str(X / 'ADJUNTOS_TRAS_UPGRADE.json')], cwd=str(BASE / 'backend'), env=dict(c.entorno(), DATABASE_URL=url), capture_output=True, text=True, encoding='utf-8')
        check('adjuntos_historicos_integros_tras_upgrade', r.returncode == 0, (r.stdout[-200:], r.stderr[-200:]))
        R['completed'] = True
    except BaseException as e:
        R['completed'] = False; R['error'] = repr(e)[:600]; R['traza'] = traceback.format_exc()[-1500:]
    finally:
        if c: c.parar()
        R['limpieza'] = m.detener_y_borrar('a'); R.update(PASS=sum(x['passed'] for x in checks), FAIL=sum(not x['passed'] for x in checks))
        (X / 'GATE2B_UPGRADE.json').write_text(json.dumps(R, ensure_ascii=False, indent=1), encoding='utf-8'); print('UPGRADE', R.get('completed'), R['PASS'], R['FAIL'], R['limpieza'], flush=True)


if __name__ == '__main__':
    fixture() if FASE == 'fixture' else principal()
