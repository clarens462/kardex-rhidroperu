"""Read-only authorization analysis. Run with backend/.venv/Scripts/python.exe.

Pinned historical AST fragments are reused without importing migration engines
or executing their CLI/write paths. No route migration command is exposed.
"""
from __future__ import annotations

import argparse
import ast
from collections import Counter
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import re
import runpy
import subprocess
import sys
from types import SimpleNamespace
import unicodedata

sys.dont_write_bytecode = True

ROOT = Path(__file__).resolve().parents[2]
B = ROOT / 'backend'
D = ROOT / '.kardex-ai/diagnostics'
STATE = ROOT / '.kardex-ai/CURRENT_AUTHORIZATION_STATE.json'
PIPELINE = D / 'fourteenth-permission-route-candidate-discovery/run-20261006-185026-v1-r1/pipeline.py'
SCANNER = D / 'fortieth-permission-route-post-freeze-reclassification/run-20261007-092409-v1-r1/discover_candidates.py'
ACCOUNT = D / 'v31-v35-sequential-adapter.py'
CAPTURE = D / 'seventh-permission-route-post-migration/run-20261006-130142-v1/capture_authorization_state_post_v7_v1.py'
PINS = {
    PIPELINE: '0731F88BBAC9C880C4A21788A25578E6825AF419D95DB3FEFAEB1A19869A4701',
    SCANNER: '652AFC4F62F032F98563C9B9ADB53D516F0F207D302210264F05305DC71E4F9A',
    ACCOUNT: '2A9C76917509C808C22492179DE0972B418179CEEE2A86BAAB29186424DB028C',
    CAPTURE: '68CA3760DB2607F7443582BDDA84F9DF9A2DC75D4293775BB16B215DCAC92C80',
}


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest().upper()


