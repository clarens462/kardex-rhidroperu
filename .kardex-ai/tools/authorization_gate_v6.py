"""Clone-authorized GRE persistence successor gate; V5 history remains immutable.

No registration or deployment approval is implied. Full gate requires separate
certified-database authorization; this entry point never opens a shared DB.
"""
import argparse, json, runpy
from pathlib import Path


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command',choices=['validate-state'])
    parser.add_argument('--static-only',action='store_true')
    parser.add_argument('--negative-controls',action='store_true')
    args=parser.parse_args()
    if not args.static_only:
        print(json.dumps(dict(status='BLOCKED',reason='CERTIFIED_DB_FULL_GATE_NOT_AUTHORIZED',database_connections=0)))
        return 78
    contract=runpy.run_path(str(Path(__file__).with_name('gre_official_persistence_successor_v1_contract.py')))
    result=contract['validate']()
    if args.negative_controls:result['negative_controls']=contract['negative_controls']()
    print(json.dumps(dict(result,gate='AUTHORIZATION_GATE_V6_CANDIDATE'),indent=2))
    return 0


if __name__=='__main__':raise SystemExit(main())
