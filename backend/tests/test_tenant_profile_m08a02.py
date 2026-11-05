"""M08 contracts on disposable in-memory SQLite; PDP/audit adapters simulated.

No PostgreSQL access, migration execution or real grants. Persistence behavior
tested here does not certify PostgreSQL locking or production audit hooks.
"""
import asyncio
from hashlib import sha256
from io import BytesIO
from types import SimpleNamespace
import pytest
from fastapi import HTTPException, Response, UploadFile
from PIL import Image
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session
from app.api import tenant_profile as api
from app.models.authorization import Tenant


@pytest.fixture
def ctx(monkeypatch, tmp_path):
    engine=create_engine('sqlite://')
    Tenant.__table__.create(engine)
    with engine.begin() as conn:
        conn.exec_driver_sql('CREATE TABLE tenant_branding(tenant_id INTEGER PRIMARY KEY, version INTEGER, logo_storage_key TEXT, logo_sha256 TEXT, logo_mime_type TEXT, logo_size_bytes INTEGER, actualizado_en TEXT)')
        conn.connection.driver_connection.create_function('now',0,lambda:'2026-10-25')
    db=Session(engine,expire_on_commit=False)
    db.add_all([Tenant(id=1,codigo='TEST_A',nombre='Cliente A'),Tenant(id=2,codigo='TEST_B',nombre='Cliente B')]);db.commit()
    actor=SimpleNamespace(id=11,tenant_id=1,rol='ADMIN',grant=True,scope='RESTRICTED')
    calls=[];audits=[]
    monkeypatch.setattr(api,'PRIVATE_BASE',tmp_path/'private')
    monkeypatch.setattr(api,'resolver_rol_efectivo',lambda db,a:a.rol)
    def decision(db,a,code,**kwargs):
        calls.append((code,kwargs))
        assert kwargs['resolver_tenant_recurso'](db,'tenant',str(a.tenant_id))==a.tenant_id
        return SimpleNamespace(permitido=a.grant,scope_mode=a.scope)
    monkeypatch.setattr(api,'evaluar_permiso',decision)
    monkeypatch.setattr(api,'registrar_auditoria',lambda db,**kw:audits.append((actor.tenant_id,kw)))
    yield SimpleNamespace(db=db,actor=actor,calls=calls,audits=audits,root=tmp_path/'private')
    db.close();engine.dispose()


def profile(c): return api.consultar_perfil(Response(),c.db,c.actor)
def patch(c,name='Nuevo cliente',version='"0"'):
    return api.actualizar_nombre(api.EditarNombre(nombre=name),Response(),version,c.db,c.actor)
def image(fmt='PNG'):
    out=BytesIO();Image.new('RGB',(12,10),'blue').save(out,format=fmt);return out.getvalue()
def upload(c,data=None,version='"0"'):
    return asyncio.run(api.subir_logo(Response(),UploadFile(filename='../../evil.html',file=BytesIO(image() if data is None else data)),version,c.db,c.actor))


def test_read_identity_and_resource_context(ctx):
    response=Response();p=api.consultar_perfil(response,ctx.db,ctx.actor)
    assert (p.tenant_id,p.nombre,p.version,p.tiene_logo,p.puede_editar)==(1,'Cliente A',0,False,True)
    assert response.headers['etag']=='"0"' and response.headers['cache-control']=='private, no-store'
    assert ctx.calls[-1][0]=='tenant.perfil.editar'
    assert ctx.calls[-1][1]['recurso_clave']==1


def test_update_and_tenant_independence(ctx):
    assert patch(ctx,'  Cliente   actualizado ').nombre=='Cliente actualizado'
    assert profile(ctx).version==1
    ctx.actor.tenant_id=2
    assert profile(ctx).nombre=='Cliente B' and profile(ctx).version==0
    assert patch(ctx,'Cliente segundo').version==1
    ctx.actor.tenant_id=1
    assert profile(ctx).nombre=='Cliente actualizado'
    assert ctx.audits[0][0]==1 and ctx.audits[0][1]['entidad']=='TENANT'


