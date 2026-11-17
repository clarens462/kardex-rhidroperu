"""GRE end to end on the V10 candidate, disposable PostgreSQL only (run_e2e_gre.py). Everything synthetic; no SUNAT host.

User creates the guide through the real API -> validates -> reserves the number -> preparar-envio (XML, signature, XSD,
ZIP, hash, outbox) -> gre5e worker (`worker.py simular` code path) over real TLS against the in-process SUNAT simulator ->
ticket -> polling -> CDR -> state the UI reads -> protected XML/CDR downloads.

Simulated rows may show the verdict carried by their synthetic CDR, always fuente=SIMULACION and valido_sunat=False.
The OFFICIAL path is rehearsed with a synthetic PKI only (CA-issued emitter certificate from a fake custody, CDR anchor
of the simulator, TLS redirected to loopback): it proves that only a policy-verified CDR yields ACEPTADA/RECHAZADA.
"""
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
import base64, hashlib, json, os, secrets, shutil, ssl, uuid
import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.hazmat.primitives.serialization import pkcs12
from cryptography.x509.oid import NameOID
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from app.services.gre_catalogos import ruc_valido
from app.services.gre5e.contracts import ErrorConector, Identidad
from app.services.gre5e.outbox_pg import OutboxTrabajadorPostgres
from app.services.gre5e.simulador import SimuladorSunat
from app.services.gre5e.worker import AutorizadorAmbito, WorkerEnsayo, main as worker_main
from kardex_test_network import permitir_tcp_local
from test_gre_local_e2e import asgi

pytestmark = pytest.mark.skipif(not (os.environ.get('KARDEX_OFFICIAL_CLONE_URL') and os.environ.get('KARDEX_E2E_BUNDLE_SOURCE')),
                                reason='Use .kardex-ai/tools/gre_e2e/run_e2e_gre.py')
RUC = '20000000001'
RUCS = [str(n) for n in range(20000000000, 20000000100) if ruc_valido(str(n))]


