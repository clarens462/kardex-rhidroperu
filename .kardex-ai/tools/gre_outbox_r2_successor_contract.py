"""GRE_OUTBOX_R2_SUCCESSOR_V1: additive successor of the R2 backend boundary for the worker outbox adapter.

The historical R2 test file and proyecto_scope.py are pinned and the historical static assertion (single GUC writer,
no route reaching outbox/GUC) is executed UNCHANGED. On top of it this contract proves, statically, that the
product adapter backend/app/services/gre5e/outbox_pg.py:
  - writes no session context at all (no set_config / SET LOCAL|SESSION|ROLE / RESET / dotted GUC / kardex.*),
  - verifies the worker login instead (dedicated worker group, single scope row, no superuser/BYPASSRLS),
  - touches only the outbox tables, the worker scope table and read-only catalogs (no stock/FIFO/commercial tables),
  - imports no network/HTTP module (no transmission path) and exposes no backend-side writer (preparar/pendiente),
  - is imported by no module of backend/app and not loaded by app.main.
Negative controls mutate in-memory copies; each must be detected. Usage: python gre_outbox_r2_successor_contract.py
"""
from pathlib import Path
import ast,json,os,re,sys,hashlib,subprocess
ROOT=Path(__file__).resolve().parents[2];MANIFEST=Path(__file__).with_name('gre_outbox_r2_successor_v1.json')
sha=lambda p:hashlib.sha256(Path(p).read_bytes()).hexdigest()
FORBIDDEN_TEXT=[r'set_config',r'current_setting',r'\bSET\s+(LOCAL|SESSION|ROLE)\b',r'\bRESET\b',r'\bSET\s+[a-z_]+\.[a-z_]+',r'kardex\.',r'row_security',r'search_path']
TABLE_RE=re.compile(r'\b(?:FROM|JOIN|UPDATE|INTO)\s+([A-Za-z0-9_"{}.]+)',re.I)

def adapter_findings(source,m):
 out=[];tree=ast.parse(source)
 # Docstrings are prose, not SQL; every other string literal (including f-string templates) is inspected.
 docs={id(n.body[0].value) for n in ast.walk(tree) if isinstance(n,(ast.Module,ast.ClassDef,ast.FunctionDef)) and n.body and isinstance(n.body[0],ast.Expr) and isinstance(n.body[0].value,ast.Constant)}
 strings=[n.value for n in ast.walk(tree) if isinstance(n,ast.Constant) and isinstance(n.value,str) and id(n) not in docs]
 strings+=[''.join(v.value if isinstance(v,ast.Constant) else '{'+ast.unparse(v.value)+'}' for v in n.values) for n in ast.walk(tree) if isinstance(n,ast.JoinedStr)]
 for pattern in FORBIDDEN_TEXT:
  if any(re.search(pattern,s,re.I) for s in strings):out.append('context_write:'+pattern)
 tables={t.strip('"') for s in strings for t in TABLE_RE.findall(s)}
 if tables-set(m['allowed_tables']):out.append('tables:'+','.join(sorted(tables-set(m['allowed_tables']))))
 imports={(n.module if isinstance(n,ast.ImportFrom) else a.name).split('.')[0] if not (isinstance(n,ast.ImportFrom) and n.level) else '.'+(n.module or '')
  for n in ast.walk(tree) if isinstance(n,(ast.Import,ast.ImportFrom)) for a in (n.names if isinstance(n,ast.Import) else [None])}
 if imports-set(m['allowed_imports']):out.append('imports:'+','.join(sorted(imports-set(m['allowed_imports']))))
 classes={n.name:{f.name for f in n.body if isinstance(f,ast.FunctionDef)} for n in tree.body if isinstance(n,ast.ClassDef)}
 if set(classes)!={'OutboxTrabajadorPostgres'}:out.append('classes:'+','.join(sorted(classes)))
 methods=set().union(*classes.values()) if classes else set()
 if methods & set(m['forbidden_methods']):out.append('backend_writer:'+','.join(sorted(methods & set(m['forbidden_methods']))))
 # Every transaction entry point must verify the worker identity before yielding the connection.
 for f in (n for n in ast.walk(tree) if isinstance(n,ast.FunctionDef) and n.name in ('_tx','_read')):
  if not any(isinstance(c,ast.Call) and getattr(c.func,'attr','')=='_verificar' for c in ast.walk(f)):out.append('unverified_entry:'+f.name)
 verify=next((n for n in ast.walk(tree) if isinstance(n,ast.FunctionDef) and n.name=='_verificar'),None)
 vtext=ast.unparse(verify) if verify else ''
 for needle in ('rolsuper','rolbypassrls','current_user=session_user','gre5e_worker_scope',"pg_has_role(current_user,:w,'MEMBER')",'IDENTIDAD_TRABAJADOR_NO_AUTORIZADA','LIMITES_DE_ESPERA_NO_CONFIGURADOS'):
  if needle not in vtext:out.append('verify_missing:'+needle)
 if 'AND tenant_id=:tenant AND empresa_id=:empresa' not in source:out.append('row_filter_missing')
 for name,digest in m['semantic_sha256'].items():
  if semantic(tree,name)!=digest:out.append('semantic_drift:'+name)
 return out

