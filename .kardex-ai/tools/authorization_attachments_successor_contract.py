"""ATTACHMENTS_SUCCESSOR_V1: additive successor to the frozen successor chain for operational attachments.

Static; no settings, application imports or database. Nothing frozen is edited or re-hashed:
1. The predecessor validator and chain manifests are pinned by bytes.
2. The predecessor tree is reconstructed (new file -> ABSENT; exact reverse steps elsewhere) and the unchanged predecessor validator must PASS on it.
3. The current tree differs from it by exactly the reviewed permission-route entries, reusing existing capabilities only.
4. Route functions and service guards are pinned by semantic hash; the module stays outside every non-RHIDROPERU
   enablement list (fail-closed company boundary preserved); every route is a ROUTE_GUARD in current route coverage.
5. Isolated PostgreSQL rollback evidence (JUnit) is pinned and must be all-PASS.
Registration as the driver's official gate is NOT performed here: it needs owner approval (see manifest).
"""
import ast, hashlib, json, runpy, shutil, tempfile
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TOOLS = Path(__file__).parent
CONTRACT = Path(__file__).with_name('authorization_attachments_successor_v1.json')
ABSENT = 'ABSENT'


def sha(data): return hashlib.sha256(data).hexdigest()


def semantic(node): return sha(ast.dump(node, include_attributes=False).encode())


def tree(path): return ast.parse(path.read_text(encoding='utf-8-sig'), filename=str(path))


def permission_routes(root):
    """Same accounting as POST_V121_M03: one entry per literal requerir_permiso in a top-level route signature."""
    out = Counter()
    for path in (root / 'backend/app/api').rglob('*.py'):
        for fn in tree(path).body:
            if isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)):
                for node in ast.walk(fn.args):
                    if isinstance(node, ast.Call) and getattr(node.func, 'id', getattr(node.func, 'attr', '')) == 'requerir_permiso':
                        assert len(node.args) == 1 and isinstance(node.args[0], ast.Constant), 'DYNAMIC_PERMISSION'
                        out[(path.relative_to(root / 'backend').as_posix(), fn.name, node.args[0].value)] += 1
    return out


def legacy_calls(root):
    """POST_V121_M03 legacy accounting on the current tree: all requerir_* calls, and requerir_roles inside route signatures."""
    totals, route_roles = Counter(), 0
    for path in (root / 'backend/app/api').rglob('*.py'):
        parsed = tree(path)
        for node in ast.walk(parsed):
            if isinstance(node, ast.Call) and getattr(node.func, 'id', getattr(node.func, 'attr', '')) in ('requerir_roles', 'requerir_permiso'):
                totals[getattr(node.func, 'id', getattr(node.func, 'attr', ''))] += 1
        for fn in parsed.body:
            if isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)):
                route_roles += sum(isinstance(n, ast.Call) and getattr(n.func, 'id', getattr(n.func, 'attr', '')) == 'requerir_roles' for n in ast.walk(fn.args))
    return totals, route_roles


def reverse(data, steps):
    text = data.decode('utf-8')
    for new, old in (step['replace'] for step in steps):
        assert text.count(new) == 1, 'ATTACHMENTS_DIFF_NOT_EXACT'
        text = text.replace(new, old)
    return text.encode('utf-8')


def nodes(path):
    return {n.name: n for n in tree(path).body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}