@pytest.fixture(scope='module')
def database():
    su = create_engine(os.environ['KARDEX_OFFICIAL_CLONE_URL'], poolclass=NullPool)
    with su.begin() as c:
        assert c.exec_driver_sql('SELECT system_identifier::text FROM pg_control_system()').scalar_one() == os.environ['KARDEX_OFFICIAL_CLONE_ID']
        assert c.exec_driver_sql('SELECT current_database()').scalar_one() == 'gre_official_clone'
        assert c.exec_driver_sql('SELECT inet_server_port()').scalar_one() not in (5432, 55630, 55791)
        assert c.exec_driver_sql("SELECT to_regclass('public.gre5e_worker_scope') IS NOT NULL").scalar_one()  # d0e5 is in the V10 history
    from app.models.authorization import Tenant, AreaOrganizacional, Rol, AsignacionPermiso, AlcancePermiso
    from app.models.usuario import Usuario
    from app.models.empresa_gestionada import EmpresaGestionada
    from app.models.almacen import Almacen
    from app.models.gre import SerieGre
    from app.models.proveedor import Proveedor
    from app.models.producto import Producto
    from app.models.stock import StockAlmacen
    with Session(su) as db:
        db.add_all([Tenant(id=1, codigo='RHIDROPERU', nombre='Ensayo A'), Tenant(id=2, codigo='ENSAYO_B', nombre='Ensayo B')]); db.flush()
        db.add_all([AreaOrganizacional(id=n, tenant_id=n, codigo='ALMACEN', nombre='Área ensayo') for n in (1, 2)]); db.flush()
        roles = ('ADMIN', 'ALMACEN', 'HSE', 'CONTABILIDAD', 'CONSULTA', 'PROVEEDOR')
        for n, role in enumerate(roles, 1): db.add(Rol(id=n, tenant_id=1, codigo=role, nombre=role, es_sistema=True))
        db.add(Proveedor(id=1, tenant_id=1, razon_social='Proveedor ficticio')); db.flush()
        for n, role in enumerate(roles, 1):
            db.add(Usuario(id=n, username='synthetic_' + role, nombre='Ensayo ' + role, password_hash='!disabled', rol=role, tenant_id=1,
                           area_organizacional_id=1, rol_id=n, proveedor_id=1 if role == 'PROVEEDOR' else None))
        db.flush()
        for role_id in (1, 2):   # GRE operational roles only
            for code in ('gre.ver', 'gre.preparar'):
                permission = db.scalar(text('SELECT id FROM permisos WHERE codigo=:code'), dict(code=code))
                grant = AsignacionPermiso(rol_id=role_id, permiso_id=permission, scope_mode='RESTRICTED'); db.add(grant); db.flush()
                db.add(AlcancePermiso(asignacion_permiso_id=grant.id, permiso_id=permission, tipo_recurso='tenant', recurso_clave='1'))
        db.execute(text('''INSERT INTO asignaciones_permiso(rol_id,permiso_id,activo,scope_mode)
            SELECT 1,id,TRUE,'GLOBAL' FROM permisos WHERE codigo='movimientos.entregas.simular\''''))
        db.execute(text("INSERT INTO tenant_modulos(tenant_id,modulo_id,habilitado) SELECT 1,id,true FROM modulos WHERE codigo='warehouse'"))
        db.add_all([EmpresaGestionada(id=1, tenant_id=1, ruc=RUC, nombre='Empresa A'), EmpresaGestionada(id=2, tenant_id=1, ruc=RUCS[1], nombre='Empresa A2'),
                    EmpresaGestionada(id=3, tenant_id=2, ruc=RUC, nombre='Empresa B')]); db.flush()
        db.add_all([Almacen(id=n, tenant_id=n, codigo='ALM-001', nombre='Almacén sintético', direccion='Av. Ensayo 123', ubigeo='150101') for n in (1, 2)])
        db.add_all([SerieGre(id=n, tenant_id=1 if n < 3 else 2, empresa_id=n, serie='T001') for n in (1, 2, 3)]); db.flush()
        product = Producto(tenant_id=1, codigo='E2E-001', descripcion='Material sintético de ensayo', unidad='UND'); db.add(product); db.flush()
        db.add(StockAlmacen(almacen_id=1, producto_id=product.id, cantidad=1000, reservado=0)); db.commit(); producto_id = product.id
    worker_password = secrets.token_urlsafe(30); app_password = secrets.token_urlsafe(30)
    with su.begin() as c:
        driver = c.connection.driver_connection
        from psycopg import sql
        for name, password in [('gre_official_worker', worker_password), ('kardex_app', app_password)]:
            verifier = driver.pgconn.encrypt_password(password.encode(), name.encode(), b'scram-sha-256').decode()
            if name == 'gre_official_worker': c.exec_driver_sql('CREATE ROLE gre_official_worker LOGIN NOSUPERUSER NOBYPASSRLS NOINHERIT')
            driver.execute(sql.SQL('ALTER ROLE {} PASSWORD {}').format(sql.Identifier(name), sql.Literal(verifier)))
        c.exec_driver_sql('GRANT kardex_gre_worker TO gre_official_worker WITH INHERIT TRUE, SET FALSE')
        c.exec_driver_sql("INSERT INTO gre5e_worker_scope(rolname,tenant_id,empresa_id) VALUES('gre_official_worker',1,1)")
    worker_url = su.url.set(username='gre_official_worker', password=worker_password)
    worker = create_engine(worker_url, poolclass=NullPool, connect_args={'options': '-c lock_timeout=5000 -c statement_timeout=15000'})
    app = create_engine(su.url.set(username='kardex_app', password=app_password), poolclass=NullPool)
    yield SimpleNamespace(su=su, worker=worker, app=app, worker_url=worker_url.render_as_string(hide_password=False), producto_id=producto_id)
    worker.dispose(); app.dispose(); su.dispose()


@pytest.fixture(scope='module')
def material(tmp_path_factory):
    """DEMO signing material (self-signed CN SINTETICO) and the public, hash-verified XSD bundle."""
    base = tmp_path_factory.mktemp('gre-material'); shutil.copytree(Path(os.environ['KARDEX_E2E_BUNDLE_SOURCE']).resolve(), base / 'bundle')
    firmas = {}
    for ruc in (RUC, RUCS[1]):
        key = rsa.generate_private_key(public_exponent=65537, key_size=2048); now = datetime.now(timezone.utc)
        name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, 'EMISOR SINTETICO E2E'), x509.NameAttribute(NameOID.SERIAL_NUMBER, ruc)])
        cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key()).serial_number(x509.random_serial_number())
                .not_valid_before(now - timedelta(days=1)).not_valid_after(now + timedelta(days=5))
                .add_extension(x509.KeyUsage(digital_signature=True, content_commitment=True, key_encipherment=False, data_encipherment=False,
                                             key_agreement=False, key_cert_sign=False, crl_sign=False, encipher_only=None, decipher_only=None), critical=True)
                .sign(key, hashes.SHA256()))
        password = secrets.token_urlsafe(24).encode()
        (base / f'firma-{ruc}.p12').write_bytes(pkcs12.serialize_key_and_certificates(b'e2e', key, cert, None, serialization.BestAvailableEncryption(password)))
        (base / f'firma-{ruc}.pwd').write_bytes(password)
        firmas[ruc] = dict(tenant_id=1, perfil='DEMO_NO_PRODUCTIVO', p12=f'firma-{ruc}.p12', clave=f'firma-{ruc}.pwd')
    (base / 'config.json').write_text(json.dumps(dict(modo='SINTETICO', bundle='bundle', aprobaciones_unidades=[], firmas=firmas)), encoding='utf-8')
    return base


