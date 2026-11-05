"""Local, conservative diagnostics maintenance. Audit is default; deletion requires a saved dry run.

python diagnostics_cleanup.py [--simulate | --delete] [--review FILE] [--plan FILE]
Never follows reparse points, deletes pinned artifacts, stops servers, or changes PostgreSQL files individually.
Non-cache trees require explicit per-directory review plus live stopped-cluster checks.
"""
import argparse,bisect,datetime,hashlib,json,os,re,shutil,stat,subprocess,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
BASE=ROOT/'.kardex-ai/diagnostics'
OUT=BASE/'disk-maintenance-v1'
RECENT={'gre-fase5-v1','gre-fase5b-v1','mt12-clean-v1','empresas-ux-v1'}
PROTECTED_PARTS={'backup','backups','before','recovery','rollback','promotion','contracts','sunat','graphify-out','storage','disk-maintenance-v1'}
CACHES={'__pycache__','.pytest_cache','.mypy_cache','.ruff_cache','.vite','.vite-cache','.vite-browser','.vite-preview',
 'Cache','Code Cache','GPUCache','ShaderCache','GrShaderCache','DawnGraphiteCache','DawnWebGPUCache','CacheStorage','component_crx_cache'}
SKIP_METADATA={'node_modules','.venv','deps','.git','graphify-out','Default','Cache','Code Cache','__pycache__'}
TEXT_EXT={'.py','.ps1','.mjs','.js','.ts','.tsx','.json','.md','.yaml','.yml','.toml','.sha256','.sha256sum'}
PG=Path('C:/Program Files/PostgreSQL/18/bin')
FORBIDDEN_IDS={'7682207319030035216','7699917516987747280'}

def save(p,data):
 p=output_path(p)
 p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(data,indent=1,ensure_ascii=False),encoding='utf-8')
def output_path(p):
 p=Path(os.path.abspath(p));p.relative_to(OUT)
 if p==OUT:raise ValueError('A manifest must be a file inside the maintenance directory')
 for q in [ROOT,ROOT/'.kardex-ai',BASE,OUT,*reversed(p.relative_to(OUT).parents)]:
  if not q.is_absolute():continue
  try:
   if is_link(q.lstat()):raise ValueError('Reparse point in output path')
  except FileNotFoundError:pass
 current=OUT
 for part in p.relative_to(OUT).parts:
  current=current/part
  try:
   if is_link(current.lstat()):raise ValueError('Reparse point in output path')
  except FileNotFoundError:pass
 return p
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def is_link(s):return stat.S_ISLNK(s.st_mode) or bool(getattr(s,'st_file_attributes',0)&0x400)
def safe(path):
 """Reject every junction/symlink ancestor before resolving the final absolute target."""
 p=Path(os.path.abspath(path));p.relative_to(BASE)
 if p==BASE:raise ValueError('Refuse diagnostics root')
 if is_link(BASE.lstat()):raise ValueError('Diagnostics root is a reparse point')
 current=BASE
 for part in p.relative_to(BASE).parts:
  current=current/part
  if is_link(current.lstat()):raise ValueError('Reparse point: '+str(current))
 if not p.resolve().is_relative_to(BASE.resolve()):raise ValueError('Outside diagnostics')
 return p
def protected(p,cache=False):
 parts=p.relative_to(BASE).parts
 if any(x.lower() in PROTECTED_PARTS or any(word in x.lower() for word in ('backup','recovery','rollback','restore')) for x in parts):return True
 return parts[0] in RECENT and not cache
def cache_context(p):
 """Browser cache names require a real profile marker; never prune inside PGDATA."""
 browser=False
 for parent in p.parents:
  if not parent.is_relative_to(BASE):break
  if os.path.lexists(parent/'PG_VERSION'):return False
  try:
   marker=(parent/'Local State').lstat()
   if stat.S_ISREG(marker.st_mode) and not is_link(marker):browser=True
  except FileNotFoundError:pass
 return p.name in {'__pycache__','.pytest_cache','.mypy_cache','.ruff_cache','.vite','.vite-cache','.vite-browser','.vite-preview'} or (p.name in CACHES and browser)
