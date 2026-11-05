"""Candidate successors of E2_C1_GUARD_V1: E2-C2A promotion and V2 slice 1. Static; no settings or DB imports.

Each successor pins current bytes and the exact reverse diff to its predecessor. The unchanged E2-C1 validator then
runs on the reconstructed predecessor tree, and the current tree is checked against the behavioural invariants and
the isolated runtime evidence recorded in each manifest. Hashes alone never pass a successor.
"""
import ast, hashlib, json, runpy, shutil, tempfile
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
TOOLS = Path(__file__).parent
CHAIN = ('authorization_e2_c2a_successor_v1.json', 'authorization_v2_slice1_successor_v1.json')
ABSENT = 'ABSENT'


def sha(data): return hashlib.sha256(data).hexdigest()


def load(name): return json.loads((TOOLS / name).read_text(encoding='utf-8'))


def reverse(data, steps):
    text = data.decode('utf-8')
    for step in steps:
        if 'replace' in step:
            new, old = step['replace']
            assert text.count(new) == 1, 'SUCCESSOR_DIFF_NOT_EXACT'
            text = text.replace(new, old)
        elif 'truncate_from' in step:
            assert text.count(step['truncate_from']) == 1, 'SUCCESSOR_DIFF_NOT_EXACT'
            text = text[:text.index(step['truncate_from'])] + step.get('keep', '')
        elif step.get('eol') == 'crlf_to_lf':
            assert '\n' not in text.replace('\r\n', ''), 'SUCCESSOR_MIXED_EOL'
            text = text.replace('\r\n', '\n')
        else:
            raise AssertionError('SUCCESSOR_UNKNOWN_STEP')
    return text.encode('utf-8')


def predecessors(root=ROOT):
    """Current bytes -> E2-C1 era bytes, verifying every intermediate pin."""
    guard = json.loads((ROOT / '.kardex-ai/CURRENT_E2_C1_GUARD.json').read_text(encoding='utf-8'))
    assert sha((TOOLS / 'authorization_e2_c1_v1.json').read_bytes()) == guard['manifest_sha256'], 'E2_C1_MANIFEST_CHANGED'
    assert sha((TOOLS / 'authorization_e2_c1_contract.py').read_bytes()) == guard['validator_sha256'], 'E2_C1_VALIDATOR_CHANGED'
    e2c1 = load('authorization_e2_c1_v1.json')
    contracts = [load(name) for name in CHAIN]
    assert contracts[0]['predecessor'] == {'id': e2c1['version'], 'manifest_sha256': guard['manifest_sha256']}, 'SUCCESSOR_CHAIN_BROKEN'
    assert contracts[1]['predecessor']['id'] == contracts[0]['id'], 'SUCCESSOR_CHAIN_BROKEN'
    assert contracts[1]['predecessor']['manifest_sha256'] == sha((TOOLS / CHAIN[0]).read_bytes()), 'SUCCESSOR_CHAIN_BROKEN'
    state = {}
    for contract in reversed(contracts):
        for name, entry in contract['files'].items():
            data = state.get(name, (root / name).read_bytes())
            assert sha(data) == entry['current_sha256'], contract['id'] + '_CONTROL_CHANGED: ' + name
            data = None if entry['predecessor_sha256'] == ABSENT else reverse(data, entry['reverse'])
            assert (ABSENT if data is None else sha(data)) == entry['predecessor_sha256'], contract['id'] + '_PREDECESSOR_MISMATCH: ' + name
            state[name] = data
    for name, digest in e2c1['current_files'].items():
        data = state.get(name, (root / name).read_bytes())
        assert data is not None and sha(data) == digest, 'E2_C1_NOT_RECONSTRUCTED: ' + name
    return contracts, state


def tree(root, name): return ast.parse((root / name).read_text(encoding='utf-8-sig'))


def calls(root, func, arg):
    return sorted(f.name for f in (root / 'backend/app/api').glob('*.py') for n in ast.walk(tree(root, f.relative_to(root)))
                  if isinstance(n, ast.Call) and getattr(n.func, 'id', getattr(n.func, 'attr', '')) == func
                  and n.args and isinstance(n.args[0], ast.Constant) and n.args[0].value == arg)