@pytest.fixture
def app(database, material, monkeypatch):
    from fastapi import FastAPI
    from app.api.gre import router
    from app.database.connection import get_db
    from app.core.dependencies import obtener_usuario_actual
    from app.models.usuario import Usuario
    monkeypatch.setenv('KARDEX_GRE_PREPARACION_DIR', str(material)); monkeypatch.delenv('KARDEX_GRE_OFICIAL_CONFIG', raising=False)
    api = FastAPI(); api.include_router(router); actor = {'id': 1}
    def session():
        with Session(database.app) as db: yield db
    def usuario():
        with Session(database.app) as db: return db.get(Usuario, actor['id'])
    api.dependency_overrides[get_db] = session; api.dependency_overrides[obtener_usuario_actual] = usuario
    api.state.actor = actor
    return api


def guia_preparada(app, database, *, empresa_id=1, serie_id=1):
    """Steps 1-4 through the real API: create from Kardex data, validate, reserve number, prepare (no transmission)."""
    payload = dict(clave_idempotencia='E2E-' + uuid.uuid4().hex[:20], empresa_id=empresa_id,
                   entrega=dict(fecha=date.today().isoformat(), proyecto_id=None, detalles=[dict(producto_id=database.producto_id, cantidad='2.00')]),
                   destino_tipo='TERCERO', tercero=dict(tipo_documento='6', numero_documento=RUCS[2], razon_social='Destinatario sintético',
                                                       direccion='Jr. Ensayo 456', ubigeo='150101'),
                   motivo='13', descripcion_motivo='Ensayo local', modalidad='01', transportista=dict(ruc=RUCS[3], razon_social='Transportista sintético'),
                   fecha_inicio_traslado=date.today().isoformat(), peso_bruto='5.000')
    r = asgi(app, 'POST', '/api/gre/guias', payload); assert r.status_code == 201, r.content
    guia = r.json()['id']
    r = asgi(app, 'POST', f'/api/gre/guias/{guia}/validar'); assert r.status_code == 200, r.content
    r = asgi(app, 'POST', f'/api/gre/guias/{guia}/reservar-correlativo', dict(serie_id=serie_id)); assert r.status_code == 200, r.content
    r = asgi(app, 'POST', f'/api/gre/guias/{guia}/preparar-envio', dict(operacion_id=str(uuid.uuid4()))); assert r.status_code == 200, r.content
    envio = r.json()
    with Session(database.su) as db: correlativo = db.scalar(text('SELECT correlativo FROM guias_remision WHERE id=:g'), dict(g=guia))
    return guia, envio, correlativo


def vista(app, guia):
    r = asgi(app, 'GET', f'/api/gre/guias/{guia}/envio'); assert r.status_code == 200, r.content
    return r.json()


def worker_simulado(database, sim, ambito=(1, 1, RUC), *, guia=None):
    """Queue worker (base identity) or, with guia=(id, correlativo), the per-row worker that ciclo() builds for each candidate."""
    g, n = guia or (1, 1)
    return WorkerEnsayo(OutboxTrabajadorPostgres(database.worker), sim.cliente(), AutorizadorAmbito(ambito), Identidad(*ambito[:2], g, 1, ambito[2], 'T001', n))


