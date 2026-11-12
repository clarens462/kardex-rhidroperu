"""Fresh commercial installation: initial ADMIN administers an operational ALMACEN user end to end.

Runs only against a disposable installation created by
.kardex-ai/diagnostics/kardex-commercial-web-gre-v1/commercial-install-v1/run_install.py (fresh migrate_install.py,
one organization per database). Real application, real login/JWT, real dependencies; no overrides.
"""
from types import SimpleNamespace
import asyncio, json, os, secrets, socket
import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.pool import NullPool

pytestmark=pytest.mark.skipif(not os.environ.get('KARDEX_COMMERCIAL_SU_URL'),reason='Use commercial-install-v1/run_install.py')
CODE=os.environ.get('KARDEX_COMMERCIAL_ORG_CODE','');NAME=os.environ.get('KARDEX_COMMERCIAL_ORG_NAME','')
# Phase 'install' bootstraps and operates; phase 'after_restart' runs after the runner restarted PostgreSQL.
AFTER_RESTART=os.environ.get('KARDEX_COMMERCIAL_PHASE')=='after_restart'
ADMIN_PW=os.environ.get('KARDEX_COMMERCIAL_ADMIN_PW') or secrets.token_urlsafe(24)
OPERATOR_PW=os.environ.get('KARDEX_COMMERCIAL_OPERATOR_PW') or secrets.token_urlsafe(18)
first_phase=pytest.mark.skipif(AFTER_RESTART,reason='install phase only')


class LocalLoop(asyncio.SelectorEventLoop):
    # Owned loopback self-pipe (same as the GRE E2E); the default network deny stays active.
    def _make_self_pipe(self):
        from kardex_test_network import permitir_tcp_local
        with socket.socket() as listener:
            listener.bind(('127.0.0.1',0));listener.listen(1)
            self._csock=socket.socket()
            with permitir_tcp_local(*listener.getsockname()):self._csock.connect(listener.getsockname())
            self._ssock,_=listener.accept()
        self._ssock.setblocking(False);self._csock.setblocking(False)
        self._internal_fds+=1;self._add_reader(self._ssock.fileno(),self._read_from_self)


def call(app,method,path,body=None,token=None):
    async def run():
        raw=b'' if body is None else json.dumps(body).encode();messages=[]
        async def receive():return dict(type='http.request',body=raw,more_body=False)
        async def send(message):messages.append(message)
        headers=[(b'content-type',b'application/json'),(b'content-length',str(len(raw)).encode())] if body is not None else []
        if token:headers.append((b'authorization',b'Bearer '+token.encode()))
        path_only,_,query=path.partition('?')
        await app(dict(type='http',asgi={'version':'3.0'},http_version='1.1',method=method,scheme='http',path=path_only,raw_path=path_only.encode(),
            query_string=query.encode(),root_path='',headers=headers,client=('127.0.0.1',0),server=('asgi.local',80)),receive,send)
        start=next(m for m in messages if m['type']=='http.response.start')
        content=b''.join(m.get('body',b'') for m in messages if m['type']=='http.response.body')
        return SimpleNamespace(status_code=start['status'],content=content,json=lambda:json.loads(content))
    with asyncio.Runner(loop_factory=LocalLoop) as runner:return runner.run(run())


@pytest.fixture(scope='module')
def installation():
    if AFTER_RESTART: pytest.skip('install phase only')
    su=create_engine(os.environ['KARDEX_COMMERCIAL_SU_URL'],poolclass=NullPool)
    assert su.url.host=='127.0.0.1' and su.url.port not in (5432,55435,55460)
    from scripts.install_clean import bootstrap_admin, provision_installation
    password=ADMIN_PW
    with su.begin() as c:
        assert c.exec_driver_sql('SELECT system_identifier::text FROM pg_control_system()').scalar_one()==os.environ['KARDEX_COMMERCIAL_ID']
        assert c.exec_driver_sql('SELECT count(*) FROM tenants').scalar_one()==0
        first=bootstrap_admin(c,codigo=CODE,nombre_organizacion=NAME,username='admin_inicial',nombre='Administrador inicial',password=password)
    counts=lambda c:{t:c.exec_driver_sql('SELECT count(*) FROM '+t).scalar_one() for t in ('tenants','roles','asignaciones_permiso','alcances_permiso','usuarios','auditoria','areas_organizacionales')}
    with su.begin() as c:
        before=counts(c)
        again=bootstrap_admin(c,codigo=CODE,nombre_organizacion=NAME,username='admin_inicial',nombre='Administrador inicial',password=password)
        after=counts(c)
    with su.begin() as c:
        with pytest.raises(RuntimeError,match='another organization'):
            provision_installation(c,codigo='OTRA_ORGANIZACION',nombre='Otra organización')
    yield SimpleNamespace(su=su,password=password,first=first,again=again,before=before,after=after)
    su.dispose()


