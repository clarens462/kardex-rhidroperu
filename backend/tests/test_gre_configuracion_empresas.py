"""Company SUNAT GRE onboarding through the real API, disposable PostgreSQL only (run_e2e_gre.py). Synthetic data and secrets only.

Organization A (tenant 1) has companies 1 and 2; organization B (tenant 2) has company 3 with the SAME RUC as company 1, so the
custody scope (tenant, company, RUC) is exercised. The KXBK2 store runs in ENSAYO under DEMO mode; verification uses the loopback
simulator. Asserts the server-side boundaries: foreign ids, roles, rotation/revocation independence and no secret anywhere.
"""
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
import json, os, secrets, uuid
import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.hazmat.primitives.serialization import pkcs12
from cryptography.x509.oid import NameOID
from sqlalchemy import text
from sqlalchemy.orm import Session

from test_gre_e2e_v10 import RUC, RUCS, database   # noqa: F401  (same synthetic seed; the clone is restored afterwards)
from test_gre_local_e2e import asgi
from test_gre_configuracion_unidad import simulador_local   # noqa: F401

pytestmark = pytest.mark.skipif(not os.environ.get('KARDEX_OFFICIAL_CLONE_URL'), reason='Use .kardex-ai/tools/gre_e2e/run_e2e_gre.py')
ADMIN_A, ALMACEN_A, PROVEEDOR_A, ADMIN_B = 1, 2, 6, 7


@pytest.fixture(scope='module', autouse=True)
def clon_restaurable():
    """The shared seed uses fixed ids and creates a cluster role, so it can run once per database. Snapshot the fresh clone before
    seeding (autouse: runs before `database`) and restore it afterwards, so the next module of a full suite seeds the same state."""
    from sqlalchemy import create_engine
    from sqlalchemy.pool import NullPool
    url = __import__('sqlalchemy').engine.make_url(os.environ['KARDEX_OFFICIAL_CLONE_URL'])
    assert url.database == 'gre_official_clone'
    admin = create_engine(url.set(database='postgres'), poolclass=NullPool, isolation_level='AUTOCOMMIT')
    with admin.connect() as c:
        assert c.exec_driver_sql('SELECT system_identifier::text FROM pg_control_system()').scalar_one() == os.environ['KARDEX_OFFICIAL_CLONE_ID']
        c.exec_driver_sql("SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname='gre_official_clone' AND pid<>pg_backend_pid()")
        c.exec_driver_sql('DROP DATABASE IF EXISTS gre_onboarding_fresco')
        c.exec_driver_sql('CREATE DATABASE gre_onboarding_fresco TEMPLATE gre_official_clone')
    yield
    with admin.connect() as c:
        c.exec_driver_sql('DROP DATABASE gre_official_clone WITH (FORCE)')
        c.exec_driver_sql('CREATE DATABASE gre_official_clone TEMPLATE gre_onboarding_fresco')
        c.exec_driver_sql('DROP DATABASE gre_onboarding_fresco')
        c.exec_driver_sql('DROP ROLE IF EXISTS gre_official_worker')   # created by the seed; the next seed creates it again
    admin.dispose()
SECRETOS = {}


