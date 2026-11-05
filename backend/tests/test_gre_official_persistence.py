"""Real PostgreSQL successor tests on a fresh installation/template clone only.

Synthetic PKI/response fixtures exercise storage predicates, not official SUNAT
provenance. HTTPS local WorkerEnsayo always retains simulado=true. No external
connection, shared database, productive certificate or token request is allowed.
"""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import date
from pathlib import Path
from types import SimpleNamespace
import base64, hashlib, importlib.util, json, os, secrets, time, uuid
import pytest
from alembic.migration import MigrationContext
from alembic.operations import Operations
from fastapi import HTTPException
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from app.services.gre5e.contracts import Identidad, Estado, ErrorConector, Conflicto
from app.services.gre5e.outbox_pg import OutboxTrabajadorPostgres
from app.services.gre5e.outbox_backend import OutboxPreparacion
from app.services.gre5e.preparacion import _contexto
from app.services.gre5e.cdr_documentos import documento_cdr, cdr_envio
from app.services.gre5e.persistencia_oficial import PoliticaCdr
from app.services.gre5e.client import ConsultaOffline5E
from app.services.gre_cliente_offline import TicketRecibido
from app.services.gre_sunat import empaquetar
from app.services.gre_catalogos import ruc_valido
from test_gre_sunat_real import sunat_pki, cdr, IDN, env, _reset, transporte, hab, CRED, TOKEN, M

ROOT=Path(__file__).resolve().parents[2]
pytestmark=pytest.mark.skipif(not os.environ.get('KARDEX_OFFICIAL_CLONE_URL'),reason='Use official-persistence-v1/run_clone.py')


def migration(c, direction):
    # Pin all four server facts before EVERY migration, including downgrade.
    assert c.exec_driver_sql('SELECT system_identifier::text FROM pg_control_system()').scalar_one()==os.environ['KARDEX_OFFICIAL_CLONE_ID']
    assert c.exec_driver_sql('SELECT current_database()').scalar_one()=='gre_official_clone'
    assert Path(c.exec_driver_sql('SHOW data_directory').scalar_one()).resolve()==Path(os.environ['KARDEX_OFFICIAL_CLONE_DIRECTORY']).resolve()
    assert c.exec_driver_sql('SELECT inet_server_port()').scalar_one() not in (5432,55435,55460)
    spec=importlib.util.spec_from_file_location('successor_migration',ROOT/'deploy/migrations/d0e5f1a2026_official_persistence.py')
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    with Operations.context(MigrationContext.configure(c)):getattr(module,direction)()


