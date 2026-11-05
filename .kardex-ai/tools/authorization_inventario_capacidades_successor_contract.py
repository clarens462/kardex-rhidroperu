"""INVENTARIO_CAPACIDADES_SUCCESSOR_V1: one read-only AUTHENTICATED_SELF route GET /api/inventarios-fisicos/capacidades.

Owner approval 2026-10-29 (UAT: UI must reflect effective permissions; backend authorization unchanged). Same technique
as GRE_GUIAS_SUCCESSOR_V1 (helpers reused): exact reverse steps rebuild the GRE_GUIAS_SUCCESSOR_V1 tree, where that
UNCHANGED contract (and through it the whole frozen chain) must PASS; the current tree must keep context writes
centralized and classify with the frozen route registry extended in memory only by the reviewed routes of all successors.
The new route must be authenticated, write nothing and only evaluate the caller's own capabilities.
Usage: python authorization_inventario_capacidades_successor_contract.py [--negative-controls]
"""
import ast,json,runpy,shutil,sys,tempfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2];TOOLS=Path(__file__).parent;CONTRACT=TOOLS/'authorization_inventario_capacidades_successor_v1.json'
BASE=runpy.run_path(str(TOOLS/'authorization_gre_backend_successor_contract.py'))
sha,semantic,reverse,functions,context_writers=BASE['sha'],BASE['semantic'],BASE['reverse'],BASE['functions'],BASE['context_writers']

def validate(root=ROOT):
 m=json.loads(CONTRACT.read_text(encoding='utf-8'))
 for name,digest in m['predecessor']['pins'].items():assert sha((ROOT/name).read_bytes())==digest,'PREDECESSOR_CHANGED: '+name
 state={}
 for name,entry in m['files'].items():
  data=(root/name).read_bytes();assert sha(data)==entry['current_sha256'],'INV_CAPS_CONTROL_CHANGED: '+name
  state[name]=reverse(data,entry['reverse']);assert sha(state[name])==entry['predecessor_sha256'],'INV_CAPS_PREDECESSOR_MISMATCH: '+name
 predecessor=runpy.run_path(str(ROOT/m['predecessor']['validator']))
 with tempfile.TemporaryDirectory(prefix='kardex-inv-caps-successor-') as d:
  projected=Path(d)
  shutil.copytree(root/'backend',projected/'backend',ignore=shutil.ignore_patterns('.venv','storage','__pycache__','.pytest_cache','.env*','uploads','*.log'))
  shutil.copytree(root/'.kardex-ai/tools',projected/'.kardex-ai/tools',ignore=shutil.ignore_patterns('__pycache__'))
  for name,data in state.items():(projected/name).write_bytes(data)
  historical=predecessor['validate'](projected)  # unchanged GRE_GUIAS_SUCCESSOR_V1 on its exact predecessor tree
 prev=historical['gre_guias_successor'];assert prev['status']=='PASS','PREDECESSOR_NOT_PASS'
 writers=context_writers(root);assert sorted(writers)==['backend/app/services/proyecto_scope.py'],'UNAUTHORIZED_CONTEXT_WRITER: '+','.join(sorted(writers))
 for row in m['reviewed_nodes']:
  nodes=functions(root/row['file']);assert row['name'] in nodes and semantic(nodes[row['name']])==row['semantic_sha256'],'REVIEWED_NODE_CHANGED: '+row['file']+':'+row['name']
 route=functions(root/'backend/app/api/inventarios_fisicos.py')['capacidades_inventario'];src=ast.unparse(route)
 assert 'tiene_permiso(db, usuario,' in src and not any(w in src for w in ('.add(','.commit(','.execute(','.delete(','set_config')),'ROUTE_NOT_READ_ONLY_SELF'
 coverage=runpy.run_path(str(TOOLS/'authorization_route_coverage.py'))
 registry=json.loads(coverage['REGISTRY'].read_text(encoding='utf-8'))
 service_ext={}
 for manifest in m['predecessor']['route_extension_manifests']:service_ext.update(json.loads((ROOT/manifest).read_text(encoding='utf-8'))['route_registry_extension'])
 assert not set(m['authenticated_self_extension'])&(set(registry['authenticated_self'])|set(registry['service_guarded'])|set(service_ext)),'EXTENSION_OVERLAP'
 extended=dict(registry,service_guarded={**registry['service_guarded'],**{k:dict(sha256=v) for k,v in service_ext.items()}},
  authenticated_self={**registry['authenticated_self'],**{k:dict(sha256=v) for k,v in m['authenticated_self_extension'].items()}})
 classes,failures=coverage['classify'](root,extended)
 assert not failures,'ROUTE_COVERAGE_FAIL: '+'; '.join(failures[:5])
 assert len(classes)==prev['current_http_routes']+len(m['authenticated_self_extension']),'ROUTE_DELTA_NOT_EXACT'
 assert all(classes.get(k)=='AUTHENTICATED_SELF' for k in m['authenticated_self_extension']),'NEW_ROUTE_NOT_AUTHENTICATED_SELF'
 summary=dict(status='PASS',id=m['id'],predecessor=m['predecessor']['id'],predecessor_status=prev['status'],predecessor_http_routes=prev['current_http_routes'],
  current_http_routes=len(classes),authorized_routes=len(m['authenticated_self_extension']),permission_routes=prev['permission_routes'],
  official_gate=m['registration']['status'],scope='STATIC_SUCCESSOR_NOT_GLOBAL')
 return dict(historical,inventario_capacidades_successor=summary)

def negative_controls():
 rel='backend/app/api/inventarios_fisicos.py'
 cases={
  'route_unauthenticated':lambda s:s.replace('    usuario: Usuario = Depends(obtener_usuario_actual),\r\n):\r\n    """Effective capabilities','    usuario: Usuario = None,\r\n):\r\n    """Effective capabilities',1),
  'route_writes':lambda s:s.replace('    from app.services.permission import contexto_permiso_catalogo, tiene_permiso\r\n','    from app.services.permission import contexto_permiso_catalogo, tiene_permiso\r\n    db.commit()\r\n',1),
  'existing_inventory_guard_weakened':lambda s:s.replace('requerir_permiso(\r\n            "inventarios_fisicos.ver"\r\n        )','requerir_permiso(\r\n            "inventarios_fisicos.ver2"\r\n        )',1),
  'extra_unreviewed_route':lambda s:s+'\r\n\r\n@router.get("/extra")\r\ndef extra(usuario: Usuario = Depends(obtener_usuario_actual)):\r\n    return {}\r\n',
 }
 out={}
 for name,mutate in cases.items():
  with tempfile.TemporaryDirectory(prefix='kardex-inv-caps-nc-') as d:
   tree=Path(d);shutil.copytree(ROOT/'backend',tree/'backend',ignore=shutil.ignore_patterns('.venv','storage','__pycache__','.pytest_cache','.env*','uploads','*.log'))
   shutil.copytree(ROOT/'.kardex-ai/tools',tree/'.kardex-ai/tools',ignore=shutil.ignore_patterns('__pycache__'))
   p=tree/rel;txt=p.read_bytes().decode('utf-8');new=mutate(txt);assert new!=txt,name;p.write_bytes(new.encode('utf-8'))
   try:validate(tree);out[name]=False
   except AssertionError:out[name]=True
 return out

if __name__=='__main__':
 res=validate()['inventario_capacidades_successor']
 if '--negative-controls' in sys.argv:res['negative_controls']=negative_controls();res['status']='PASS' if all(res['negative_controls'].values()) else 'FAIL'
 print(json.dumps(res,indent=1))
