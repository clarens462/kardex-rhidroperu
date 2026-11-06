"""Repeat only additional checks after a diagnostic expectation fix, not the 402-check battery."""
import importlib.util,json,os,sys
from pathlib import Path
BASE=Path('D:/KardexIntegracionV10');OUT=Path('D:/KardexCierreFuncionalV10')
driver=BASE/'.kardex-ai/tools/v10_consolidacion/instalacion_limpia_v10.py'
sys.argv=[str(driver),'cierre-extra-final'];spec=importlib.util.spec_from_file_location('extra_clean',driver);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
m.ENV0['KARDEX_CABEZA']='d7e8f9a0b1c2';os.environ.update(m.ENV0)
ns={'__name__':'extra_fixture_adapter'};exec(compile((m.H/'ab_v10.py').read_text(encoding='utf-8').split('accion = sys.argv[1]')[0],str(m.H/'ab_v10.py'),'exec'),ns)
from final_partial_ui_focus_v10 import run
results={};cleanup={}
try:
    for n in ('a','b'):
        assert not m.raiz(n).exists() and not m.abierto(m.PUERTO[n]),'DISPOSABLE_CLUSTER_BUSY'
        assert not m.abierto(8041 if n=='a' else 8042),'DISPOSABLE_API_BUSY'
    for n in ('a','b'):
        assert m.instalar(n),'INSTALLATION_FAILED'
        results[n]=run(ns['a9'],OUT,n)
        (OUT/'FINAL_EXTRA_RECHECK.json').write_text(json.dumps(results,indent=1),encoding='utf-8')
finally:
    for n in ('a','b'):cleanup[n]=m.detener_y_borrar(n)
    (OUT/'FINAL_EXTRA_CLEANUP.json').write_text(json.dumps(cleanup,indent=1),encoding='utf-8')