def validate(root=ROOT):
    manifest = json.loads(CONTRACT.read_text(encoding='utf-8'))
    for name, digest in manifest['predecessor']['pins'].items():
        assert sha((ROOT / name).read_bytes()) == digest, 'PREDECESSOR_CHANGED: ' + name
    state = {}
    for name, entry in manifest['files'].items():
        data = (root / name).read_bytes()
        assert sha(data) == entry['current_sha256'], 'ATTACHMENTS_CONTROL_CHANGED: ' + name
        state[name] = None if entry['predecessor_sha256'] == ABSENT else reverse(data, entry['reverse'])
        assert (ABSENT if state[name] is None else sha(state[name])) == entry['predecessor_sha256'], 'ATTACHMENTS_PREDECESSOR_MISMATCH: ' + name
    predecessor = runpy.run_path(str(ROOT / manifest['predecessor']['validator']))
    with tempfile.TemporaryDirectory(prefix='kardex-attachments-successor-') as directory:
        projected = Path(directory)
        shutil.copytree(root / 'backend', projected / 'backend', ignore=shutil.ignore_patterns(
            '.venv', 'storage', '__pycache__', '.pytest_cache', '.env*', 'uploads', '*.log'))
        shutil.copytree(root / '.kardex-ai/tools', projected / '.kardex-ai/tools', ignore=shutil.ignore_patterns('__pycache__'))
        for name, data in state.items():
            if data is None: (projected / name).unlink()
            else: (projected / name).write_bytes(data)
        historical = predecessor['validate'](projected)  # unchanged frozen chain on the exact predecessor tree
        before = permission_routes(projected)
    assert historical['successor_status'] == 'PASS', 'PREDECESSOR_NOT_PASS'
    current = permission_routes(root)
    reviewed = Counter(tuple(row['entry']) for row in manifest['routes'])
    assert not (before - current), 'ATTACHMENTS_REMOVED_PREDECESSOR_ROUTE'
    assert current - before == reviewed and all(v == 1 for v in reviewed.values()), 'ATTACHMENTS_INVENTORY_DRIFT'
    known = {code for _, _, code in before}
    assert {code for _, _, code in reviewed} <= known, 'ATTACHMENTS_NEW_PERMISSION_REQUIRES_APPROVAL'
    for row in manifest['routes'] + manifest['reviewed_nodes']:
        fns = nodes(root / row['file'])
        name = row['entry'][1] if 'entry' in row else row['name']
        assert name in fns and semantic(fns[name]) == row['sha256'], 'ATTACHMENTS_REVIEWED_CONTROL_CHANGED: ' + name
    module = manifest['module']
    for name in manifest['fail_closed_sources']:
        assert module not in (root / name).read_text(encoding='utf-8'), 'ATTACHMENTS_COMPANY_BOUNDARY_WIDENED: ' + name
    coverage = runpy.run_path(str(TOOLS / 'authorization_route_coverage.py'))
    registry = json.loads(coverage['REGISTRY'].read_text(encoding='utf-8'))
    classes, failures = coverage['classify'](root, registry)
    assert not failures, 'ROUTE_COVERAGE_FAIL: ' + '; '.join(failures[:5])
    for row in manifest['routes']:
        key = 'backend/' + row['entry'][0] + ':' + row['entry'][1]
        assert classes.get(key) == 'ROUTE_GUARD', 'ATTACHMENTS_ROUTE_NOT_GUARDED: ' + key
    totals, route_roles = legacy_calls(root)
    assert totals['requerir_permiso'] == sum(current.values()), 'NON_ROUTE_PERMISSION_OR_DUPLICATE'
    assert totals['requerir_roles'] == 2 and route_roles == 0, 'LEGACY_ROLE_DRIFT'
    accounting = dict(permission_routes=sum(current.values()), total_legacy_calls=2, route_legacy_guards=0, non_route_legacy_calls=2)
    assert historical['historical_accounting']['permission_routes'] == 133, 'V121_HISTORICAL_ACCOUNTING_CHANGED'
    proofs = {}
    for item in manifest['evidence']:
        path = ROOT / item['path']
        assert sha(path.read_bytes()) == item['sha256'], 'EVIDENCE_CHANGED: ' + item['path']
        import xml.etree.ElementTree as ET
        node = ET.parse(path).getroot()
        suite = node if node.tag == 'testsuite' else node.find('testsuite')
        assert (int(suite.get('tests')), int(suite.get('failures')), int(suite.get('errors'))) == (item['tests'], 0, 0), 'EVIDENCE_NOT_PASS: ' + item['path']
        proofs[item['path']] = item['tests']
    summary = dict(status='PASS', id=manifest['id'], predecessor=manifest['predecessor']['id'],
                predecessor_status=historical['successor_status'], predecessor_permission_routes=sum(before.values()),
                permission_routes=sum(current.values()), authorized_extensions=len(reviewed), evidence=proofs,
                predecessor_http_routes=historical['route_coverage']['routes'], current_http_routes=len(classes),
                official_gate=manifest['registration']['status'], scope='STATIC_SUCCESSOR_PLUS_PINNED_ISOLATED_EVIDENCE_NOT_GLOBAL')
    # Same return contract as the predecessor chain (consumed by the MT validator): historical keys unchanged, the
    # predecessor-tree accounting replaced by the current-tree accounting that d.accounting() must equal.
    return dict(historical, accounting=accounting, predecessor_accounting=historical['accounting'], attachments_successor=summary)


if __name__ == '__main__':
    print(json.dumps(validate()['attachments_successor']))