def cluster_roots(sizes,version_directories):
 # Each PostgreSQL database also contains PG_VERSION. Only a cluster root has
 # its own ordinary global/pg_control; database subdirectories are never targets.
 roots=[]
 for rel in version_directories:
  if rel+'/global' not in sizes:continue
  try:
   control=(BASE/rel/'global/pg_control').lstat()
   if stat.S_ISREG(control.st_mode) and not is_link(control):roots.append(rel)
  except OSError:pass
 return roots
def walk_sizes():
 sizes={};links=[];errors=[];clusters=[];files=0
 def walk(p):
  nonlocal files
  total=0
  try:
   with os.scandir(p) as items:
    for e in items:
     try:
      s=e.stat(follow_symlinks=False)
      if is_link(s):links.append(Path(e.path).relative_to(BASE).as_posix());continue
      if stat.S_ISDIR(s.st_mode):total+=walk(Path(e.path))
      else:
       total+=s.st_size;files+=1
       if e.name=='PG_VERSION':clusters.append(p.relative_to(BASE).as_posix())
     except OSError as ex:errors.append([str(Path(e.path).relative_to(BASE)),str(ex)])
  except OSError as ex:errors.append([str(p.relative_to(BASE)),str(ex)])
  sizes[p.relative_to(BASE).as_posix()]=total;return total
 total=walk(BASE)
 return dict(free_bytes=shutil.disk_usage(ROOT).free,diagnostics_bytes=total,files=files,
  top20=sorted([dict(path=p,bytes=n) for p,n in sizes.items() if '/' not in p and p!='.'],key=lambda v:-v['bytes'])[:20],
  excluded_links=links,errors=errors,clusters_found=cluster_roots(sizes,clusters)),sizes
def metadata():
 """Retain code/checkpoints/checksums; identify path pins and external runtime references."""
 docs={};pins=set();inputs={}
 roots=[ROOT/'.kardex-ai',ROOT/'backend/tests',ROOT/'scripts']
 def scan(p):
  if p==OUT:return
  try:
   with os.scandir(p) as items:
    for e in items:
     try:
      s=e.stat(follow_symlinks=False);q=Path(e.path)
      if is_link(s):continue
      if stat.S_ISDIR(s.st_mode):
       if e.name not in SKIP_METADATA and not os.path.lexists(q/'PG_VERSION') and not os.path.lexists(q/'Local State'):scan(q)
      elif (q.suffix.lower() in TEXT_EXT or re.search(r'(sha256sums|checksums|manifest\.txt)$',e.name,re.I)) and s.st_size<4_000_000:
       raw=q.read_bytes();content=raw.decode('utf-8-sig',errors='replace');rel=q.relative_to(ROOT).as_posix()
       docs[rel]=content.lower().replace('\\','/');inputs[rel]=hashlib.sha256(raw).hexdigest()
       if q.suffix.lower()=='.json':
        try:extract_pins(json.loads(content),q)
        except (ValueError,TypeError):
         if re.search(r'[a-fA-F0-9]{64}',content):pins.add(q.parent if q.parent.is_relative_to(BASE) else BASE)
       elif q.suffix.lower() in {'.sha256','.sha256sum'} or re.search(r'(sha256sums|checksums|manifest\.txt)$',e.name,re.I):
        for line in content.splitlines():
         match=re.match(r'\s*[a-fA-F0-9]{64}\s+\*?(.+?)\s*$',line)
         if match:paths(match[1],q,True)
     except OSError:continue
  except OSError:pass
 def paths(value,source,bare=False):
  if not isinstance(value,str) or not value or len(value)>1000 or (not bare and not ('/' in value or '\\' in value or '.' in value)):return
  normalized=value.replace('\\','/');v=Path(normalized)
  options=[v] if v.is_absolute() else [ROOT/v,BASE/v,source.parent/v]
  try:
   phase=source.relative_to(BASE).parts[0];options.append(BASE/phase/v)
  except ValueError:pass
  for option in options:
   try:
    # Conservative lexical pins need no existence checks. Never probe network,
    # external drives, or junction targets from untrusted metadata strings.
    local=Path(os.path.abspath(option));local.relative_to(BASE)
    if local==BASE:continue
    pins.add(local)
   except OSError:pass
   except ValueError:pass
 def extract_pins(obj,source):
  if isinstance(obj,dict):
   hashed=any(isinstance(v,str) and re.fullmatch('[a-fA-F0-9]{64}',v) for v in obj.values())
   for k,v in obj.items():
    if isinstance(v,str) and re.fullmatch('[a-fA-F0-9]{64}',v):paths(k,source,True)
    if hashed:
     if isinstance(v,str):paths(v,source,k in {'path','file','filename','folder','directory','root','workspace','out','source'})
     if isinstance(v,list):
      for entry in v:paths(entry,source)
    if isinstance(v,(dict,list)):extract_pins(v,source)
  elif isinstance(obj,list):
   for entry in obj:extract_pins(entry,source)
 for directory in roots:
  if directory.exists():scan(directory)
 return docs,pins,hashlib.sha256(json.dumps(inputs,sort_keys=True).encode()).hexdigest()
