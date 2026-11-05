"""GRE_BACKEND_SUCCESSOR_V1: authorized evolution of proyecto_scope.py (GRE outbox context) + 3 offline GRE routes.

Owner approval 2026-10-29 ("AUTORIZO el sucesor controlado de R2"). No historical contract, pin or hash is edited:
  * the current tree is reverted with EXACT reverse steps (each must match once) to the ATTACHMENTS_SUCCESSOR_V1 tree;
    added modules are removed; every reverted file must hash to its recorded predecessor value, so any change to a
    historical function (not only the GRE addition) breaks the reconstruction;
  * the UNCHANGED predecessor contract (and through it the frozen chain: E2-C2A, V2-SLICE1, POST_V121_M03, route
    coverage, MT-12 sources) validates that reconstructed tree;
  * on the current tree it proves: context writes stay centralized in proyecto_scope.py (only the historical
    kardex.tenant_id writer plus the new GRE function, which writes only kardex.gre5e_tenant/empresa), the route delta is
    exactly the 3 reviewed SERVICE_GUARDED routes, and every reviewed node matches its semantic hash.
Usage: python authorization_gre_backend_successor_contract.py [--negative-controls]
"""
import ast,hashlib,json,re,runpy,shutil,sys,tempfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2];TOOLS=Path(__file__).parent;CONTRACT=TOOLS/'authorization_gre_backend_successor_v1.json';ABSENT='ABSENT'
def sha(data):return hashlib.sha256(data).hexdigest()
def semantic(node):return sha(ast.dump(node,include_attributes=False).encode())
def reverse(data,steps):
 text=data.decode('utf-8')
 for new,old in (step['replace'] for step in steps):
  assert text.count(new)==1,'GRE_BACKEND_DIFF_NOT_EXACT'
  text=text.replace(new,old)
 return text.encode('utf-8')
def functions(path):return {n.name:n for n in ast.walk(ast.parse(path.read_text(encoding='utf-8-sig'))) if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef))}
def context_writers(root):
 out={}
 for p in (root/'backend/app').rglob('*.py'):
  src=p.read_text(encoding='utf-8-sig')
  # Same literal as the historical R2 test (case-sensitive call) plus any SQL string starting with SET LOCAL/SESSION.
  if re.search(r'set_config\(',src) or re.search(r'''['"]\s*SET\s+(LOCAL|SESSION)\s''',src,re.I):out[p.relative_to(root).as_posix()]=src
 return out
def guc_names(node):
 return sorted(set(re.findall(r"set_config\('([a-z0-9_.]+)'",ast.unparse(node))))