@pytest.fixture(scope='module')
def base(database):
    """Organization B's ADMIN (id 7) with GRE permissions, GRE module for both organizations, stock for B."""
    from app.models.authorization import Rol, AsignacionPermiso, AlcancePermiso
    from app.models.usuario import Usuario
    from app.models.producto import Producto
    from app.models.stock import StockAlmacen
    with Session(database.su) as db:
        db.add(Rol(id=7, tenant_id=2, codigo='ADMIN', nombre='ADMIN', es_sistema=True)); db.flush()
        db.add(Usuario(id=ADMIN_B, username='synthetic_admin_b', nombre='Ensayo admin B', password_hash='!disabled', rol='ADMIN', tenant_id=2, area_organizacional_id=2, rol_id=7)); db.flush()
        for code in ('gre.ver', 'gre.preparar'):
            permiso = db.scalar(text('SELECT id FROM permisos WHERE codigo=:c'), dict(c=code))
            g = AsignacionPermiso(rol_id=7, permiso_id=permiso, scope_mode='RESTRICTED'); db.add(g); db.flush()
            db.add(AlcancePermiso(asignacion_permiso_id=g.id, permiso_id=permiso, tipo_recurso='tenant', recurso_clave='2'))
        # Same delivery-simulation grant the shared seed gives organization A's ADMIN (GLOBAL, no scope rows).
        db.execute(text('''INSERT INTO asignaciones_permiso(rol_id,permiso_id,activo,scope_mode)
            SELECT 7,id,TRUE,'GLOBAL' FROM permisos WHERE codigo='movimientos.entregas.simular\''''))
        db.execute(text("INSERT INTO tenant_modulos(tenant_id,modulo_id,habilitado) SELECT 2,id,true FROM modulos WHERE codigo='warehouse' ON CONFLICT DO NOTHING"))
        db.execute(text("INSERT INTO tenant_modulos(tenant_id,modulo_id,habilitado) SELECT t,id,true FROM modulos, (VALUES (1),(2)) v(t) WHERE codigo='gre' ON CONFLICT DO NOTHING"))
        db.execute(text("UPDATE almacenes SET direccion='Av. Ensayo B 1', ubigeo='150101' WHERE tenant_id=2"))
        p = Producto(tenant_id=2, codigo='B-001', descripcion='Material sintético B', unidad='UND'); db.add(p); db.flush()
        db.add(StockAlmacen(almacen_id=2, producto_id=p.id, cantidad=50, reservado=0))
        # The shared seed inserts series 1..3 with explicit ids: move the sequence past them like a real install would be.
        db.execute(text("SELECT setval(pg_get_serial_sequence('series_gre','id'), (SELECT max(id) FROM series_gre))"))
        db.execute(text("UPDATE empresas_gestionadas SET razon_social='EMPRESA A SINTETICA SAC', domicilio_fiscal='Av. Ensayo A 1' WHERE id=1"))
        db.commit(); return dict(producto_b=p.id)


@pytest.fixture
def app(database, base, tmp_path_factory, monkeypatch, simulador_local):
    from fastapi import FastAPI
    from app.api.gre import router as gre_router
    from app.api.gre_configuracion import router
    from app.database.connection import get_db
    from app.core.dependencies import obtener_usuario_actual
    from app.models.usuario import Usuario
    from app.services.gre5e import configuracion_empresa
    custodia = Path(os.environ.get('KARDEX_E2E_CUSTODIA') or tmp_path_factory.getbasetemp() / 'custodia-onboarding')
    os.environ['KARDEX_E2E_CUSTODIA'] = str(custodia)   # one store for the whole module run
    monkeypatch.setenv('KARDEX_GRE_MODO', 'DEMO'); monkeypatch.setenv('KARDEX_GRE_DEMO_DIR', str(custodia / 'demo'))
    monkeypatch.setenv('KARDEX_GRE_ENTORNO', 'ENSAYO'); monkeypatch.setenv('KARDEX_GRE_SECRETOS_DIR', str(custodia / 'registros'))
    monkeypatch.setenv('KARDEX_GRE_CLAVES_DIR', str(custodia / 'claves')); monkeypatch.delenv('KARDEX_GRE_OFICIAL_CONFIG', raising=False)
    monkeypatch.setattr(configuracion_empresa, '_proveedores', {})
    api = FastAPI(); api.include_router(router); api.include_router(gre_router); actor = {'id': ADMIN_A}
    def session():
        with Session(database.app) as db: yield db
    def usuario():
        with Session(database.app) as db: return db.get(Usuario, actor['id'])
    api.dependency_overrides[get_db] = session; api.dependency_overrides[obtener_usuario_actual] = usuario
    api.state.actor = actor; api.state.custodia = custodia
    return api


def como(app, usuario, metodo, ruta, cuerpo=None):
    app.state.actor['id'] = usuario
    r = asgi(app, metodo, ruta, cuerpo)
    texto = r.content.decode('utf-8', 'replace')
    assert not any(s in texto for s in SECRETOS.values()), f'SECRET LEAKED in {metodo} {ruta}'
    return r


def credenciales(prefijo):
    c = dict(client_id=f'cli-{prefijo}-{secrets.token_hex(4)}', client_secret=f'sec-{prefijo}-' + secrets.token_urlsafe(12),
             usuario_sol='USU' + prefijo.upper().replace('-', '') + '1', clave_sol=f'clv-{prefijo}-' + secrets.token_urlsafe(8))
    SECRETOS.update({f'{prefijo}_{k}': v for k, v in c.items() if k in ('client_secret', 'clave_sol')}); return c


