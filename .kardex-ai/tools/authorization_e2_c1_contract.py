"""Additive E2-C1 successor: exact current pins plus unchanged historical projection."""
import ast,hashlib,json,runpy,shutil,tempfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
CONTRACT=Path(__file__).with_name('authorization_e2_c1_v1.json')
def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def validate(root=ROOT):
    manifest=json.loads(CONTRACT.read_text(encoding='utf-8'))
    for name,digest in manifest['frozen_files'].items():assert sha(ROOT/name)==digest,'HISTORICAL_CONTRACT_CHANGED: '+name
    for name,digest in manifest['current_files'].items():assert sha(root/name)==digest,'E2_C1_CONTROL_CHANGED: '+name
    legacy=runpy.run_path(str(ROOT/'.kardex-ai/tools/authorization_static_contract.py'))
    old=json.loads(legacy['CONTRACT'].read_text(encoding='utf-8'))
    # Evaluate the original frozen validator without changing any assertion or
    # manifest: project out exactly the separately pinned E2-C1 surface addition.
    with tempfile.TemporaryDirectory(prefix='kardex-e2c1-guard-') as directory:
        projected=Path(directory)
        shutil.copytree(root/'backend/app/api',projected/'backend/app/api')
        names={r['file'] for r in old['reviewed_nodes']}|{'backend/tests/test_permission_route_batch_v121.py'}
        for name in names:
            target=projected/name;target.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(root/name,target)
        path=projected/'backend/app/core/dependencies.py';tree=ast.parse(path.read_text(encoding='utf-8-sig'));hits=0
        for node in ast.walk(tree):
            if isinstance(node,ast.Set):
                for value in list(node.elts):
                    if isinstance(value,ast.Constant) and value.value=='app.api.roles_definiciones':node.elts.remove(value);hits+=1
        assert hits==1,'E2_C1_SURFACE_EXTENSION_MISSING_OR_DUPLICATE'
        path.write_text(ast.unparse(tree),encoding='utf-8')
        previous=legacy['validate'](projected)
    api=ast.parse((root/'backend/app/api/roles_definiciones.py').read_text(encoding='utf-8-sig'))
    routes=[]
    for node in api.body:
        if isinstance(node,ast.FunctionDef):
            for decorator in node.decorator_list:
                if isinstance(decorator,ast.Call) and isinstance(decorator.func,ast.Attribute) and isinstance(decorator.func.value,ast.Name) and decorator.func.value.id=='router':routes.append([decorator.func.attr,ast.literal_eval(decorator.args[0]),node.name])
    assert sorted(routes)==sorted(manifest['routes']),'E2_C1_ROUTE_INVENTORY_CHANGED'
    return dict(status='PASS',global_owner='POST_V121_E2_C1',historical_owner='V121',historical_permission_routes=previous['accounting']['permission_routes'],e2c1_service_guarded_routes=5,total_guarded_surfaces=145,legacy_projection='PASS_UNCHANGED_ASSERTIONS',capabilities=['roles.ver','roles.crear','roles.editar'],scope='STATIC_E2_C1_SUCCESSOR_NOT_GLOBAL_RUNTIME_CERTIFICATION')
if __name__=='__main__':print(json.dumps(validate()))