def processes():
 command="@(Get-CimInstance Win32_Process | Select-Object ProcessId,Name,CommandLine) | ConvertTo-Json -Compress"
 p=subprocess.run(['powershell','-NoProfile','-Command',command],capture_output=True,text=True,timeout=45)
 if p.returncode:raise RuntimeError('Process activity unknown; no deletion allowed')
 return json.loads(p.stdout)
def in_use(p,procs,cache=False):
 text=str(p).lower().replace('\\','/')
 phase=str(BASE/p.relative_to(BASE).parts[0]).lower().replace('\\','/')
 for proc in procs:
  cmd=proc.get('CommandLine');name=proc['Name'].lower()
  if not cmd and name in {'chrome.exe','chromium.exe','msedge.exe','msedgewebview2.exe','python.exe','pytest.exe'}:return True
  if cmd:
   cmd=cmd.lower().replace('\\','/')
   if text in cmd or phase in cmd:return True
   if ('-m pytest' in cmd or name=='pytest.exe') and str(BASE).lower().replace('\\','/') not in cmd:return True
   if cache:
    # A browser owns all children of its user-data-dir, not just literal cache paths.
    m=re.search(r'--user-data-dir(?:=|\s+)["\']?([^"\r\n]+?)(?:["\']|\s+--|$)',cmd)
    if m and text.startswith(m[1].rstrip(' /')):return True
 return False
def cluster_check(p):
 if (p/'postmaster.pid').exists():raise ValueError('postmaster.pid present: active or unknown')
 if not (p/'PG_VERSION').is_file() or not (p/'global/pg_control').is_file():raise ValueError('Not a complete identified cluster')
 env={**os.environ,'LC_ALL':'C','LANG':'C'}
 info=subprocess.run([str(PG/'pg_controldata.exe'),'-D',str(p)],capture_output=True,text=True,timeout=10,env=env)
 status=subprocess.run([str(PG/'pg_ctl.exe'),'-D',str(p),'status'],capture_output=True,text=True,timeout=10,env=env)
 if info.returncode or status.returncode!=3:raise ValueError('PostgreSQL activity not positively stopped')
 server=re.search(r'Database system identifier:\s*(\d+)',info.stdout)
 if not server or server[1] in FORBIDDEN_IDS or not re.search(r'Database cluster state:\s*shut down\s*$',info.stdout,re.M):raise ValueError('Unapproved identity or not cleanly shut down')
 return dict(server=server[1],pg_ctl_status=status.returncode,state='shut down')
def tree_stamp(p):
 """Inspect every descendant without following links. Refuse any unreadable subtree."""
 digest=hashlib.sha256();total=0;count=0
 def walk(q):
  nonlocal total,count
  with os.scandir(q) as entries:
   for e in sorted(entries,key=lambda e:e.name):
    s=e.stat(follow_symlinks=False)
    if is_link(s):raise ValueError('Nested reparse point')
    rel=Path(e.path).relative_to(p).as_posix();digest.update(f'{rel}|{s.st_size}|{s.st_mtime_ns}|{s.st_mode}\n'.encode())
    if stat.S_ISDIR(s.st_mode):walk(Path(e.path))
    else:total+=s.st_size;count+=1
 walk(p);return dict(bytes=total,files=count,stamp=digest.hexdigest())
class PinIndex:
 def __init__(self,paths):
  self.exact={os.path.normcase(str(p)) for p in paths};self.ordered=sorted(self.exact)
 def overlaps(self,p):
  if any(os.path.normcase(str(q)) in self.exact for q in [p,*p.parents]):return True
  prefix=os.path.normcase(str(p))+os.sep;i=bisect.bisect_left(self.ordered,prefix)
  return i<len(self.ordered) and self.ordered[i].startswith(prefix)
