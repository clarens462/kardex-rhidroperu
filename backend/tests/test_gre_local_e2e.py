"""Complete local GRE flow on a disposable PostgreSQL template clone only.

Real API (create -> validate -> reserve -> preparar-envio with DEMO signature, XSD,
ZIP and hash) -> existing WorkerEnsayo over loopback HTTPS -> synthetic ticket ->
worker restart -> poll -> synthetic CDR -> protected download -> audit.

Everything stays synthetic: simulado=true, no SUNAT acceptance, no trusted CDR,
emitir() remains blocked. The signing certificate is generated here (CN SINTETICO);
only the public, hash-verified XSD bundle is copied from KARDEX_E2E_BUNDLE_SOURCE.
"""
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
import asyncio, base64, hashlib, json, os, secrets, shutil, socket, uuid
import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.hazmat.primitives.serialization import pkcs12
from cryptography.x509.oid import NameOID
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.services.gre5e.contracts import Identidad
from test_gre_official_persistence import database, policy, local_worker
from test_gre_sunat_real import sunat_pki, cdr, IDN, env, _reset, M

pytestmark=pytest.mark.skipif(not (os.environ.get('KARDEX_OFFICIAL_CLONE_URL') and os.environ.get('KARDEX_E2E_BUNDLE_SOURCE')),
    reason='Use local-e2e-v1/run_e2e.py')


@pytest.fixture(scope='module')
def material(tmp_path_factory):
    base=tmp_path_factory.mktemp('gre-material')
    source=Path(os.environ['KARDEX_E2E_BUNDLE_SOURCE']).resolve()
    shutil.copytree(source,base/'bundle')
    key=rsa.generate_private_key(public_exponent=65537,key_size=2048);now=datetime.now(timezone.utc)
    name=x509.Name([x509.NameAttribute(NameOID.COMMON_NAME,'EMISOR SINTETICO E2E'),x509.NameAttribute(NameOID.SERIAL_NUMBER,IDN.ruc)])
    cert=(x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key()).serial_number(x509.random_serial_number())
        .not_valid_before(now-timedelta(days=1)).not_valid_after(now+timedelta(days=5))
        .add_extension(x509.KeyUsage(digital_signature=True,content_commitment=True,key_encipherment=False,data_encipherment=False,
            key_agreement=False,key_cert_sign=False,crl_sign=False,encipher_only=None,decipher_only=None),critical=True).sign(key,hashes.SHA256()))
    password=secrets.token_urlsafe(24).encode()
    (base/'firma.p12').write_bytes(pkcs12.serialize_key_and_certificates(b'e2e',key,cert,None,serialization.BestAvailableEncryption(password)))
    (base/'firma.pwd').write_bytes(password)
    (base/'config.json').write_text(json.dumps(dict(modo='SINTETICO',bundle='bundle',aprobaciones_unidades=[],
        firmas={IDN.ruc:dict(perfil='DEMO_NO_PRODUCTIVO',p12='firma.p12',clave='firma.pwd')})),encoding='utf-8')
    return base


@pytest.fixture(scope='module')
def seeded(database):
    from app.models.producto import Producto
    from app.models.stock import StockAlmacen
    with Session(database.su) as db:
        # Delivery simulation capability for ADMIN only, granted exactly as f9c3d7b216e0 does (GLOBAL, no scope rows).
        db.execute(text('''INSERT INTO asignaciones_permiso(rol_id,permiso_id,activo,scope_mode)
            SELECT 1,id,TRUE,'GLOBAL' FROM permisos WHERE codigo='movimientos.entregas.simular\''''))
        db.execute(text("UPDATE almacenes SET direccion='Av. Ensayo 123',ubigeo='150101' WHERE id=1"))
        product=Producto(tenant_id=1,codigo='E2E-001',descripcion='Material sintético de ensayo',unidad='UND');db.add(product);db.flush()
        db.add(StockAlmacen(almacen_id=1,producto_id=product.id,cantidad=10,reservado=0));db.commit()
        return product.id