def validate(root=ROOT):
 m=json.loads(CONTRACT.read_text(encoding='utf-8'))
 for name,digest in m['predecessor']['pins'].items():assert sha((ROOT/name).read_bytes())==digest,'PREDECESSOR_CHANGED: '+name
 state={}
 for name,entry in m['files'].items():
  path=root/name
  if entry['current_sha256']==ABSENT:assert not path.exists(),'GRE_BACKEND_UNEXPECTED_FILE: '+name;continue
  data=path.read_bytes();assert sha(data)==entry['current_sha256'],'GRE_BACKEND_CONTROL_CHANGED: '+name
  state[name]=None if entry['predecessor_sha256']==ABSENT else reverse(data,entry['reverse'])
  assert (ABSENT if state[name] is None else sha(state[name]))==entry['predecessor_sha256'],'GRE_BACKEND_PREDECESSOR_MISMATCH: '+name
 predecessor=runpy.run_path(str(ROOT/m['predecessor']['validator']))
 with tempfile.TemporaryDirectory(prefix='kardex-gre-backend-successor-') as directory:
  projected=Path(directory)
  shutil.copytree(root/'backend',projected/'backend',ignore=shutil.ignore_patterns('.venv','storage','__pycache__','.pytest_cache','.env*','uploads','*.log'))
  shutil.copytree(root/'.kardex-ai/tools',projected/'.kardex-ai/tools',ignore=shutil.ignore_patterns('__pycache__'))
  for name,data in state.items():
   if data is None:(projected/name).unlink()
   else:(projected/name).write_bytes(data)
  historical=predecessor['validate'](projected)  # unchanged ATTACHMENTS_SUCCESSOR_V1 on its exact predecessor tree
  before=historical['attachments_successor']['current_http_routes']
 assert historical['attachments_successor']['status']=='PASS','PREDECESSOR_NOT_PASS'
 # Centralized context: only proyecto_scope.py writes session context; inside it exactly the historical + GRE writers.
 writers=context_writers(root);assert sorted(writers)==['backend/app/services/proyecto_scope.py'],'UNAUTHORIZED_CONTEXT_WRITER: '+','.join(sorted(writers))
 scope=functions(root/'backend/app/services/proyecto_scope.py')
 setters={n for n,f in scope.items() if 'set_config' in ast.unparse(f) and not any('set_config' in ast.unparse(g) for g in ast.walk(f) if g is not f and isinstance(g,ast.FunctionDef))}
 assert setters==set(m['context']['writer_functions']),'CONTEXT_WRITER_FUNCTIONS: '+','.join(sorted(setters))
 assert guc_names(scope['configurar_contexto_gre'])==m['context']['gre_gucs'],'GRE_GUC_SET_CHANGED'
 for row in m['reviewed_nodes']:
  nodes=functions(root/row['file']);assert row['name'] in nodes and semantic(nodes[row['name']])==row['semantic_sha256'],'REVIEWED_NODE_CHANGED: '+row['file']+':'+row['name']
 # Route delta: the frozen ROUTE_COVERAGE_V1 registry, extended IN MEMORY with only the reviewed routes, must classify the
 # whole current tree without failures; the reviewed routes must be SERVICE_GUARDED (authenticated + chain to a primitive).
 coverage=runpy.run_path(str(TOOLS/'authorization_route_coverage.py'))
 registry=json.loads(coverage['REGISTRY'].read_text(encoding='utf-8'))
 assert not set(m['route_registry_extension'])&set(registry['service_guarded']),'EXTENSION_OVERLAPS_FROZEN_REGISTRY'
 extended=dict(registry,service_guarded={**registry['service_guarded'],**{k:dict(sha256=v) for k,v in m['route_registry_extension'].items()}})
 classes,failures=coverage['classify'](root,extended)
 assert not failures,'ROUTE_COVERAGE_FAIL: '+'; '.join(failures[:5])
 assert len(classes)==before+len(m['route_registry_extension']),'ROUTE_DELTA_NOT_EXACT'
 assert all(classes.get(k)=='SERVICE_GUARDED' for k in m['route_registry_extension']),'NEW_ROUTES_NOT_SERVICE_GUARDED'
 summary=dict(status='PASS',id=m['id'],predecessor=m['predecessor']['id'],predecessor_status=historical['attachments_successor']['status'],
  predecessor_http_routes=before,current_http_routes=len(classes),authorized_routes=len(m['route_registry_extension']),permission_routes=historical['attachments_successor']['permission_routes'],
  context_writers=sorted(setters),gre_gucs=m['context']['gre_gucs'],official_gate=m['registration']['status'],scope='STATIC_SUCCESSOR_PLUS_ISOLATED_DYNAMIC_EVIDENCE_NOT_GLOBAL')
 return dict(historical,gre_backend_successor=summary)

def negative_controls():
 """Each mutation is applied to a COPY of the current tree; validate() must reject it."""
 m=json.loads(CONTRACT.read_text(encoding='utf-8'));results={}
 scope='backend/app/services/proyecto_scope.py'
 cases={
  'extra_setter_in_service':('backend/app/services/gre5e/preparacion.py',lambda s:s+'\n_X="SELECT set_config(\'kardex.gre5e_tenant\',\'1\',true)"\n'),
  'historical_scope_function_changed':(scope,lambda s:s.replace("detail='La sesion debe establecer su scope antes de cargar recursos.'","detail='scope'",1)),
  'gre_guc_renamed':(scope,lambda s:s.replace("set_config('kardex.gre5e_empresa',:empresa,true)","set_config('kardex.tenant_id',:empresa,true)",1)),
  'tenant_filter_removed':(scope,lambda s:s.replace('WHERE g.id=:guia AND g.tenant_id=:tenant FOR SHARE','WHERE g.id=:guia FOR SHARE',1)),
  'route_guard_weakened':('backend/app/api/gre.py',lambda s:s.replace('return _tx(db, service.preparar_envio, actor.id, guia_id, datos.operacion_id)','return _tx(db, service.preparar_envio, 1, guia_id, datos.operacion_id)',1)),
 }
 for name,(rel,mutate) in cases.items():
  with tempfile.TemporaryDirectory(prefix='kardex-gre-nc-') as d:
   tree=Path(d);shutil.copytree(ROOT/'backend',tree/'backend',ignore=shutil.ignore_patterns('.venv','storage','__pycache__','.pytest_cache','.env*','uploads','*.log'))
   shutil.copytree(ROOT/'.kardex-ai/tools',tree/'.kardex-ai/tools',ignore=shutil.ignore_patterns('__pycache__'))
   p=tree/rel;raw=p.read_bytes();txt=raw.decode('utf-8');new=mutate(txt);assert new!=txt,name;p.write_bytes(new.encode('utf-8'))
   try:validate(tree);results[name]=False
   except AssertionError:results[name]=True
 return results

if __name__=='__main__':
 out=validate()['gre_backend_successor']
 if '--negative-controls' in sys.argv:out['negative_controls']=negative_controls();out['status']='PASS' if all(out['negative_controls'].values()) else 'FAIL'
 print(json.dumps(out,indent=1))
