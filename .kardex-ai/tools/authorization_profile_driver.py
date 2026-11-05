"""Additive explicit data-profile entry point; the historical driver and default behavior remain intact."""
import argparse,hashlib,json,os,runpy,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
def main():
 ap=argparse.ArgumentParser(description=__doc__)
 ap.add_argument('command',choices=['validate-state'])
 ap.add_argument('--profile',required=True)
 args=ap.parse_args()
 registry=json.loads((ROOT/'.kardex-ai/tools/authorization_data_profiles_v1.json').read_text())
 if args.profile not in registry['profiles']:raise RuntimeError('UNKNOWN_DATA_PROFILE')
 entry=registry['profiles'][args.profile]
 for key in ('validator','manifest'):
  if key in entry:
   p=ROOT/entry[key]
   assert hashlib.sha256(p.read_bytes()).hexdigest()==entry[key+'_sha256'],'PROFILE_REGISTRATION_CHANGED'
 os.chdir(ROOT/'backend');sys.path.insert(0,str(ROOT/'backend'))
 if args.profile=='HISTORICAL_MT12':
  return runpy.run_path(str(ROOT/entry['validator']))['validate_state']()
 return runpy.run_path(str(ROOT/entry['validator']))['validate'](args.profile)
if __name__=='__main__':
 try:print(json.dumps(main()))
 except Exception as ex:print(json.dumps(dict(status='FAIL',error=str(ex))));sys.exit(1)
