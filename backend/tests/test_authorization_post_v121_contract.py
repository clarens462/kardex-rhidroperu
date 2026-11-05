"""Active static replacement for the two preserved V121 global assertions."""
from pathlib import Path
import runpy
import shutil
import pytest


def contract():
    return runpy.run_path(str(Path(__file__).resolve().parents[2] / '.kardex-ai/tools/authorization_static_contract.py'))


def test_post_v121_exact_authorized_inventory_and_legacy_accounting():
    result = contract()['validate']()
    assert result['preserved_entries'] == 133
    assert result['authorized_extensions'] == 7


def test_post_v121_rejects_inventory_and_security_regressions(tmp_path):
    root = Path(__file__).resolve().parents[2]
    scope = contract()
    # Mutations occur solely in a temporary source copy. These must fail even
    # when the global count remains 140 (permission, role, method and scope).
    for directory in ('backend/app/api',):
        shutil.copytree(root / directory, tmp_path / directory)
    paths = {'backend/tests/test_permission_route_batch_v121.py'}
    import json
    manifest = json.loads(scope['CONTRACT'].read_text(encoding='utf-8'))
    paths.update(row['file'] for row in manifest['reviewed_nodes'])
    for relative in paths:
        target = tmp_path / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes((root / relative).read_bytes())
    mutations = [
        ('backend/app/api/empresas_gestionadas.py', "requerir_permiso('empresas.crear',", "requerir_permiso('empresas.editar',"),
        ('backend/app/api/empresas_gestionadas.py', "'CONTABILIDAD', 'CONSULTA')", "'CONTABILIDAD', 'CONSULTA', 'PROVEEDOR')"),
        ('backend/app/api/empresas_gestionadas.py', "@router.post('',", "@router.get('',"),
        ('backend/app/api/empresas_gestionadas.py', 'EmpresaGestionada.tenant_id == usuario.tenant_id', 'EmpresaGestionada.tenant_id == 1'),
        ('backend/app/api/compras.py', 'Almacen.tenant_id == usuario_actual.tenant_id', 'Almacen.tenant_id == 1'),
        ('backend/app/services/empresa_gestionada.py', 'EmpresaGestionada.tenant_id == actor.tenant_id', 'EmpresaGestionada.tenant_id == 1'),
        ('backend/app/api/compras.py', 'def almacenes_permitidos(', "def unexpected_permission(u=requerir_permiso('historial.ver')): pass\n\ndef almacenes_permitidos("),
    ]
    scope['validate'](tmp_path)
    for relative, old, new in mutations:
        target = tmp_path / relative
        original = target.read_bytes()
        source = original.decode('utf-8-sig')
        assert old in source
        # The purchase module also contains the same predicate in its list;
        # mutate the reviewed detail handler (the last occurrence).
        target.write_text(new.join(source.rsplit(old, 1)), encoding='utf-8')
        with pytest.raises(AssertionError):
            scope['validate'](tmp_path)
        target.write_bytes(original)