def invariants(root, contracts):
    c2a, v2 = contracts
    routes = []
    for node in tree(root, 'backend/app/api/roles_definiciones.py').body:
        for d in getattr(node, 'decorator_list', ()):
            if isinstance(d, ast.Call) and getattr(d.func, 'attr', None) and getattr(d.func.value, 'id', '') == 'router':
                routes.append([d.func.attr, ast.literal_eval(d.args[0]), node.name])
    assert sorted(routes) == sorted(load('authorization_e2_c1_v1.json')['routes'] + c2a['routes_added']), 'C2A_ROUTE_INVENTORY_CHANGED'
    permission = (root / 'backend/app/services/permission.py').read_text(encoding='utf-8')
    assert permission.count('POLITICAS_ROLES_V2 = MappingProxyType({})') == 1, 'V2_GLOBAL_REGISTRY_NOT_EMPTY'
    slice_ = tree(root, 'backend/app/services/autorizacion_v2.py')
    registry = [n for n in ast.walk(slice_) if isinstance(n, ast.Assign) and any(getattr(t, 'id', '') == 'POLITICAS' for t in n.targets)]
    assert len(registry) == 1 and [k.value for k in registry[0].value.args[0].keys] == v2['registry'], 'V2_SLICE_REGISTRY_CHANGED'
    source = (root / 'backend/app/services/autorizacion_v2.py').read_text(encoding='utf-8')
    assert v2['gate_env'] in source and 'KARDEX_DELEGATION_D1A' not in source and 'GLOBAL' not in source, 'V2_GATE_CONTRACT_CHANGED'
    for name, count in v2['dispatch_sites'].items():
        assert (root / name).read_text(encoding='utf-8').count('decidir(') == count, 'V2_DISPATCH_SITES_CHANGED: ' + name
    for code, consumers in v2['route_consumers'].items():
        assert calls(root, 'requerir_permiso', code) == consumers, 'V2_ROUTE_CONSUMERS_CHANGED: ' + code
    d1a = (root / 'backend/app/services/roles_capacidades.py').read_text(encoding='utf-8')
    assert d1a.count("os.environ.get('KARDEX_DELEGATION_D1A') == '1'") == 1, 'D1A_DEFAULT_OFF_CHANGED'


def evidence(contracts):
    out = {}
    for contract in contracts:
        for item in contract['evidence']:
            path = ROOT / item['path']
            assert sha(path.read_bytes()) == item['sha256'], 'EVIDENCE_CHANGED: ' + item['path']
            if path.suffix == '.xml':
                import xml.etree.ElementTree as ET
                root = ET.parse(path).getroot()
                suite = root if root.tag == 'testsuite' else root.find('testsuite')
                assert (int(suite.get('tests')), int(suite.get('failures')), int(suite.get('errors'))) == (item['tests'], 0, 0), 'EVIDENCE_NOT_PASS: ' + item['path']
            out[item['path']] = item.get('tests', 'pinned')
    return out


def legacy_accounting(projected):
    """The POST_V121_M03 static contract produces historical_accounting/accounting; E2-C1 runs it but only returns the
    route count. Re-run it, unchanged, on the same E2-C1 projection (the pinned E2-C1 surface removed) of the predecessor tree."""
    legacy = runpy.run_path(str(TOOLS / 'authorization_static_contract.py'))
    old = json.loads(legacy['CONTRACT'].read_text(encoding='utf-8'))
    with tempfile.TemporaryDirectory(prefix='kardex-legacy-') as directory:
        target = Path(directory)
        shutil.copytree(projected / 'backend/app/api', target / 'backend/app/api')
        for name in {r['file'] for r in old['reviewed_nodes']} | {'backend/tests/test_permission_route_batch_v121.py'}:
            (target / name).parent.mkdir(parents=True, exist_ok=True); shutil.copyfile(projected / name, target / name)
        path = target / 'backend/app/core/dependencies.py'; tree = ast.parse(path.read_text(encoding='utf-8-sig')); hits = 0
        for node in ast.walk(tree):
            if isinstance(node, ast.Set):
                for value in list(node.elts):
                    if isinstance(value, ast.Constant) and value.value == 'app.api.roles_definiciones':
                        node.elts.remove(value); hits += 1
        assert hits == 1, 'E2_C1_SURFACE_EXTENSION_MISSING_OR_DUPLICATE'
        path.write_text(ast.unparse(tree), encoding='utf-8')
        return legacy['validate'](target)


