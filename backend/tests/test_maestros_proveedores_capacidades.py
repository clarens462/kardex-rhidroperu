"""Projection contract only: simulated PDP, no database connections or writes."""
from types import SimpleNamespace

import pytest

from app.api import configuracion_integrada as endpoint
from app.services import onboarding_autorizacion


@pytest.mark.parametrize('role', ['ADMIN', 'ALMACEN', 'HSE', 'CONTABILIDAD', 'CONSULTA', 'PROVEEDOR'])
@pytest.mark.parametrize('allowed', [True, False])
def test_supplier_capabilities_project_pdp_context_without_role_inference(monkeypatch, role, allowed):
    actor = SimpleNamespace(id=71, tenant_id=29, rol=role)
    db = object()
    calls = []
    codes = {'cotizaciones.catalogos.proveedores.ver', 'catalogos.proveedores.crear'}

    def context(actual_db, actual_actor, code):
        assert actual_db is db and actual_actor is actor
        return {'tenant_id': actor.tenant_id, 'tipo_recurso': 'catalogo'}

    def pdp(actual_db, actual_actor, code, **kwargs):
        assert actual_db is db and actual_actor is actor
        assert kwargs == {'tenant_id': 29, 'tipo_recurso': 'catalogo'}
        calls.append(code)
        return allowed if code in codes else False

    monkeypatch.setattr(endpoint, 'contexto_permiso_catalogo', context)
    monkeypatch.setattr(endpoint, 'tiene_permiso', pdp)
    monkeypatch.setattr(onboarding_autorizacion, 'permitido', lambda *_: False)
    result = endpoint.capacidades(db=db, actor=actor)
    assert all(result[code] is allowed for code in codes)
    assert all(calls.count(code) == 1 for code in codes)
    assert result['compras.catalogos.productos.ver'] is False
    assert result['onboarding.ver'] is False
