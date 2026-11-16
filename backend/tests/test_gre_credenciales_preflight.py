"""GRE Credentials Preflight V1: las 23 pruebas originales (credenciales ficticias, transporte simulado, red bloqueada).

Incorporadas en Preflight V2 sin cambios, salvo la aserción de H5: la clave maestra inválida ya tiene su propio código.
La ampliación V2 (entorno, DPAPI, rotación, respaldo, CLI) está en test_gre_credenciales_v2.py.
"""
from datetime import datetime, timedelta, timezone
import json, logging, socket, traceback
import pytest

from app.services.gre_cliente_offline import CredencialesMemoria
from app.services.gre5e.contracts import ErrorConector, Identidad
from app.services.gre5e.credenciales import CustodioCredenciales, Referencia, EstadoRevision
from app.services.gre5e.secretos_proveedor import ProveedorArchivoCifrado, credenciales_de_emisor
from app.services.gre5e.oauth import ErrorOAuth, Fallo, PerfilToken
from app.services.gre5e.sunat_real import ClienteSunatGre, Habilitacion, TransporteHttpsSunat
from app.services.gre_catalogos import ruc_valido

CANARIOS = ('CANARIO-SECRET-7f3a9', 'CANARIOUSR', 'CANARIO-CLAVE-SOL-91b', 'CANARIO-TOKEN-' + 'x' * 32)
SECRET, USR, CLAVE, TOKEN = CANARIOS
CRED = CredencialesMemoria('cliente-ficticio-01', SECRET, USR, CLAVE)
NOW = datetime(2026, 11, 16, 12, 0, tzinfo=timezone.utc)


def _ruc(base):
    return next(base + str(d) for d in range(10) if ruc_valido(base + str(d)))


RUC_A, RUC_B = _ruc('2000000000'), _ruc('2099999999')


@pytest.fixture(autouse=True)
def sin_red(monkeypatch):
    def bloquea(*a, **k):
        raise AssertionError('INTENTO_DE_RED')
    monkeypatch.setattr(socket, 'create_connection', bloquea)
    monkeypatch.setattr(socket.socket, 'connect', bloquea)


class ClaveFija:
    def __init__(self, k): self.k = k
    def obtener(self): return self.k


def ident(tenant=1, empresa=1, ruc=RUC_A):
    return Identidad(tenant, empresa, 1, 1, ruc, 'T001', 1)


def proveedor(tmp_path, clave=b'\x01' * 32, **kw):
    return ProveedorArchivoCifrado(tmp_path / 'secretos', ClaveFija(clave), **kw)


# ---------- almacenamiento cifrado
def test_roundtrip_y_sin_texto_plano_en_disco(tmp_path):
    p = proveedor(tmp_path); ref = Referencia(1, 1, RUC_A, 'r1')
    p.guardar_revision(ref, CRED)
    assert p.leer(p.vigente(1, 1, RUC_A).referencia) == CRED
    for f in (tmp_path / 'secretos').rglob('*'):
        if f.is_file():
            data = f.read_bytes()
            assert not any(c.encode() in data for c in CANARIOS), f.name


@pytest.mark.parametrize('destino', [(2, 1, RUC_A), (1, 2, RUC_A), (1, 1, RUC_B)])
def test_registro_copiado_a_otro_ambito_no_descifra(tmp_path, destino):
    p = proveedor(tmp_path); p.guardar_revision(Referencia(1, 1, RUC_A, 'r1'), CRED)
    raiz = tmp_path / 'secretos'
    src = raiz / 't1' / 'e1' / RUC_A / 'r1.CREDENCIAL_API.enc'
    dst = raiz / f't{destino[0]}' / f'e{destino[1]}' / destino[2] / 'r1.CREDENCIAL_API.enc'
    dst.parent.mkdir(parents=True, exist_ok=True); dst.write_bytes(src.read_bytes())
    with pytest.raises(ErrorConector, match='SECRETO_NO_DISPONIBLE'):
        p.leer(Referencia(*destino, 'r1'))