def test_flujo_completo_simulado_aceptada(app, database):
    guia, envio, correlativo = guia_preparada(app, database)
    assert envio['estado'] == 'PENDIENTE_ENVIO' and envio['simulado'] and envio['resultado']['etapa'] == 'EN_COLA'
    xml = asgi(app, 'GET', f'/api/gre/guias/{guia}/envio/xml')
    assert xml.status_code == 200 and b'SignatureValue' in xml.content and hashlib.sha256(xml.content).hexdigest() == envio['hash_xml']
    assert b'<cbc:ID>T001-%d</cbc:ID>' % correlativo in xml.content and RUC.encode() in xml.content
    assert asgi(app, 'GET', f'/api/gre/guias/{guia}/envio/cdr').status_code == 404
    with SimuladorSunat(RUC) as sim, permitir_tcp_local('127.0.0.1', sim.puerto):
        w = worker_simulado(database, sim)
        assert w.ciclo(espera_segundos=0)['procesados'] >= 1                     # send -> ticket
        v = vista(app, guia); assert v['ticket'] and v['resultado']['etapa'] == 'ENVIADA'
        w.ciclo(espera_segundos=0)                                                # poll -> CDR
        v = vista(app, guia)
        assert sim.envios == {f'{RUC}-09-T001-{correlativo}.xml': 1} and sim.tokens_emitidos == 1
    assert v['resultado'] == dict(etapa='ACEPTADA', fuente='SIMULACION', valido_sunat=False, codigo_cdr='0', codigos=[], tiene_cdr=True)
    assert v['simulado'] and not v['aceptacion_sunat'] and not v['cdr_confiable']   # never an official acceptance
    cdr = asgi(app, 'GET', f'/api/gre/guias/{guia}/envio/cdr')
    assert cdr.status_code == 200 and cdr.headers['x-kardex-simulado'] == 'true' and cdr.headers['x-kardex-aceptacion-sunat'] == 'false'
    assert 'SIMULADO-' in cdr.headers['content-disposition'] and cdr.content[:2] == b'PK'
    assert asgi(app, 'POST', f'/api/gre/guias/{guia}/emitir').status_code == 409   # a simulated result never becomes an emission
    app.state.actor['id'] = 3                                                     # HSE: no GRE role
    assert asgi(app, 'GET', f'/api/gre/guias/{guia}/envio/cdr').status_code == 403
    app.state.actor['id'] = 1
    with Session(database.su) as db:
        acciones = set(db.scalars(text("SELECT accion FROM auditoria WHERE entidad='GUIA_REMISION' AND entidad_id=:g"), dict(g=guia)))
        eventos = list(db.scalars(text("SELECT payload->>'tipo' FROM gre_outbox_eventos_5e WHERE envio_id=:e ORDER BY secuencia"), dict(e=envio['envio_id'])))
    assert {'PREPARAR_GRE', 'RESERVAR_CORRELATIVO_GRE', 'PREPARAR_ENVIO_GRE'} <= acciones
    assert eventos == ['PREPARAR', 'PENDIENTE', 'ENVIO_INICIADO', 'ENVIO_RESULTADO', 'CONSULTA_INICIADO', 'CONSULTA_RESULTADO']


@pytest.mark.parametrize('escenario,etapa,codigo', [('OBSERVADA', 'ACEPTADA_CON_OBSERVACIONES', '0'), ('RECHAZADA', 'RECHAZADA', '2335'),
                                                    ('ERROR_SIN_CDR', 'ERROR_SUNAT', None)])
def test_respuestas_sunat_simuladas(app, database, escenario, etapa, codigo):
    guia, envio, _ = guia_preparada(app, database)
    with SimuladorSunat(RUC, escenario=escenario) as sim, permitir_tcp_local('127.0.0.1', sim.puerto):
        w = worker_simulado(database, sim)
        w.ciclo(espera_segundos=0); w.ciclo(espera_segundos=0)
        assert sum(sim.envios.values()) == 1
    r = vista(app, guia)['resultado']
    assert r['etapa'] == etapa and r['fuente'] == 'SIMULACION' and not r['valido_sunat'] and r['codigo_cdr'] == codigo
    if escenario == 'ERROR_SIN_CDR': assert r['codigos'] == ['1033'] and not r['tiene_cdr']


def test_consulta_pendiente_y_luego_resultado(app, database):
    guia, envio, n = guia_preparada(app, database)
    with SimuladorSunat(RUC, escenario='PENDIENTE:2') as sim, permitir_tcp_local('127.0.0.1', sim.puerto):
        w = worker_simulado(database, sim, guia=(guia, n))
        w.procesar(envio['envio_id']); w.procesar(envio['envio_id'])
        assert vista(app, guia)['resultado']['etapa'] == 'PENDIENTE_SUNAT'
        w.procesar(envio['envio_id']); assert vista(app, guia)['resultado']['etapa'] == 'PENDIENTE_SUNAT'
        w.procesar(envio['envio_id'])
        assert vista(app, guia)['resultado']['etapa'] == 'ACEPTADA' and sum(sim.envios.values()) == 1 and sum(sim.consultas.values()) == 3


