"""AUTHORIZATION_GATE_V6 (owner approval 2026-10-31): registers GRE_OFFICIAL_PERSISTENCE_SUCCESSOR_V1.

Usage:
  backend/.venv/Scripts/python.exe .kardex-ai/tools/authorization_gate_v6_active.py validate-state --static-only [--negative-controls]
  backend/.venv/Scripts/python.exe .kardex-ai/tools/authorization_gate_v6_active.py register   (one time, V5 -> V6)

Nothing reviewed is edited: authorization_gate_v6.py, its contract and its manifest stay byte-identical. That
manifest pins .kardex-ai/CURRENT_AUTHORIZATION_GATE.json at its V5 bytes, so registration preserves those bytes in
authorization_gate_v5_record_20261029.json (same sha256). Same technique as AUTHORIZATION_GATE_V5's
successor_ownership: the contract's current_checks runs verbatim except ONE statement, the historical-pin loop, in
which only the record path reads the preserved V5 bytes. Every other file is read from the working tree.
Full mode stays with the authorized operator (certified DB); this entry point opens no database.
"""
import argparse, ast, hashlib, json, runpy, sys
from datetime import datetime, timezone, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TOOLS = Path(__file__).parent
VERSION = 'AUTHORIZATION_GATE_V6'
RECORD_NAME = '.kardex-ai/CURRENT_AUTHORIZATION_GATE.json'
RECORD = ROOT / RECORD_NAME
V5_RECORD = TOOLS / 'authorization_gate_v5_record_20261029.json'
V5_RECORD_SHA = 'ec9fe05aac6de0bd32cd172f63e993e13e7b6a9980c27d093c3832c45b26fa07'
CONTRACT = '.kardex-ai/tools/gre_official_persistence_successor_v1_contract.py'
PINS = (
    '.kardex-ai/tools/authorization_gate_v6.py', CONTRACT, '.kardex-ai/tools/gre_official_persistence_successor_v1.json',
    '.kardex-ai/tools/authorization_gate_v5.py', '.kardex-ai/tools/authorization_gate_v4.py',
    '.kardex-ai/tools/authorization_gate_v3.py', '.kardex-ai/tools/authorization_gate_v2.py',
    '.kardex-ai/tools/authorization_gate_v5_record_20261029.json',
)
SUPERSEDED = (
    "for name, digest in m['historical_pins'].items():\n"
    "    assert sha((root / name).read_bytes()) == digest, 'HISTORICAL_PIN_CHANGED: ' + name",
    "for name, digest in m['historical_pins'].items():\n"
    "    assert sha(V5_RECORD_BYTES if name == RECORD_NAME else (root / name).read_bytes()) == digest, 'HISTORICAL_PIN_CHANGED: ' + name",
)


def sha(path): return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def v5_record_bytes():
    # Before registration the live record still is the V5 record; afterwards only the preserved copy is.
    source = V5_RECORD if V5_RECORD.exists() else RECORD
    data = source.read_bytes()
    assert hashlib.sha256(data).hexdigest() == V5_RECORD_SHA, 'GATE_V6_V5_RECORD_CHANGED'
    return data


def successor_contract():
    """The unchanged contract with current_checks compiled into its own namespace, one statement superseded."""
    contract = runpy.run_path(str(ROOT / CONTRACT))
    namespace = contract['validate'].__globals__
    fn = next(n for n in ast.parse((ROOT / CONTRACT).read_text(encoding='utf-8')).body
              if isinstance(n, ast.FunctionDef) and n.name == 'current_checks')
    hits = 0
    for index, node in enumerate(fn.body):
        if ast.unparse(node) == SUPERSEDED[0]:
            fn.body[index] = ast.parse(SUPERSEDED[1]).body[0]; hits += 1
    assert hits == 1, 'GATE_V6_HISTORICAL_PIN_ANCHOR_CHANGED'
    namespace.update(V5_RECORD_BYTES=v5_record_bytes(), RECORD_NAME=RECORD_NAME)
    exec(compile(ast.fix_missing_locations(ast.Module(body=[fn], type_ignores=[])), CONTRACT + '#' + VERSION, 'exec'), namespace)
    return namespace


def run_contract(negative):
    contract = successor_contract()
    result = contract['validate']()
    if negative: result['negative_controls'] = contract['negative_controls']()
    return result