def pin_overlap(p,pins):return (pins if isinstance(pins,PinIndex) else PinIndex(pins)).overlaps(p)
def refs(p,docs):
 token=p.parent.name.lower() if (p/'PG_VERSION').exists() else p.name.lower()
 return [rel for rel,content in docs.items() if token in content and not (ROOT/rel).is_relative_to(p)]
def remove_tree(p):
 """Python filesystem API end-to-end; exact scoped targets, no shell deletion/reparse traversal."""
 safe(p)
 with os.scandir(p) as entries:
  for e in entries:
   s=e.stat(follow_symlinks=False);q=Path(e.path)
   if is_link(s):raise ValueError('Concurrent reparse point: '+str(q))
   if stat.S_ISDIR(s.st_mode):remove_tree(q)
   else:q.unlink()
 p.rmdir()
def main():
 ap=argparse.ArgumentParser(description=__doc__);mode=ap.add_mutually_exclusive_group()
 mode.add_argument('--simulate',action='store_true');mode.add_argument('--delete',action='store_true')
 ap.add_argument('--review',type=Path,default=OUT/'CLUSTER_REVIEW.json');ap.add_argument('--plan',type=Path,default=OUT/'PLAN.json')
 ap.add_argument('--inventory',type=Path,help='Reuse a prior size inventory for planning only; every deletion target is freshly inspected')
 ap.add_argument('--postgres-only',action='store_true',help='Plan only explicitly reviewed PostgreSQL clusters')
 args=ap.parse_args()
 args.plan=output_path(args.plan);args.review=output_path(args.review)
 if args.inventory:args.inventory=output_path(args.inventory)
 OUT.mkdir(exist_ok=True)
 docs,pins,fingerprint=metadata();procs=processes()
 pinindex=PinIndex(pins)
 print(json.dumps(dict(stage='REFERENCES_CHECKED',metadata_documents=len(docs),conservative_pins=len(pins))),flush=True)
 if args.delete:
  plan=json.loads(args.plan.read_text());assert plan['root']==str(BASE.resolve()) and plan['metadata_fingerprint']==fingerprint,'Metadata changed; simulate again'
  assert plan['mode']=='SIMULATION';results=[];free=shutil.disk_usage(ROOT).free
  run_log=OUT/'deletions'/datetime.datetime.now().strftime('%Y%m%dT%H%M%S_%f.json')
  reviews=json.loads(args.review.read_text()) if args.review.exists() else {}
  for entry in plan['eligible']:
   p=BASE/entry['path'];record=dict(path=entry['path'],kind=entry['kind'],expected_bytes=entry['bytes']);attempted=False
   try:
    safe(p);cache=entry['kind']=='cache'
    if protected(p,cache) or pin_overlap(p,pinindex) or in_use(p,procs,cache):raise ValueError('Protected, pinned or in use')
    if cache and (p.name not in CACHES or not cache_context(p)):raise ValueError('Not a verified regenerable cache context')
    assert tree_stamp(p)=={k:entry[k] for k in ('bytes','files','stamp')},'Tree changed; simulate again'
    if not cache:
     if entry['kind']!='postgres':raise ValueError('Unknown deletion class')
     assert reviews.get(entry['path'])==entry['review'] and entry['review']['approved_disposable'] is True,'Review changed or missing'
     assert entry['review'].get('unique_backup') is False and entry['review'].get('needed_for_gre_continuation') is False,'Backup or continuation status unknown'
     if refs(p,docs):raise ValueError('External references appeared or were not reviewed')
     assert entry['identity']==cluster_check(p)
    attempted=True;remove_tree(p);record.update(status='DELETED',bytes=entry['bytes'])
   except (OSError,ValueError,AssertionError,subprocess.SubprocessError) as ex:
    record.update(status='PARTIAL_UNKNOWN' if attempted else 'PRESERVED',reason=str(ex))
    if attempted:
     try:
      remaining=tree_stamp(p)['bytes'] if p.exists() else 0
      removed=max(0,entry['bytes']-remaining);record.update(status='PARTIAL' if removed else 'PRESERVED',bytes=removed,remaining_bytes=remaining)
     except (OSError,ValueError):pass
   results.append(record);save(run_log,dict(start_free=free,end_free=shutil.disk_usage(ROOT).free,entries=results))
  save(OUT/'DELETIONS.json',dict(start_free=free,end_free=shutil.disk_usage(ROOT).free,archive=run_log.relative_to(OUT).as_posix(),entries=results))
  print(json.dumps(dict(deleted=sum(v['status']=='DELETED' for v in results),deleted_bytes=sum(v.get('bytes',0) for v in results),free_bytes=shutil.disk_usage(ROOT).free)));return
 if args.inventory:
  if not args.simulate:raise ValueError('Inventory reuse is allowed only for simulation')
  sizes=json.loads(args.inventory.read_text());audit=json.loads((OUT/'AUDIT_LATEST.json').read_text())
 else:
  audit,sizes=walk_sizes();save(OUT/'AUDIT_LATEST.json',audit);save(OUT/'DIRECTORY_SIZES_LATEST.json',sizes)
 pgpaths=[BASE/p for p in audit.get('clusters_found',[]) or [p for p in sizes if Path(p).name in {'pgdata','isolated-pgdata'}]]
 references={p.relative_to(BASE).as_posix():refs(p,docs) for p in pgpaths};save(OUT/'CLUSTER_REFERENCES.json',references)
 save(OUT/'PINS.json',dict(conservative_pin_count=len(pins),metadata_fingerprint=fingerprint,
  evidence='Each protected target and reason is retained in the simulation plan; raw derived path permutations are not duplicated'))
 if not args.simulate:
  print(json.dumps(dict(mode='AUDIT',free_bytes=audit['free_bytes'],diagnostics_bytes=audit['diagnostics_bytes'],clusters=len(pgpaths),pins=len(pins),errors=len(audit['errors']),top20=audit['top20'])));return
 review=json.loads(args.review.read_text()) if args.review.exists() else {}
 targets=[];held=[]
 candidates=[] if args.postgres_only else [(BASE/p,'cache',None) for p in sizes if p!='.' and Path(p).name in CACHES]
 candidates += [(BASE/p,'postgres',r) for p,r in review.items()]
 for p,kind,r in sorted(candidates,key=lambda v:len(v[0].parts)):
  if any(p.is_relative_to(BASE/e['path']) for e in targets):continue
  try:
   safe(p);cache=kind=='cache'
   if protected(p,cache):raise ValueError('Protected phase/artifact/recovery')
   if cache and not cache_context(p):raise ValueError('Unverified cache context or inside PGDATA')
   if pin_overlap(p,pinindex):raise ValueError('Mandatory hash or pinned parent/child')
   if in_use(p,procs,cache):raise ValueError('Process in use or activity unknown')
   entry=dict(path=p.relative_to(BASE).as_posix(),kind=kind)
   entry.update(tree_stamp(p))
   if not cache:
    if r.get('approved_disposable') is not True or not r.get('fixture') or not r.get('closure_evidence'):raise ValueError('Missing review/provenance/fixture')
    if r.get('unique_backup') is not False or r.get('needed_for_gre_continuation') is not False:raise ValueError('Backup or continuation status unknown')
    for rel in (r['fixture'],r['closure_evidence']):
     if not (ROOT/rel).is_file():raise ValueError('Review evidence missing')
    relevant=refs(p,docs)
    if relevant:raise ValueError('External code/metadata references remain')
    entry.update(identity=cluster_check(p),review=r)
   targets.append(entry)
  except (OSError,ValueError,subprocess.SubprocessError) as ex:held.append(dict(path=p.relative_to(BASE).as_posix(),reason=str(ex)))
 plan=dict(mode='SIMULATION',created=datetime.datetime.now().isoformat(),root=str(BASE.resolve()),metadata_fingerprint=fingerprint,
  protected_recent=sorted(RECENT),protected_parts=sorted(PROTECTED_PARTS),eligible=targets,held=held,total_bytes=sum(e['bytes'] for e in targets))
 save(args.plan,plan);print(json.dumps(dict(mode='SIMULATION',eligible=len(targets),bytes=plan['total_bytes'],held=len(held))))
if __name__=='__main__':main()
