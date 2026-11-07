"""Gate 2B: regresión de la batería certificada de dos instalaciones (Gate 1) sobre la cabeza F9, sin cambiar sus aserciones.
Identifica qué comprobaciones históricas cambian por el nuevo contrato de salida con GRE externa (habilitación y aprobación previas).
Ejecutar con certificacion_redirigir_v10.py y CERT_V10_OUT."""
import importlib.util, json, os, subprocess, sys
from pathlib import Path

BASE = Path('D:/KardexIntegracionV10'); H = BASE / '.kardex-ai/tools/v10_consolidacion'
driver = H / 'instalacion_limpia_v10.py'; sys.argv = [str(driver), 'gate2b-bateria']
spec = importlib.util.spec_from_file_location('g2b_bateria', driver); m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m); m.ENV0['KARDEX_CABEZA'] = 'f9a0b1c2d3e4'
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