@pytest.fixture(scope='module')
def database():
    su=create_engine(os.environ['KARDEX_OFFICIAL_CLONE_URL'],poolclass=NullPool)
    assert su.url.host=='127.0.0.1' and su.url.port not in (5432,55435,55460)
    with su.begin() as c:
        assert c.exec_driver_sql('SELECT version_num FROM alembic_version').scalar_one()=='c8f4e2a6d1b3'
        migration(c,'upgrade');migration(c,'downgrade');migration(c,'upgrade')
    from app.models.authorization import Tenant, AreaOrganizacional, Rol, AsignacionPermiso, AlcancePermiso
    from app.models.usuario import Usuario
    from app.models.empresa_gestionada import EmpresaGestionada
    from app.models.almacen import Almacen
    from app.models.gre import SerieGre
    from app.models.proveedor import Proveedor
    with Session(su) as db:
        db.add_all([Tenant(id=1,codigo='RHIDROPERU',nombre='Ensayo A'),Tenant(id=2,codigo='ENSAYO_B',nombre='Ensayo B')]);db.flush()
        db.add_all([AreaOrganizacional(id=n,tenant_id=n,codigo='ALMACEN',nombre='Área ensayo') for n in (1,2)]);db.flush()
        roles=('ADMIN','ALMACEN','HSE','CONTABILIDAD','CONSULTA','PROVEEDOR')
        for n,role in enumerate(roles,1):db.add(Rol(id=n,tenant_id=1,codigo=role,nombre=role,es_sistema=True))
        db.add(Proveedor(id=1,tenant_id=1,razon_social='Proveedor ficticio'));db.flush()
        for n,role in enumerate(roles,1):
            db.add(Usuario(id=n,username='synthetic_'+role,nombre='Ensayo '+role,password_hash='!disabled',rol=role,tenant_id=1,area_organizacional_id=1,rol_id=n,proveedor_id=1 if role=='PROVEEDOR' else None))
        db.flush()
        for role_id in range(1,7):
            for code in ('gre.ver','gre.preparar'):
                permission=db.scalar(text('SELECT id FROM permisos WHERE codigo=:code'),dict(code=code))
                grant=AsignacionPermiso(rol_id=role_id,permiso_id=permission,scope_mode='RESTRICTED');db.add(grant);db.flush()
                db.add(AlcancePermiso(asignacion_permiso_id=grant.id,permiso_id=permission,tipo_recurso='tenant',recurso_clave='1'))
        db.execute(text("INSERT INTO tenant_modulos(tenant_id,modulo_id,habilitado) SELECT 1,id,true FROM modulos WHERE codigo='warehouse'"))
        rucs=[str(n) for n in range(20000000000,20000000100) if ruc_valido(str(n))]
        db.add_all([EmpresaGestionada(id=1,tenant_id=1,ruc=IDN.ruc,nombre='Empresa A'),
                    EmpresaGestionada(id=2,tenant_id=1,ruc=rucs[1],nombre='Empresa A2'),
                    EmpresaGestionada(id=3,tenant_id=2,ruc=IDN.ruc,nombre='Empresa B')]);db.flush()
        db.add_all([Almacen(id=n,tenant_id=n,codigo='ALM-001',nombre='Almacén sintético') for n in (1,2)])
        db.add_all([SerieGre(id=n,tenant_id=1 if n<3 else 2,empresa_id=n,serie='T001') for n in (1,2,3)])
        db.commit()
    worker_password=secrets.token_urlsafe(30);app_password=secrets.token_urlsafe(30)
    with su.begin() as c:
        driver=c.connection.driver_connection
        from psycopg import sql
        for name,password in [('gre_official_worker',worker_password),('kardex_app',app_password)]:
            verifier=driver.pgconn.encrypt_password(password.encode(),name.encode(),b'scram-sha-256').decode()
            if name=='gre_official_worker':c.exec_driver_sql('CREATE ROLE gre_official_worker LOGIN NOSUPERUSER NOBYPASSRLS NOINHERIT')
            driver.execute(sql.SQL('ALTER ROLE {} PASSWORD {}').format(sql.Identifier(name),sql.Literal(verifier)))
        c.exec_driver_sql('GRANT kardex_gre_worker TO gre_official_worker WITH INHERIT TRUE, SET FALSE')
        c.exec_driver_sql("INSERT INTO gre5e_worker_scope(rolname,tenant_id,empresa_id) VALUES('gre_official_worker',1,1)")
    options={'options':'-c lock_timeout=5000 -c statement_timeout=15000'}
    worker=create_engine(su.url.set(username='gre_official_worker',password=worker_password),poolclass=NullPool,connect_args=options)
    app=create_engine(su.url.set(username='kardex_app',password=app_password),poolclass=NullPool)
    yield SimpleNamespace(su=su,worker=worker,app=app)
    worker.dispose();app.dispose();su.dispose()


@pytest.fixture
def policy(sunat_pki):
    return PoliticaCdr(1,1,IDN.ruc,'SYNTHETIC CLONE POLICY ONLY',(sunat_pki['ca'],),(('2335','RECHAZADA'),))