@pytest.mark.parametrize('role',['ALMACEN','HSE','CONTABILIDAD','CONSULTA','PROVEEDOR'])
def test_no_automatic_role_privileges(ctx,role):
    ctx.actor.rol=role
    with pytest.raises(HTTPException) as exc:patch(ctx)
    assert exc.value.status_code==403
    assert not ctx.audits


@pytest.mark.parametrize('scope,grant',[('RESTRICTED',False),('GLOBAL',True),('INVALID',True)])
def test_admin_requires_explicit_restricted_permission(ctx,scope,grant):
    ctx.actor.scope=scope;ctx.actor.grant=grant
    assert not profile(ctx).puede_editar
    with pytest.raises(HTTPException) as exc:patch(ctx)
    assert exc.value.status_code==403


@pytest.mark.parametrize('value,status',[(None,428),('0',409),('W/"0"',409),('"1"',409),('*',409)])
def test_if_match_validation(ctx,value,status):
    with pytest.raises(HTTPException) as exc:patch(ctx,version=value)
    assert exc.value.status_code==status and profile(ctx).version==0


def test_stale_client_conflict(ctx):
    patch(ctx)
    with pytest.raises(HTTPException) as exc:patch(ctx,'Segundo cliente')
    assert exc.value.status_code==409 and profile(ctx).nombre=='Nuevo cliente'


@pytest.mark.parametrize('fmt',['PNG','JPEG','WEBP'])
def test_valid_bytes_normalized_private_hash(ctx,fmt):
    p=upload(ctx,image(fmt));assert p.tiene_logo and p.version==1
    row=api._branding(ctx.db,1);path=api._path_for_storage(row['logo_storage_key'],1)
    assert path.is_file() and row['logo_mime_type']=='image/webp'
    assert sha256(path.read_bytes()).hexdigest()==row['logo_sha256']
    response=api.obtener_logo(ctx.db,ctx.actor)
    assert response._verified_content==path.read_bytes() and response.headers['cache-control']=='private, no-store'


@pytest.mark.parametrize('data',[b'<svg onload="evil()"/>',b'<html>evil</html>',b'\x89PNG\r\n\x1a\nFAKE',image()+b'<script>evil</script>',image()[:20]])
def test_false_malicious_truncated_formats(ctx,data):
    with pytest.raises(HTTPException) as exc:upload(ctx,data)
    assert exc.value.status_code==422 and not list(ctx.root.rglob('*.webp'))


def test_empty_and_oversized(ctx):
    for data in (b'',b'x'*(api.MAX_UPLOAD+1)):
        with pytest.raises(HTTPException) as exc:upload(ctx,data)
        assert exc.value.status_code==413


def test_animation_rejected(ctx):
    out=BytesIO();Image.new('RGB',(8,8),'red').save(out,format='WEBP',save_all=True,append_images=[Image.new('RGB',(8,8),'blue')],duration=100)
    with pytest.raises(HTTPException) as exc:upload(ctx,out.getvalue())
    assert exc.value.status_code==422


def test_replace_remove_and_no_cross_tenant_logo(ctx):
    upload(ctx);old=api._path_for_storage(api._branding(ctx.db,1)['logo_storage_key'],1)
    upload(ctx,image('JPEG'),'"1"');assert not old.exists()
    new=api._path_for_storage(api._branding(ctx.db,1)['logo_storage_key'],1)
    ctx.actor.tenant_id=2
    with pytest.raises(HTTPException) as exc:api.obtener_logo(ctx.db,ctx.actor)
    assert exc.value.status_code==404
    ctx.actor.tenant_id=1
    assert not api.quitar_logo(Response(),'"2"',ctx.db,ctx.actor).tiene_logo
    assert not new.exists() and profile(ctx).version==3


def test_integrity_failure(ctx):
    upload(ctx);path=api._path_for_storage(api._branding(ctx.db,1)['logo_storage_key'],1)
    content=path.read_bytes();path.write_bytes(b'x'*len(content))
    with pytest.raises(HTTPException) as exc:api.obtener_logo(ctx.db,ctx.actor)
    assert exc.value.status_code==500