def test_registro_alterado_o_clave_maestra_distinta(tmp_path):
    p = proveedor(tmp_path); ref = Referencia(1, 1, RUC_A, 'r1'); p.guardar_revision(ref, CRED)
    f = tmp_path / 'secretos' / 't1' / 'e1' / RUC_A / 'r1.CREDENCIAL_API.enc'
    b = bytearray(f.read_bytes()); b[-1] ^= 1; f.write_bytes(bytes(b))
    with pytest.raises(ErrorConector, match='SECRETO_NO_DISPONIBLE'):
        p.leer(ref)
    p.guardar_revision(ref, CRED)
    with pytest.raises(ErrorConector, match='SECRETO_NO_DISPONIBLE'):
        proveedor(tmp_path, clave=b'\x02' * 32).leer(ref)
    # H5 corregido: antes se enmascaraba como SECRETO_NO_DISPONIBLE (ErrorConector hereda de ValueError); sigue fallando cerrado.
    with pytest.raises(ErrorConector, match='CLAVE_MAESTRA_INVALIDA'):
        proveedor(tmp_path, clave=b'corta').leer(ref)


def test_revocacion_expiracion_y_rotacion(tmp_path):
    reloj = [NOW]
    p = proveedor(tmp_path, reloj=lambda: reloj[0]); cus = CustodioCredenciales(p); i = ident()
    p.guardar_revision(Referencia(1, 1, RUC_A, 'r1'), CRED, valido_hasta=NOW + timedelta(days=1))
    assert cus.cargar(i, cus.revision(i)) == CRED
    reloj[0] = NOW + timedelta(days=2)
    with pytest.raises(ErrorConector, match='revocada o inactiva'):
        cus.revision(i)
    nueva = CredencialesMemoria('cliente-ficticio-02', SECRET + 'b', USR, CLAVE)
    p.guardar_revision(Referencia(1, 1, RUC_A, 'r2'), nueva)
    with pytest.raises(ErrorConector, match='obsoleta'):
        cus.cargar(i, 'r1')
    assert cus.cargar(i, 'r2') == nueva
    p.revocar(Referencia(1, 1, RUC_A, 'r2'))
    with pytest.raises(ErrorConector):
        cus.revision(i)


def test_separacion_por_empresa_y_ruc(tmp_path):
    p = proveedor(tmp_path); cus = CustodioCredenciales(p)
    p.guardar_revision(Referencia(1, 1, RUC_A, 'r1'), CRED)
    with pytest.raises(ErrorConector):
        cus.revision(ident(empresa=2))
    with pytest.raises(ErrorConector, match='CREDENCIAL_DE_OTRO_RUC'):
        credenciales_de_emisor(ident(), cus)(RUC_B)


# ---------- OAuth2 simulado
class TransporteFalso:
    simulado = True
    def __init__(self, *respuestas):
        self.respuestas = list(respuestas); self.posts = 0; self.solicitudes = []
    def post(self, sol):
        self.posts += 1; r = self.respuestas.pop(0)
        if isinstance(r, BaseException):
            raise r
        return r
    def solicitar(self, metodo, url, headers, *, form=None, json=None):
        self.solicitudes.append((metodo, url)); r = self.respuestas.pop(0)
        return r


def ok(expires=3600):
    return 200, 'application/json', json.dumps(dict(access_token=TOKEN, token_type='JWT', expires_in=expires)).encode()


def hab(**kw):
    base = dict(ruc=RUC_A, modo='SOLO_TOKEN', perfil_token=PerfilToken.STANDARD_FORM, aprobado_por='Ficticio',
                aprobado_en=NOW - timedelta(hours=1), valido_hasta=NOW + timedelta(days=1), referencia='PREFLIGHT-OFFLINE')
    base.update(kw); return Habilitacion(**base)


def cliente(t, reloj, **kw):
    return ClienteSunatGre(t, hab(**kw), lambda ruc: CRED, reloj=lambda: reloj[0])


def test_token_cacheado_y_renovado_al_expirar():
    reloj = [NOW]; t = TransporteFalso(ok(), ok()); c = cliente(t, reloj)
    a = c.token('SOLO_TOKEN'); assert c.token('SOLO_TOKEN') is a and t.posts == 1
    reloj[0] = NOW + timedelta(seconds=3600 - 59)  # dentro del margen de 60 s
    c.token('SOLO_TOKEN'); assert t.posts == 2


