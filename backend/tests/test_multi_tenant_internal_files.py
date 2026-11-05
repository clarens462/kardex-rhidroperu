"""MT-11 storage attacks use disposable files and the existing A/B fixtures."""
import json
import subprocess
import asyncio
from hashlib import sha256
from pathlib import Path

import pytest
from fastapi import HTTPException
from sqlalchemy import text, select
from sqlalchemy.orm import Session

from app.services.documento_compra import guardar_archivo_exclusivo, ruta_empresarial_documento
from test_multi_tenant_warehouse import companies, create_file_purchase, raw_call, upload_body, call


@pytest.mark.parametrize('side', ['A', 'B'])
def test_audit_permission_never_restores_revoked_project_scope(internal, side):
    from test_multi_tenant_warehouse import transaction_projects, transaction_payload
    db, users, ids = internal
    transaction_projects(internal)
    for j, current in enumerate(('A', 'B')):
        db.execute(text("INSERT INTO asignaciones_permiso(id,usuario_id,permiso_id,scope_mode,activo) SELECT :id,:user,id,'GLOBAL',TRUE FROM permisos WHERE codigo='auditoria.ver'"),
                   dict(id=-1190000-j, user=users[current, 'ALMACEN'].id))
    status, result = call(internal, side, 'ALMACEN', method='POST', path='/api/entregas', body=transaction_payload(internal, side))
    assert status == 201, result
    mid = result['movimiento_id']
    status, audit = call(internal, side, 'ALMACEN', path='/api/auditoria')
    assert status == 200 and any(r['entidad_id'] == mid for r in audit['items'])
    before = snapshot(db)
    db.execute(text('UPDATE usuarios_proyectos SET activo=FALSE WHERE usuario_id=:user'), dict(user=users[side, 'ALMACEN'].id))
    status, audit = call(internal, side, 'ALMACEN', path='/api/auditoria')
    assert status == 200 and all(r['entidad_id'] != mid for r in audit['items']) and audit['total'] == 0
    assert snapshot(db) == before
    assert any(r['entidad_id'] == mid for r in call(internal, side, path='/api/auditoria')[1]['items'])


def test_offline_seed_requires_actor_and_remains_company_local(companies, monkeypatch):
    import importlib.util
    from app.models.inspeccion_hse import ChecklistHSE
    source = Path(__file__).parents[1]/'scripts/seed_hse_botiquin.py'
    spec = importlib.util.spec_from_file_location('seed_mt11', source)
    seed = importlib.util.module_from_spec(spec); spec.loader.exec_module(seed)
    db, users, ids = companies
    with pytest.raises(SystemExit): seed.main([])
    counter = 990100000
    for side in ('A', 'B'):
        db.execute(text("INSERT INTO asignaciones_permiso(id,usuario_id,permiso_id,scope_mode,activo) SELECT :id,:user,id,'GLOBAL',TRUE FROM permisos WHERE codigo='checklists.crear'"),
                   dict(id=ids[side]['tenant']*1000, user=users[side, 'ADMIN'].id))
        for _, _, code, _ in seed.ITEMS:
            counter += 1
            db.execute(text("INSERT INTO productos(id,codigo,descripcion,unidad,tenant_id) VALUES(:id,:code,'Synthetic seed product','UND',:tenant)"),
                       dict(id=counter, code=code, tenant=ids[side]['tenant']))
    def session():
        return Session(bind=db.bind, autoflush=False, expire_on_commit=False, join_transaction_mode='create_savepoint')
    monkeypatch.setattr(seed, 'SessionLocal', session)
    for side in ('A', 'B'):
        seed.main(['--usuario-id', str(users[side, 'ADMIN'].id)])
        rows = db.execute(text('SELECT tenant_id,id FROM checklists_hse WHERE codigo=:code'), dict(code=seed.CHECKLIST_CODIGO)).all()
        assert any(r.tenant_id == ids[side]['tenant'] for r in rows)
        before = snapshot(db)
        count = db.scalar(text('SELECT count(*) FROM checklists_hse'))
        seed.main(['--usuario-id', str(users[side, 'ADMIN'].id)])
        assert db.scalar(text('SELECT count(*) FROM checklists_hse')) == count and snapshot(db) == before
    before = snapshot(db)
    with pytest.raises(HTTPException): seed.main(['--usuario-id', str(users['A', 'CONSULTA'].id)])
    assert snapshot(db) == before