@pytest.mark.parametrize('key',['tenant_2/'+'a'*32+'.webp','tenant_1/../../secret','tenant_1/'+'A'*32+'.webp'])
def test_unsafe_storage_keys(ctx,key):
    with pytest.raises(HTTPException):api._path_for_storage(key,1)


def test_failed_commit_removes_new_and_retains_old(ctx,monkeypatch):
    upload(ctx);old=api._path_for_storage(api._branding(ctx.db,1)['logo_storage_key'],1)
    monkeypatch.setattr(ctx.db,'commit',lambda:(_ for _ in ()).throw(RuntimeError('simulated database failure')))
    with pytest.raises(RuntimeError):upload(ctx,image('JPEG'),'"1"')
    assert old.exists() and len(list(ctx.root.rglob('*.webp')))==1
    assert profile(ctx).version==1


def test_no_logo_and_provider_read(ctx):
    with pytest.raises(HTTPException) as exc:api.obtener_logo(ctx.db,ctx.actor)
    assert exc.value.status_code==404
    ctx.actor.rol='PROVEEDOR'
    with pytest.raises(HTTPException) as exc:profile(ctx)
    assert exc.value.status_code==403


def test_two_managed_companies_are_not_tenant_identity(ctx):
    ctx.db.execute(text('CREATE TABLE empresas_gestionadas(id INTEGER, tenant_id INTEGER, nombre TEXT)'))
    ctx.db.execute(text("INSERT INTO empresas_gestionadas VALUES(10,1,'Legal principal'),(11,1,'Legal vinculada'),(20,2,'Legal ajena')"))
    ctx.db.commit()
    before=ctx.db.execute(text('SELECT * FROM empresas_gestionadas ORDER BY id')).all()
    patch(ctx,'Identidad compartida')
    assert profile(ctx).nombre=='Identidad compartida'
    assert ctx.db.execute(text('SELECT * FROM empresas_gestionadas ORDER BY id')).all()==before


def test_actual_auth_dependency_allows_isolated_core_router(ctx,monkeypatch):
    """Execute real dependency with simulated principal lookup and scope binding."""
    from fastapi import Request
    from fastapi.security import HTTPAuthorizationCredentials
    from app.core import dependencies
    from app.services import proyecto_scope
    bindings=[]
    monkeypatch.setattr(dependencies,'decodificar_access_token',lambda token:{'sub':'11'})
    monkeypatch.setattr(dependencies,'resolver_rol_efectivo',lambda db,a:a.rol)
    monkeypatch.setattr(proyecto_scope,'configurar_scope_proyectos',lambda db,a,r:bindings.append((a.tenant_id,r)))
    ctx.actor.activo=True
    class PrincipalLookup:
        def get(self,model,id): return ctx.actor
        def execute(self,*a,**kw): raise AssertionError('Core profile must not depend on Warehouse entitlement or tenant code')
    for tenant in (1,2):
        ctx.actor.tenant_id=tenant
        for endpoint in (api.consultar_perfil,api.actualizar_nombre,api.obtener_logo,api.subir_logo,api.quitar_logo):
            request=Request({'type':'http','endpoint':endpoint})
            actor=dependencies.obtener_usuario_actual(request,HTTPAuthorizationCredentials(scheme='Bearer',credentials='contract-only'),PrincipalLookup())
            assert actor is ctx.actor
    assert len(bindings)==10 and set(bindings)=={(1,'ADMIN'),(2,'ADMIN')}


def test_extra_tenant_fields_rejected():
    from pydantic import ValidationError
    with pytest.raises(ValidationError):api.EditarNombre(nombre='Seguro',tenant_id=2)


def test_exclusive_file_creation_preserves_existing(ctx,monkeypatch):
    fixed='a'*32
    path=api._path_for_storage('tenant_1/'+fixed+'.webp',1)
    path.parent.mkdir(parents=True);path.write_bytes(b'existing')
    monkeypatch.setattr(api,'uuid4',lambda:SimpleNamespace(hex=fixed))
    with pytest.raises(FileExistsError):upload(ctx)
    assert path.read_bytes()==b'existing' and profile(ctx).version==0