@first_phase
def test_bootstrap_is_complete_minimal_and_idempotent(installation):
    i=installation
    assert i.first['admin_created'] and sorted(i.first['roles'])==['ADMIN','ALMACEN','CONSULTA','CONTABILIDAD','HSE','PROVEEDOR']
    assert i.first['grants']=={'ADMIN':121,'ALMACEN':58,'CONSULTA':18,'CONTABILIDAD':26,'HSE':84,'PROVEEDOR':0}
    assert not i.again['admin_created'] and i.again['admin_grants_added']==[] and i.before==i.after
    with i.su.connect() as c:
        assert c.exec_driver_sql('SELECT codigo,nombre FROM tenants').all()==[(CODE,NAME)]
        # Personal grants: only the initial ADMIN, tenant-scoped except company administration; no stock grant.
        personal=c.exec_driver_sql("""SELECT u.username,p.codigo,a.scope_mode,coalesce(string_agg(s.tipo_recurso||':'||s.recurso_clave,','),'')
            FROM asignaciones_permiso a JOIN usuarios u ON u.id=a.usuario_id JOIN permisos p ON p.id=a.permiso_id
            LEFT JOIN alcances_permiso s ON s.asignacion_permiso_id=a.id GROUP BY 1,2,3 ORDER BY 2""").all()
        tenant=str(c.exec_driver_sql('SELECT id FROM tenants').scalar_one())
        assert {r[0] for r in personal}=={'admin_inicial'} and len(personal)==18  # UAT-010: + areas.gestionar
        assert all(r[3]==('tenant:'+tenant if r[2]=='RESTRICTED' else '') for r in personal)
        assert {r[1] for r in personal if r[2]=='GLOBAL'}=={'empresas.crear','empresas.editar','empresas.estado.editar'}
        assert not any(r[1].startswith('stock.') for r in personal)
        audit=c.exec_driver_sql("SELECT usuario_id,detalle FROM auditoria WHERE accion='INSTALACION_INICIAL'").all()
        assert len(audit)==1 and audit[0][0]==i.first['admin_id'] and 'password' not in audit[0][1].lower()
        assert c.exec_driver_sql("SELECT count(*) FROM pg_roles WHERE rolname LIKE 'kardex%%' AND (rolsuper OR rolbypassrls OR rolcreaterole)").scalar_one()==0
        for table in ('stock_almacen','movimientos','requerimientos','ordenes_compra','proyectos','almacenes'):
            assert c.exec_driver_sql('SELECT count(*) FROM '+table).scalar_one()==0