def new_row(database,policy,*,simulado=False):
    """Real INSERT as least-privileged backend; direct fixture evidence is never an emission claim.

    Productive preparation verification is tested separately. This fixture creates
    protocol-shaped bytes to exercise PostgreSQL, RLS, leases, hashes and audit.
    """
    from app.models.gre import GuiaRemision
    with Session(database.su) as db:
        guide=GuiaRemision(tenant_id=1,empresa_id=1,clave_idempotencia=str(uuid.uuid4()),hash_contenido='0'*64,
            estado='CORRELATIVO_RESERVADO',serie_id=1,correlativo=100000+int(uuid.uuid4().int%900000),origen_almacen_id=1,
            destino_tipo='TERCERO',entrega={},partida={},llegada={},destinatario={'remitente':{'ruc':IDN.ruc}},
            transporte={},motivo='01',modalidad='02',fecha_inicio_traslado=date.today(),peso_bruto=1,creado_por_id=1)
        db.add(guide);db.flush();i=Identidad(1,1,guide.id,1,IDN.ruc,'T001',guide.correlativo);db.commit()
    from lxml import etree as E
    ns={'cbc':'urn:oasis:names:specification:ubl:schema:xsd:CommonBasicComponents-2','cac':'urn:oasis:names:specification:ubl:schema:xsd:CommonAggregateComponents-2'}
    root=E.Element('{urn:oasis:names:specification:ubl:schema:xsd:DespatchAdvice-2}DespatchAdvice',nsmap=ns)
    E.SubElement(root,'{'+ns['cbc']+'}ID').text=i.documento
    party=E.SubElement(E.SubElement(E.SubElement(root,'{'+ns['cac']+'}DespatchSupplierParty'),'{'+ns['cac']+'}Party'),'{'+ns['cac']+'}PartyIdentification')
    E.SubElement(party,'{'+ns['cbc']+'}ID').text=i.ruc
    xml=E.tostring(root);payload=empaquetar(i.nombre,xml)['archivo'];zipdata=base64.b64decode(payload['arcGreZip'])
    receipt={} if simulado else dict(origen='SUNAT_HTTPS',perfil_sha256=policy.sha256,firma_sha256='1'*64,aprobacion_referencia='SYNTHETIC STORAGE FIXTURE ONLY')
    envio=str(uuid.uuid4())
    with Session(database.app) as db:
        _contexto(db,1,i.guia_id,'gre.preparar')
        db.execute(text('''INSERT INTO gre_outbox_5e(id,tenant_id,empresa_id,guia_id,actor_id,ruc,serie,correlativo,operacion_id,xml,zip,hash_xml,hash_zip,simulado,recibo)
            VALUES(:id,1,1,:g,1,:r,'T001',:n,:op,:xml,:zip,:hx,:hz,:sim,CAST(:receipt AS jsonb))'''),
            dict(id=envio,g=i.guia_id,r=i.ruc,n=i.correlativo,op=str(uuid.uuid4()),xml=xml,zip=zipdata,hx=hashlib.sha256(xml).hexdigest(),hz=payload['hashZip'],sim=simulado,receipt=json.dumps(receipt)))
        repo=OutboxPreparacion(db);row=repo._row(db.connection(),i,envio)
        repo._event(db.connection(),i,row,'PREPARAR');repo.pendiente(i,envio);db.commit()
    return i,envio


def send_ticket(repo,i,envio,policy):
    claim=repo.reclamar(i,envio,'ENVIO');ticket=str(uuid.uuid4())
    repo.finalizar_oficial(i,envio,claim,politica=policy,ticket_recibido=TicketRecibido(ticket,'2026-10-31T12:00:00'),transporte_simulado=False)
    return ticket


def response(data):return ConsultaOffline5E('0',data,())


def test_migration_cycle_and_least_privileges(database):
    with database.su.connect() as c:
        assert c.exec_driver_sql("SELECT relrowsecurity AND relforcerowsecurity FROM pg_class WHERE oid='gre_outbox_5e'::regclass").scalar_one()
        assert not c.exec_driver_sql("SELECT has_table_privilege('gre_official_worker','usuarios','UPDATE')").scalar_one()
        assert not c.exec_driver_sql("SELECT has_table_privilege('gre_official_worker','stock_almacen','UPDATE')").scalar_one()
        assert not c.exec_driver_sql("SELECT has_column_privilege('kardex_app','gre_outbox_5e','aceptacion_sunat','UPDATE')").scalar_one()