def test_error_de_autenticacion_no_envia_y_queda_bloqueado(app, database):
    guia, envio, n = guia_preparada(app, database)
    with SimuladorSunat(RUC) as sim, permitir_tcp_local('127.0.0.1', sim.puerto):
        sim.token_401 = True
        w = worker_simulado(database, sim, guia=(guia, n)); w.procesar(envio['envio_id'])
        assert sim.envios == {} and vista(app, guia)['resultado']['etapa'] == 'ERROR_AUTENTICACION'
        # Credential rejected (401): the queue stops retrying it automatically until an operator acts.
        assert envio['envio_id'] not in [c['envio'] for c in w.candidatos(espera_segundos=0)]
        assert w.estado_operativo()['credenciales_bloqueadas'] >= 1


def test_token_expirado_se_renueva_sin_duplicar_envio(app, database):
    import time
    guia, envio, n = guia_preparada(app, database)
    with SimuladorSunat(RUC, vida_token=4) as sim, permitir_tcp_local('127.0.0.1', sim.puerto):
        w = worker_simulado(database, sim, guia=(guia, n)); w.procesar(envio['envio_id'])
        time.sleep(3)                                                             # client margin makes the token stale after ~2 s
        w.procesar(envio['envio_id'])
        assert sim.tokens_emitidos == 2 and sum(sim.envios.values()) == 1
    assert vista(app, guia)['resultado']['etapa'] == 'ACEPTADA'


def test_respuesta_perdida_nunca_reenvia(app, database, monkeypatch):
    from app.services.gre5e.sunat_real import ClienteSunatGre, ErrorSunat
    guia, envio, n = guia_preparada(app, database)
    original = ClienteSunatGre.enviar
    def perdida(self, *a):
        original(self, *a); raise ErrorSunat('TIEMPO_AGOTADO')                 # SUNAT received it, the answer was lost
    with SimuladorSunat(RUC) as sim, permitir_tcp_local('127.0.0.1', sim.puerto):
        w = worker_simulado(database, sim, guia=(guia, n))
        monkeypatch.setattr(ClienteSunatGre, 'enviar', perdida); w.procesar(envio['envio_id']); monkeypatch.setattr(ClienteSunatGre, 'enviar', original)
        cola = worker_simulado(database, sim)
        for _ in range(3): cola.ciclo(espera_segundos=0); w.procesar(envio['envio_id'])
        assert sum(sim.envios.values()) == 1
    v = vista(app, guia); assert v['ticket'] is None and v['resultado']['etapa'] == 'REQUIERE_REVISION'


def test_separacion_por_empresa_y_ruc(app, database):
    guia, envio, _ = guia_preparada(app, database, empresa_id=2, serie_id=2)   # empresa 2, another RUC
    with SimuladorSunat(RUC) as sim, permitir_tcp_local('127.0.0.1', sim.puerto):
        w = worker_simulado(database, sim)
        assert envio['envio_id'] not in [c['envio'] for c in w.candidatos(espera_segundos=0)]
        # The client is bound to one RUC, and the worker DB login (scope 1/1) cannot read empresa 2 even with a matching client.
        with pytest.raises(ErrorConector, match='HABILITACION_DE_OTRO_RUC'):
            worker_simulado(database, sim, ambito=(1, 2, RUCS[1]))
        with SimuladorSunat(RUCS[1]) as otro, permitir_tcp_local('127.0.0.1', otro.puerto):
            with pytest.raises(ErrorConector, match='IDENTIDAD_TRABAJADOR_NO_AUTORIZADA'):
                worker_simulado(database, otro, ambito=(1, 2, RUCS[1])).candidatos(espera_segundos=0)
            assert otro.envios == {}
        assert all(not k.startswith(RUCS[1]) for k in sim.envios)


def test_cli_simular(app, database, monkeypatch):
    guia, envio, _ = guia_preparada(app, database)
    salida = []
    monkeypatch.setenv('KARDEX_GRE_WORKER_URL', database.worker_url)
    import app.services.gre5e.simulador as simulador
    class Simulador(SimuladorSunat):
        def __enter__(self):
            super().__enter__(); self._permiso = permitir_tcp_local('127.0.0.1', self.puerto); self._permiso.__enter__(); return self
        def __exit__(self, *e):
            self._permiso.__exit__(*e); super().__exit__(*e)
    monkeypatch.setattr(simulador, 'SimuladorSunat', Simulador)
    assert worker_main(['simular', '--tenant', '1', '--empresa', '1', '--ruc', RUC, '--ciclos', '4', '--intervalo', '2'], salida=salida.append) == 0
    assert salida[-1]['modo'] == 'SIMULADO' and salida[-1]['aceptacion_sunat'] is False
    assert vista(app, guia)['resultado']['etapa'] == 'ACEPTADA'
    monkeypatch.delenv('KARDEX_GRE_OFICIAL_CONFIG', raising=False)
    assert worker_main(['solo-token', '--tenant', '1', '--empresa', '1', '--confirmo-solo-token', 'x'], salida=salida.append) == 78
    assert salida[-1] == dict(error='GRE_OFICIAL_NO_CONFIGURADO')