def certificado_sintetico(ruc, cn='EMISOR SINTETICO DEMO'):
    k = rsa.generate_private_key(public_exponent=65537, key_size=2048); ahora = datetime.now(timezone.utc)
    n = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, cn), x509.NameAttribute(NameOID.SERIAL_NUMBER, ruc)])
    c = (x509.CertificateBuilder().subject_name(n).issuer_name(n).public_key(k.public_key()).serial_number(x509.random_serial_number())
         .not_valid_before(ahora - timedelta(days=1)).not_valid_after(ahora + timedelta(days=90))
         .add_extension(x509.KeyUsage(digital_signature=True, content_commitment=True, key_encipherment=False, data_encipherment=False, key_agreement=False,
                                      key_cert_sign=False, crl_sign=False, encipher_only=None, decipher_only=None), critical=True).sign(k, hashes.SHA256()))
    clave = secrets.token_urlsafe(10); SECRETOS[f'cert_{ruc}_{clave[:4]}'] = clave
    return pkcs12.serialize_key_and_certificates(b'c', k, c, None, serialization.BestAvailableEncryption(clave.encode())), clave


def subir_certificado(app, usuario, empresa, p12, clave):
    """multipart/form-data through the real ASGI app (the helper only sends JSON)."""
    import asyncio
    from test_gre_local_e2e import LocalLoop
    lim = 'LimiteEnsayo'
    cuerpo = (f'--{lim}\r\nContent-Disposition: form-data; name="clave"\r\n\r\n{clave}\r\n--{lim}\r\nContent-Disposition: form-data; name="archivo"; '
              f'filename="c.p12"\r\nContent-Type: application/x-pkcs12\r\n\r\n').encode() + p12 + f'\r\n--{lim}--\r\n'.encode()
    app.state.actor['id'] = usuario
    async def llamar():
        mensajes = []
        async def recibir(): return dict(type='http.request', body=cuerpo, more_body=False)
        async def enviar(m): mensajes.append(m)
        ruta = f'/api/gre/configuracion/empresas/{empresa}/certificado'
        await app(dict(type='http', asgi={'version': '3.0'}, http_version='1.1', method='POST', scheme='http', path=ruta, raw_path=ruta.encode(), query_string=b'', root_path='',
                       headers=[(b'content-type', f'multipart/form-data; boundary={lim}'.encode()), (b'content-length', str(len(cuerpo)).encode())],
                       client=('127.0.0.1', 0), server=('asgi.local', 80)), recibir, enviar)
        inicio = next(m for m in mensajes if m['type'] == 'http.response.start')
        return inicio['status'], b''.join(m.get('body', b'') for m in mensajes if m['type'] == 'http.response.body')
    with asyncio.Runner(loop_factory=LocalLoop) as runner:
        status, contenido = runner.run(llamar())
    assert not any(s.encode() in contenido for s in SECRETOS.values())
    return status, json.loads(contenido or b'null')


E = '/api/gre/configuracion/empresas'


def test_flujo_completo_empresa_a(app, database):
    r = como(app, ADMIN_A, 'GET', f'{E}/1'); assert r.status_code == 200, r.content
    e = r.json(); assert e['credenciales']['estado'] == 'SIN_CONFIGURAR' and e['modo'] == 'DEMO' and e['puede_configurar'] and e['empresa']['tenant_id'] == 1
    assert e['pasos']['datos_fiscales'] and e['emision_real'] == 'DESHABILITADA'
    r = como(app, ADMIN_A, 'POST', f'{E}/1/credenciales', credenciales('a')); assert r.status_code == 200, r.content
    e = r.json(); assert e['credenciales']['estado'] == 'ACTIVA' and len(e['credenciales']['revisiones']) == 1
    p12, clave = certificado_sintetico(RUC); s, e = subir_certificado(app, ADMIN_A, 1, p12, clave); assert s == 200, e
    assert e['certificado']['identificador'] == RUC and e['certificado']['autofirmado'] and e['credenciales']['revisiones'][0]['certificado']
    r = como(app, ADMIN_A, 'POST', f'{E}/1/series', dict(serie='t050')); assert r.status_code == 201, r.content
    nueva = next(x for x in r.json() if x['serie'] == 'T050'); assert nueva['siguiente'] == 1 and nueva['numeros_usados'] == 0 and nueva['activo']
    assert como(app, ADMIN_A, 'POST', f'{E}/1/series', dict(serie='T050')).status_code == 409          # duplicate (DB unique)
    assert not next(x for x in como(app, ADMIN_A, 'PATCH', f'{E}/1/series/{nueva["id"]}', dict(activo=False)).json() if x['serie'] == 'T050')['activo']
    assert como(app, ADMIN_A, 'POST', f'{E}/1/series', dict(serie='X1')).status_code == 422
    r = como(app, ADMIN_A, 'POST', f'{E}/1/verificar', dict(confirmo=True)); assert r.status_code == 200 and r.json()['resultado'] == 'AUTENTICACION_CORRECTA' and r.json()['simulado']
    assert 'token' not in json.dumps(r.json()['detalle']).lower().replace('token_type', '')
    r = como(app, ADMIN_A, 'POST', f'{E}/1/verificar', dict(confirmo=True, escenario='CREDENCIALES_RECHAZADAS')); assert r.json()['resultado'] == 'CREDENCIALES_RECHAZADAS'
    assert como(app, ADMIN_A, 'POST', f'{E}/1/verificar', dict(confirmo=False)).status_code == 422
    e = como(app, ADMIN_A, 'GET', f'{E}/1').json()
    assert e['pasos'] == dict(datos_fiscales=True, credenciales=True, verificacion=False, certificado=True, serie=True, confianza_cdr=False, emision_real=False)
    assert e['verificacion']['resultado'] == 'CREDENCIALES_RECHAZADAS' and e['verificacion']['modo'] == 'SIMULADO'


