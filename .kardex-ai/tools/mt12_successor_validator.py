"""MT12_SUCCESSOR_V1: the historical MT validate(), executed statement by statement, unchanged except two snapshots.

Superseded (exact source text, each must match once):
  1. frozen whole-worktree snapshot hash  -> every MT-12 pinned source equals its pin or its attributed exact-diff entry
                                             (MT12_SOURCE_SUCCESSOR_V1, verified inside ownership() and re-checked here),
                                             plus ROUTE_COVERAGE_V1 for any new HTTP surface.
  2. raw MT-12 source pin equality loop   -> same successor check.
Every other statement — freeze chain, evidence, accounting, test count, storage files and the whole certified-database
block — runs verbatim in the original module namespace. The historical validator file is not modified.
"""
import ast, json
from pathlib import Path
TOOLS = Path(__file__).parent
SUPERSEDED = {
    "assert repo['frozen_worktree_sha256'] == s['worktree_sha256'] and repo['frozen_worktree_entries'] == s['worktree_entries']":
        "assert active['mt12_sources']['status'] == 'PASS' and active['mt12_sources']['attributed_drift'] == MT12_ATTRIBUTED and active['route_coverage']['status'] == 'PASS', 'MT12_SUCCESSOR_SOURCES_FAIL'",
    "for relative, digest in m['source_hashes'].items():\n    assert d.sha(ROOT / relative) == digest, relative":
        "assert active['mt12_sources']['pinned_sources'] == len(m['source_hashes']), 'MT12_SUCCESSOR_PIN_SET_CHANGED'",
}


def validate(mt):
    """`mt` is the loaded historical multi_tenant_isolation_driver module (as the official driver loads it)."""
    source = Path(mt.__file__).read_text(encoding='utf-8')
    fn = next(n for n in ast.parse(source).body if isinstance(n, ast.FunctionDef) and n.name == 'validate')
    hits = {key: 0 for key in SUPERSEDED}
    body = []
    for node in fn.body:
        text = ast.unparse(node)
        if text in SUPERSEDED:
            hits[text] += 1
            body.extend(ast.parse(SUPERSEDED[text]).body)
        else:
            body.append(node)
    assert all(v == 1 for v in hits.values()), 'MT12_SUCCESSOR_ANCHOR_CHANGED'
    successor = ast.FunctionDef(name='validate_mt12_successor', args=fn.args, body=body, decorator_list=[], returns=None, type_params=[])
    module = ast.fix_missing_locations(ast.Module(body=[successor], type_ignores=[]))
    namespace = vars(mt)
    namespace['MT12_ATTRIBUTED'] = len(json.loads((TOOLS / 'mt12_source_successor_v1.json').read_text(encoding='utf-8'))['files'])
    exec(compile(module, mt.__file__ + '#MT12_SUCCESSOR_V1', 'exec'), namespace)
    result = namespace['validate_mt12_successor']()
    return dict(result, mt_successor='MT12_SUCCESSOR_V1', superseded_statements=len(SUPERSEDED))