class LocalLoop(asyncio.SelectorEventLoop):
    # Same owned loopback self-pipe as the persistence download test; default network deny stays.
    def _make_self_pipe(self):
        from kardex_test_network import permitir_tcp_local
        with socket.socket() as listener:
            listener.bind(('127.0.0.1',0));listener.listen(1)
            self._csock=socket.socket()
            with permitir_tcp_local(*listener.getsockname()):self._csock.connect(listener.getsockname())
            self._ssock,_=listener.accept()
        self._ssock.setblocking(False);self._csock.setblocking(False)
        self._internal_fds+=1;self._add_reader(self._ssock.fileno(),self._read_from_self)


def asgi(app,method,path,body=None):
    """Actual ASGI app/router/dependencies; no HTTP socket or optional client package."""
    async def call():
        raw=b'' if body is None else json.dumps(body).encode();messages=[]
        async def receive():return dict(type='http.request',body=raw,more_body=False)
        async def send(message):messages.append(message)
        headers=[(b'content-type',b'application/json'),(b'content-length',str(len(raw)).encode())] if body is not None else []
        await app(dict(type='http',asgi={'version':'3.0'},http_version='1.1',method=method,scheme='http',path=path,raw_path=path.encode(),
            query_string=b'',root_path='',headers=headers,client=('127.0.0.1',0),server=('asgi.local',80)),receive,send)
        start=next(m for m in messages if m['type']=='http.response.start')
        content=b''.join(m.get('body',b'') for m in messages if m['type']=='http.response.body')
        return SimpleNamespace(status_code=start['status'],headers={k.decode().lower():v.decode() for k,v in start['headers']},content=content,
            json=lambda:json.loads(content))
    with asyncio.Runner(loop_factory=LocalLoop) as runner:return runner.run(call())