@pytest.mark.parametrize('code,expected',[('0','ACEPTADA'),('2335','RECHAZADA')])
def test_real_pg_terminal_storage_contract_with_synthetic_signed_fixture(database,policy,sunat_pki,code,expected):
    i,envio=new_row(database,policy);repo=OutboxTrabajadorPostgres(database.worker)
    ticket=send_ticket(repo,i,envio,policy);claim=repo.reclamar(i,envio,'CONSULTA')
    data=cdr(sunat_pki,doc=i.documento,name='R-'+i.nombre,code=code)
    row=repo.finalizar_oficial(i,envio,claim,politica=policy,ticket_consultado=ticket,respuesta=response(data),transporte_simulado=False)
    assert row['estado']==expected and row['cdr_confiable'] and row['aceptacion_sunat']==(code=='0')
    assert len(repo.eventos(i,envio))==row['version']+1
    doc=documento_cdr(i,row,ticket_consultado=ticket);assert doc.contenido==data and not doc.simulado
    with Session(database.app) as db:assert cdr_envio(db,1,i.guia_id).contenido==data
    # Terminal rows cannot be claimed or resent after restart.
    assert OutboxTrabajadorPostgres(database.worker).reclamar(i,envio,'CONSULTA') is None
    with database.su.begin() as c:
        with pytest.raises(RuntimeError,match='EXPLICIT_RECOVERY'):migration(c,'downgrade')


@pytest.mark.parametrize('change',['tamper','foreign_ruc','foreign_ticket','wrong_policy','local_transport'])
def test_untrusted_or_unbound_result_cannot_be_accepted(database,policy,sunat_pki,change):
    i,envio=new_row(database,policy);repo=OutboxTrabajadorPostgres(database.worker)
    ticket=send_ticket(repo,i,envio,policy);claim=repo.reclamar(i,envio,'CONSULTA')
    data=cdr(sunat_pki,doc=i.documento,name='R-'+i.nombre,tamper=change=='tamper',ruc='20999999991' if change=='foreign_ruc' else i.ruc)
    if change=='tamper':
        row=repo.finalizar_oficial(i,envio,claim,politica=policy,ticket_consultado=ticket,respuesta=response(data),transporte_simulado=False)
        assert not row['cdr_confiable'] and not row['aceptacion_sunat'] and row['estado']=='RESULTADO_DESCONOCIDO'
    else:
        with pytest.raises((ErrorConector,ValueError)):
            repo.finalizar_oficial(i,envio,claim,politica=replace(policy,referencia='another') if change=='wrong_policy' else policy,
                ticket_consultado=str(uuid.uuid4()) if change=='foreign_ticket' else ticket,respuesta=response(data),transporte_simulado=change=='local_transport')
        assert not repo.obtener(i,envio)['aceptacion_sunat']


@pytest.mark.parametrize('change',['tenant','empresa','ruc','no_worker'])
def test_worker_scope_is_real_postgresql_identity(database,policy,change):
    i,envio=new_row(database,policy);repo=OutboxTrabajadorPostgres(database.app if change=='no_worker' else database.worker)
    with pytest.raises(ErrorConector):repo.obtener(replace(i,**({'tenant_id':2} if change=='tenant' else {'empresa_id':2} if change=='empresa' else {'ruc':'20100070970'} if change=='ruc' else {})),envio)


@pytest.mark.parametrize('statement',[
    'UPDATE gre_outbox_5e SET simulado=false,version=version+1 WHERE id=:id',
    "UPDATE gre_outbox_5e SET aceptacion_sunat=true,cdr_confiable=true,estado='ACEPTADA',version=version+1 WHERE id=:id",
    "UPDATE gre_outbox_5e SET estado='ACEPTADA',version=version+1 WHERE id=:id",
    "UPDATE gre_outbox_5e SET recibo=jsonb_build_object('password','NO_SECRET_FIXTURE'),version=version+1 WHERE id=:id",
    'DELETE FROM gre_outbox_5e WHERE id=:id',
])
def test_database_negative_controls_reject_direct_writes(database,policy,statement):
    i,envio=new_row(database,policy,simulado=True)
    from sqlalchemy.exc import DBAPIError
    with pytest.raises(DBAPIError):
        with database.worker.begin() as c:c.execute(text(statement),dict(id=envio))
    assert OutboxTrabajadorPostgres(database.worker).obtener(i,envio)['simulado']


