"""Unit: company SUNAT GRE onboarding rules (no database). Synthetic data only; the simulator is loopback."""
from datetime import datetime, timedelta, timezone
import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.hazmat.primitives.serialization import pkcs12
from cryptography.x509.oid import NameOID
from fastapi import HTTPException
from app.services.gre5e import configuracion_empresa as cfg

RUC_PJ, RUC_PN, OTRO = '20000000001', '10710792157', '20000000028'


def _cert(cn, serial, *, emisor=None, dias=30, ca_key=None):
    k = rsa.generate_private_key(public_exponent=65537, key_size=2048); ahora = datetime.now(timezone.utc)
    sujeto = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, cn), x509.NameAttribute(NameOID.SERIAL_NUMBER, serial)])
    c = (x509.CertificateBuilder().subject_name(sujeto).issuer_name(emisor or sujeto).public_key(k.public_key()).serial_number(x509.random_serial_number())
         .not_valid_before(ahora - timedelta(days=2)).not_valid_after(ahora + timedelta(days=dias))
         .add_extension(x509.KeyUsage(digital_signature=True, content_commitment=True, key_encipherment=False, data_encipherment=False, key_agreement=False,
                                      key_cert_sign=False, crl_sign=False, encipher_only=None, decipher_only=None), critical=True).sign(ca_key or k, hashes.SHA256()))
    return pkcs12.serialize_key_and_certificates(b'x', k, c, None, serialization.BestAvailableEncryption(b'clave-cert')), b'clave-cert'


def _emitido_por_ca(cn, serial, dias=30):
    ca_k = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    return _cert(cn, serial, emisor=x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, 'ENTIDAD CERTIFICADORA ACREDITADA')]), dias=dias, ca_key=ca_k)


def test_produccion_acepta_certificado_de_entidad_para_ruc_y_persona_natural():
    r = cfg.validar_certificado_empresa(*_emitido_por_ca('EMPRESA EMISORA SAC', RUC_PJ), RUC_PJ, 'PRODUCCION')
    assert not r['autofirmado'] and not r['vencido'] and r['identificador'] == RUC_PJ
    assert cfg.validar_certificado_empresa(*_emitido_por_ca('JUAN PEREZ', 'DNI 71079215'), RUC_PN, 'PRODUCCION')['identificador'] == 'DNI 71079215'


@pytest.mark.parametrize('archivo,ruc,modo,texto', [
    (lambda: _cert('EMISOR SINTETICO DEMO', RUC_PJ), RUC_PJ, 'PRODUCCION', 'entidad acreditada'),          # no synthetic certificate in production
    (lambda: _emitido_por_ca('EMPRESA', RUC_PJ), RUC_PJ, 'DEMO', 'solo se admiten certificados sintéticos'),  # DEMO never takes a real-looking one
    (lambda: _emitido_por_ca('EMPRESA', RUC_PJ), OTRO, 'PRODUCCION', 'no es válido para el RUC'),           # another company's certificate
    (lambda: _emitido_por_ca('EMPRESA', RUC_PJ, dias=-1), RUC_PJ, 'PRODUCCION', 'no es válido'),             # expired
    (lambda: (b'no es un p12', b'x'), RUC_PJ, 'PRODUCCION', 'No se pudo abrir'),
])
def test_certificados_rechazados(archivo, ruc, modo, texto):
    p12, clave = archivo()
    with pytest.raises(HTTPException) as e:
        cfg.validar_certificado_empresa(p12, clave, ruc, modo)
    assert e.value.status_code == 422 and texto in str(e.value.detail)


def test_contrasena_de_certificado_incorrecta():
    p12, _ = _cert('EMISOR SINTETICO DEMO', RUC_PJ)
    with pytest.raises(HTTPException, match='contraseña'):
        cfg.validar_certificado_empresa(p12, b'otra', RUC_PJ, 'DEMO')


