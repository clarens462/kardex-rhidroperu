"""POST_V121_M03: read-only successor to V121 global inventory accounting.

No application imports, settings, database, pytest fixtures or graph writes.
Provenance and limitations: diagnostics/v121-final-closure/REPORT.md.
"""
import ast
from collections import Counter
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CONTRACT = Path(__file__).with_name('authorization_post_v121_m03.json')


def parse(path):
    return ast.parse(path.read_text(encoding='utf-8-sig'), filename=str(path))


def call_name(node):
    return node.func.id if isinstance(node.func, ast.Name) else node.func.attr if isinstance(node.func, ast.Attribute) else ''


def semantic_hash(node):
    return hashlib.sha256(ast.dump(node, include_attributes=False).encode()).hexdigest()


def validate(root=ROOT):
    contract = json.loads(CONTRACT.read_text(encoding='utf-8'))
    historical = parse(root / 'backend/tests/test_permission_route_batch_v121.py')
    exact = next(n for n in historical.body if isinstance(n, ast.FunctionDef) and n.name.startswith('historical_exact_'))
    baseline = ast.literal_eval(exact.body[0].value)
    assert len(baseline) == 133, 'V121_BASELINE_CHANGED'
    # Check the preserved frozen assertions themselves, including 133/133/2/0.
    preserved = set()
    for node in historical.body:
        if isinstance(node, ast.FunctionDef) and node.name.startswith('historical_'):
            original_name = 'test_' + node.name.removeprefix('historical_')
            preserved.add(original_name)
            node.name = original_name
            assert semantic_hash(node) == contract['historical_functions'][original_name], 'V121_ASSERTIONS_CHANGED'
    assert preserved == set(contract['historical_functions']), 'V121_ASSERTIONS_MISSING'
    extensions = {tuple(row['entry']) for row in contract['extensions']}
    assert len(extensions) == 7 and not baseline.intersection(extensions), 'INVALID_EXTENSION_SET'
    actual = Counter()
    totals = Counter()
    route_roles = 0
    for path in (root / 'backend/app/api').rglob('*.py'):
        tree = parse(path)
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and call_name(node) in ('requerir_roles', 'requerir_permiso'):
                totals[call_name(node)] += 1
        for fn in tree.body:
            if not isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            for node in ast.walk(fn.args):
                if not isinstance(node, ast.Call):
                    continue
                if call_name(node) == 'requerir_roles':
                    route_roles += 1
                if call_name(node) == 'requerir_permiso':
                    assert len(node.args) == 1 and isinstance(node.args[0], ast.Constant), 'DYNAMIC_PERMISSION'
                    actual[(path.relative_to(root / 'backend').as_posix(), fn.name, node.args[0].value)] += 1
    expected = Counter({entry: 1 for entry in baseline | extensions})
    assert actual == expected, f'INVENTORY_DRIFT missing={list((expected-actual).elements())} extra={list((actual-expected).elements())}'
    assert totals['requerir_permiso'] == sum(actual.values()), 'NON_ROUTE_PERMISSION_OR_DUPLICATE'
    assert totals['requerir_roles'] == 2 and route_roles == 0, 'LEGACY_ROLE_DRIFT'
    for row in contract['reviewed_nodes']:
        nodes = [n for n in parse(root / row['file']).body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Assign)) and
                 (getattr(n, 'name', None) == row['name'] or isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == row['name'] for t in n.targets))]
        assert len(nodes) == 1 and semantic_hash(nodes[0]) == row['sha256'], 'REVIEWED_CONTROL_CHANGED: ' + row['file'] + ':' + row['name']
    accounting = dict(permission_routes=sum(actual.values()), total_legacy_calls=2, route_legacy_guards=0, non_route_legacy_calls=2)
    return dict(status='PASS', global_owner='POST_V121_M03', historical_owner='V121',
                historical_accounting=dict(accounting, permission_routes=len(baseline)),
                accounting=accounting, preserved_entries=len(baseline), authorized_extensions=len(extensions),
                contract=CONTRACT.relative_to(ROOT).as_posix(), scope='STATIC_ONLY')


if __name__ == '__main__':
    print(json.dumps(validate(), separators=(',', ':')))