def test_rotacion_y_revocacion_independientes(app, database):
    como(app, ADMIN_A, 'POST', f'{E}/2/credenciales', credenciales('a2'))
    como(app, ADMIN_B, 'POST', f'{E}/3/credenciales', credenciales('b'))
    antes = {n: como(app, u, 'GET', f'{E}/{n}').json()['credenciales'] for n, u in ((2, ADMIN_A), (3, ADMIN_B))}
    r1 = como(app, ADMIN_A, 'GET', f'{E}/1').json()['credenciales']; vieja = r1['revision_vigente']
    rot = como(app, ADMIN_A, 'POST', f'{E}/1/credenciales', credenciales('a-rot')).json()['credenciales']
    assert rot['revision_vigente'] != vieja and rot['revisiones'][0]['certificado']                      # rotation keeps the certificate
    assert como(app, ADMIN_A, 'POST', f'{E}/1/credenciales/{rot["revision_vigente"]}/revocar').json()['credenciales']['estado'] == 'REVOCADA'
    assert como(app, ADMIN_A, 'POST', f'{E}/1/credenciales/{vieja}/activar').json()['credenciales']['revision_vigente'] == vieja   # explicit rollback
    assert como(app, ADMIN_A, 'POST', f'{E}/1/credenciales/{rot["revision_vigente"]}/activar').status_code == 409                  # revocation is final
    for n, u in ((2, ADMIN_A), (3, ADMIN_B)):
        assert como(app, u, 'GET', f'{E}/{n}').json()['credenciales'] == antes[n]                       # A's rotation/revocation does not touch others
    rev_b = antes[3]['revision_vigente']
    assert como(app, ADMIN_A, 'POST', f'{E}/1/credenciales/{rev_b}/revocar').status_code == 409          # B's revision is unreachable from A's scope
    assert como(app, ADMIN_B, 'GET', f'{E}/3').json()['credenciales']['estado'] == 'ACTIVA'


@pytest.mark.parametrize('metodo,sufijo,cuerpo', [('GET', '', None), ('POST', '/credenciales', 'cred'), ('POST', '/series', {'serie': 'T009'}),
                                                  ('POST', '/verificar', {'confirmo': True}), ('PATCH', '/series/1', {'activo': False})])
def test_organizacion_a_no_alcanza_a_b_ni_al_reves(app, database, metodo, sufijo, cuerpo):
    datos = credenciales('x') if cuerpo == 'cred' else cuerpo
    assert como(app, ADMIN_A, metodo, f'{E}/3{sufijo}', datos).status_code == 404                     # B's company from A (same RUC!)
    assert como(app, ADMIN_B, metodo, f'{E}/1{sufijo}', datos).status_code == 404                     # and A's company from B
    assert como(app, ADMIN_A, metodo, f'{E}/999999{sufijo}', datos).status_code == 404               # same answer as a missing id


