"""GRE_GUIAS_SUCCESSOR_V1: persistent GRE guide list (1 read-only route) + DEMO-only signer profile. Owner approval 2026-10-29.

Same technique as GRE_BACKEND_SUCCESSOR_V1 (whose helpers are reused, not copied): exact reverse steps rebuild the
GRE_BACKEND_SUCCESSOR_V1 tree, where that UNCHANGED contract (and through it the whole frozen chain) must PASS; then
the current tree must keep context writes centralized and classify with the frozen route registry extended in memory
only by the reviewed routes of both successors. Usage: python authorization_gre_guias_successor_contract.py [--negative-controls]
"""
import ast,json,runpy,shutil,sys,tempfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2];TOOLS=Path(__file__).parent;CONTRACT=TOOLS/'authorization_gre_guias_successor_v1.json'
BASE=runpy.run_path(str(TOOLS/'authorization_gre_backend_successor_contract.py'))
sha,semantic,reverse,functions,context_writers=BASE['sha'],BASE['semantic'],BASE['reverse'],BASE['functions'],BASE['context_writers']

def validate(root=ROOT):
 m=json.loads(CONTRACT.read_text(encoding='utf-8'))
 for name,digest in m['predecessor']['pins'].items():assert sha((ROOT/name).read_bytes())==digest,'PREDECESSOR_CHANGED: '+name
 state={}
 for name,entry in m['files'].items():
  data=(root/name).read_bytes();assert sha(data)==entry['current_sha256'],'GRE_GUIAS_CONTROL_CHANGED: '+name
  state[name]=None if entry['predecessor_sha256']=='ABSENT' else reverse(data,entry['reverse'])
  assert ('ABSENT' if state[name] is None else sha(state[name]))==entry['predecessor_sha256'],'GRE_GUIAS_PREDECESSOR_MISMATCH: '+name
 predecessor=runpy.run_path(str(ROOT/m['predecessor']['validator']))
 with tempfile.TemporaryDirectory(prefix='kardex-gre-guias-successor-') as d:
  projected=Path(d)
  shutil.copytree(root/'backend',projected/'backend',ignore=shutil.ignore_patterns('.venv','storage','__pycache__','.pytest_cache','.env*','uploads','*.log'))
  shutil.copytree(root/'.kardex-ai/tools',projected/'.kardex-ai/tools',ignore=shutil.ignore_patterns('__pycache__'))
  for name,data in state.items():
   if data is None:(projected/name).unlink()
   else:(projected/name).write_bytes(data)
  historical=predecessor['validate'](projected)  # unchanged GRE_BACKEND_SUCCESSOR_V1 on its exact predecessor tree
 prev=historical['gre_backend_successor'];assert prev['status']=='PASS','PREDECESSOR_NOT_PASS'
 writers=context_writers(root);assert sorted(writers)==['backend/app/services/proyecto_scope.py'],'UNAUTHORIZED_CONTEXT_WRITER: '+','.join(sorted(writers))
 for row in m['reviewed_nodes']:
  nodes=functions(root/row['file']);assert row['name'] in nodes and semantic(nodes[row['name']])==row['semantic_sha256'],'REVIEWED_NODE_CHANGED: '+row['file']+':'+row['name']
 coverage=runpy.run_path(str(TOOLS/'authorization_route_coverage.py'))
 registry=json.loads(coverage['REGISTRY'].read_text(encoding='utf-8'))
 base_ext=json.loads((ROOT/m['predecessor']['manifest']).read_text(encoding='utf-8'))['route_registry_extension']
 assert not (set(m['route_registry_extension'])&(set(registry['service_guarded'])|set(base_ext))),'EXTENSION_OVERLAP'
 extended=dict(registry,service_guarded={**registry['service_guarded'],**{k:dict(sha256=v) for k,v in {**base_ext,**m['route_registry_extension']}.items()}})
 classes,failures=coverage['classify'](root,extended)
 assert not failures,'ROUTE_COVERAGE_FAIL: '+'; '.join(failures[:5])
 assert len(classes)==prev['current_http_routes']+len(m['route_registry_extension']),'ROUTE_DELTA_NOT_EXACT'
 assert all(classes.get(k)=='SERVICE_GUARDED' for k in m['route_registry_extension']),'NEW_ROUTES_NOT_SERVICE_GUARDED'
 summary=dict(status='PASS',id=m['id'],predecessor=m['predecessor']['id'],predecessor_status=prev['status'],predecessor_http_routes=prev['current_http_routes'],
  current_http_routes=len(classes),authorized_routes=len(m['route_registry_extension']),permission_routes=prev['permission_routes'],
  official_gate=m['registration']['status'],scope='STATIC_SUCCESSOR_PLUS_ISOLATED_DYNAMIC_EVIDENCE_NOT_GLOBAL')
 return dict(historical,gre_guias_successor=summary)

def negative_controls():
 cases={
  'list_route_actor_replaced':('backend/app/api/gre.py',lambda s:s.replace('return service.listar_guias(db, actor.id,','return service.listar_guias(db, 1,',1)),
  'list_tenant_filter_removed':('backend/app/services/gre5e/consulta.py',lambda s:s.replace('.where(GuiaRemision.tenant_id == actor.tenant_id))','.where(True))',1)),
  'wrapper_authorization_removed':('backend/app/services/gre.py',lambda s:s.replace("    autorizar(db, usuario_id, 'gre.ver', 'gre.preparar')\r\n    from app.services.gre5e.consulta import listar","    from app.services.gre5e.consulta import listar",1)),
  'demo_profile_check_removed':('backend/app/services/gre5e/material.py',lambda s:s.replace("if entry.get('perfil')!='DEMO_NO_PRODUCTIVO':raise ErrorConector('SOLO_PERFIL_DEMO_NO_PRODUCTIVO_EN_ESTA_FASE')","pass",1)),
  'extra_setter_in_listing':('backend/app/services/gre5e/consulta.py',lambda s:s+"\n_X=\"SELECT set_config('kardex.gre5e_tenant','1',true)\"\n"),
 }
 out={}
 for name,(rel,mutate) in cases.items():
  with tempfile.TemporaryDirectory(prefix='kardex-gre-guias-nc-') as d:
   tree=Path(d);shutil.copytree(ROOT/'backend',tree/'backend',ignore=shutil.ignore_patterns('.venv','storage','__pycache__','.pytest_cache','.env*','uploads','*.log'))
   shutil.copytree(ROOT/'.kardex-ai/tools',tree/'.kardex-ai/tools',ignore=shutil.ignore_patterns('__pycache__'))
   p=tree/rel;txt=p.read_bytes().decode('utf-8');new=mutate(txt);assert new!=txt,name;p.write_bytes(new.encode('utf-8'))
   try:validate(tree);out[name]=False
   except AssertionError:out[name]=True
 return out

if __name__=='__main__':
 res=validate()['gre_guias_successor']
 if '--negative-controls' in sys.argv:res['negative_controls']=negative_controls();res['status']='PASS' if all(res['negative_controls'].values()) else 'FAIL'
 print(json.dumps(res,indent=1))