def test_audit_insert_failure_rolls_back_ticket_and_fencing(database,policy):
    i,envio=new_row(database,policy);repo=OutboxTrabajadorPostgres(database.worker);claim=repo.reclamar(i,envio,'ENVIO')
    with database.su.begin() as c:
        c.exec_driver_sql("CREATE FUNCTION public.fixture_fail_audit() RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN RAISE EXCEPTION 'SYNTHETIC AUDIT FAILURE'; END $$")
        c.exec_driver_sql('CREATE TRIGGER fixture_fail BEFORE INSERT ON gre_outbox_eventos_5e FOR EACH ROW EXECUTE FUNCTION public.fixture_fail_audit()')
    try:
        from sqlalchemy.exc import DBAPIError
        with pytest.raises(DBAPIError):repo.finalizar_oficial(i,envio,claim,politica=policy,ticket_recibido=TicketRecibido(str(uuid.uuid4()),'2026-10-31T12:00:00'),transporte_simulado=False)
        row=repo.obtener(i,envio);assert row['ticket'] is None and row['version']==claim['version'] and str(row['lease_id'])==claim['token']
    finally:
        with database.su.begin() as c:c.exec_driver_sql('DROP TRIGGER fixture_fail ON gre_outbox_eventos_5e');c.exec_driver_sql('DROP FUNCTION public.fixture_fail_audit()')


def test_concurrency_restart_and_expired_unknown_send(database,policy):
    i,envio=new_row(database,policy);repo=OutboxTrabajadorPostgres(database.worker,lease_seconds=.05)
    with ThreadPoolExecutor(max_workers=2) as pool:
        claims=list(pool.map(lambda _:repo.reclamar(i,envio,'ENVIO'),range(2)))
    assert sum(c is not None for c in claims)==1
    claim=next(c for c in claims if c);time.sleep(.08)
    restarted=OutboxTrabajadorPostgres(database.worker);row=restarted.recuperar(i,envio)
    assert row['estado']=='RESULTADO_DESCONOCIDO' and row['ticket'] is None
    assert restarted.reclamar(i,envio,'ENVIO') is None
    with pytest.raises(Conflicto):restarted.finalizar_oficial(i,envio,claim,politica=policy,ticket_recibido=TicketRecibido(str(uuid.uuid4()),'2026-10-31T12:00:00'),transporte_simulado=False)


def test_ticket_pending_poll_and_transport_failure_survive_new_engine(database,policy):
    i,envio=new_row(database,policy);repo=OutboxTrabajadorPostgres(database.worker);ticket=send_ticket(repo,i,envio,policy)
    claim=repo.reclamar(i,envio,'CONSULTA')
    row=repo.finalizar_oficial(i,envio,claim,politica=policy,ticket_consultado=ticket,respuesta=ConsultaOffline5E('98',None,()),transporte_simulado=False)
    assert row['estado']=='EN_PROCESAMIENTO'
    database.worker.dispose();restarted=OutboxTrabajadorPostgres(database.worker)
    claim=restarted.reclamar(i,envio,'CONSULTA')
    row=restarted.finalizar_oficial(i,envio,claim,politica=policy,error=TimeoutError(),transporte_simulado=False)
    assert row['ticket']==uuid.UUID(ticket) and row['estado']=='RESULTADO_DESCONOCIDO'
    assert restarted.reclamar(i,envio,'ENVIO') is None


@pytest.mark.parametrize('actor,allowed',[(1,True),(2,True),(3,False),(4,False),(5,False),(6,False)])
def test_cdr_six_role_boundary_and_no_cdr_404(database,policy,actor,allowed):
    i,envio=new_row(database,policy,simulado=True)
    with Session(database.app) as db:
        with pytest.raises(HTTPException) as error:cdr_envio(db,actor,i.guia_id)
        assert error.value.status_code==(404 if allowed else 403)


def local_worker(database,i,envio,env):
    """Real local TLS, with a preloaded synthetic token: zero OAuth requests."""
    from datetime import datetime,timezone,timedelta
    from app.services.gre5e.oauth import TokenOAuth
    from app.services.gre5e.worker import WorkerEnsayo
    from app.services.gre5e.sunat_real import ClienteSunatGre
    from app.services.gre5e.packet import integridad
    client=ClienteSunatGre(transporte(env),hab(ruc=i.ruc),lambda r:CRED)
    client._token=TokenOAuth(TOKEN,'JWT',datetime.now(timezone.utc)+timedelta(minutes=10))
    class Policy:
        def exigir(self,identidad,permiso):
            assert identidad==i and permiso=='gre.preparar'
    return WorkerEnsayo(OutboxTrabajadorPostgres(database.worker),client,Policy(),i)


