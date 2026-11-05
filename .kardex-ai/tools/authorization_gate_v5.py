"""AUTHORIZATION_GATE_V5: successor of AUTHORIZATION_GATE_V4 (owner approval 2026-10-29) registering INVENTARIO_CAPACIDADES_SUCCESSOR_V1.

Usage: backend/.venv/Scripts/python.exe .kardex-ai/tools/authorization_gate_v5.py validate-state

Identical mechanism to V2 (pinned below, not edited); only the superseding contract changes:
  authorization_successors_contract.py -> authorization_gre_backend_successor_contract.py, which runs the unchanged
  ATTACHMENTS_SUCCESSOR_V1 (V2's contract) on the reconstructed predecessor tree.

No historical file is edited. Same technique as MT12_SUCCESSOR_V1:
  * authorization_migration_driver.validate_state()'s active MT branch is reproduced after asserting its exact source;
  * inside the MT driver's own copy of the authorization driver, ownership() runs verbatim except ONE statement:
        authorization_successors_contract.py  ->  authorization_attachments_successor_contract.py
    The successor runs the unchanged frozen chain (and through it E2-C1, POST_V121_M03, route coverage, MT-12 sources)
    on the reconstructed predecessor tree and proves the current delta is exactly its reviewed routes;
  * mt12_successor_validator then runs the historical MT validate() as before.
Every file whose behaviour this gate relies on is pinned; any change requires a reviewed successor of this gate.
"""
import argparse, ast, hashlib, importlib.util, json, os, runpy, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TOOLS = Path(__file__).parent
VERSION = 'AUTHORIZATION_GATE_V5'
PINS = {
    '.kardex-ai/tools/authorization_migration_driver.py': 'f0030d34abb5b700f35ef1c72ddf0a9536485919f81a48a4e7f10fe6d2d87fdf',
    '.kardex-ai/tools/multi_tenant_isolation_driver.py': '68ea136b0c1badf31812809dbd1e6087c9f0c59098bed7b28d175a4cd6f46398',
    '.kardex-ai/tools/mt12_successor_validator.py': '4731020afca7991fd2d7ef0efd6e6b7e07c113e67cd88848945be5635bda0a06',
    '.kardex-ai/tools/authorization_successors_contract.py': '99cd46b36a16cef603d444bc0470e470785ca9a86d33f2ba8cceea39d25b3269',
    '.kardex-ai/tools/authorization_gate_v4.py': '41768c0d2726100b94d0205c3271cdd9244871aa1252f19676f650be92020b5c',
    '.kardex-ai/tools/authorization_gate_v3.py': 'bcaf9cd969f22e84391aa853e3434accdcd101863d10a551c6a7a0542d2e8e33',
    '.kardex-ai/tools/authorization_gate_v2.py': '96e44e3b5dded73d86e8ca259a719d0c669068230ea795c278e1df7470406e0d',
}
SUPERSEDED = (
    "contract = runpy.run_path(str(ROOT / '.kardex-ai/tools/authorization_successors_contract.py'))",
    "contract = runpy.run_path(str(ROOT / '.kardex-ai/tools/authorization_inventario_capacidades_successor_contract.py'))",
)
MT_BRANCH = (
    "if mt_state.exists():\n"
    "    import importlib.util\n"
    "    spec = importlib.util.spec_from_file_location('active_mt_validation', ROOT / '.kardex-ai/tools/multi_tenant_isolation_driver.py')\n"
    "    mt = importlib.util.module_from_spec(spec)\n"
    "    spec.loader.exec_module(mt)\n"
    "    return runpy.run_path(str(ROOT / '.kardex-ai/tools/mt12_successor_validator.py'))['validate'](mt)"
)


def sha(path): return hashlib.sha256(path.read_bytes()).hexdigest()


def function(path, name):
    return next(n for n in ast.parse(path.read_text(encoding='utf-8')).body if isinstance(n, ast.FunctionDef) and n.name == name)


def check_pins():
    record = json.loads((ROOT / '.kardex-ai/CURRENT_AUTHORIZATION_GATE.json').read_text(encoding='utf-8'))
    assert record['version'] == VERSION, 'GATE_V5_RECORD_VERSION_MISMATCH'
    for name, digest in record['successor_pins'].items():
        assert sha(ROOT / name) == digest, 'GATE_V5_SUCCESSOR_CHANGED: ' + name
    for name, digest in PINS.items():
        assert sha(ROOT / name) == digest, 'GATE_V5_PINNED_FILE_CHANGED: ' + name
    branch = function(ROOT / '.kardex-ai/tools/authorization_migration_driver.py', 'validate_state').body
    assert ast.unparse(branch[1]) == MT_BRANCH, 'GATE_V5_MT_BRANCH_CHANGED'


def successor_ownership(driver):
    """driver.ownership with exactly one statement superseded; compiled into the driver's own namespace."""
    fn = function(Path(driver.__file__), 'ownership')
    hits = 0
    for index, node in enumerate(fn.body):
        if ast.unparse(node) == SUPERSEDED[0]:
            fn.body[index] = ast.parse(SUPERSEDED[1]).body[0]; hits += 1
    assert hits == 1, 'GATE_V5_OWNERSHIP_ANCHOR_CHANGED'
    fn.name = 'ownership_gate_v2'
    namespace = vars(driver)
    exec(compile(ast.fix_missing_locations(ast.Module(body=[fn], type_ignores=[])), driver.__file__ + '#' + VERSION, 'exec'), namespace)
    return namespace['ownership_gate_v2']


def validate_state():
    check_pins()
    mt_state = ROOT / '.kardex-ai/diagnostics/multi-tenant-isolation/MT_CURRENT_STATE.json'
    assert mt_state.exists(), 'GATE_V5_REQUIRES_ACTIVE_MT_BRANCH'
    spec = importlib.util.spec_from_file_location('active_mt_validation', ROOT / '.kardex-ai/tools/multi_tenant_isolation_driver.py')
    mt = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mt)
    mt.d.ownership = successor_ownership(mt.d)
    result = runpy.run_path(str(TOOLS / 'mt12_successor_validator.py'))['validate'](mt)
    return dict(result, gate=VERSION, ownership_successor='INVENTARIO_CAPACIDADES_SUCCESSOR_V1')


def static_only():
    check_pins()
    result = runpy.run_path(str(TOOLS / 'authorization_inventario_capacidades_successor_contract.py'))['validate']()
    return dict(result, gate=VERSION)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command', choices=['validate-state'])
    parser.add_argument('--static-only', action='store_true', help='Ownership/static successor only; no settings or DB imports')
    args = parser.parse_args()
    os.chdir(ROOT / 'backend'); sys.path.insert(0, str(ROOT / 'backend'))
    try:
        print(json.dumps(static_only() if args.static_only else validate_state(), default=str))
    except AssertionError as error:
        print(json.dumps(dict(status='FAIL', gate=VERSION, error=str(error)))); sys.exit(1)
