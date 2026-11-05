"""GRE_OFFICIAL_PERSISTENCE_SUCCESSOR_V1, development/clone scope only.

Preserves V5 and GRE_OUTBOX_R2_SUCCESSOR_V3 verbatim on an exact reconstructed
predecessor. Current code is separately pinned and all HTTP routes classified;
the only extension is the protected CDR download. No database connection here.
"""
import ast, hashlib, importlib.util, json, runpy, shutil, sys, tempfile
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
TOOLS=Path(__file__).parent
MANIFEST=TOOLS/'gre_official_persistence_successor_v1.json'
sha=lambda data:hashlib.sha256(data).hexdigest()


def current_checks(root=ROOT, overrides=None):
    m=json.loads(MANIFEST.read_text(encoding='utf-8'));overrides=overrides or {}
    for name,digest in m['current_files'].items():
        data=overrides.get(name,(root/name).read_bytes())
        assert sha(data)==digest,'OFFICIAL_SUCCESSOR_SOURCE_CHANGED: '+name
    for name,digest in m['historical_pins'].items():
        assert sha((root/name).read_bytes())==digest,'HISTORICAL_PIN_CHANGED: '+name
    base=runpy.run_path(str(TOOLS/'authorization_gre_backend_successor_contract.py'))
    assert sorted(base['context_writers'](root))==['backend/app/services/proyecto_scope.py'],'CONTEXT_WRITER_CHANGED'
    route=base['functions'](root/'backend/app/api/gre.py')['cdr_envio']
    src=ast.unparse(route)
    assert 'Depends(obtener_usuario_actual)' in src and 'documento(db, actor.id, guia_id)' in src,'CDR_ROUTE_GUARD_CHANGED'
    assert not any(s in src for s in ('.commit(','.add(','.execute(','.delete(','set_config')),'CDR_ROUTE_WRITES'
    coverage=runpy.run_path(str(TOOLS/'authorization_route_coverage.py'))
    registry=json.loads(coverage['REGISTRY'].read_text(encoding='utf-8'))
    inv=json.loads((TOOLS/'authorization_inventario_capacidades_successor_v1.json').read_text(encoding='utf-8'))
    services={}
    for name in inv['predecessor']['route_extension_manifests']:
        services.update(json.loads((ROOT/name).read_text(encoding='utf-8'))['route_registry_extension'])
    services.update(m['route_registry_extension'])
    extended=dict(registry,service_guarded={**registry['service_guarded'],**{k:dict(sha256=v) for k,v in services.items()}},
        authenticated_self={**registry['authenticated_self'],**{k:dict(sha256=v) for k,v in inv['authenticated_self_extension'].items()}})
    # The frozen resolver does not follow function-local relative imports. Bridge
    # only this exact newly reviewed service to its already frozen context guard;
    # all other service resolution stays in the unchanged classifier.
    old_resolver=coverage['classify'].__globals__['Resolver']
    class CdrResolver(old_resolver):
        def reaches(self,path,fn,depth=0,seen=None):
            if (path,fn)==('backend/app/services/gre5e/cdr_documentos.py','cdr_envio'):
                body=ast.unparse(base['functions'](root/path)[fn])
                assert "_contexto(db, usuario_id, guia_id, 'gre.ver')" in body,'CDR_CONTEXT_GUARD_REMOVED'
                return 'cdr_envio->_contexto->gre.autorizar/configurar_contexto_gre (frozen preparacion.py)'
            return super().reaches(path,fn,depth,seen)
    coverage['classify'].__globals__['Resolver']=CdrResolver
    classes,failures=coverage['classify'](root,extended)
    assert not failures,'ROUTE_COVERAGE_FAIL: '+str(failures[:5])
    assert len(classes)==222 and all(classes.get(k)=='SERVICE_GUARDED' for k in m['route_registry_extension']),'ROUTE_DELTA_NOT_EXACT'
    return dict(http_routes=222,permission_routes=152,new_routes=1,context_writers='UNCHANGED')