@pytest.fixture
def internal(companies):
    db, users, ids = companies
    for side in ('A', 'B'):
        for j, code in enumerate(('movimientos.ver', 'inventario.catalogos.ver', 'inventario.ver',
                                  'movimientos.revision.editar', 'auditoria.ver')):
            db.execute(text("INSERT INTO asignaciones_permiso(id,usuario_id,permiso_id,scope_mode,activo) SELECT :id,:user,id,'GLOBAL',TRUE FROM permisos WHERE codigo=:code"),
                       dict(id=ids[side]['tenant']*10000-j, user=users[side, 'ADMIN'].id, code=code))
    return companies


def snapshot(db):
    tables = ('movimientos', 'movimiento_detalles', 'lotes', 'stock_almacen', 'auditoria', 'expedientes_compra', 'documentos_compra')
    return {t: db.execute(text('SELECT to_jsonb(t)::text FROM '+t+' t ORDER BY to_jsonb(t)::text')).scalars().all() for t in tables}


@pytest.mark.parametrize('side', ['A', 'B'])
def test_internal_reports_document_control_audit_and_generic_annulment(internal, side, monkeypatch, tmp_path):
    from app.services import documento_compra as files
    monkeypatch.setattr(files, 'STORAGE_COMPRAS', tmp_path/'compras')
    db, users, ids = internal
    foreign = 'B' if side == 'A' else 'A'
    own = create_file_purchase(internal, side)
    other = create_file_purchase(internal, foreign)
    status, movements = call(internal, side, path='/api/movimientos', query=b'pagina=1&limite=1')
    assert status == 200 and movements['total'] == 1, movements
    assert movements['items'][0]['id'] == own
    assert call(internal, side, path=f'/api/movimientos/{own}')[0] == 200
    assert call(internal, side, path=f'/api/movimientos/{other}')[0] == 404
    for path in ('/api/movimientos/catalogos/proveedores', '/api/reportes/inventario/catalogos'):
        status, data = call(internal, side, path=path)
        assert status == 200 and 'SUPPLIER_'+foreign not in json.dumps(data), data
    status, report = call(internal, side, path='/api/reportes/inventario', query=b'fecha_desde=2026-10-13&fecha_hasta=2026-10-13')
    assert status == 200 and report['kpis']['total_movimientos'] == 1, report
    assert str(other) not in json.dumps(report)
    status, control = call(internal, side, path='/api/compras/documentacion')
    assert status == 200 and control['total_registros'] == 1, control
    assert control['items'][0]['movimiento_id'] == own
    body, ctype = upload_body()
    assert raw_call(internal, side, method='POST', path=f'/api/compras/{own}/documentos', body=body, content_type=ctype)[0] == 201
    before = snapshot(db)
    assert call(internal, side, method='PATCH', path=f'/api/compras/documentacion/{other}/revision', body=dict(estado='OBSERVADA', observacion='Synthetic'))[0] == 404
    assert call(internal, side, method='POST', path=f'/api/anulaciones/movimiento/{other}', query=b'motivo=Synthetic')[0] == 400
    assert snapshot(db) == before
    status, revision = call(internal, side, method='PATCH', path=f'/api/compras/documentacion/{own}/revision', body=dict(estado='OBSERVADA', observacion='Synthetic'))
    assert status == 200, revision
    status, audit = call(internal, side, path='/api/auditoria')
    assert status == 200 and all(row['usuario_id'] == users[side, 'ADMIN'].id for row in audit['items']), audit
    status, integrity = call(internal, side, path='/api/integridad')
    assert status == 200 and integrity['productos_stock'] == 1 and integrity['movimientos'] == 1, integrity
    assert call(internal, side, method='POST', path=f'/api/anulaciones/movimiento/{own}', query=b'motivo=Synthetic')[0] == 200
    assert db.scalar(text('SELECT estado FROM movimientos WHERE id=:id'), dict(id=own)) == 'ANULADO'
    assert db.scalar(text('SELECT estado FROM movimientos WHERE id=:id'), dict(id=other)) == 'CONFIRMADO'


