"""Independent entrypoint: frozen C6 fixture -> additive D7 -> focused real API/UI; own cluster only."""
import importlib.util,json,os,subprocess,sys
from pathlib import Path
from legacy_sources_v10 import prepare
OUT=Path('D:/KardexCierreFuncionalV10');BASE=Path('D:/KardexIntegracionV10');script=BASE/'.kardex-ai/tools/v10_consolidacion/instalacion_limpia_v10.py';sys.argv=[str(script),'partial-replay-final'];spec=importlib.util.spec_from_file_location('replay_clean',script);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
assert not m.abierto(8041) and not m.abierto(5291),'OWNED_API_OR_BROWSER_STILL_RUNNING'
original=OUT/'partial-initial-attempts';original.mkdir(exist_ok=True)
for name in ('LEGACY_C6_FIXTURE.json','PARTIAL_FOCUS.json','PARTIAL_CONCURRENCY.json','PARTIAL_UI.json','recepcion-parcial-375.png','recepcion-parcial-1440.png'):
 p=OUT/name
 if p.exists() and not (original/name).exists():(original/name).write_bytes(p.read_bytes())
print('PREVIOUS_OWN_CLUSTER_CLEANUP',m.detener_y_borrar('a'),flush=True)
snapshot=prepare();steps=[]
try:
 for name,env_extra in [('prepare_legacy_c6_v10.py',{'PYTHONPATH':str(snapshot)}),('partial_upgrade_focus_v10.py',{}),('partial_concurrency_focus_v10.py',{}),('partial_ui_focus_v10.py',{})]:
  log=OUT/('REPLAY_'+name.replace('.py','.log'));print('START',name,flush=True)
  with log.open('w',encoding='utf-8') as stream:
   r=subprocess.run([sys.executable,str(Path(__file__).resolve().parent/name)],cwd=BASE,env=dict(os.environ,PYTHONIOENCODING='utf-8',PYTHONDONTWRITEBYTECODE='1',**env_extra),stdout=stream,stderr=subprocess.STDOUT,timeout=1200)
  steps.append(dict(script=name,exit=r.returncode,log=str(log)));print('END',name,r.returncode,flush=True);assert r.returncode==0,(name,str(log))
finally:
 cleanup=m.detener_y_borrar('a');(OUT/'PARTIAL_REPLAY.json').write_text(json.dumps(dict(steps=steps,cleanup=cleanup),indent=1),encoding='utf-8');print('CLEANUP',cleanup,flush=True)