@pytest.mark.parametrize('code,tamper',[('0',False),('2335',False),('0',True)])
def test_local_https_worker_persists_synthetic_results_without_official_flags_or_token_request(database,policy,sunat_pki,env,code,tamper):
    i,envio=new_row(database,policy,simulado=True);worker=local_worker(database,i,envio,env)
    row=worker.procesar(envio)
    assert row['ticket'] and row['estado']=='ENVIADA_CON_TICKET'
    data=cdr(sunat_pki,doc=i.documento,name='R-'+i.nombre,code=code,tamper=tamper)
    M.consulta=dict(codRespuesta='0',indCdrGenerado='1',arcCdr=base64.b64encode(data).decode())
    row=worker.procesar(envio)
    assert row['simulado'] and not row['aceptacion_sunat'] and not row['cdr_confiable']
    assert row['estado']=='RESULTADO_DESCONOCIDO' and bytes(row['cdr'])==data
    assert len(worker.conector.repo.eventos(i,envio))==row['version']+1
    assert M.ct_token==[] and len(M.envios)==1
    with Session(database.app) as db:
        doc=cdr_envio(db,1,i.guia_id)
        assert doc.simulado and not doc.aceptacion_sunat and doc.nombre.startswith('SIMULADO-')


def test_local_worker_cannot_dispatch_official_row(database,policy,env):
    i,envio=new_row(database,policy);worker=local_worker(database,i,envio,env)
    with pytest.raises(ErrorConector,match='OFICIAL'):worker.procesar(envio)
    assert M.ct_token==[] and M.envios==[]


def test_local_https_response_lost_and_restart_never_resends(database,policy,env,monkeypatch):
    i,envio=new_row(database,policy,simulado=True);worker=local_worker(database,i,envio,env)
    client=worker.conector.cliente._cliente;send=client.enviar
    def lost(*args):
        send(*args)
        raise TimeoutError('synthetic lost response')
    monkeypatch.setattr(client,'enviar',lost)
    assert worker.procesar(envio)['estado']=='RESULTADO_DESCONOCIDO'
    restarted=local_worker(database,i,envio,env)
    for _ in range(2):assert restarted.procesar(envio)['ticket'] is None
    assert len(M.envios)==1 and M.ct_token==[]


def test_local_https_concurrent_workers_dispatch_once(database,policy,env):
    i,envio=new_row(database,policy,simulado=True)
    workers=[local_worker(database,i,envio,env) for _ in range(2)]
    with ThreadPoolExecutor(max_workers=2) as pool:list(pool.map(lambda w:w.procesar(envio),workers))
    assert len(M.envios)==1 and M.ct_token==[]


def test_backend_idempotence_and_demo_promotion_rejected(database,policy,sunat_pki):
    from app.services.gre5e.packet import integridad
    i,envio=new_row(database,policy,simulado=True)
    with Session(database.app) as db:
        _contexto(db,1,i.guia_id,'gre.preparar');repo=OutboxPreparacion(db);row=repo.obtener(i,envio)
        # Adapter-level fixture, not a claim of complete XSD/productive signing.
        packet=SimpleNamespace(identidad=i,xml=bytes(row['xml']),zip=bytes(row['zip']),hash_xml=row['hash_xml'],hash_zip=row['hash_zip'],_certificado=sunat_pki['ca'])
        packet.comprobar=lambda:integridad(i,packet.xml,packet.zip,packet.hash_xml,packet.hash_zip)
        again=repo.preparar(i,packet,row['operacion_id'])
        assert str(again['id'])==envio and again['version']==row['version']
        with pytest.raises(Conflicto):repo.preparar(i,packet,str(uuid.uuid4()))
        with pytest.raises(ErrorConector,match='DEMO_NO_PUEDE_SER_OFICIAL'):
            repo.preparar(i,packet,row['operacion_id'],configuracion_oficial=dict(habilitacion=hab(),politica=policy,anclas_emisor=(sunat_pki['ca'],)))
        assert repo.obtener(i,envio)['simulado']


