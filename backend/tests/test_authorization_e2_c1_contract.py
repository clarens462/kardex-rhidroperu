from pathlib import Path
import json,runpy,shutil
import pytest
ROOT=Path(__file__).resolve().parents[2]
def contract():return runpy.run_path(str(ROOT/'.kardex-ai/tools/authorization_e2_c1_contract.py'))
def test_e2_c1_successor_preserves_frozen_inventory():
    result=contract()['validate']()
    assert result['historical_permission_routes']==140
    assert result['e2c1_service_guarded_routes']==5 and result['total_guarded_surfaces']==145
@pytest.mark.parametrize('target,old,new',[
    ('backend/app/api/roles_definiciones.py',"actor_id=usuario.id","actor_id=1"),
    ('backend/app/services/roles_definiciones.py',"Rol.tenant_id == actor.tenant_id","Rol.tenant_id == 1"),
    ('backend/app/services/roles_definiciones.py',"if rol.es_sistema or assigned_v2","if False or assigned_v2"),
    ('backend/app/core/dependencies.py',"'app.api.roles_definiciones'","'app.api.roles_definiciones', 'app.api.unreviewed'"),
])
def test_e2_c1_guard_rejects_security_mutations(tmp_path,target,old,new):
    scope=contract();manifest=json.loads(scope['CONTRACT'].read_text())
    for name in manifest['current_files']:
        path=tmp_path/name;path.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(ROOT/name,path)
    path=tmp_path/target;s=path.read_text(encoding='utf-8-sig');assert old in s;path.write_text(s.replace(old,new),encoding='utf-8')
    with pytest.raises(AssertionError):scope['validate'](tmp_path)