@pytest.mark.parametrize('service', ['integridad', 'control', 'annulment'])
def test_internal_unbound_context_denied_without_effects(companies, service):
    from app.services.integridad import validar_integridad_kardex
    from app.services.control_documentario import listar_control_documentario
    from app.services.anulacion_movimiento import anular_movimiento
    db, users, ids = companies
    before = snapshot(db)
    with pytest.raises(HTTPException) as error:
        if service == 'integridad': validar_integridad_kardex(db)
        elif service == 'control': listar_control_documentario(db, 'ADMIN')
        else: anular_movimiento(db, 1, None, 'Synthetic')
    assert error.value.status_code == 403
    assert snapshot(db) == before


@pytest.mark.parametrize('service', ['product', 'supplier', 'purchase_link', 'audit'])
def test_shared_service_capability_and_unbound_audit_denied(companies, service):
    from app.services.catalogos_compra import crear_producto_compra, crear_proveedor_compra
    from app.services.compra_requerimiento import finalizar_vinculo_compra_requerimiento
    from app.services.auditoria import registrar_auditoria
    from app.schemas.compra import CompraProductoCrear, CompraProveedorCrear
    db, users, ids = companies
    before = snapshot(db)
    with pytest.raises(HTTPException) as error:
        if service == 'product':
            crear_producto_compra(db, CompraProductoCrear(codigo='DENIED', descripcion='Synthetic', unidad='UND'), users['A', 'CONSULTA'].id)
        elif service == 'supplier':
            crear_proveedor_compra(db, CompraProveedorCrear(razon_social='DENIED'), users['A', 'CONSULTA'].id)
        elif service == 'purchase_link':
            finalizar_vinculo_compra_requerimiento(db, requerimiento_id=1, cotizacion_id=1, movimiento_financiero_id=1, compra_movimiento_id=1, usuario_id=users['A', 'CONSULTA'].id)
        else:
            registrar_auditoria(db, usuario_id=users['A', 'ADMIN'].id, accion='DENIED', entidad='PRODUCTO')
    assert error.value.status_code == 403
    assert snapshot(db) == before


@pytest.mark.parametrize('service', ['project_create', 'project_rename', 'project_state', 'document_list', 'document_download'])
def test_project_and_document_internal_services_require_independent_capability(companies, service):
    from app.services.proyecto_scope import contexto_operativo_verificado
    from app.services.proyecto import crear_proyecto, renombrar_proyecto, cambiar_estado_proyecto
    from app.services.documento_compra import listar_documentos_compra, obtener_archivo_documento_compra
    from app.schemas.proyecto import ProyectoCrear
    db, users, ids = companies
    actor = users['A', 'CONSULTA']
    contexto_operativo_verificado(db, actor.id)
    before = snapshot(db)
    with pytest.raises(HTTPException) as error:
        if service == 'project_create': crear_proyecto(db, datos=ProyectoCrear(nombre='Denied'), usuario_id=actor.id)
        elif service == 'project_rename': renombrar_proyecto(db, proyecto_id=1, nombre='Denied', usuario_id=actor.id)
        elif service == 'project_state': cambiar_estado_proyecto(db, proyecto_id=1, activo=False, usuario_id=actor.id)
        elif service == 'document_list': listar_documentos_compra(db, 1, 'CONSULTA')
        else: obtener_archivo_documento_compra(db, 1, 'CONSULTA')
    assert error.value.status_code == 403
    assert snapshot(db) == before


@pytest.mark.parametrize('side', ['A', 'B'])
def test_real_login_binds_company_and_audit_before_token_response(companies, side):
    from app.core.security import generar_hash_password
    db, users, ids = companies
    user = users[side, 'ADMIN']
    password = 'Synthetic-MT11-Password'
    username = ('mt_'+side+'_ADMIN').lower()
    db.execute(text('UPDATE usuarios SET username=:username,password_hash=:hash WHERE id=:id'), dict(username=username, hash=generar_hash_password(password), id=user.id))
    status, login = call(companies, side, method='POST', path='/api/auth/login', body=dict(username=username, password=password))
    assert status == 200 and login['access_token'] and login['usuario']['id'] == user.id
    assert db.execute(text("SELECT tenant_id,usuario_id FROM auditoria WHERE accion='LOGIN'")).all() == [(ids[side]['tenant'], user.id)]
    before = snapshot(db)
    assert call(companies, side, method='POST', path='/api/auth/login', body=dict(username='mt_'+side+'_ADMIN', password='invalid'))[0] == 401
    assert snapshot(db) == before