def test_certificado_de_otra_empresa_y_lista_por_organizacion(app, database):
    p12, clave = certificado_sintetico(RUC)                                                          # A's RUC
    s, _ = subir_certificado(app, ADMIN_A, 2, p12, clave); assert s == 422                           # cannot be used by company 2 (another RUC)
    s, _ = subir_certificado(app, ADMIN_A, 3, p12, clave); assert s == 404                           # nor reach organization B
    assert {x['id'] for x in como(app, ADMIN_A, 'GET', E).json()} == {1, 2}
    assert {x['id'] for x in como(app, ADMIN_B, 'GET', E).json()} == {3}


def test_roles_operador_y_proveedor(app, database):
    r = como(app, ALMACEN_A, 'GET', f'{E}/1'); assert r.status_code == 200 and not r.json()['puede_configurar']      # GRE operator reads status
    for metodo, sufijo, cuerpo in (('POST', '/credenciales', credenciales('op')), ('POST', '/series', {'serie': 'T077'}), ('POST', '/verificar', {'confirmo': True})):
        assert como(app, ALMACEN_A, metodo, f'{E}/1{sufijo}', cuerpo).status_code == 403
    s, _ = subir_certificado(app, ALMACEN_A, 1, *certificado_sintetico(RUC)); assert s == 403
    for ruta in (E, f'{E}/1'):
        assert como(app, PROVEEDOR_A, 'GET', ruta).status_code == 403                                 # suppliers never see fiscal configuration


def test_guias_de_otra_organizacion_inaccesibles(app, database, base):
    app.state.actor['id'] = ADMIN_B
    payload = dict(clave_idempotencia='B-' + uuid.uuid4().hex[:20], empresa_id=3,
                   entrega=dict(fecha=date.today().isoformat(), proyecto_id=None, detalles=[dict(producto_id=base['producto_b'], cantidad='1.00')]),
                   destino_tipo='TERCERO', tercero=dict(tipo_documento='6', numero_documento=RUCS[2], razon_social='Destinatario B', direccion='Jr. B 1', ubigeo='150101'),
                   motivo='13', descripcion_motivo='Ensayo B', modalidad='01', transportista=dict(ruc=RUCS[3], razon_social='Transportista B'),
                   fecha_inicio_traslado=date.today().isoformat(), peso_bruto='1.000')
    r = asgi(app, 'POST', '/api/gre/guias', payload); assert r.status_code == 201, r.content
    guia_b = r.json()['id']
    for ruta in (f'/api/gre/guias/{guia_b}', f'/api/gre/guias/{guia_b}/envio', f'/api/gre/guias/{guia_b}/envio/xml', f'/api/gre/guias/{guia_b}/envio/cdr'):
        assert como(app, ADMIN_A, 'GET', ruta).status_code in (403, 404), ruta
    assert como(app, ADMIN_A, 'POST', '/api/gre/guias', dict(payload, clave_idempotencia='A-' + uuid.uuid4().hex[:20])).status_code in (403, 404, 422)   # A cannot issue as B


def test_xml_usa_razon_social_legal(app, database):
    app.state.actor['id'] = ADMIN_A
    payload = dict(clave_idempotencia='RS-' + uuid.uuid4().hex[:20], empresa_id=1,
                   entrega=dict(fecha=date.today().isoformat(), proyecto_id=None, detalles=[dict(producto_id=database.producto_id, cantidad='1.00')]),
                   destino_tipo='TERCERO', tercero=dict(tipo_documento='6', numero_documento=RUCS[2], razon_social='Destinatario', direccion='Jr. 1', ubigeo='150101'),
                   motivo='13', descripcion_motivo='Ensayo', modalidad='01', transportista=dict(ruc=RUCS[3], razon_social='Transportista'),
                   fecha_inicio_traslado=date.today().isoformat(), peso_bruto='1.000')
    r = asgi(app, 'POST', '/api/gre/guias', payload); assert r.status_code == 201, r.content
    assert r.json()['destinatario']['remitente']['nombre'] == 'EMPRESA A SINTETICA SAC'


def test_ningun_secreto_en_auditoria_ni_en_archivos(app, database):
    with database.su.connect() as c:
        filas = [x[0] or '' for x in c.execute(text("SELECT detalle FROM auditoria WHERE accion LIKE 'GRE_%'"))]
    assert len(filas) >= 5 and not any(s in d for d in filas for s in SECRETOS.values())
    for f in Path(app.state.custodia).rglob('*'):
        if f.is_file():
            datos = f.read_bytes(); assert not any(s.encode() in datos for s in SECRETOS.values()), f.name   # encrypted at rest
