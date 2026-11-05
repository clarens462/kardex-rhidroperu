"""GRE_OUTBOX_R2_SUCCESSOR_V3: keeps GRE_OUTBOX_R2_SUCCESSOR_V2 valid after GRE_GUIAS_SUCCESSOR_V1.

1. V2 (file + manifest pinned, unchanged) is executed on the GRE_BACKEND_SUCCESSOR_V1 tree rebuilt with the exact
   reverse steps of authorization_gre_guias_successor_v1.json (V2 itself then rebuilds V1's tree and re-runs V1).
2. V2's rule set (V1 code + V2 manifest) runs on the current tree. No rule, pin or negative control is changed.
Usage: python gre_outbox_r2_successor_v3_contract.py
"""
from pathlib import Path
import hashlib,importlib.util,json,os,shutil,subprocess,sys,tempfile
ROOT=Path(__file__).resolve().parents[2];TOOLS=Path(__file__).parent
V2=TOOLS/'gre_outbox_r2_successor_v2_contract.py';V2M=TOOLS/'gre_outbox_r2_successor_v2.json';V1M=TOOLS/'gre_outbox_r2_successor_v1.json'
GUIAS=TOOLS/'authorization_gre_guias_successor_v1.json'
sha=lambda p:hashlib.sha256(Path(p).read_bytes()).hexdigest()

def validate():
 record=json.loads((TOOLS/'gre_outbox_r2_successor_v3.json').read_text(encoding='utf-8'))
 for rel,digest in record['pins'].items():assert sha(ROOT/rel)==digest,'V3_PIN_CHANGED: '+rel
 m=json.loads(GUIAS.read_text(encoding='utf-8'));v1m=json.loads(V1M.read_text(encoding='utf-8'))
 with tempfile.TemporaryDirectory(prefix='kardex-gre-outbox-v3-') as d:
  tree=Path(d)
  shutil.copytree(ROOT/'backend',tree/'backend',ignore=shutil.ignore_patterns('.venv','storage','__pycache__','.pytest_cache','.env*','uploads','*.log'))
  shutil.copytree(TOOLS,tree/'.kardex-ai/tools',ignore=shutil.ignore_patterns('__pycache__'))
  for rel in v1m['pins']:
   if rel.startswith('.kardex-ai/diagnostics/'):(tree/rel).parent.mkdir(parents=True,exist_ok=True);shutil.copy2(ROOT/rel,tree/rel)
  for name,entry in m['files'].items():
   p=tree/name
   if entry['predecessor_sha256']=='ABSENT':p.unlink();continue
   text=p.read_bytes().decode('utf-8')
   for step in entry['reverse']:
    new,old=step['replace'];assert text.count(new)==1,'REVERSE_NOT_EXACT: '+name;text=text.replace(new,old)
   p.write_bytes(text.encode('utf-8'));assert sha(p)==entry['predecessor_sha256'],'PREDECESSOR_MISMATCH: '+name
  r=subprocess.run([sys.executable,'-B',str(tree/'.kardex-ai/tools/gre_outbox_r2_successor_v2_contract.py')],cwd=tree,env={**os.environ,'PYTHONDONTWRITEBYTECODE':'1'},capture_output=True,text=True,timeout=1200)
  historical=json.loads(r.stdout) if r.stdout.strip().startswith('{') else dict(status='ERROR',stderr=r.stderr[-800:])
 spec=importlib.util.spec_from_file_location('gre_outbox_r2_v2',V2);mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
 current=mod.v1_rules_on_current_tree()
 ok=r.returncode==0 and historical.get('status')=='PASS' and current['status']=='PASS'
 return dict(status='PASS' if ok else 'FAIL',id='GRE_OUTBOX_R2_SUCCESSOR_V3',v2_on_predecessor_tree=dict(exit=r.returncode,status=historical.get('status')),
  rules_on_current_tree=dict(status=current['status'],negative_controls=current.get('negative_controls'),findings=current['checks']['adapter_findings']))

if __name__=='__main__':
 res=validate();print(json.dumps(res,indent=1));sys.exit(0 if res['status']=='PASS' else 1)