@pytest.mark.parametrize('path', ['/api/movimientos', '/api/reportes/inventario', '/api/compras/documentacion', '/api/auditoria', '/api/integridad'])
def test_internal_no_permission_or_role_denied(companies, path):
    before = snapshot(companies[0])
    assert call(companies, 'A', 'CONSULTA', path=path)[0] == 403
    assert snapshot(companies[0]) == before


@pytest.mark.parametrize('existing', ['temporary', 'destination'])
def test_exclusive_publication_preserves_collision_and_foreign_file(tmp_path, existing):
    temp, dest = tmp_path/'.own.tmp', tmp_path/'own.pdf'
    foreign = tmp_path/'foreign.pdf'
    foreign.write_bytes(b'FOREIGN')
    target = temp if existing == 'temporary' else dest
    target.write_bytes(b'PREEXISTING')
    with pytest.raises(HTTPException):
        guardar_archivo_exclusivo(temp, dest, b'NEW')
    assert target.read_bytes() == b'PREEXISTING'
    assert foreign.read_bytes() == b'FOREIGN'
    if existing == 'destination':
        assert not temp.exists()


def test_exclusive_publication_success_and_failed_publication_cleanup(tmp_path, monkeypatch):
    temp, dest = tmp_path/'.own.tmp', tmp_path/'own.pdf'
    guardar_archivo_exclusivo(temp, dest, b'OWN')
    assert dest.read_bytes() == b'OWN' and not temp.exists()
    import app.services.documento_compra as service
    def fail(*args):
        raise OSError('synthetic publication failure')
    monkeypatch.setattr(service.os, 'link', fail)
    with pytest.raises(HTTPException):
        guardar_archivo_exclusivo(temp, tmp_path/'new.pdf', b'NEW')
    assert dest.read_bytes() == b'OWN' and not temp.exists()
    assert not (tmp_path/'new.pdf').exists()


@pytest.mark.parametrize('attack', ['absolute', 'traversal', 'backslash', 'drive', 'foreign', 'ads'])
@pytest.mark.parametrize('family', ['compras', 'cotizaciones', 'finanzas', 'maar'])
def test_stored_path_boundary_rejects_noncanonical_and_foreign_paths(tmp_path, attack, family):
    storage = tmp_path/family
    suffix = Path('2026/10/RESOURCE_1')
    relative = f'{family}/tenant_1/{suffix.as_posix()}/own.pdf'
    own = tmp_path/relative
    own.parent.mkdir(parents=True)
    own.write_bytes(b'OWN')
    assert ruta_empresarial_documento(storage, relative, 'own.pdf', suffix, 1) == own
    bad = {'absolute': str(own), 'traversal': f'{family}/tenant_1/../tenant_1/{suffix.as_posix()}/own.pdf',
           'backslash': relative.replace('/', '\\'), 'drive': 'C:/secret.pdf',
           'foreign': relative.replace('tenant_1', 'tenant_2'), 'ads': relative+':secret'}[attack]
    with pytest.raises(HTTPException):
        ruta_empresarial_documento(storage, bad, 'own.pdf', suffix, 1)
    assert own.read_bytes() == b'OWN'


@pytest.mark.parametrize('family', ['compras', 'cotizaciones', 'finanzas', 'maar'])
def test_legacy_exact_resource_directory_compatibility(tmp_path, family):
    storage = tmp_path/family
    relative = f'{family}/2026/10/RESOURCE_1/legacy.pdf'
    old = tmp_path/relative
    old.parent.mkdir(parents=True)
    old.write_bytes(b'LEGACY')
    assert ruta_empresarial_documento(storage, relative, 'legacy.pdf', Path('2026/10/RESOURCE_1'), 1).read_bytes() == b'LEGACY'