def validate():
    m=json.loads(MANIFEST.read_text(encoding='utf-8'))
    current=current_checks()
    snapshots=ROOT/m['predecessor_directory']
    for name,digest in m['predecessor_files'].items():
        assert sha((snapshots/name).read_bytes())==digest,'PREDECESSOR_SNAPSHOT_CHANGED: '+name
    # Existing frozen validators require their source projection. Copy source only;
    # never venv, storage, DBs, frontend or the whole repository.
    with tempfile.TemporaryDirectory(prefix='kardex-official-predecessor-') as temp:
        tree=Path(temp)
        shutil.copytree(ROOT/'backend',tree/'backend',ignore=shutil.ignore_patterns('.venv','storage','__pycache__','.pytest_cache','.env*','uploads','*.log','*.dump','backups'))
        shutil.copytree(TOOLS,tree/'.kardex-ai/tools',ignore=shutil.ignore_patterns('__pycache__'))
        for name in m['predecessor_files']:shutil.copy2(snapshots/name,tree/name)
        inv=runpy.run_path(str(TOOLS/'authorization_inventario_capacidades_successor_contract.py'))
        historical=inv['validate'](tree)
        assert historical['inventario_capacidades_successor']['status']=='PASS'
        # V3's own unchanged program runs its unchanged V2/V1 chain. Copy only
        # pinned diagnostic fixtures it explicitly requires, not diagnostics trees.
        for filename in ('gre_outbox_r2_successor_v1.json','gre_outbox_r2_successor_v2.json','gre_outbox_r2_successor_v3.json'):
            record=json.loads((TOOLS/filename).read_text(encoding='utf-8'))
            for name in record.get('pins',{}):
                if name.startswith('.kardex-ai/diagnostics/'):
                    p=tree/name;p.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(ROOT/name,p)
        spec=importlib.util.spec_from_file_location('official_predecessor_v3',tree/'.kardex-ai/tools/gre_outbox_r2_successor_v3_contract.py')
        v3=importlib.util.module_from_spec(spec);spec.loader.exec_module(v3)
        result=v3.validate()
        assert result['status']=='PASS','OUTBOX_V3_PREDECESSOR_FAILED: '+json.dumps(result)
    return dict(status='PASS',id=m['id'],scope='DEVELOPMENT_AND_DISPOSABLE_POSTGRES_ONLY',
        predecessor_v5='PASS_UNCHANGED_CHAIN',predecessor_outbox_v3='PASS_UNCHANGED_CHAIN',
        static=current,full_gate='NOT_RUN',pilot_migration='NOT_APPLIED',sunat_real='NOT_CONTACTED')


def negative_controls():
    cases={
        'route_actor_replaced':('backend/app/api/gre.py','doc = documento(db, actor.id, guia_id)','doc = documento(db, 1, guia_id)'),
        'provenance_mutable':('deploy/migrations/d0e5f1a2026_official_persistence.py','NEW.simulado IS DISTINCT FROM OLD.simulado','false'),
        'trust_verifier_removed':('backend/app/services/gre5e/outbox_pg.py','report=politica.verificar(raw,i)','report=None'),
        'tenant_boundary_removed':('backend/app/services/gre5e/outbox_pg.py','AND tenant_id=:tenant AND empresa_id=:empresa',''),
        'productive_cli_enabled':('backend/app/services/gre5e/worker.py','return 78','return 0'),
    }
    result={}
    for name,(path,old,new) in cases.items():
        data=(ROOT/path).read_bytes();assert old.encode() in data
        try:current_checks(overrides={path:data.replace(old.encode(),new.encode(),1)});result[name]=False
        except AssertionError:result[name]=True
    assert all(result.values()),'NEGATIVE_CONTROL_SURVIVED'
    return result


if __name__=='__main__':
    result=validate()
    if '--negative-controls' in sys.argv:result['negative_controls']=negative_controls()
    print(json.dumps(result,indent=2))