# --- OFFICIAL path, rehearsed with a synthetic PKI only (no SUNAT, no real certificate, no real credential)
def _ca(nombre):
    k = rsa.generate_private_key(public_exponent=65537, key_size=2048); n = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, nombre)])
    now = datetime.now(timezone.utc)
    c = (x509.CertificateBuilder().subject_name(n).issuer_name(n).public_key(k.public_key()).serial_number(x509.random_serial_number())
         .not_valid_before(now - timedelta(days=1)).not_valid_after(now + timedelta(days=30)).add_extension(x509.BasicConstraints(ca=True, path_length=None), critical=True)
         .add_extension(x509.KeyUsage(digital_signature=False, content_commitment=False, key_encipherment=False, data_encipherment=False, key_agreement=False,
                                      key_cert_sign=True, crl_sign=True, encipher_only=None, decipher_only=None), critical=True).sign(k, hashes.SHA256()))
    return k, c


@pytest.fixture
def oficial(app, database, tmp_path, monkeypatch):
    """Owner-style configuration file + fake KXBK2 custody returning a CA-issued emitter certificate and the simulator's credentials."""
    from app.services.gre5e import operacion_oficial, sunat_real
    from app.services.gre_cliente_offline import CredencialesMemoria
    ca_k, ca_c = _ca('AUTORIDAD CERTIFICADORA LOCAL'); now = datetime.now(timezone.utc)
    ek = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    ec = (x509.CertificateBuilder().subject_name(x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, 'EMPRESA EMISORA SAC'), x509.NameAttribute(NameOID.SERIAL_NUMBER, RUC)]))
          .issuer_name(ca_c.subject).public_key(ek.public_key()).serial_number(x509.random_serial_number()).not_valid_before(now - timedelta(days=1))
          .not_valid_after(now + timedelta(days=10)).add_extension(x509.KeyUsage(digital_signature=True, content_commitment=True, key_encipherment=False,
           data_encipherment=False, key_agreement=False, key_cert_sign=False, crl_sign=False, encipher_only=None, decipher_only=None), critical=True)
          .sign(ca_k, hashes.SHA256()))
    clave = secrets.token_urlsafe(16).encode()
    p12 = pkcs12.serialize_key_and_certificates(b'emisor', ek, ec, None, serialization.BestAvailableEncryption(clave))
    sim = SimuladorSunat(RUC).__enter__(); permiso = permitir_tcp_local('127.0.0.1', sim.puerto); permiso.__enter__()
    (tmp_path / 'ca_emisora.pem').write_bytes(ca_c.public_bytes(serialization.Encoding.PEM)); (tmp_path / 'cdr_ca.pem').write_bytes(sim.ancla_cdr_pem)
    estado = {'guias': []}
    def escribir(modo):
        (tmp_path / 'oficial.json').write_text(json.dumps(dict(tenant_id=1, empresa_id=1, habilitacion=dict(ruc=RUC, modo=modo, perfil_token='STANDARD_FORM',
            aprobado_por='Ensayo sintético', aprobado_en=(now - timedelta(hours=1)).isoformat(), valido_hasta=(now + timedelta(hours=2)).isoformat(),
            referencia='ENSAYO-SINTETICO-001', representacion_hashzip='hex'), referencia_perfil_confirmado='ENSAYO', referencia_custodia='ENSAYO',
            referencia_identidad_emisor='ENSAYO', anclas_emisor=['ca_emisora.pem'],
            politica_cdr=dict(referencia='ENSAYO CDR SINTETICA', anclas=['cdr_ca.pem'], clasificacion=[['2335', 'RECHAZADA']]),
            guias_autorizadas=estado['guias'] or [999999])), encoding='utf-8')
    escribir('EMISION'); monkeypatch.setenv('KARDEX_GRE_OFICIAL_CONFIG', str(tmp_path / 'oficial.json'))
    monkeypatch.setattr(operacion_oficial, 'REPOSITORIO', tmp_path / 'no-es-el-repositorio')
    class Proveedor:
        entorno = 'PRODUCCION'
        def vigente(self, t, e, r): return SimpleNamespace(referencia='ref')
        def leer_certificado(self, ref): return SimpleNamespace(pkcs12=p12, clave=clave)
    class Custodio:
        def revision(self, i): return 'r1'
        def cargar(self, i, rev): return sim.credenciales
    monkeypatch.setattr(operacion_oficial, '_custodia', lambda: (Proveedor(), Custodio()))
    # TLS to the real hostnames is redirected to the loopback simulator and verified against its CA.
    def connect(self):   # only the official path uses the base class; _Conexion (simulated transports) overrides connect
        import socket
        self.sock = self._context.wrap_socket(socket.create_connection(('127.0.0.1', sim.puerto), self.timeout), server_hostname=self.host)
    monkeypatch.setattr(sunat_real.http.client.HTTPSConnection, 'connect', connect)
    ctx = ssl.create_default_context(cadata=sim.ca_tls_pem.decode())
    monkeypatch.setattr(operacion_oficial, 'TransporteHttpsSunat', lambda **kw: sunat_real.TransporteHttpsSunat(contexto_tls=ctx, **kw))
    def autorizar(guia): estado['guias'] = [guia]; escribir('EMISION')
    try:
        yield SimpleNamespace(sim=sim, autorizar=autorizar)
    finally:
        permiso.__exit__(None, None, None); sim.__exit__(None, None, None)


