"""Gate 2B: regresión de la batería certificada de dos instalaciones (Gate 1) sobre la cabeza del Gate 2B (A0 por omisión), sin cambiar sus aserciones.
Identifica qué comprobaciones históricas cambian por el nuevo contrato de GRE externa.
Uso: certificacion_redirigir_v10.py gate2b_bateria_v10.py [tal-cual|pdf-completo]   con CERT_V10_OUT.
'pdf-completo' activa gate2b_adaptador_pdf/sitecustomize.py: solo completa la marca %%EOF de los PDF sintéticos históricos que se envían
a /api/gre-externas/{id}/evidencia|verificar (el Gate 2B exige un PDF íntegro). Ninguna aserción cambia."""
import importlib.util, os, sys
from pathlib import Path

BASE = Path('D:/KardexIntegracionV10'); H = BASE / '.kardex-ai/tools/v10_consolidacion'
MODO = sys.argv[1] if len(sys.argv) > 1 else 'tal-cual'
if MODO == 'pdf-completo':
    os.environ['PYTHONPATH'] = str(H / 'gate2b_adaptador_pdf') + os.pathsep + os.environ.get('PYTHONPATH', '')
CABEZA = os.environ.get('G2B_CABEZA', 'a0b1c2d3e4f5'); ETQ = os.environ.get('G2B_ETIQUETA', 'gate2b-catalogo-bateria')  # la evidencia F9 conserva su etiqueta
driver = H / 'instalacion_limpia_v10.py'; sys.argv = [str(driver), ETQ + ('-pdf-completo' if MODO == 'pdf-completo' else '')]
spec = importlib.util.spec_from_file_location('g2b_bateria', driver); m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m); m.ENV0['KARDEX_CABEZA'] = CABEZA
original_suite = m.suite
def suite(name, cmd, cwd, env_extra=None, tiempo=900):
    cmd = [str(H / 'ab_funcional_v10.py') if str(x) == str(m.H / 'ab_v10.py') else x for x in cmd]
    return original_suite(name, cmd, cwd, env_extra, tiempo)
m.suite = suite
try:
    for n in ('a', 'b'): assert not m.raiz(n).exists() and not m.abierto(m.PUERTO[n]), 'DISPOSABLE_BUSY'
    try: m.main()
    except AssertionError as e: print('BATERIA_CON_DIFERENCIAS', e, flush=True)
finally:
    for n in ('a', 'b'):
        try: m.CHK[f'{n}_limpieza'] = m.detener_y_borrar(n)
        except BaseException as e: m.CHK[f'{n}_limpieza'] = 'FALLO ' + repr(e)[:120]
    print('LIMPIEZA', {k: v for k, v in m.CHK.items() if 'limpieza' in k}, flush=True)