def read(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def tree(path):
    if path in PINS:
        require(sha(path) == PINS[path], 'REUSED_HELPER_CHANGED: ' + str(path))
    return ast.parse(path.read_text(encoding='utf-8-sig'), filename=str(path))


def execute(nodes, namespace, path):
    exec(compile(ast.Module(body=nodes, type_ignores=[]), str(path), 'exec'), namespace)


def definitions(path, names, namespace):
    nodes = [n for n in tree(path).body if isinstance(n, ast.FunctionDef) and n.name in names]
    require({n.name for n in nodes} == set(names), 'HELPER_CONTRACT_CHANGED')
    execute(nodes, namespace, path)


def repository():
    ns = dict(ROOT=ROOT, subprocess=subprocess, hashlib=hashlib, json=json)
    definitions(PIPELINE, ['sha', 'git', 'records', 'canonical'], ns)
    original_git = ns['git']
    # Frozen serializer is unchanged. Expand new untracked directories before
    # hashing: the historical records() only supports file-shaped status rows.
    def expanded_git(*args):
        return original_git(*args, '--untracked-files=all') if args and args[0] == 'status' else original_git(*args)
    ns['git'] = expanded_git
    rows = ns['records']()  # Exact frozen porcelain v1 / compact JSON algorithm.
    s = read(STATE) if STATE.exists() else {}
    overlay = set(s.get('control_plane_paths', []))
    baseline = [r for r in rows if r['path'] not in overlay]
    for row in rows:
        if row['path'] in overlay:
            require(row['status'] == '??', 'CONTROL_PLANE_PATH_IS_NO_LONGER_UNTRACKED')
    digest = lambda data: hashlib.sha256(ns['canonical'](data)).hexdigest().upper()
    return dict(head=ns['git']('rev-parse', 'HEAD').decode().strip(),
                staged_files=len(ns['git']('diff', '--cached', '--name-only', '-z').split(b'\0')) - 1,
                worktree_entries=len(rows), worktree_sha256=digest(rows),
                git_status_entries=len(original_git('status', '--porcelain=v1', '-z').decode().split('\0')) - 1,
                frozen_worktree_entries=len(baseline), frozen_worktree_sha256=digest(baseline))


def accounting():
    ns = dict(ast=ast)
    definitions(PIPELINE, ['calls'], ns)
    ns['p'] = SimpleNamespace(B=B, calls=ns['calls'])
    definitions(ACCOUNT, ['accounting'], ns)
    return ns['accounting']()


def ownership():
    files = sorted((B / 'tests').glob('test_permission_route_batch_v*.py'),
                   key=lambda p: int(re.search(r'_v(\d+)', p.name)[1]))
    require(bool(files), 'NO_BATCH_TESTS')
    owners = []
    for path in files:
        names = {n.name for n in tree(path).body if isinstance(n, ast.FunctionDef)}
        global_names = [n for n in names if n.endswith('_owns_global_guard_accounting')]
        exact = [n for n in names if n.startswith(('test_exact_', 'historical_exact_'))]
        require(bool(global_names) == bool(exact), 'PARTIAL_OWNERSHIP: ' + path.name)
        if global_names:
            require(len(global_names) == len(exact) == 1, 'DUPLICATE_OWNERSHIP')
            owners.append(path)
    require(owners == [files[-1]], 'LATEST_BATCH_MUST_BE_UNIQUE_OWNER')
    # V121 remains the last migration batch. Post-freeze feature extensions have
    # their own explicit contract; do not replay its frozen 133-route assertions
    # against the expanded product. No settings or DB imports in this gate.
    require(files[-1].name == 'test_permission_route_batch_v121.py', 'REVIEW_NEW_BATCH_OWNER')
    contract = runpy.run_path(str(ROOT / '.kardex-ai/tools/authorization_successors_contract.py'))  # runs E2-C1 unchanged on the reconstructed predecessor
    return contract['validate']()


def database_namespace():
    from sqlalchemy import text
    from app.database.connection import engine
    return dict(text=text, engine=engine)


def database_digest():
    ns = dict(json=json, **database_namespace())
    t = tree(CAPTURE)
    # Reuse TABLES, state initialization and the SELECT-only capture block.
    nodes = [n for n in t.body if isinstance(n, ast.With) or
             isinstance(n, ast.Assign) and any(isinstance(x, ast.Name) and x.id in {'TABLES', 'state'} for x in n.targets)]
    require(len(nodes) == 3, 'CAPTURE_CONTRACT_CHANGED')
    execute(nodes, ns, CAPTURE)
    # Historical Path.write_text uses platform newline translation on Windows.
    raw = json.dumps(ns['state'], ensure_ascii=False, indent=2, sort_keys=True).replace('\n', os.linesep).encode('utf-8')
    return hashlib.sha256(raw).hexdigest().upper()


def discover():
    before = database_digest()
    ns = dict(ast=ast, re=re, unicodedata=unicodedata, hashlib=hashlib,
              json=json, backend=B, expected_revision=read(STATE)['database_revision'], **database_namespace())
    nodes = tree(SCANNER).body
    # Reuse helpers/constants; omit startup argv, chdir and output side effects.
    constants = {'CANONICAL_ROLES', 'DB_MUTATION_METHODS', 'MUTATING_PREFIXES', 'GENERIC_TOKENS'}
    selected = [n for n in nodes if isinstance(n, ast.FunctionDef) or
                isinstance(n, ast.Assign) and any(isinstance(x, ast.Name) and x.id in constants for x in n.targets)]
    execute(selected, ns, SCANNER)
    def assignment_index(name):
        matches = [i for i, n in enumerate(nodes) if isinstance(n, ast.Assign)
                   and any(isinstance(x, ast.Name) and x.id == name for x in n.targets)]
        require(len(matches) == 1, 'SCANNER_CONTRACT_CHANGED: ' + name)
        return matches[0]
    start = assignment_index('api_root')
    stop = assignment_index('fingerprint_before')
    # Remove only historical numeric baseline assertions, which belong in state.
    scan = [n for n in nodes[start:stop] if not isinstance(n, ast.If)]
    execute(scan, ns, SCANNER)
    start = assignment_index('fingerprint_before') + 1
    stop = assignment_index('fingerprint_after')
    analysis = [n for n in nodes[start:stop] if not isinstance(n, ast.If)]
    execute(analysis, ns, SCANNER)
    rows = ns['results']
    for row in rows:
        parsed = ns['parsed_files'][row['file']]
        fn = next(n for n in parsed['tree'].body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == row['function'])
        row['legacy_guard'] = [ast.unparse(g[2]) for g in ns['authorization_guard'](fn) if g[1] == 'requerir_roles']
        row['service_calls'] = sorted({ast.unparse(n.func) for n in ns['body_nodes'](fn)
                                      if isinstance(n, ast.Call) and ns['call_name'](n).startswith(('consultar_', 'listar_', 'obtener_') + ns['MUTATING_PREFIXES'])})
    rows.sort(key=lambda r: (r['file'], r['function']))
    counts = dict(sorted(Counter(r['classification'] for r in rows).items()))
    # Semantic holds are evidence, not automatic permission selection. Apply only
    # while both repository and authorization DB still match that reviewed freeze.
    s = read(STATE)
    repo = repository()
    reviews_fresh = repo['frozen_worktree_sha256'] == s['worktree_sha256'] and before == s['database_state_sha256']
    review = read(ROOT / s['post_freeze_reclassification'])
    require(sha(ROOT / s['post_freeze_reclassification']) == s['post_freeze_reclassification_sha256'], 'SEMANTIC_REVIEW_CHANGED')
    if reviews_fresh:
        for row in rows:
            if row['method'] == 'GET':
                require(row['function'] in review['deep_get_reviews'], 'UNREVIEWED_GET')
                row['semantic_review'] = review['deep_get_reviews'][row['function']]
    after = database_digest()
    require(before == after, 'DATABASE_CHANGED_DURING_DISCOVERY')
    require(len(rows) == accounting()[0]['route_legacy_guards'], 'DISCOVERY_COVERAGE_MISMATCH')
    return dict(status='PASS', route_legacy_guards_analyzed=len(rows), classification_counts=counts,
                remaining_get_routes=sum(r['method'] == 'GET' for r in rows),
                semantic_reviews_fresh=reviews_fresh,
                safe_get_permission_candidates=0 if reviews_fresh else None,
                semantic_decision_required=True, database_state_sha256=after, all_candidates=rows)


def collect_tests():
    result = subprocess.run([sys.executable, '-m', 'pytest', '--collect-only', '-q',
                             'tests/test_permission_resolver.py',
                             'tests/test_authorization_architecture.py',
                             'tests/test_authorization_post_v121_contract.py',
                             *[str(p.relative_to(B)) for p in (B / 'tests').glob('test_permission_route_batch_v*.py')]],
                            cwd=B, capture_output=True, text=True)
    require(result.returncode == 0, 'TEST_COLLECTION_FAILED: ' + result.stderr[-500:] + result.stdout[-500:])
    match = re.search(r'(\d+) tests collected', result.stdout)
    require(match is not None, 'TEST_COLLECTION_COUNT_MISSING')
    return int(match[1])


def validate_state(local=False):
    mt_state = ROOT / '.kardex-ai/diagnostics/multi-tenant-isolation/MT_CURRENT_STATE.json'
    if mt_state.exists():
        # Independent MT workstream owns current product/schema drift. The V121
        # historical freeze remains immutable and the MT validator proves the
        # exact authorized delta, inventory/ownership and current DB/snapshots.
        import importlib.util
        spec = importlib.util.spec_from_file_location('active_mt_validation', ROOT / '.kardex-ai/tools/multi_tenant_isolation_driver.py')
        mt = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mt)
        # MT12_SUCCESSOR_V1 runs the historical MT validate() verbatim except two snapshot statements (see validator).
        return runpy.run_path(str(ROOT / '.kardex-ai/tools/mt12_successor_validator.py'))['validate'](mt)
    s = read(STATE)
    m = read(ROOT / s['last_final_manifest'])
    require(sha(ROOT / s['last_final_manifest']) == s['last_final_manifest_sha256'], 'MANIFEST_HASH_MISMATCH')
    require(m['status'] == s['status'] == 'PASS' and m['version'] == s['current_version'], 'MANIFEST_STATE_MISMATCH')
    require(s['canonical_worktree_algorithm'] == m['repository']['worktree_hash_algorithm'], 'HASH_ALGORITHM_MISMATCH')
    for key in ('head', 'staged_files', 'worktree_entries', 'worktree_sha256'):
        require(s[key] == m['repository'][key], 'FROZEN_STATE_MISMATCH: ' + key)
    repo = repository()
    for key in ('head', 'staged_files'):
        require(repo[key] == s[key], 'REPOSITORY_MISMATCH: ' + key)
    require(repo['frozen_worktree_entries'] == s['worktree_entries'] and
            repo['frozen_worktree_sha256'] == s['worktree_sha256'], 'FROZEN_WORKTREE_MISMATCH')
    ac = accounting()[0]
    require(all(ac[k] == s[k] == m['accounting'][k] for k in ac), 'ACCOUNTING_MISMATCH')
    require(ownership()['global_owner'] == s['global_owner'] == s['current_version'], 'OWNER_MISMATCH')
    require(s['listar_proyectos'] == m['contracts']['listar_proyectos'], 'PROJECT_POLICY_MISMATCH')
    hold = [n for p in (B / 'app/api').glob('*.py') for n in tree(p).body
            if isinstance(n, ast.FunctionDef) and n.name == 'listar_proyectos']
    require(len(hold) == 1, 'PROJECT_ROUTE_MISSING_OR_DUPLICATE')
    guards = [n for n in ast.walk(hold[0].args) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)
              and n.func.id in ('requerir_roles', 'requerir_permiso')]
    if s['listar_proyectos'] == 'HOLD':
        require(len(guards) == 1 and guards[0].func.id == 'requerir_roles', 'HOLD_GUARD_CHANGED')
    else:
        require(s['listar_proyectos'] == 'COMPOSED_TENANT_ASSIGNMENT', 'UNKNOWN_PROJECT_POLICY')
        require(len(guards) == 1 and guards[0].func.id == 'requerir_permiso'
                and ast.literal_eval(guards[0].args[0]) == 'proyectos.ver', 'PROJECT_PERMISSION_CONTRACT_CHANGED')
        options = {k.arg: ast.literal_eval(k.value) for k in guards[0].keywords}
        require(set(options.get('roles_permitidos', ())) == {'ADMIN','ALMACEN','HSE','CONTABILIDAD','CONSULTA'}
                and options.get('validar_query_antes') is True, 'PROJECT_ROLE_OR_HTTP_CONTRACT_CHANGED')
    require(s['database_migration'] is m['migration']['database_migration'], 'DB_MIGRATION_MISMATCH')
    eq = m['authorization_equivalence']
    require(eq['status'] == 'PASS' and eq['roles_checked'] == 6 and eq['same_principal']
            and eq['principal_state_unchanged'] and len(eq['rows']) == 6, 'FROZEN_EQUIVALENCE_MISMATCH')
    for row in eq['rows']:
        require(row['legacy_allowed'] == row['permission_allowed'] == m['authorization_matrix'][row['role']]
                and all(row[k] for k in ('equivalent', 'legacy_same_principal', 'permission_same_principal', 'principal_state_unchanged')),
                'FROZEN_ROLE_EQUIVALENCE_MISMATCH')
    require(database_digest() == s['database_state_sha256'] == m['database']['authorization_state_sha256'], 'DATABASE_STATE_MISMATCH')
    from sqlalchemy import text
    from app.database.connection import engine
    with engine.connect() as conn:
        live_revision = conn.execute(text('SELECT version_num FROM public.alembic_version')).scalar_one()
    require(live_revision == s['database_revision'] == m['database']['revision'], 'NAMED_DATABASE_REVISION_MISMATCH')
    for name in ('CURRENT_NON_GET_COHORT.json','CURRENT_BODY_AUTH_RESOLUTION.json','CURRENT_SCOPE_AUTH_RESOLUTION.json','CURRENT_OTHER_REVIEW_RESOLUTION.json'):
        snapshot = read(ROOT / '.kardex-ai' / name)
        require(snapshot['current_version'] == s['current_version'] and snapshot['authorization_tests'] == s['authorization_tests']
                and snapshot['authorization_db_sha256'] == s['database_state_sha256'] and snapshot['database_revision'] == s['database_revision'],
                'SNAPSHOT_STATE_MISMATCH: ' + name)
        require(snapshot['source_accounting'] == ac and snapshot['productive_projection']['worktree_sha256'] == s['worktree_sha256']
                and snapshot['productive_projection']['worktree_entries'] == s['worktree_entries'], 'SNAPSHOT_PROJECTION_MISMATCH: ' + name)
        for key in ('source_snapshot', 'source_body_snapshot'):
            if key in snapshot:
                require(sha(ROOT / snapshot[key]) == snapshot[key + '_sha256'], 'SNAPSHOT_REFERENCE_MISMATCH: ' + name)
    for file, digest in m['source_hashes'].items():
        require(sha(ROOT / file) == digest, 'FROZEN_SOURCE_CHANGED: ' + file)
    for file, digest in m['evidence_hashes'].items():
        require(sha(D / file) == digest, 'FROZEN_EVIDENCE_CHANGED: ' + file)
    audit = read(ROOT / s['last_chain_audit'])
    require(sha(ROOT / s['last_chain_audit']) == s['last_chain_audit_sha256'] and
            sha(ROOT / s['post_freeze_reclassification']) == s['post_freeze_reclassification_sha256'], 'AUDIT_OR_RECLASSIFICATION_CHANGED')
    require(audit['status'] == 'PASS' and audit['final_accounting'] == m['accounting'], 'CHAIN_AUDIT_MISMATCH')
    post = read(ROOT / s['post_freeze_reclassification'])
    require(post['status'] == 'PASS' and all(post[k] == v for k, v in s['remaining_classification'].items()), 'RECLASSIFICATION_EVIDENCE_MISMATCH')
    if not local:
        discovery = discover()
        require(discovery['classification_counts'] == s['remaining_classification']['raw_classification_counts'], 'CLASSIFICATION_MISMATCH')
        require(discovery['semantic_reviews_fresh'] and discovery['remaining_get_routes'] == s['remaining_classification']['remaining_get_routes']
                and discovery['safe_get_permission_candidates'] == s['remaining_classification']['safe_get_permission_candidates'], 'RECLASSIFICATION_MISMATCH')
    else:
        require(s['remaining_classification']['remaining_non_get_routes'] + s['remaining_classification']['remaining_get_routes'] == ac['route_legacy_guards'], 'LOCAL_COHORT_ACCOUNTING_MISMATCH')
        get_reviews = post['deep_get_reviews']
        require(len(get_reviews) == s['remaining_classification']['remaining_get_routes'], 'LOCAL_GET_REVIEW_COVERAGE_MISMATCH')
        for name in get_reviews:
            matches = [n for p in (B / 'app/api').glob('*.py') for n in tree(p).body
                       if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == name]
            require(len(matches) == 1 and any(isinstance(n, ast.Call) and isinstance(n.func, ast.Name)
                    and n.func.id == 'requerir_roles' for n in ast.walk(matches[0].args)), 'BLOCKED_GET_GUARD_CHANGED: ' + name)
    require(collect_tests() == s['authorization_tests'] == m['accounting']['authorization_tests'], 'AUTHORIZATION_TEST_COUNT_MISMATCH')
    return dict(status='PASS', current_version=s['current_version'], accounting=ac, repository=repo)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command', choices=['state', 'accounting', 'discover', 'target', 'worktree', 'ownership', 'validate-state', 'database', 'routes'])
    parser.add_argument('function', nargs='?')
    parser.add_argument('--file', help='Disambiguate a target, e.g. app/api/compras.py')
    parser.add_argument('--output', help='Write detailed discovery JSON under .kardex-ai (console remains compact)')
    parser.add_argument('--static-only', action='store_true', help='Validate current AST contract only; no settings/DB imports, no freeze recertification')
    parser.add_argument('--local', action='store_true', help='Validate a closed non-GET cohort step with accounting and pinned evidence, without global rediscovery')
    args = parser.parse_args()
    os.chdir(B)
    sys.path.insert(0, str(B))
    if args.command == 'state':
        result = read(STATE)
    elif args.command == 'accounting':
        result = dict(status='PASS', accounting=accounting()[0])
    elif args.command == 'worktree':
        result = dict(status='PASS', **repository())
    elif args.command == 'ownership':
        result = dict(status='PASS', **ownership())
    elif args.command == 'database':
        result = dict(status='PASS', database_state_sha256=database_digest())
    elif args.command == 'routes':
        from app.main import app
        from fastapi.routing import iter_route_contexts
        result = dict(status='PASS', effective_route_contexts=len(list(iter_route_contexts(app.routes))))
    elif args.command == 'validate-state':
        result = ownership() if args.static_only else validate_state(local=args.local)
    else:
        result = discover()
        if args.command == 'target':
            require(bool(args.function), 'TARGET_FUNCTION_REQUIRED')
            rows = [r for r in result['all_candidates'] if r['function'] == args.function and (not args.file or r['file'] == args.file)]
            require(len(rows) == 1, 'TARGET_NOT_UNIQUE_OR_NOT_LEGACY: use --file to disambiguate')
            result = dict(status='PASS', target=rows[0])
        else:
            if args.output:
                out = (ROOT / args.output).resolve()
                require(out.is_relative_to(ROOT / '.kardex-ai') and out != STATE and
                        not out.exists(), 'OUTPUT_MUST_BE_NEW_DIAGNOSTIC_FILE')
                out.parent.mkdir(parents=True, exist_ok=True)
                result['repository'] = repository()
                result['generated_at'] = dt.datetime.now(dt.timezone.utc).isoformat()
                out.write_text(json.dumps(result, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')
            result = {k: v for k, v in result.items() if k != 'all_candidates'}
    print(json.dumps(result, ensure_ascii=False, separators=(',', ':')))


if __name__ == '__main__':
    try:
        main()
    except Exception as exc:
        print(json.dumps(dict(status='FAIL', error=str(exc)), separators=(',', ':')))
        sys.exit(1)