def test_local_e2e_prepare_worker_ticket_cdr_download_restart(database,policy,sunat_pki,env,material,seeded,monkeypatch):
    from fastapi import FastAPI
    from app.api.gre import router
    from app.database.connection import get_db
    from app.core.dependencies import obtener_usuario_actual
    from app.models.usuario import Usuario
    monkeypatch.setenv('KARDEX_GRE_PREPARACION_DIR',str(material))
    app=FastAPI();app.include_router(router)
    def session():
        with Session(database.app) as db:yield db
    actor={'id':1}
    def authenticated_actor():
        with Session(database.app) as db:return db.get(Usuario,actor['id'])
    app.dependency_overrides[get_db]=session;app.dependency_overrides[obtener_usuario_actual]=authenticated_actor

    # 1. Guide prepared from masters through the real API, validated and numbered.
    payload=dict(clave_idempotencia='E2E-'+uuid.uuid4().hex[:20],empresa_id=1,
        entrega=dict(fecha=date.today().isoformat(),proyecto_id=None,detalles=[dict(producto_id=seeded,cantidad='2.00')]),
        destino_tipo='TERCERO',tercero=dict(tipo_documento='6',numero_documento=IDN.ruc,razon_social='Destinatario sintético',
            direccion='Jr. Ensayo 456',ubigeo='150101'),
        motivo='13',descripcion_motivo='Ensayo local',modalidad='01',transportista=dict(ruc=IDN.ruc,razon_social='Transportista sintético'),
        fecha_inicio_traslado=date.today().isoformat(),peso_bruto='5.000')
    r=asgi(app,'POST','/api/gre/guias',payload);assert r.status_code==201,r.content
    guia_id=r.json()['id']
    r=asgi(app,'POST',f'/api/gre/guias/{guia_id}/validar');assert r.status_code==200,r.content
    r=asgi(app,'POST',f'/api/gre/guias/{guia_id}/reservar-correlativo',dict(serie_id=1));assert r.status_code==200,r.content
    with Session(database.su) as db:correlativo=db.scalar(text('SELECT correlativo FROM guias_remision WHERE id=:g'),dict(g=guia_id))

    # 2-4. DEMO-signed XML, local XSD, ZIP + hash, PENDIENTE_ENVIO outbox row; idempotent replay.
    operacion=str(uuid.uuid4())
    r=asgi(app,'POST',f'/api/gre/guias/{guia_id}/preparar-envio',dict(operacion_id=operacion));assert r.status_code==200,r.content
    envio=r.json();assert envio['estado']=='PENDIENTE_ENVIO' and envio['simulado'] and envio['ticket'] is None
    assert asgi(app,'POST',f'/api/gre/guias/{guia_id}/preparar-envio',dict(operacion_id=operacion)).json()['envio_id']==envio['envio_id']
    xml=asgi(app,'GET',f'/api/gre/guias/{guia_id}/envio/xml')
    assert xml.status_code==200 and b'SignatureValue' in xml.content
    assert hashlib.sha256(xml.content).hexdigest()==envio['hash_xml']
    assert asgi(app,'GET',f'/api/gre/guias/{guia_id}/envio/cdr').status_code==404

    # 5-8. Worker scoped to one company, local HTTPS, synthetic ticket persisted.
    i=Identidad(1,1,guia_id,1,IDN.ruc,'T001',correlativo)
    row=local_worker(database,i,envio['envio_id'],env).procesar(envio['envio_id'])
    assert row['estado']=='ENVIADA_CON_TICKET' and row['ticket'] and row['simulado'] and len(M.envios)==1

    # 15 (mid-flow). New worker object, new engine connections: nothing resent, ticket kept.
    database.worker.dispose()
    restarted=local_worker(database,i,envio['envio_id'],env)
    data=cdr(sunat_pki,doc=i.documento,name='R-'+i.nombre,code='0')
    M.consulta=dict(codRespuesta='0',indCdrGenerado='1',arcCdr=base64.b64encode(data).decode())

    # 9-12. Poll, synthetic CDR retrieved, integrity bound and persisted without official verdict.
    row=restarted.procesar(envio['envio_id'])
    assert row['estado']=='RESULTADO_DESCONOCIDO' and bytes(row['cdr'])==data and row['hash_cdr']==hashlib.sha256(data).hexdigest()
    assert row['simulado'] and not row['aceptacion_sunat'] and not row['cdr_confiable']
    assert len(M.envios)==1 and M.ct_token==[]

    # 13. Audit: business audit rows and the verified outbox event chain.
    eventos=restarted.conector.repo.eventos(i,envio['envio_id']);assert len(eventos)==row['version']+1
    with Session(database.su) as db:
        acciones=set(db.scalars(text("SELECT accion FROM auditoria WHERE entidad='GUIA_REMISION' AND entidad_id=:g"),dict(g=guia_id)))
    assert {'PREPARAR_GRE','RESERVAR_CORRELATIVO_GRE','PREPARAR_ENVIO_GRE'}<=acciones

    # 14. What the UI reads: state view and protected CDR download, still synthetic.
    vista=asgi(app,'GET',f'/api/gre/guias/{guia_id}/envio').json()
    assert vista['ticket']==str(row['ticket']) and vista['simulado'] and not vista['aceptacion_sunat'] and not vista['cdr_confiable']
    r=asgi(app,'GET',f'/api/gre/guias/{guia_id}/envio/cdr')
    assert r.status_code==200 and r.content==data and r.headers['cache-control']=='no-store'
    assert r.headers['x-kardex-simulado']=='true' and r.headers['x-kardex-aceptacion-sunat']=='false'
    assert 'SIMULADO-' in r.headers['content-disposition']
    actor['id']=3  # HSE: no GRE operational role
    assert asgi(app,'GET',f'/api/gre/guias/{guia_id}/envio/cdr').status_code==403
    actor['id']=1

    # emitir() stays blocked; a synthetic result never becomes an emission.
    assert asgi(app,'POST',f'/api/gre/guias/{guia_id}/emitir').status_code==409

    # 15. Full restart: fresh engine + worker after completion re-reads the same persisted state, no resend.
    database.worker.dispose();database.app.dispose()
    final=local_worker(database,i,envio['envio_id'],env).conector.repo.obtener(i,envio['envio_id'])
    assert final['estado']=='RESULTADO_DESCONOCIDO' and bytes(final['cdr'])==data and len(M.envios)==1