def preparar_oficial(app, database, oficial):
    """A guide becomes official only when the owner lists it in guias_autorizadas before preparation."""
    r = asgi(app, 'POST', '/api/gre/guias', dict(clave_idempotencia='OF-' + uuid.uuid4().hex[:20], empresa_id=1,
        entrega=dict(fecha=date.today().isoformat(), proyecto_id=None, detalles=[dict(producto_id=database.producto_id, cantidad='1.00')]),
        destino_tipo='TERCERO', tercero=dict(tipo_documento='6', numero_documento=RUCS[2], razon_social='Destinatario sintético', direccion='Jr. Ensayo 456', ubigeo='150101'),
        motivo='13', descripcion_motivo='Ensayo local', modalidad='01', transportista=dict(ruc=RUCS[3], razon_social='Transportista sintético'),
        fecha_inicio_traslado=date.today().isoformat(), peso_bruto='5.000'))
    assert r.status_code == 201, r.content
    guia = r.json()['id']
    assert asgi(app, 'POST', f'/api/gre/guias/{guia}/validar').status_code == 200
    assert asgi(app, 'POST', f'/api/gre/guias/{guia}/reservar-correlativo', dict(serie_id=1)).status_code == 200
    oficial.autorizar(guia)
    r = asgi(app, 'POST', f'/api/gre/guias/{guia}/preparar-envio', dict(operacion_id=str(uuid.uuid4()))); assert r.status_code == 200, r.content
    return guia, r.json()


@pytest.mark.parametrize('escenario,etapa,aceptada', [('ACEPTADA', 'ACEPTADA', True), ('OBSERVADA', 'ACEPTADA_CON_OBSERVACIONES', True),
                                                      ('RECHAZADA', 'RECHAZADA', False)])
def test_camino_oficial_ensayado_con_pki_sintetica(app, database, oficial, monkeypatch, escenario, etapa, aceptada):
    guia, envio = preparar_oficial(app, database, oficial)
    assert envio['simulado'] is False and envio['resultado']['fuente'] == 'SUNAT' and envio['resultado']['etapa'] == 'EN_COLA'
    oficial.sim.escenario = escenario
    salida = []
    monkeypatch.setenv('KARDEX_GRE_WORKER_URL', database.worker_url)
    aprobado = Path(os.environ['KARDEX_GRE_OFICIAL_CONFIG']).parent / 'GRE_WORKER_APROBADO'
    assert worker_main(['oficial', '--tenant', '1', '--empresa', '1', '--confirmo-emision', 'ENSAYO-SINTETICO-001'], salida=salida.append) == 77
    aprobado.write_text('ensayo', encoding='utf-8'); monkeypatch.setenv('KARDEX_GRE_WORKER_APROBADO', str(aprobado))
    assert worker_main(['oficial', '--tenant', '1', '--empresa', '1', '--confirmo-emision', 'otra'], salida=salida.append) == 77
    assert worker_main(['oficial', '--tenant', '1', '--empresa', '1', '--confirmo-emision', 'ENSAYO-SINTETICO-001', '--ciclos', '4', '--intervalo', '2'],
                       salida=salida.append) == 0, salida
    v = vista(app, guia)
    assert v['resultado']['etapa'] == etapa and v['resultado']['valido_sunat'] and v['cdr_confiable'] and v['aceptacion_sunat'] is aceptada
    assert sum(oficial.sim.envios.values()) == 1 and oficial.sim.tokens_emitidos == 1
    cdr = asgi(app, 'GET', f'/api/gre/guias/{guia}/envio/cdr')
    assert cdr.status_code == 200 and cdr.headers['x-kardex-simulado'] == 'false' and 'SIMULADO-' not in cdr.headers['content-disposition']


