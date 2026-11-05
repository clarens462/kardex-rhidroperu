"""Web storage boundary, independent of the developer workstation ACL."""
import pytest
from test_multi_tenant_warehouse import companies, raw_call

@pytest.mark.parametrize('path', [
    '/api/compras/documentos/1/archivo',
    '/api/cotizaciones/1/archivo',
    '/api/contabilidad/movimientos/1/evidencia',
    '/api/hse/maar/1/evidencias/1/archivo',
])
def test_web_file_download_requires_identity_before_resource_lookup(companies, monkeypatch, path):
    import app.core.security as security
    monkeypatch.setattr(security, 'crear_access_token', lambda *args: ('', None))
    status, body, _ = raw_call(companies, path=path)
    assert status == 401 and b'backend/storage' not in body

@pytest.mark.parametrize('prefix', ['/storage/', '/static/', '/backend/storage/'])
def test_web_storage_has_no_public_mount(companies, monkeypatch, tmp_path, prefix):
    import app.core.security as security
    from app.main import app
    from starlette.routing import Mount
    from fastapi.routing import iter_route_contexts
    secret = tmp_path/'private.pdf'
    secret.write_bytes(b'%PDF-PRIVATE-SYNTHETIC')
    assert not any(isinstance(route, Mount) for route in app.routes)
    assert all('storage' not in ctx.path for ctx in iter_route_contexts(app.routes))
    monkeypatch.setattr(security, 'crear_access_token', lambda *args: ('', None))
    status, body, _ = raw_call(companies, path=prefix+'private.pdf')
    assert status == 404 and b'PRIVATE-SYNTHETIC' not in body
    assert secret.read_bytes() == b'%PDF-PRIVATE-SYNTHETIC'