@pytest.mark.parametrize('status,fallo', [(400, Fallo.SOLICITUD_INVALIDA), (401, Fallo.CREDENCIAL_RECHAZADA),
                                          (403, Fallo.SIN_AUTORIZACION), (415, Fallo.MEDIA_TYPE_NO_SOPORTADO),
                                          (503, Fallo.SERVICIO_NO_DISPONIBLE), (418, Fallo.RESPUESTA_NO_DOCUMENTADA)])
def test_errores_oauth_un_solo_intento_y_saneados(status, fallo):
    cuerpo = json.dumps(dict(cod='1001', msg=SECRET, exc=CLAVE)).encode()
    t = TransporteFalso((status, 'application/json', cuerpo)); c = cliente(t, [NOW])
    with pytest.raises(ErrorOAuth) as e:
        c.token('SOLO_TOKEN')
    assert e.value.fallo == fallo and t.posts == 1
    texto = ''.join(traceback.format_exception(e.value))
    assert not any(x in texto for x in CANARIOS)


@pytest.mark.parametrize('cuerpo', [dict(access_token='corto', token_type='JWT', expires_in=3600),
                                    dict(access_token=TOKEN, token_type='MAC', expires_in=3600),
                                    dict(access_token=TOKEN, token_type='JWT', expires_in=0),
                                    dict(access_token=TOKEN, token_type='JWT', expires_in=10**6)])
def test_token_malformado_rechazado(cuerpo):
    t = TransporteFalso((200, 'application/json', json.dumps(cuerpo).encode()))
    with pytest.raises(ErrorOAuth, match='RESPUESTA_NO_DOCUMENTADA'):
        cliente(t, [NOW]).token('SOLO_TOKEN')


def test_solo_token_no_conserva_token_ni_lo_devuelve():
    t = TransporteFalso(ok()); c = cliente(t, [NOW]); r = c.prueba_solo_token()
    assert c._token is None and TOKEN not in json.dumps(r)


def test_habilitacion_solo_token_no_permite_emision():
    t = TransporteFalso(ok()); c = cliente(t, [NOW])
    with pytest.raises(ErrorConector, match='HABILITACION_SOLO_TOKEN'):
        c.enviar(f'{RUC_A}-09-T001-1.xml', b'<x/>')
    assert t.posts == 0


def test_habilitacion_vencida_bloquea_antes_de_credenciales():
    llamadas = []
    c = ClienteSunatGre(TransporteFalso(ok()), hab(), lambda ruc: llamadas.append(ruc) or CRED,
                        reloj=lambda: NOW + timedelta(days=2))
    with pytest.raises(ErrorConector, match='FUERA_DE_VIGENCIA'):
        c.token('SOLO_TOKEN')
    assert llamadas == []


# ---------- fugas y red
def test_ningun_secreto_en_logs_repr_ni_excepciones(tmp_path, caplog, capsys):
    caplog.set_level(logging.DEBUG)
    p = proveedor(tmp_path); p.guardar_revision(Referencia(1, 1, RUC_A, 'r1'), CRED)
    cus = CustodioCredenciales(p); c = cliente(TransporteFalso(ok()), [NOW]); tok = c.token('SOLO_TOKEN')
    textos = [repr(x) for x in (CRED, p, cus, c, tok)] + [str(x) for x in (CRED, tok)]
    try:
        p.leer(Referencia(1, 1, RUC_A, 'r9'))
    except ErrorConector as e:
        textos.append(''.join(traceback.format_exception(e)))
    out = capsys.readouterr()
    textos += [caplog.text, out.out, out.err]
    assert not any(x in t for t in textos for x in CANARIOS)


def test_transporte_real_sin_configuracion_oficial_falla_antes_del_socket():
    t = TransporteHttpsSunat()
    with pytest.raises(ErrorConector, match='CONEXION_OFICIAL_DESACTIVADA'):
        t.solicitar('GET', 'https://api-cpe.sunat.gob.pe/v1/contribuyente/gem/comprobantes/envios/x', {})
    with pytest.raises(ErrorConector, match='CONFIGURACION_OFICIAL_NO_VINCULADA'):
        ClienteSunatGre(t, hab(), lambda ruc: CRED)
