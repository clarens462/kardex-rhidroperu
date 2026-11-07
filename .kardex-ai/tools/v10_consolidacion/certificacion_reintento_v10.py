"""Certificación V10: repite sobre dos instalaciones E8 recién creadas los extras de seis roles/recepción parcial por UI y los circuitos C/E/F.
Motivo: la batería deja a propósito un inventario EN_CONTEO y operaciones en cola en B (E42/E43); con ese estado las compras se encolan y los
extras no son aplicables (mismo criterio que final_extra_suite_v10 en el cierre anterior). Registra los códigos HTTP de cada rol. Ejecutar con el redirector."""
import importlib.util, json, os, subprocess, sys, traceback
from pathlib import Path

SOLO = os.environ.get('CERT_SOLO')  # p. ej. "circuitos_cef_a": repetir solo esa etapa sobre su propia instalación nueva
BASE = Path('D:/KardexIntegracionV10'); H = BASE / '.kardex-ai/tools/v10_consolidacion'; CERT = Path(os.environ['CERT_V10_OUT']); X = CERT / ('reintento' + ('-' + SOLO if SOLO else '')); X.mkdir(parents=True, exist_ok=True)
driver = H / 'instalacion_limpia_v10.py'; sys.argv = [str(driver), 'certificacion-reintento']
spec = importlib.util.spec_from_file_location('cert_retry', driver); m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m); m.ENV0['KARDEX_CABEZA'] = 'e8f9a0b1c2d3'; os.environ.update(m.ENV0)
ns = {'__name__': 'cert_retry_adapter'}; exec(compile((m.H / 'ab_v10.py').read_text(encoding='utf-8').split('accion = sys.argv[1]')[0], str(m.H / 'ab_v10.py'), 'exec'), ns); a9 = ns['a9']
R = dict(head=subprocess.check_output(['git', '-C', str(BASE), 'rev-parse', 'HEAD'], text=True).strip(), etapas={}, http_roles=[])
def guardar(): (X / 'CERT_REINTENTO.json').write_text(json.dumps(R, ensure_ascii=False, indent=1, default=str), encoding='utf-8')
post0 = a9.H.post
def post(self, r, cuerpo=None):
    res = post0(self, r, cuerpo)
    if '/api/compras/desde-pago/' in r: R['http_roles'].append(dict(api=self.api, ruta=r, documento=(cuerpo or {}).get('numero_documento'), status=res.status_code, detalle=res.text[:160]))
    return res
a9.H.post = post
def etapa(nombre, fn):
    if SOLO and nombre != SOLO: return
    try: R['etapas'][nombre] = dict(estado='COMPLETADA', resultado=fn())
    except BaseException as e: R['etapas'][nombre] = dict(estado='ERROR', error=repr(e)[:600], traza=traceback.format_exc()[-1500:])
    print('ETAPA', nombre, R['etapas'][nombre]['estado'], flush=True); guardar()
try:
    for n in ('a', 'b'): assert not m.raiz(n).exists() and not m.abierto(m.PUERTO[n]) and not m.abierto(8041 if n == 'a' else 8042), 'DISPOSABLE_BUSY'
    for n in (('a', 'b') if not SOLO else (SOLO[-1],)):
        assert m.instalar(n), 'INSTALLATION_FAILED'
        R.setdefault('instalacion', {})[n] = dict(cabeza=m.q(n, 'SELECT version_num FROM alembic_version'), inventarios_abiertos=m.q(n, "SELECT count(*) FROM inventarios_fisicos WHERE estado NOT IN ('CERRADO','CANCELADO')"))
    from final_partial_ui_focus_v10 import run as parcial
    from certificacion_circuitos_v10 import run as circuitos
    def circ(n):
        c = a9.Cliente(n); c.arrancar()
        try: return circuitos(c, a9.entrar(c.api, c.cfg['administrador']['usuario'], c.leer('admin.txt')), a9, X, n)
        finally: c.parar()
    for n in ('a', 'b'):
        etapa('recepcion_parcial_ui_roles_' + n, lambda n=n: parcial(a9, X, n))
        etapa('circuitos_cef_' + n, lambda n=n: circ(n))
finally:
    for n in ('a', 'b'):
        try: R.setdefault('limpieza', {})[n] = m.detener_y_borrar(n)
        except BaseException as e: R.setdefault('limpieza', {})[n] = 'FALLO ' + repr(e)[:200]
    guardar(); print('LIMPIEZA', R.get('limpieza'), flush=True)