def test_credenciales_validadas_sin_repetir_valores():
    secreto = 'SECRETO-QUE-NO-DEBE-SALIR-123'
    with pytest.raises(HTTPException) as e:
        cfg._credencial(dict(client_id=secreto + ' con espacio', client_secret=secreto, usuario_sol='USU 1', clave_sol=secreto))
    assert e.value.detail['campos'] == ['client_id', 'usuario_sol'] and secreto not in str(e.value.detail)
    with pytest.raises(HTTPException):
        cfg._credencial(dict(client_id='a', client_secret='b', usuario_sol='c', clave_sol='d', tenant_id=2))   # no scope from the client
    assert cfg._credencial(dict(client_id='cli-1', client_secret='s3cr3t!', usuario_sol='usu01', clave_sol='k#1')).usuario_sol == 'USU01'


@pytest.fixture
def custodia(monkeypatch, tmp_path):
    for v in ('KARDEX_GRE_MODO', 'KARDEX_ENSAYO_RECIBO', 'KARDEX_GRE_ENSAYO_SALIDA', 'KARDEX_GRE_IDENTIDAD_SERVICIO'):
        monkeypatch.delenv(v, raising=False)
    monkeypatch.setenv('KARDEX_GRE_SECRETOS_DIR', str(tmp_path / 'registros')); monkeypatch.setenv('KARDEX_GRE_CLAVES_DIR', str(tmp_path / 'claves'))
    monkeypatch.setattr(cfg, '_proveedores', {})
    return tmp_path


def test_custodia_demo_solo_ensayo_y_produccion_exige_identidad_y_clave(custodia, monkeypatch):
    monkeypatch.setenv('KARDEX_GRE_MODO', 'DEMO'); monkeypatch.setenv('KARDEX_GRE_ENTORNO', 'PRODUCCION')
    with pytest.raises(HTTPException, match='solo puede usar la custodia de ENSAYO'): cfg.proveedor()
    monkeypatch.setenv('KARDEX_GRE_ENTORNO', 'ENSAYO')
    assert cfg.proveedor().entorno == 'ENSAYO' and (custodia / 'claves').exists()       # ENSAYO key created on first use
    monkeypatch.delenv('KARDEX_GRE_MODO'); monkeypatch.setenv('KARDEX_GRE_ENTORNO', 'PRODUCCION'); monkeypatch.setattr(cfg, '_proveedores', {})
    with pytest.raises(HTTPException, match='identidad de servicio'): cfg.proveedor()
    monkeypatch.setenv('KARDEX_GRE_IDENTIDAD_SERVICIO', 'S-1-5-21-283250714-317681242-2640957232-1001')
    monkeypatch.setenv('KARDEX_GRE_CLAVES_DIR', str(custodia / 'claves-prod')); monkeypatch.setenv('KARDEX_GRE_SECRETOS_DIR', str(custodia / 'registros-prod'))
    with pytest.raises(HTTPException, match='no está inicializada'): cfg.proveedor()      # production never auto-creates its key


@pytest.fixture
def simulador_local(monkeypatch):
    """The pytest network plugin denies sockets: allow only the in-process simulator's own loopback port."""
    from kardex_test_network import permitir_tcp_local
    from app.services.gre5e import simulador
    original_enter, original_exit = simulador.SimuladorSunat.__enter__, simulador.SimuladorSunat.__exit__
    def enter(self):
        original_enter(self); self._permiso = permitir_tcp_local('127.0.0.1', self.puerto); self._permiso.__enter__(); return self
    def exit_(self, *e):
        self._permiso.__exit__(*e); return original_exit(self, *e)
    monkeypatch.setattr(simulador.SimuladorSunat, '__enter__', enter); monkeypatch.setattr(simulador.SimuladorSunat, '__exit__', exit_)


def test_verificacion_simulada_correcta_y_rechazada(simulador_local):
    from app.services.gre_cliente_offline import CredencialesMemoria
    from app.services.gre5e.oauth import ErrorOAuth
    c = CredencialesMemoria('cli-DEMO', 'secreto-demo', 'USUDEMO', 'clave-demo')
    hechos = cfg._verificar_simulado(RUC_PJ, c, 'OK')
    assert hechos['obtenido'] and hechos['token_type'] == 'Bearer' and 'valor' not in hechos
    with pytest.raises(ErrorOAuth) as e:
        cfg._verificar_simulado(RUC_PJ, c, 'CREDENCIALES_RECHAZADAS')
    assert str(e.value.fallo) == 'CREDENCIAL_RECHAZADA'
