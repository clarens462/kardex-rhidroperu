"""MT12-CLEAN-V1: explicit, provenance-bound clean-dataset certificate. Never replaces historical MT-12."""
import hashlib,json,os,subprocess,sys,xml.etree.ElementTree as ET
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
MANIFEST=ROOT/'.kardex-ai/tools/mt12_clean_v1.json'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def require(condition,message):
 if not condition:raise RuntimeError(message)
def read(p):return json.loads(p.read_text(encoding='utf-8'))
def verify_identity(actual,expected):
 require(set(actual)==set(expected),'IDENTITY_FIELDS_CHANGED')
 require(actual==expected,'CLEAN_SOURCE_IDENTITY_MISMATCH')
 require(actual['database']=='kardex_rhidroperu_clean_v1' and actual['port']==5432,'UNKNOWN_DATA_PROFILE')
def verify_restored_profile(profile,source,target,content_sha256):
 require(profile=='MT12-CLEAN-V1','UNKNOWN_DATA_PROFILE')
 manifest=read(MANIFEST)
 verify_identity(source['source'],manifest['source_identity'])
 require(sha(ROOT/source['creation_receipt'])==source['creation_receipt_sha256'],'CLEAN_CREATION_LINEAGE_CHANGED')
 require(sha(Path(source['dump']))==source['dump_sha256'],'CLEAN_DUMP_CHANGED')
 require(content_sha256==source['content_sha256'],'RESTORE_NOT_IDENTICAL_TO_CERTIFIED_SOURCE')
 cluster=read(ROOT/'.kardex-ai/diagnostics/gre-fase5b-v1/ruc-option2/REUSED_CLUSTER.json')
 require(target['server']==cluster['server'] and target['port']==cluster['port'],'UNKNOWN_RESTORED_CLUSTER')
 require(target['database']=='mt12_clean_fixture' and target['oid']>0,'UNKNOWN_RESTORED_DATABASE')
 require(Path(target['pgdata']).resolve()==Path(cluster['pgdata']).resolve(),'RESTORE_DIRECTORY_CHANGED')
 require(target['port'] not in (5432,55435) and target['revision']==source['source']['revision'],'INVALID_RESTORE_IDENTITY')
 return dict(profile=profile,origin='VERIFIED_CLEAN_SOURCE_DUMP',restoration='PASS',scope='PROVENANCE_ONLY_NOT_FULL_SECURITY_PASS')
def variant(tree,manifest):
 records={}
 for rel in manifest['product_files']:
  p=tree/rel;records[rel]=sha(p) if p.exists() else 'ABSENT'
 for name,wanted in manifest['product_variants'].items():
  if records==wanted:return name
 raise RuntimeError('UNRECOGNIZED_CODE_VARIANT')
def resolve_cases(cases,inventory):
 expected={r['key'] for r in inventory}
 require(len(expected)==len(inventory),'DUPLICATE_COLLECTED_CASE')
 keys=[]
 for case in cases:
  module=case.get('classname','').rsplit('.',1)[-1]
  name=case.get('name','')
  if module:key=module+'::'+name
  else:
   # Pytest on Windows leaves classname empty for files outside backend/rootdir.
   # Resolve ONLY an unambiguous name from the independently collected inventory.
   matches=[key for key in expected if key.split('::',1)[1]==name]
   require(len(matches)==1,'AMBIGUOUS_OR_UNKNOWN_JUNIT_CASE')
   key=matches[0]
  keys.append(key)
 require(set(keys)==expected and len(keys)==len(expected),'COLLECTED_SECURITY_CASES_NOT_ALL_EXECUTED')
 return keys