def mt12_sources(root=ROOT):
    """MT12_SOURCE_SUCCESSOR_V1: every MT-12 pinned source equals its pin or its exact, attributed successor entry."""
    import difflib
    manifest = load('mt12_source_successor_v1.json')
    mt = ROOT / '.kardex-ai/diagnostics/multi-tenant-isolation'
    assert sha((mt / 'MT_CURRENT_STATE.json').read_bytes()) == manifest['predecessor']['state_sha256'], 'MT12_STATE_CHANGED'
    freeze_path = mt / manifest['predecessor']['freeze']
    assert sha(freeze_path.read_bytes()).upper() == manifest['predecessor']['freeze_sha256'].upper(), 'MT12_FREEZE_CHANGED'
    freeze = json.loads(freeze_path.read_text(encoding='utf-8'))
    for rel, digest in freeze['evidence_hashes'].items():
        assert sha((mt / rel).read_bytes()).upper() == digest.upper(), 'MT12_EVIDENCE_CHANGED: ' + rel
    norm = lambda b: b.decode('utf-8').replace('\r\n', '\n').splitlines()
    drifted = set()
    for rel, pin in freeze['source_hashes'].items():
        current = (root / rel).read_bytes()
        if sha(current) == pin.lower():
            continue
        entry = manifest['files'].get(rel)
        assert entry is not None, 'MT12_UNATTRIBUTED_DRIFT: ' + rel
        frozen = (ROOT / entry['frozen_copy']).read_bytes()
        assert entry['mt_pin'] == pin.lower() and sha(frozen) == entry['mt_pin'], 'MT12_FROZEN_COPY_CHANGED: ' + rel
        assert sha(current) == entry['current_sha256'], 'MT12_SUCCESSOR_CONTROL_CHANGED: ' + rel
        diff = '\n'.join(difflib.unified_diff(norm(frozen), norm(current), lineterm='', n=0)).encode()
        assert sha(diff) == entry['diff_sha256'], 'MT12_DIFF_CHANGED: ' + rel
        assert sha((ROOT / entry['attribution']['path']).read_bytes()) == entry['attribution']['sha256'], 'MT12_ATTRIBUTION_CHANGED: ' + rel
        drifted.add(rel)
    assert drifted == set(manifest['files']), 'MT12_STALE_SUCCESSOR_ENTRY: ' + ', '.join(sorted(set(manifest['files']) - drifted))
    return dict(status='PASS', pinned_sources=len(freeze['source_hashes']), attributed_drift=len(drifted),
                phases=sorted({e['attribution']['phase'] for e in manifest['files'].values()}))


def validate(root=ROOT):
    contracts, state = predecessors(root)
    e2c1 = runpy.run_path(str(TOOLS / 'authorization_e2_c1_contract.py'))
    with tempfile.TemporaryDirectory(prefix='kardex-successors-') as directory:
        projected = Path(directory)
        shutil.copytree(root / 'backend', projected / 'backend', ignore=shutil.ignore_patterns('.venv', 'storage', '__pycache__', '.pytest_cache', '.env*', 'uploads', '*.log'))
        for name, data in state.items():
            target = projected / name
            if data is None: target.unlink()
            else: target.write_bytes(data)
        historical = e2c1['validate'](projected)  # unchanged E2-C1 validator on the exact predecessor tree
        legacy = legacy_accounting(projected)
    assert legacy['historical_owner'] == historical['historical_owner'] == 'V121', 'LEGACY_OWNER_MISMATCH'
    assert legacy['accounting']['permission_routes'] == historical['historical_permission_routes'], 'LEGACY_ACCOUNTING_MISMATCH'
    invariants(root, contracts)
    proofs = evidence(contracts)
    routes = runpy.run_path(str(TOOLS / 'authorization_route_coverage.py'))['validate'](root)
    sources = mt12_sources(root)
    # Stable return contract: every E2-C1 key unchanged, plus the legacy contract's own accounting fields that MT consumes.
    return dict(historical, historical_accounting=legacy['historical_accounting'], accounting=legacy['accounting'],
                successor_status='PASS', successors=[c['id'] for c in contracts], successor_evidence=proofs,
                route_coverage=routes, mt12_sources=sources,
                successor_scope='STATIC_SUCCESSORS_PLUS_PINNED_ISOLATED_EVIDENCE_NOT_GLOBAL')


if __name__ == '__main__':
    print(json.dumps(validate()))