def test_oficial_sin_ancla_de_la_cdr_no_acepta(app, database, oficial, monkeypatch):
    """Same official row, but the CDR is signed by a key the policy does not trust: never ACEPTADA."""
    guia, envio = preparar_oficial(app, database, oficial)
    otra = SimuladorSunat(RUC)                       # different CDR CA
    oficial.sim._cdr_k, oficial.sim._cdr_c = otra._cdr_k, otra._cdr_c
    monkeypatch.setenv('KARDEX_GRE_WORKER_URL', database.worker_url)
    aprobado = Path(os.environ['KARDEX_GRE_OFICIAL_CONFIG']).parent / 'GRE_WORKER_APROBADO'; aprobado.write_text('ensayo', encoding='utf-8')
    monkeypatch.setenv('KARDEX_GRE_WORKER_APROBADO', str(aprobado))
    assert worker_main(['oficial', '--tenant', '1', '--empresa', '1', '--confirmo-emision', 'ENSAYO-SINTETICO-001', '--ciclos', '4', '--intervalo', '2'], salida=lambda d: None) == 0
    v = vista(app, guia)
    assert v['resultado']['etapa'] == 'REQUIERE_REVISION' and not v['aceptacion_sunat'] and not v['cdr_confiable'] and v['resultado']['tiene_cdr']


def test_guia_no_autorizada_no_puede_ser_oficial(app, database, oficial):
    guia, envio, _ = guia_preparada(app, database)    # not listed in guias_autorizadas
    assert envio['simulado'] is True and envio['resultado']['fuente'] == 'SIMULACION'


# --- DEMO mode from the API (what the browser uses): server environment only, simulated rows only
def test_demo_desde_la_api_envio_consulta_cdr_y_descargas(app, database, tmp_path, monkeypatch):
    from app.services.gre5e import demo
    monkeypatch.setenv('KARDEX_GRE_MODO', 'DEMO'); monkeypatch.setenv('KARDEX_GRE_DEMO_DIR', str(tmp_path / 'demo'))
    monkeypatch.setenv('KARDEX_GRE_WORKER_URL', database.worker_url)
    guia, envio, _ = guia_preparada(app, database)
    sim = demo.simulador(RUC)
    try:
        with permitir_tcp_local('127.0.0.1', sim.puerto):
            v = vista(app, guia); assert v['demo']['simulador'] and v['demo']['verificacion_cdr'] is None and v['demo']['validez_tributaria'] is False
            assert asgi(app, 'POST', f'/api/gre/guias/{guia}/envio/simular', dict(escenario='OTRO')).status_code == 422
            r = asgi(app, 'POST', f'/api/gre/guias/{guia}/envio/simular', dict(escenario='OBSERVADA')); assert r.status_code == 200, r.content
            assert r.json()['resultado']['etapa'] == 'ENVIADA' and r.json()['ticket']
            r = asgi(app, 'POST', f'/api/gre/guias/{guia}/envio/simular', dict(escenario='ACEPTADA')); assert r.status_code == 200, r.content
            v = r.json()
            assert v['resultado']['etapa'] == 'ACEPTADA_CON_OBSERVACIONES' and v['resultado']['fuente'] == 'SIMULACION' and not v['aceptacion_sunat']
            assert v['demo']['verificacion_cdr']['firma_verificada'] and v['demo']['verificacion_cdr']['estado'] == 'ACEPTADA_CON_OBSERVACIONES'
            assert sum(sim.envios.values()) == 1 and sim.tokens_emitidos == 1
        xml = asgi(app, 'GET', f'/api/gre/guias/{guia}/envio/xml')
        assert xml.headers['x-kardex-simulado'] == 'true' and 'SIMULADO-' in xml.headers['content-disposition']
        cdr = asgi(app, 'GET', f'/api/gre/guias/{guia}/envio/cdr')
        assert cdr.headers['x-kardex-simulado'] == 'true' and cdr.headers['x-kardex-aceptacion-sunat'] == 'false'
    finally:
        demo.cerrar()
    # restart: the fictitious DEMO authority is persisted, the stored CDR still verifies; nothing becomes official
    v = vista(app, guia); assert v['demo']['verificacion_cdr']['firma_verificada'] and not v['cdr_confiable']
    monkeypatch.delenv('KARDEX_GRE_MODO')
    assert asgi(app, 'POST', f'/api/gre/guias/{guia}/envio/simular', dict(escenario='ACEPTADA')).status_code == 404
    assert 'demo' not in vista(app, guia)
