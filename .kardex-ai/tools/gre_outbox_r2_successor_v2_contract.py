"""GRE_OUTBOX_R2_SUCCESSOR_V2: successor of V1 after GRE_BACKEND_SUCCESSOR_V1 evolved proyecto_scope.py.

1. V1 is executed UNCHANGED (its own file and manifest) on the predecessor tree rebuilt with the exact reverse steps
   recorded in authorization_gre_backend_successor_v1.json, so V1's historical PASS is re-proved where it applies.
2. The same V1 checks run on the current tree with gre_outbox_r2_successor_v2.json, whose only pin change is the new
   proyecto_scope.py hash (every other V1 pin, rule and negative control is kept).
Usage: python gre_outbox_r2_successor_v2_contract.py
"""
from pathlib import Path
import hashlib,importlib.util,json,os,shutil,subprocess,sys,tempfile
ROOT=Path(__file__).resolve().parents[2];TOOLS=Path(__file__).parent
V1=TOOLS/'gre_outbox_r2_successor_contract.py';V1M=TOOLS/'gre_outbox_r2_successor_v1.json';V2M=TOOLS/'gre_outbox_r2_successor_v2.json'
BACKEND=TOOLS/'authorization_gre_backend_successor_v1.json'
sha=lambda p:hashlib.sha256(Path(p).read_bytes()).hexdigest()

def v1_on_predecessor_tree():
 m=json.loads(BACKEND.read_text(encoding='utf-8'));v1m=json.loads(V1M.read_text(encoding='utf-8'))
 with tempfile.TemporaryDirectory(prefix='kardex-gre-outbox-v1-') as d:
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
  env={**os.environ,'PYTHONDONTWRITEBYTECODE':'1'}
  r=subprocess.run([sys.executable,'-B',str(tree/'.kardex-ai/tools/gre_outbox_r2_successor_contract.py')],cwd=tree,env=env,capture_output=True,text=True,timeout=900)
  out=json.loads(r.stdout) if r.stdout.strip().startswith('{') else dict(status='ERROR',stderr=r.stderr[-800:])
  return r.returncode,out

def v1_rules_on_current_tree():
 spec=importlib.util.spec_from_file_location('gre_outbox_r2_v1_rules',V1);mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
 mod.MANIFEST=V2M  # same V1 code, successor manifest
 return mod.validate()

def validate():
 v2=json.loads(V2M.read_text(encoding='utf-8'));v1=json.loads(V1M.read_text(encoding='utf-8'))
 assert sha(V1)==v2['predecessor']['contract_sha256'] and sha(V1M)==v2['predecessor']['manifest_sha256'],'V1_CHANGED'
 changed={k for k in set(v1['pins'])|set(v2['pins']) if v1['pins'].get(k)!=v2['pins'].get(k)}
 assert changed=={'backend/app/services/proyecto_scope.py'},'V2_PIN_DELTA_NOT_EXACT: '+','.join(sorted(changed))
 assert {k:v for k,v in v1.items() if k not in ('id','pins','predecessor','created','approval','status')}=={k:v for k,v in v2.items() if k not in ('id','pins','predecessor','created','approval','status')},'V2_RULES_DIFFER_FROM_V1'
 rc,historical=v1_on_predecessor_tree()
 current=v1_rules_on_current_tree()
 ok=rc==0 and historical.get('status')=='PASS' and current['status']=='PASS'
 return dict(status='PASS' if ok else 'FAIL',id=v2['id'],v1_on_predecessor_tree=dict(exit=rc,status=historical.get('status'),negative_controls=historical.get('negative_controls')),
  v2_on_current_tree=dict(status=current['status'],negative_controls=current.get('negative_controls'),findings=current['checks']['adapter_findings']))

if __name__=='__main__':
 res=validate();print(json.dumps(res,indent=1));sys.exit(0 if res['status']=='PASS' else 1)