def semantic(tree,name):
 f=next((n for n in ast.walk(tree) if isinstance(n,ast.FunctionDef) and n.name==name),None)
 return hashlib.sha256(ast.dump(f,include_attributes=False).encode()).hexdigest() if f else None

def importers(files):
 found=[]
 for rel,src in files.items():
  for n in ast.walk(ast.parse(src)):
   names=[a.name for a in n.names] if isinstance(n,(ast.Import,ast.ImportFrom)) else []
   mod=n.module or '' if isinstance(n,ast.ImportFrom) else ''
   if isinstance(n,(ast.Import,ast.ImportFrom)) and ('outbox_pg' in mod or any('outbox_pg' in x or x=='OutboxTrabajadorPostgres' for x in names)) and not rel.endswith('gre5e/outbox_pg.py'):found.append(rel)
 return sorted(set(found))

def app_sources():
 base=ROOT/'backend/app';return {p.relative_to(base.parent).as_posix():p.read_text(encoding='utf-8') for p in base.rglob('*.py')}

def historical_r2():
 env={**os.environ,'DATABASE_URL':'postgresql+psycopg://invalid@127.0.0.1:1/none','JWT_SECRET_KEY':'x'*64,'PYTHONDONTWRITEBYTECODE':'1'}
 test=ROOT/'.kardex-ai/diagnostics/gre-fase5f-b2b-r2-v1/test_gre_backend_boundary.py'
 p=subprocess.run([sys.executable,'-B','-m','pytest',f'{test}::test_no_route_reaches_outbox_raw_sql_or_client_context','-q','-p','no:cacheprovider'],cwd=ROOT/'backend',env=env,capture_output=True,text=True,timeout=600)
 return p.returncode,p.stdout.strip().splitlines()[-1:] if p.stdout else []

def app_main_does_not_load_adapter():
 code="import sys;import app.main;print(any(m.endswith('gre5e.outbox_pg') for m in sys.modules))"
 env={**os.environ,'DATABASE_URL':'postgresql+psycopg://invalid@127.0.0.1:1/none','JWT_SECRET_KEY':'x'*64,'PYTHONDONTWRITEBYTECODE':'1'}
 p=subprocess.run([sys.executable,'-B','-c',code],cwd=ROOT/'backend',env=env,capture_output=True,text=True,timeout=300)
 return p.returncode==0 and p.stdout.strip()=='False'

def validate(*,negative_controls=True):
 m=json.loads(MANIFEST.read_text(encoding='utf-8'));r=dict(id=m['id'],checks={})
 c=r['checks']
 c['pins']={k:sha(ROOT/k)==v for k,v in m['pins'].items()}
 adapter=(ROOT/m['adapter']).read_text(encoding='utf-8')
 c['adapter_findings']=adapter_findings(adapter,m)
 c['adapter_sha_registered']=sha(ROOT/m['adapter'])==m['adapter_sha256']
 files=app_sources();c['importers']=importers(files)
 c['setters_only_proyecto_scope']=sorted(k for k,v in files.items() if 'set_config' in v)==['app/services/proyecto_scope.py']
 c['app_main_does_not_load_adapter']=app_main_does_not_load_adapter()
 rc,tail=historical_r2();c['historical_r2_static']=dict(exit=rc,tail=tail)
 ok=all(c['pins'].values()) and not c['adapter_findings'] and c['adapter_sha_registered'] and not c['importers'] and c['setters_only_proyecto_scope'] and c['app_main_does_not_load_adapter'] and rc==0
 if negative_controls:
  muts={'set_config_injected':("with self.engine.begin() as c:self._verificar(c,i);yield c","with self.engine.begin() as c:c.execute(text(\"SELECT set_config('kardex.gre5e_tenant','1',true)\"));yield c"),
   'set_local_injected':("self._verificar(c,i);yield c","c.exec_driver_sql('SET LOCAL kardex.gre5e_tenant = 1');yield c"),
   'identity_check_removed':("if not who[0] or who[1] or who[2] or not who[3] or not who[4] or who[5]:raise ErrorConector('IDENTIDAD_TRABAJADOR_NO_AUTORIZADA')","pass"),
   'tenant_filter_removed':(' AND tenant_id=:tenant AND empresa_id=:empresa',''),
   'stock_table_touched':("SELECT tenant_id,empresa_id FROM public.gre5e_worker_scope","SELECT tenant_id,empresa_id FROM public.gre5e_worker_scope JOIN stock_almacen s ON true"),
   'http_client_imported':('import json,re,uuid,hashlib','import json,re,uuid,hashlib,urllib.request'),
   'backend_writer_added':(' def obtener(self,i,envio):',' def preparar(self,i,paquete,operacion):return None\n def obtener(self,i,envio):')}
  nc={}
  for name,(a,b) in muts.items():
   assert adapter.count(a)>=1,name;nc[name]=bool(adapter_findings(adapter.replace(a,b,1),m))
  route=dict(files);route['app/api/gre.py']+='\nfrom app.services.gre5e.outbox_pg import OutboxTrabajadorPostgres\n';nc['route_imports_adapter']=bool(importers(route))
  r['negative_controls']=nc;ok=ok and all(nc.values())
 r['status']='PASS' if ok else 'FAIL';return r

if __name__=='__main__':
 res=validate();print(json.dumps(res,indent=1));sys.exit(0 if res['status']=='PASS' else 1)