def validate(profile,tree=ROOT):
 require(profile=='MT12-CLEAN-V1','UNKNOWN_DATA_PROFILE')
 require(os.environ.get('KARDEX_DELEGATION_D1A')!='1' and not os.environ.get('KARDEX_AUTHZ_V2_MEMBERSHIPS','').strip(),'UNAPPROVED_AUTHORIZATION_MODE')
 manifest=read(MANIFEST)
 require(manifest['id']==profile and manifest['version']==1,'UNKNOWN_MANIFEST_VERSION')
 require(manifest['status']=='COMPLETE','MT12_CLEAN_INCOMPLETE')
 for rel,digest in manifest['immutable_historical_files'].items():
  require(sha(ROOT/rel)==digest,'HISTORICAL_CONTROL_CHANGED: '+rel)
 for rel,digest in manifest['evidence_hashes'].items():
  p=(ROOT/rel).resolve();require(p.is_relative_to(ROOT),'EVIDENCE_OUTSIDE_REPOSITORY')
  require(sha(p)==digest,'CLEAN_EVIDENCE_CHANGED: '+rel)
 chosen=variant(tree,manifest)
 result=read(ROOT/manifest['comparison'])
 require(result.get('status')=='PASS' and all(result['equivalence'].values()),'CLEAN_EQUIVALENCE_NOT_PROVEN')
 proof=read(ROOT/manifest['validator_tests_receipt'])
 require(proof['status']=='PASS' and proof['validator_sha256']==sha(Path(__file__))
  and proof['counts']==dict(tests=14,failures=0,errors=0,skipped=0),'VALIDATOR_NEGATIVE_TESTS_NOT_VERIFIED')
 sys.path.insert(0,str(tree/'backend'))
 from alembic.config import Config
 from alembic.script import ScriptDirectory
 alembic=Config(str(tree/'backend/alembic.ini'))
 alembic.set_main_option('script_location',str(tree/'backend/migrations'))
 require(ScriptDirectory.from_config(alembic).get_heads()==[manifest['source_identity']['revision']],'CLEAN_REVISION_NOT_CODE_HEAD')
 for label in ('baseline','candidate'):
  entry=result['variants'][label]
  require(entry['status']=='PASS' and entry['returncode']==0 and entry['original_rows_preserved'],'CLEAN_RUNTIME_FAILED')
  require(entry['tests']['tests']>=1227,'CLEAN_SECURITY_COVERAGE_REDUCED')
  require(all(entry['tests'][key]==0 for key in ('failures','errors','skipped')),'CLEAN_TESTS_NOT_ALL_EXECUTED')
  source=read(ROOT/'.kardex-ai/diagnostics/mt12-clean-v1/SOURCE.json')
  target=read(ROOT/manifest['variant_evidence'][label]['identity'])
  verify_restored_profile(profile,source,target,entry['initial_sha256'])
  require(result['variants']['baseline']['fixture_initial_sha256']==result['variants']['candidate']['fixture_initial_sha256'],'FIXTURES_DIFFER_BETWEEN_TREES')
  require(result['variants']['baseline']['fixture_final_sha256']==result['variants']['candidate']['fixture_final_sha256'],'PERSISTED_EFFECTS_DIFFER_BETWEEN_TREES')
  require(entry['source_inputs_unchanged'],'CODE_CHANGED_DURING_RUNTIME_PROOF')
  xml=ROOT/manifest['variant_evidence'][label]['xml']
  suite=ET.parse(xml).getroot().find('testsuite')
  require(suite is not None,'INVALID_TEST_REPORT')
  require({k:int(suite.get(k,0)) for k in entry['tests']}==entry['tests'],'TEST_REPORT_CHANGED')
  cases=list(suite.iter('testcase'))
  inventory=read(ROOT/manifest['runtime_inventory'])
  keys=resolve_cases(cases,inventory)
  require(sum('matrix' in k.split('::',1)[1] and 'permission_route_batch' in k.split('::',1)[0] for k in keys)==786,'SIX_ROLE_MATRIX_COVERAGE_CHANGED')
  require(sum(k.split('::',1)[0].startswith('test_multi_tenant_') or k.split('::',1)[0] in ('test_mt12_clean_warehouse','test_clean_internal_files') for k in keys)==438,'MT12_RUNTIME_COVERAGE_CHANGED')
  docs=ROOT/manifest['variant_evidence'][label]['documents']
  entries=[json.loads(line) for line in docs.read_text().splitlines() if line.strip()]
  require({v['side'] for v in entries}=={'A','B'} and all(v['denials_without_effects'] for v in entries),'DOCUMENT_GUARANTEE_INCOMPLETE')
  require(all(isinstance(v['document_id'],int) and isinstance(v['movement_id'],int) for v in entries),'MISSING_CREATED_IDENTIFIERS')
 expected_sources=read(ROOT/manifest['variant_evidence'][chosen]['app_sources'])
 actual_sources={p.relative_to(tree).as_posix():sha(p) for p in sorted((tree/'backend/app').rglob('*.py'))}
 require(actual_sources==expected_sources,'CERTIFIED_APPLICATION_SOURCES_CHANGED')
 command=[sys.executable,'-B',str(tree/'.kardex-ai/tools/authorization_migration_driver.py'),'validate-state','--static-only']
 process=subprocess.run(command,cwd=tree/'backend',capture_output=True,text=True,encoding='utf-8',timeout=120)
 require(process.returncode==0,'OFFICIAL_STATIC_FAILED')
 static=json.loads(process.stdout.strip().splitlines()[-1])
 require(static['legacy_projection']=='PASS_UNCHANGED_ASSERTIONS' and static['mt12_sources']['status']=='PASS','FROZEN_SECURITY_NOT_VERIFIED')
 require(static['route_coverage']['routes']==manifest['routes'][chosen],'ROUTE_INVENTORY_CHANGED')
 # Source identity must match the registered clean creation lineage, not the absence of documents.
 sys.path.insert(0,str(tree/'backend'))
 from app.database.connection import engine
 require(engine.url.database==manifest['source_identity']['database'] and engine.url.port==5432
  and engine.url.host in ('localhost','127.0.0.1','::1'),'WRONG_RUNTIME_DATABASE')
 with engine.connect() as c:
  c.exec_driver_sql('SET TRANSACTION READ ONLY')
  actual=dict(database=c.exec_driver_sql('SELECT current_database()').scalar_one(),
   oid=c.exec_driver_sql('SELECT oid FROM pg_database WHERE datname=current_database()').scalar_one(),
   server=c.exec_driver_sql('SELECT system_identifier::text FROM pg_control_system()').scalar_one(),
   port=c.exec_driver_sql('SELECT inet_server_port()').scalar_one(),
   revision=c.exec_driver_sql('SELECT version_num FROM alembic_version').scalar_one())
  verify_identity(actual,manifest['source_identity'])
  c.exec_driver_sql("SET LOCAL TIME ZONE 'UTC'")
  tables=c.exec_driver_sql("SELECT tablename FROM pg_tables WHERE schemaname='public' ORDER BY 1").scalars().all()
  rows={}
  for table in tables:
   require(table.replace('_','').isalnum(),'UNEXPECTED_TABLE_IDENTIFIER')
   rows[table]=list(c.exec_driver_sql('SELECT count(*),md5(coalesce(string_agg(to_jsonb(t)::text,\'|\' ORDER BY to_jsonb(t)::text),\'\')) FROM public."'+table+'" t').one())
  schema=[list(r) for r in c.exec_driver_sql("SELECT table_name,column_name,data_type,is_nullable,column_default FROM information_schema.columns WHERE table_schema='public' ORDER BY 1,2")]
  digest=hashlib.sha256(json.dumps(dict(rows=rows,schema=schema),sort_keys=True,default=str).encode()).hexdigest()
  require(digest==manifest['source_content_sha256'],'CLEAN_CERTIFIED_SNAPSHOT_CHANGED')
  c.rollback()
 return dict(status='PASS',profile=profile,version=1,code_variant=chosen,scope='CLEAN_DATA_PROFILE_CERTIFICATION',
  historical_mt12=result['historical_on_historical'],historical_on_clean=result['historical_on_clean'],
  baseline='PASS',candidate='PASS',security_equivalence='PASS',routes=static['route_coverage']['routes'])