def test_windows_junction_escape_rejected(tmp_path):
    # Junctions are the actual deployment-platform directory-redirection threat.
    storage, foreign = tmp_path/'compras', tmp_path/'foreign'
    storage.mkdir(); foreign.mkdir()
    secret = foreign/'own.pdf'; secret.write_bytes(b'FOREIGN')
    junction = storage/'tenant_1'
    result = subprocess.run(['cmd', '/c', 'mklink', '/J', str(junction), str(foreign)], capture_output=True)
    assert result.returncode == 0, 'JUNCTION_FIXTURE_FAILED'
    try:
        with pytest.raises(HTTPException):
            ruta_empresarial_documento(storage, 'compras/tenant_1/own.pdf', 'own.pdf', Path('.'), 1)
        assert secret.read_bytes() == b'FOREIGN'
    finally:
        # Remove only the junction itself; never recurse into its target.
        junction.rmdir()


@pytest.mark.parametrize('method,http_range,status', [
    ('GET', None, 200), ('HEAD', None, 200), ('GET', 'bytes=0-3', 206),
    ('GET', 'bytes=0-1,4-5', 206), ('GET', 'bytes=999-1000', 416),
    ('GET', 'bad-range', 400),
])
def test_download_snapshot_prevents_late_swap_and_preserves_range_contract(tmp_path, method, http_range, status):
    from app.core.file_response import VerifiedFileResponse
    path = tmp_path/'own.pdf'; content = b'%PDF-1.4\nOWN'
    path.write_bytes(content)
    response = VerifiedFileResponse(path, expected_sha256=sha256(content).hexdigest(), expected_size=len(content),
                                    media_type='application/pdf', filename='own.pdf', headers={'Cache-Control': 'private, no-store'})
    path.write_bytes(b'FOREIGN-SECRET')
    async def invoke():
        messages = []
        async def receive(): return {'type': 'http.disconnect'}
        async def send(message): messages.append(message)
        scope = {'type': 'http', 'method': method, 'headers': [] if http_range is None else [(b'range', http_range.encode())],
                 'extensions': {'http.response.pathsend': {}}}
        await response(scope, receive, send)
        return messages
    messages = asyncio.run(invoke())
    assert messages[0]['status'] == status
    assert all(m['type'] != 'http.response.pathsend' for m in messages)
    raw = b''.join(m.get('body', b'') for m in messages)
    assert b'FOREIGN-SECRET' not in raw
    if method == 'HEAD': assert raw == b''
    elif http_range is None: assert raw == content
    elif http_range == 'bytes=0-3': assert raw == content[:4]
    elif http_range == 'bytes=0-1,4-5':
        assert b'%P' in raw and b'-1' in raw
        assert int(dict(messages[0]['headers'])[b'content-length']) == len(raw)


def test_download_hash_mismatch_denied_before_any_response(tmp_path):
    from app.core.file_response import VerifiedFileResponse
    path = tmp_path/'own.pdf'; path.write_bytes(b'FOREIGN')
    with pytest.raises(HTTPException):
        VerifiedFileResponse(path, expected_sha256=sha256(b'ORIGINAL').hexdigest(), expected_size=7)


@pytest.mark.parametrize('side', ['A', 'B'])
def test_actual_download_absolute_tamper_and_static_url_denied(companies, monkeypatch, tmp_path, side):
    from app.services import documento_compra as service
    monkeypatch.setattr(service, 'STORAGE_COMPRAS', tmp_path/'compras')
    movement = create_file_purchase(companies, side)
    body, ctype = upload_body()
    status, response, _ = raw_call(companies, side, method='POST', path=f'/api/compras/{movement}/documentos', body=body, content_type=ctype)
    assert status == 201, response
    doc = json.loads(response)['id']
    db = companies[0]
    relative = db.scalar(text('SELECT ruta_relativa FROM documentos_compra WHERE id=:id'), dict(id=doc))
    own = tmp_path/relative
    download = f'/api/compras/documentos/{doc}/archivo'
    assert raw_call(companies, side, path=download)[0] == 200
    assert raw_call(companies, 'B' if side == 'A' else 'A', path=download)[0] == 404
    for prefix in ('/storage/', '/static/', '/backend/storage/'):
        assert raw_call(companies, side, path=prefix+relative)[0] == 404
    db.execute(text('UPDATE documentos_compra SET ruta_relativa=:path WHERE id=:id'), dict(path=str(own), id=doc))
    assert raw_call(companies, side, path=download)[0] == 500
    assert own.read_bytes() == b'%PDF-1.4\nMT-SYNTHETIC'