def check_record():
    record = json.loads(RECORD.read_text(encoding='utf-8'))
    assert record['version'] == VERSION, 'GATE_V6_RECORD_VERSION_MISMATCH'
    assert sha(V5_RECORD) == V5_RECORD_SHA, 'GATE_V6_V5_RECORD_CHANGED'
    assert set(PINS) <= set(record['successor_pins']), 'GATE_V6_PIN_SET_REDUCED'
    for name, digest in record['successor_pins'].items():
        assert sha(ROOT / name) == digest, 'GATE_V6_PINNED_FILE_CHANGED: ' + name


def static_only(negative):
    check_record()
    result = run_contract(negative)
    assert result['status'] == 'PASS'
    return dict(result, gate=VERSION, full_gate='PENDING (authorized operator, certified DB)')


def register():
    """V5 -> V6. Refuses unless the record is exactly the reviewed V5 bytes and the successor passes with its controls."""
    assert sha(RECORD) == V5_RECORD_SHA, 'GATE_V6_REGISTER_REQUIRES_EXACT_V5_RECORD'
    assert not V5_RECORD.exists() or sha(V5_RECORD) == V5_RECORD_SHA, 'GATE_V6_V5_RECORD_CONFLICT'
    live = run_contract(True)
    assert live['status'] == 'PASS' and all(live['negative_controls'].values()), 'GATE_V6_SUCCESSOR_NOT_PASS'
    v5 = RECORD.read_bytes()
    if not V5_RECORD.exists(): V5_RECORD.write_bytes(v5)
    old = json.loads(v5)
    record = dict(
        version=VERSION, registered=datetime.now(timezone(timedelta(hours=-5))).isoformat(timespec='seconds'),
        approval='Owner 2026-10-31 (V1 comercial web + GRE): register GRE_OFFICIAL_PERSISTENCE_SUCCESSOR_V1 after static, reconstructed chain, 5 negative controls, CDR guard, context writers, inventories and integrity',
        entrypoint='backend/.venv/Scripts/python.exe .kardex-ai/tools/authorization_gate_v6_active.py validate-state --static-only [--negative-controls]',
        supersedes_entrypoint=old['entrypoint'],
        chain=old['chain'] + ['GRE_OFFICIAL_PERSISTENCE_SUCCESSOR_V1 (HTTP 221->222, GET /api/gre/guias/{id}/envio/cdr SERVICE_GUARDED; permission routes 152; context writers unchanged; V5 inventory chain + GRE_OUTBOX_R2_SUCCESSOR_V3 unchanged on the reconstructed predecessor)'],
        inventories=dict(old['inventories'], gre_official_persistence='HTTP routes 222 (1 new SERVICE_GUARDED read-only route); permission routes 152'),
        successor_pins={name: sha(ROOT / name) for name in PINS + ('.kardex-ai/tools/authorization_gate_v6_active.py',)},
        related_successors=old['related_successors'],
        negative_controls=dict(gre_official_persistence=sorted(live['negative_controls']), previous=old['negative_controls']),
        known_environment_limit=old['known_environment_limit'],
        history=old['history'] + [dict(version=old['version'], registered=old['registered'], entrypoint=old['entrypoint'],
            record_snapshot='.kardex-ai/tools/authorization_gate_v5_record_20261029.json', record_sha256=V5_RECORD_SHA,
            status_on_new_tree='expected FAIL (GATE_V5_RECORD_VERSION_MISMATCH; its chain also pins api/gre.py)')],
        full_mode='PENDING (authorized operator, certified DB; not run)',
    )
    RECORD.write_text(json.dumps(record, indent=1, ensure_ascii=False) + '\n', encoding='utf-8')
    check_record()
    return dict(status='REGISTERED', gate=VERSION, record_sha256=sha(RECORD), v5_record_sha256=V5_RECORD_SHA, successor=live)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command', choices=['validate-state', 'register'])
    parser.add_argument('--static-only', action='store_true')
    parser.add_argument('--negative-controls', action='store_true')
    args = parser.parse_args()
    if args.command == 'validate-state' and not args.static_only:
        print(json.dumps(dict(status='BLOCKED', gate=VERSION, reason='FULL_GATE_PENDING_AUTHORIZED_OPERATOR', database_connections=0)))
        sys.exit(78)
    try:
        print(json.dumps(register() if args.command == 'register' else static_only(args.negative_controls), indent=2, default=str))
    except AssertionError as error:
        print(json.dumps(dict(status='FAIL', gate=VERSION, error=str(error)))); sys.exit(1)