@first_phase
def test_admin_creates_almacen_user_who_operates_but_cannot_administer(installation):
    from app.main import app
    i=installation
    login=call(app,'POST','/api/auth/login',dict(username='admin_inicial',password=i.password))
    assert login.status_code==200,login.content
    admin=login.json()['access_token']
    roles=call(app,'GET','/api/v2/roles',token=admin)
    assert roles.status_code==200,roles.content
    assert 'ALMACEN' in json.dumps(roles.json())
    warehouse=call(app,'POST','/api/almacenes',dict(codigo='ALM-01',nombre='Almacén central',direccion='Av. Ensayo 123',ubigeo='150101'),token=admin)
    assert warehouse.status_code==201,warehouse.content
    project=call(app,'POST','/api/proyectos',dict(nombre='Proyecto de prueba comercial'),token=admin)
    assert project.status_code in (200,201),project.content
    project_id=project.json()['id']
    supplier=call(app,'POST','/api/compras/catalogos/proveedores',dict(razon_social='Proveedor Comercial Ensayo S.A.C.'),token=admin)
    assert supplier.status_code==201,supplier.content
    me=call(app,'GET','/api/auth/me',token=admin).json()
    password=OPERATOR_PW
    created=call(app,'POST','/api/usuarios',dict(username='operador_almacen',nombre='Operador de almacén',email=None,password=password,
        rol='ALMACEN',area_organizacional_id=me['area_organizacional_id'],proveedor_id=None),token=admin)
    assert created.status_code==201,created.content   # previously 422: no ALMACEN role in a fresh tenant
    user_id=created.json()['id']
    assigned=call(app,'PUT',f'/api/proyectos/{project_id}/usuarios/{user_id}',dict(activo=True),token=admin)
    assert assigned.status_code in (200,201,204),assigned.content
    with i.su.connect() as c:
        assert c.execute(text('SELECT rol,tenant_id FROM usuarios WHERE id=:u'),dict(u=user_id)).one()==('ALMACEN',int(i.first['tenant_id']))
        assert c.execute(text('SELECT count(*) FROM asignaciones_permiso WHERE usuario_id=:u'),dict(u=user_id)).scalar_one()==0
        assert c.execute(text("SELECT count(*) FROM auditoria WHERE usuario_id=:a AND accion<>'INSTALACION_INICIAL'"),dict(a=i.first['admin_id'])).scalar_one()>=1
    login2=call(app,'POST','/api/auth/login',dict(username='operador_almacen',password=password))
    assert login2.status_code==200,login2.content
    operator=login2.json()['access_token']
    projects=call(app,'GET','/api/proyectos',token=operator)
    assert projects.status_code==200 and project_id in [p['id'] for p in (projects.json() if isinstance(projects.json(),list) else projects.json().get('items',[]))]
    product=call(app,'POST','/api/compras/catalogos/productos',dict(codigo='MAT-001',descripcion='Material de prueba comercial',unidad='UND'),token=operator)
    assert product.status_code==201,product.content
    for method,path,body in (('GET','/api/usuarios',None),
                             ('POST','/api/usuarios',dict(username='intruso',nombre='Intruso',email=None,password=secrets.token_urlsafe(12),rol='ADMIN',area_organizacional_id=me['area_organizacional_id'],proveedor_id=None)),
                             ('POST','/api/almacenes',dict(codigo='ALM-02',nombre='Otro almacén')),
                             ('PUT',f'/api/proyectos/{project_id}/usuarios/{user_id}',dict(activo=True)),
                             ('GET','/api/v2/roles',None)):
        denied=call(app,method,path,body,token=operator)
        assert denied.status_code==403,(method,path,denied.status_code,denied.content)
    with i.su.connect() as c:
        assert c.execute(text("SELECT count(*) FROM usuarios WHERE username='intruso'")).scalar_one()==0


@pytest.mark.skipif(not AFTER_RESTART,reason='after_restart phase only')
def test_data_persists_and_logins_work_after_postgres_restart():
    from app.main import app
    su=create_engine(os.environ['KARDEX_COMMERCIAL_SU_URL'],poolclass=NullPool)
    with su.connect() as c:
        assert c.exec_driver_sql('SELECT system_identifier::text FROM pg_control_system()').scalar_one()==os.environ['KARDEX_COMMERCIAL_ID']
        assert c.exec_driver_sql('SELECT codigo FROM tenants').scalars().all()==[CODE]
        assert c.exec_driver_sql('SELECT count(*) FROM roles WHERE es_sistema').scalar_one()==6
        assert sorted(c.exec_driver_sql('SELECT username,rol FROM usuarios').all())==[('admin_inicial','ADMIN'),('operador_almacen','ALMACEN')]
        assert c.exec_driver_sql("SELECT codigo FROM almacenes").scalars().all()==['ALM-01']
        assert c.exec_driver_sql("SELECT nombre FROM proyectos").scalars().all()==['Proyecto de prueba comercial']
        assert c.exec_driver_sql("SELECT count(*) FROM proveedores WHERE razon_social='Proveedor Comercial Ensayo S.A.C.'").scalar_one()==1
        assert c.exec_driver_sql("SELECT count(*) FROM productos WHERE codigo='MAT-001'").scalar_one()==1
        assert c.exec_driver_sql("SELECT count(*) FROM auditoria WHERE accion='INSTALACION_INICIAL'").scalar_one()==1
    su.dispose()
    admin=call(app,'POST','/api/auth/login',dict(username='admin_inicial',password=ADMIN_PW))
    operator=call(app,'POST','/api/auth/login',dict(username='operador_almacen',password=OPERATOR_PW))
    assert admin.status_code==200 and operator.status_code==200
    projects=call(app,'GET','/api/proyectos',token=operator.json()['access_token']).json()
    assert ['Proyecto de prueba comercial']==[p['nombre'] for p in (projects if isinstance(projects,list) else projects.get('items',[]))]
    assert call(app,'GET','/api/usuarios',token=operator.json()['access_token']).status_code==403
    assert call(app,'GET','/api/usuarios',token=admin.json()['access_token']).status_code==200