def test_download_http_authentication_roles_headers_and_integrity(database,policy,sunat_pki):
    from fastapi import FastAPI
    import asyncio, socket
    from kardex_test_network import permitir_tcp_local
    class LocalLoop(asyncio.SelectorEventLoop):
        # Windows asyncio needs a TCP self-pipe. Register only this owned
        # ephemeral loopback pair; never relax the default network deny policy.
        def _make_self_pipe(self):
            with socket.socket() as listener:
                listener.bind(('127.0.0.1',0));listener.listen(1)
                self._csock=socket.socket()
                with permitir_tcp_local(*listener.getsockname()):self._csock.connect(listener.getsockname())
                self._ssock,_=listener.accept()
            self._ssock.setblocking(False);self._csock.setblocking(False)
            self._internal_fds+=1;self._add_reader(self._ssock.fileno(),self._read_from_self)
    class AsgiClient:
        # Exercise the actual ASGI app/router/dependencies without an optional
        # HTTP client package or any HTTP socket. Assertions below stay intact.
        async def __aenter__(self):return self
        async def __aexit__(self,*args):pass
        async def get(self,path):
            messages=[]
            async def receive():return dict(type='http.request',body=b'',more_body=False)
            async def send(message):messages.append(message)
            scope=dict(type='http',asgi={'version':'3.0'},http_version='1.1',method='GET',scheme='http',
                path=path,raw_path=path.encode(),query_string=b'',root_path='',headers=[],client=('127.0.0.1',0),server=('asgi.local',80))
            await app(scope,receive,send)
            start=next(m for m in messages if m['type']=='http.response.start')
            return SimpleNamespace(status_code=start['status'],headers={k.decode().lower():v.decode() for k,v in start['headers']},
                content=b''.join(m.get('body',b'') for m in messages if m['type']=='http.response.body'))
    from app.api.gre import router
    from app.database.connection import get_db
    from app.core.dependencies import obtener_usuario_actual
    from app.models.usuario import Usuario
    app=FastAPI();app.include_router(router)
    def session():
        with Session(database.app) as db:yield db
    app.dependency_overrides[get_db]=session
    i,envio=new_row(database,policy,simulado=True)
    repo=OutboxTrabajadorPostgres(database.worker);claim=repo.reclamar(i,envio,'ENVIO');ticket=str(uuid.uuid4())
    repo.finalizar(i,envio,claim,Estado.ENVIADA_CON_TICKET,issue='TICKET_SIMULADO',recibo=dict(ticket=ticket,fecha='2026-10-31T12:00:00',origen='SIMULADOR_LOCAL',aceptacion_sunat=False))
    data=cdr(sunat_pki,doc=i.documento,name='R-'+i.nombre);claim=repo.reclamar(i,envio,'CONSULTA')
    repo.finalizar(i,envio,claim,Estado.RESULTADO_DESCONOCIDO,issue='CDR_NO_CONFIABLE',cdr=data,
        recibo=dict(ticket=ticket,origen='SIMULADOR_LOCAL',aceptacion_sunat=False,cdr_sha256=hashlib.sha256(data).hexdigest(),codigo_cdr_observado='0'))
    path=f'/api/gre/guias/{i.guia_id}/envio/cdr'
    async def exercise():
        async with AsgiClient() as client:
            assert (await client.get(path)).status_code==401
            for actor in range(1,7):
                def authenticated_actor():
                    with Session(database.app) as db:return db.get(Usuario,actor)
                app.dependency_overrides[obtener_usuario_actual]=authenticated_actor
                result=await client.get(path)
                assert result.status_code==(200 if actor in (1,2) else 403)
                if actor in (1,2):
                    assert result.content==data and result.headers['cache-control']=='no-store'
                    assert result.headers['x-kardex-simulado']=='true' and result.headers['x-kardex-aceptacion-sunat']=='false'
            app.dependency_overrides[obtener_usuario_actual]=lambda:Usuario(id=1)
            # Corruption is injected only as clone superuser; production triggers stay
            # enabled for all backend/worker operations and reject such tampering.
            with database.su.begin() as c:
                c.exec_driver_sql('SET LOCAL session_replication_role=replica')
                c.execute(text("UPDATE gre_outbox_eventos_5e SET hash_evento=:hash WHERE envio_id=:id"),dict(hash='f'*64,id=envio))
            assert (await client.get(path)).status_code==409
    with asyncio.Runner(loop_factory=LocalLoop) as runner:runner.run(exercise())
