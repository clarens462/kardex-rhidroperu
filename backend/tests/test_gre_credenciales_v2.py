"""GRE Credentials Security Preflight V2 (H1-H7): offline, fictitious secrets only, external network denied.

DPAPI tests use the real Windows DPAPI of the account running pytest. Other accounts, a lost profile or a reinstalled Windows
are simulated with a DPAPI that cannot unprotect (the real cross-account check needs a second Windows account: see the report).
"""
from datetime import datetime, timedelta, timezone
from pathlib import Path
import ast, json, logging, re, shutil, socket, sys, traceback
import pytest

from app.services.gre_catalogos import ruc_valido
from app.services.gre_cliente_offline import CredencialesMemoria
from app.services.gre5e.contracts import ErrorConector, Identidad
from app.services.gre5e.credenciales import CustodioCredenciales, Referencia
from app.services.gre5e.oauth import ErrorOAuth, Fallo, PerfilToken
from app.services.gre5e.secretos_errores import (AlmacenSinClave, ClaveMaestraAusente, ClaveMaestraInvalida, ConfiguracionInsegura,
                                                  CredencialInexistente, CredencialRevocada, CredencialVencida, EntornoIncorrecto,
                                                  FormatoInvalido, IntegridadCriptografica, RevisionExistente)
from app.services.gre5e.sunat_real import ClienteSunatGre, Habilitacion

pytestmark = pytest.mark.skipif(sys.platform != 'win32', reason='WINDOWS_LOCAL_DPAPI is the production storage chosen for this stage')
if sys.platform == 'win32':
    from app.services.gre5e.custodia_clave_dpapi import ClaveMaestraDpapi, DpapiWindows, acl_minima, identidad_actual
    from app.services.gre5e.secretos_proveedor_v2 import (ProveedorArchivoCifradoV2, credenciales_para_conexion_oficial,
                                                          proveedor_de_instalacion_v2, validar_separacion)
    from app.services.gre5e.secretos_respaldo import crear_respaldo, restaurar_respaldo

BACKEND = Path(__file__).resolve().parents[1]
CANARIOS = ('CANARIO2-SECRET-4be1', 'CANARIO2USR', 'CANARIO2-CLAVE-SOL-7c', 'CANARIO2-TOKEN-' + 'y' * 32, 'CANARIO2-FRASE-de-respaldo-larga')
SECRET, USR, CLAVE, TOKEN, FRASE = CANARIOS
CRED = CredencialesMemoria('cliente-ficticio-v2', SECRET, USR, CLAVE)
CRED2 = CredencialesMemoria('cliente-ficticio-v2b', SECRET + 'b', USR, CLAVE + 'b')
NOW = datetime(2026, 11, 16, 12, 0, tzinfo=timezone.utc)
CODIGO = re.compile(r'^[A-Z][A-Z0-9_]+$')


def _ruc(base):
    return next(base + str(d) for d in range(10) if ruc_valido(base + str(d)))


RUC_A, RUC_B = _ruc('2000000000'), _ruc('2099999999')


@pytest.fixture(autouse=True)
def sin_red(monkeypatch):
    def bloquea(*a, **k):
        raise AssertionError('INTENTO_DE_RED')
    monkeypatch.setattr(socket, 'create_connection', bloquea)
    monkeypatch.setattr(socket.socket, 'connect', bloquea)
    for v in ('KARDEX_ENSAYO_RECIBO', 'KARDEX_GRE_ENSAYO_SALIDA', 'KARDEX_GRE_SECRETOS_DIR', 'KARDEX_GRE_CLAVES_DIR', 'KARDEX_GRE_ENTORNO',
              'KARDEX_GRE_IDENTIDAD_SERVICIO', 'KARDEX_STORAGE_ROOT', 'KARDEX_BACKUP_DIR', 'KARDEX_SECRETOS_DIR'):
        monkeypatch.delenv(v, raising=False)


class DpapiOtraCuenta(DpapiWindows if sys.platform == 'win32' else object):
    """Another account, a deleted profile or a reinstalled Windows: the blob exists but cannot be unprotected."""
    def desproteger(self, blob, entropia):
        raise ClaveMaestraInvalida()


def montar(tmp_path, entorno='ENSAYO', nombre='a', reloj=None, **kw):
    clave = ClaveMaestraDpapi(tmp_path / nombre / 'claves', entorno, **kw)
    prov = ProveedorArchivoCifradoV2(tmp_path / nombre / 'secretos', clave, reloj=reloj)
    clave.crear(almacen_con_registros=prov.tiene_registros())
    return prov, clave


def guardar_activa(prov, ref, cred=CRED, **kw):
    prov.guardar_revision(ref, cred, **kw); prov.activar(ref)


def archivo(prov, t, e, ruc, rev, tipo='CREDENCIAL_API'):
    return prov._raiz / f't{t}' / f'e{e}' / ruc / f'{rev}.{tipo}.kxs2'


def ident(tenant=1, empresa=1, ruc=RUC_A):
    return Identidad(tenant, empresa, 1, 1, ruc, 'T001', 1)


def sin_canarios(raiz):
    for f in Path(raiz).rglob('*'):
        if f.is_file():
            data = f.read_bytes()
            assert not any(c.encode() in data for c in CANARIOS), f.name


# 1 ---------- cifrado y descifrado válido, sin texto plano en disco
def test_1_cifrado_descifrado_valido_sin_texto_plano(tmp_path):
    prov, clave = montar(tmp_path); ref = Referencia(1, 1, RUC_A, 'r1'); guardar_activa(prov, ref)
    assert prov.leer(prov.vigente(1, 1, RUC_A).referencia) == CRED
    assert CustodioCredenciales(prov).cargar(ident(), 'r1') == CRED
    sin_canarios(tmp_path); assert clave.obtener() not in clave.ruta.read_bytes()


# 2 ---------- clave equivocada
def test_2_clave_equivocada(tmp_path):
    prov, _ = montar(tmp_path); guardar_activa(prov, Referencia(1, 1, RUC_A, 'r1'))
    otro, _ = montar(tmp_path, nombre='b')
    shutil.copytree(prov._raiz, otro._raiz, dirs_exist_ok=True)
    with pytest.raises(ClaveMaestraInvalida, match='CLAVE_MAESTRA_DISTINTA'):
        otro.leer(Referencia(1, 1, RUC_A, 'r1'))


# 3-5 ---------- copia entre organizaciones, empresas y RUC
@pytest.mark.parametrize('destino', [(2, 1, RUC_A), (1, 2, RUC_A), (1, 1, RUC_B)], ids=['organizacion', 'empresa', 'ruc'])
def test_3_5_copia_a_otro_ambito_no_descifra(tmp_path, destino):
    prov, _ = montar(tmp_path); guardar_activa(prov, Referencia(1, 1, RUC_A, 'r1'))
    origen = prov._raiz / 't1' / 'e1' / RUC_A; dst = prov._raiz / f't{destino[0]}' / f'e{destino[1]}' / destino[2]
    shutil.copytree(origen, dst)
    with pytest.raises(IntegridadCriptografica):
        prov.vigente(*destino)  # the authenticated index is bound to its own scope too
    with pytest.raises(IntegridadCriptografica):
        prov._leer_archivo(archivo(prov, *destino, 'r1'), destino, 'r1', 'CREDENCIAL_API')


# 6 ---------- copia entre entornos (registro y clave)
def test_6_copia_entre_entornos(tmp_path):
    ens, kens = montar(tmp_path, 'ENSAYO'); guardar_activa(ens, Referencia(1, 1, RUC_A, 'r1'))
    kprod = ClaveMaestraDpapi(tmp_path / 'a' / 'claves', 'PRODUCCION'); prod = ProveedorArchivoCifradoV2(tmp_path / 'a' / 'secretos', kprod)
    kprod.crear(almacen_con_registros=prod.tiene_registros())
    shutil.copytree(ens._raiz, prod._raiz, dirs_exist_ok=True)
    with pytest.raises(EntornoIncorrecto):
        prod.leer(Referencia(1, 1, RUC_A, 'r1'))
    with pytest.raises(EntornoIncorrecto):
        prod.vigente(1, 1, RUC_A)
    blob = kens.ruta.read_bytes()  # ENSAYO key renamed as PRODUCCION: header refuses it ...
    kprod.ruta.write_bytes(blob)
    with pytest.raises(EntornoIncorrecto):
        kprod.obtener()
    kprod.ruta.write_bytes(blob[:4] + b'P' + blob[5:])  # ... and forging the header still fails: DPAPI entropy differs per environment
    with pytest.raises(ClaveMaestraInvalida):
        kprod.obtener()


def test_6b_produccion_rechazada_en_instancia_de_ensayo(tmp_path, monkeypatch):
    monkeypatch.setenv('KARDEX_ENSAYO_RECIBO', str(tmp_path / 'recibo.json'))
    with pytest.raises(EntornoIncorrecto, match='PRODUCCION_EN_INSTANCIA_DE_ENSAYO'):
        ProveedorArchivoCifradoV2(tmp_path / 's', ClaveMaestraDpapi(tmp_path / 'k', 'PRODUCCION'))
    ProveedorArchivoCifradoV2(tmp_path / 's', ClaveMaestraDpapi(tmp_path / 'k', 'ENSAYO'))  # ENSAYO is allowed there


# 7 ---------- corrupción
def test_7_corrupcion_de_ciphertext_cabecera_e_indice(tmp_path):
    prov, _ = montar(tmp_path); ref = Referencia(1, 1, RUC_A, 'r1'); guardar_activa(prov, ref)
    f = archivo(prov, 1, 1, RUC_A, 'r1'); original = f.read_bytes()
    for pos in (-1, 30, 2):
        b = bytearray(original); b[pos] ^= 1; f.write_bytes(bytes(b))
        with pytest.raises(IntegridadCriptografica):
            prov.leer(ref)
    f.write_bytes(original); assert prov.leer(ref) == CRED
    indice = prov._raiz / 't1' / 'e1' / RUC_A / 'INDICE.kxs2'; b = bytearray(indice.read_bytes()); b[-3] ^= 1; indice.write_bytes(bytes(b))
    with pytest.raises(IntegridadCriptografica):
        prov.vigente(1, 1, RUC_A)


# 8 ---------- rotación explícita y reversible
def test_8_rotacion_de_revisiones(tmp_path):
    prov, _ = montar(tmp_path); cus = CustodioCredenciales(prov); i = ident()
    guardar_activa(prov, Referencia(1, 1, RUC_A, 'r1'))
    prov.guardar_revision(Referencia(1, 1, RUC_A, 'r2'), CRED2)
    assert cus.revision(i) == 'r1'  # saving never activates
    assert prov.activar(Referencia(1, 1, RUC_A, 'r2')) == 'r1'
    with pytest.raises(ErrorConector, match='obsoleta'):
        cus.cargar(i, 'r1')
    assert cus.cargar(i, 'r2') == CRED2
    assert prov.activar(Referencia(1, 1, RUC_A, 'r1')) == 'r2'  # revert
    assert cus.cargar(i, 'r1') == CRED
    estado = prov.estado(1, 1, RUC_A)
    assert [(h['de'], h['a']) for h in estado['historial']] == [(None, 'r1'), ('r1', 'r2'), ('r2', 'r1')]
    lineas = [json.loads(x) for x in (prov._raiz / 'AUDITORIA.jsonl').read_text(encoding='utf-8').splitlines()]
    assert [x['accion'] for x in lineas] == ['GUARDAR_REVISION', 'ACTIVAR_REVISION', 'GUARDAR_REVISION', 'ACTIVAR_REVISION', 'ACTIVAR_REVISION']
    sin_canarios(prov._raiz)


# 9 ---------- revocación y vencimiento
def test_9_revocacion_y_vencimiento(tmp_path):
    reloj = [NOW]; prov, _ = montar(tmp_path, reloj=lambda: reloj[0]); cus = CustodioCredenciales(prov); i = ident()
    guardar_activa(prov, Referencia(1, 1, RUC_A, 'r1'))
    prov.revocar(Referencia(1, 1, RUC_A, 'r1'))
    with pytest.raises(CredencialInexistente):
        prov.vigente(1, 1, RUC_A)
    with pytest.raises(CredencialRevocada):
        prov.leer(Referencia(1, 1, RUC_A, 'r1'))  # a revoked revision is never decrypted, even by reference
    with pytest.raises(CredencialRevocada):
        prov.activar(Referencia(1, 1, RUC_A, 'r1'))  # revocation is final
    with pytest.raises(ErrorConector):
        cus.revision(i)
    guardar_activa(prov, Referencia(1, 1, RUC_A, 'r2'), CRED2, valido_hasta=NOW + timedelta(hours=1))
    assert cus.cargar(i, 'r2') == CRED2
    reloj[0] = NOW + timedelta(hours=2)
    with pytest.raises(CredencialVencida):
        prov.leer(Referencia(1, 1, RUC_A, 'r2'))
    with pytest.raises(ErrorConector, match='revocada o inactiva'):
        cus.revision(i)


# 10 ---------- protección DPAPI, ACL mínima y separación de directorios
def test_10_proteccion_dpapi_acl_y_separacion(tmp_path):
    prov, clave = montar(tmp_path); guardar_activa(prov, Referencia(1, 1, RUC_A, 'r1'))
    blob = clave.ruta.read_bytes(); k = clave.obtener()
    assert blob[:4] == b'KXK1' and k not in blob and len(k) == 32
    assert acl_minima(clave.ruta) and acl_minima(clave.directorio)
    assert not list(prov._base.rglob('clave_maestra*'))
    with pytest.raises(ConfiguracionInsegura, match='CLAVE_EN_EL_DIRECTORIO_DE_SECRETOS'):
        ProveedorArchivoCifradoV2(tmp_path / 's', ClaveMaestraDpapi(tmp_path / 's' / 'claves', 'ENSAYO'))
    (tmp_path / 'legado').mkdir(); (tmp_path / 'legado' / 'clave_maestra.bin').write_bytes(b'\x00' * 32)
    with pytest.raises(ConfiguracionInsegura, match='CLAVE_EN_EL_DIRECTORIO_DE_SECRETOS'):
        ProveedorArchivoCifradoV2(tmp_path / 'legado', ClaveMaestraDpapi(tmp_path / 'k2', 'ENSAYO'))


# 11 ---------- identidad de servicio
def test_11_acceso_bajo_identidad_de_servicio(tmp_path, monkeypatch):
    nombre, sid = identidad_actual()
    prov, clave = montar(tmp_path, identidad_servicio=nombre); guardar_activa(prov, Referencia(1, 1, RUC_A, 'r1'))
    assert ProveedorArchivoCifradoV2(prov._base, ClaveMaestraDpapi(clave.directorio, 'ENSAYO', identidad_servicio=sid)).leer(Referencia(1, 1, RUC_A, 'r1')) == CRED
    with pytest.raises(ConfiguracionInsegura, match='IDENTIDAD_DE_SERVICIO_DISTINTA'):
        ClaveMaestraDpapi(clave.directorio, 'ENSAYO', identidad_servicio='NT SERVICE\\otra-cuenta').obtener()
    otra = ProveedorArchivoCifradoV2(prov._base, ClaveMaestraDpapi(clave.directorio, 'ENSAYO', dpapi=DpapiOtraCuenta()))
    with pytest.raises(ClaveMaestraInvalida):
        otra.leer(Referencia(1, 1, RUC_A, 'r1'))
    for v, x in (('KARDEX_GRE_SECRETOS_DIR', tmp_path / 'p' / 's'), ('KARDEX_GRE_CLAVES_DIR', tmp_path / 'p' / 'k'), ('KARDEX_GRE_ENTORNO', 'PRODUCCION')):
        monkeypatch.setenv(v, str(x))
    with pytest.raises(ConfiguracionInsegura, match='PRODUCCION_SIN_IDENTIDAD_DE_SERVICIO'):
        proveedor_de_instalacion_v2()
    monkeypatch.setenv('KARDEX_GRE_IDENTIDAD_SERVICIO', nombre)
    assert proveedor_de_instalacion_v2().entorno == 'PRODUCCION'


# 12 ---------- pérdida simulada de la clave
def test_12_perdida_simulada_de_la_clave(tmp_path):
    prov, clave = montar(tmp_path); guardar_activa(prov, Referencia(1, 1, RUC_A, 'r1'))
    perdida = ClaveMaestraDpapi(clave.directorio, 'ENSAYO', dpapi=DpapiOtraCuenta())
    with pytest.raises(ClaveMaestraInvalida):
        ProveedorArchivoCifradoV2(prov._base, perdida).leer(Referencia(1, 1, RUC_A, 'r1'))
    with pytest.raises(ClaveMaestraAusente):
        ClaveMaestraDpapi(tmp_path / 'vacio', 'ENSAYO').obtener()
    nueva = ClaveMaestraDpapi(tmp_path / 'otra-custodia', 'ENSAYO')
    with pytest.raises(AlmacenSinClave):  # never a silent new key for a store that exists
        nueva.crear(almacen_con_registros=prov.tiene_registros())
    with pytest.raises(ConfiguracionInsegura, match='CLAVE_MAESTRA_YA_EXISTE'):
        clave.crear(almacen_con_registros=False)
    assert not nueva.existe()


# 13 ---------- recuperación mediante respaldo protegido
def test_13_recuperacion_mediante_respaldo(tmp_path):
    reloj = [NOW]; prov, clave = montar(tmp_path, reloj=lambda: reloj[0])
    guardar_activa(prov, Referencia(1, 1, RUC_A, 'r1')); prov.guardar_revision(Referencia(1, 1, RUC_A, 'r2'), CRED2)
    prov.revocar(Referencia(1, 1, RUC_A, 'r2'))
    destino = tmp_path / 'respaldo-externo' / 'secretos.kxbk'
    r = crear_respaldo(prov, clave, destino, FRASE)
    datos = destino.read_bytes(); assert r['archivos'] == 4 and clave.obtener() not in datos and acl_minima(destino)
    sin_canarios(destino.parent)
    with pytest.raises(ConfiguracionInsegura, match='RESPALDO_YA_EXISTE'):
        crear_respaldo(prov, clave, destino, FRASE)
    # Loss: the original identity/DPAPI is gone. Restore into a disposable store under the current account.
    with pytest.raises(IntegridadCriptografica):
        restaurar_respaldo(destino, FRASE + 'x', tmp_path / 'rest' / 's', tmp_path / 'rest' / 'k')
    out = restaurar_respaldo(destino, FRASE, tmp_path / 'rest' / 's', tmp_path / 'rest' / 'k', reloj=lambda: reloj[0])
    assert out['registros_verificados'] == 3 and out['huella'] == r['huella']
    rest = ProveedorArchivoCifradoV2(tmp_path / 'rest' / 's', ClaveMaestraDpapi(tmp_path / 'rest' / 'k', 'ENSAYO'), reloj=lambda: reloj[0])
    assert CustodioCredenciales(rest).cargar(ident(), 'r1') == CRED
    with pytest.raises(CredencialRevocada):
        rest.leer(Referencia(1, 1, RUC_A, 'r2'))  # revocation survives the restore
    with pytest.raises(ConfiguracionInsegura, match='DESTINO_DE_RESTAURACION_NO_VACIO'):
        restaurar_respaldo(destino, FRASE, tmp_path / 'rest' / 's', tmp_path / 'rest' / 'k2')


def test_13b_respaldo_separado_de_postgres_storage_y_frase_debil(tmp_path):
    prov, clave = montar(tmp_path); guardar_activa(prov, Referencia(1, 1, RUC_A, 'r1'))
    for prohibido in (tmp_path / 'pg-backups', tmp_path / 'storage'):
        with pytest.raises(ConfiguracionInsegura, match='RESPALDO_SOLAPA'):
            crear_respaldo(prov, clave, prohibido / 'x.kxbk', FRASE, prohibidos=[prohibido])
    with pytest.raises(ConfiguracionInsegura, match='RESPALDO_SOLAPA'):
        crear_respaldo(prov, clave, prov._base / 'x.kxbk', FRASE)
    with pytest.raises(FormatoInvalido, match='FRASE_DE_RESPALDO_DEBIL'):
        crear_respaldo(prov, clave, tmp_path / 'r' / 'x.kxbk', 'corta')
    with pytest.raises(ConfiguracionInsegura, match='SECRETOS_SOLAPAN'):
        validar_separacion(tmp_path / 'st' / 'sec', tmp_path / 'k', otros=[tmp_path / 'st'])


def test_13c_produccion_no_se_restaura_en_instancia_de_ensayo(tmp_path, monkeypatch):
    kp = ClaveMaestraDpapi(tmp_path / 'k', 'PRODUCCION'); pp = ProveedorArchivoCifradoV2(tmp_path / 's', kp); kp.crear(almacen_con_registros=False)
    guardar_activa(pp, Referencia(1, 1, RUC_A, 'r1')); crear_respaldo(pp, kp, tmp_path / 'r' / 'p.kxbk', FRASE)
    monkeypatch.setenv('KARDEX_GRE_ENSAYO_SALIDA', '1')
    with pytest.raises(EntornoIncorrecto):
        restaurar_respaldo(tmp_path / 'r' / 'p.kxbk', FRASE, tmp_path / 'x' / 's', tmp_path / 'x' / 'k')
    assert not (tmp_path / 'x').exists()  # nothing written before refusing


# 14 ---------- rechazo de sobrescritura y formatos inválidos
def test_14_rechazo_de_sobrescritura_y_formatos(tmp_path):
    prov, _ = montar(tmp_path); ref = Referencia(1, 1, RUC_A, 'r1'); guardar_activa(prov, ref)
    antes = archivo(prov, 1, 1, RUC_A, 'r1').read_bytes()
    with pytest.raises(RevisionExistente):
        prov.guardar_revision(ref, CRED2)
    assert archivo(prov, 1, 1, RUC_A, 'r1').read_bytes() == antes and prov.leer(ref) == CRED
    for mala in (Referencia(1, 1, '20000000000', 'r9'), Referencia(0, 1, RUC_A, 'r9'), Referencia(1, 1, RUC_A, '../r9'), Referencia(1, 1, '../../x', 'r9')):
        with pytest.raises(FormatoInvalido):
            prov.guardar_revision(mala, CRED)
    for mala in (CredencialesMemoria('id con espacio', SECRET, USR, CLAVE), CredencialesMemoria('id', 'sec reto', USR, CLAVE), CredencialesMemoria('id', SECRET, USR, '')):
        with pytest.raises(FormatoInvalido):
            prov.guardar_revision(Referencia(1, 1, RUC_A, 'r9'), mala)
    with pytest.raises(FormatoInvalido):
        prov.guardar_revision(Referencia(1, 1, RUC_A, 'r9'), CRED, valido_hasta=NOW - timedelta(days=1))
    for token in ('eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiJmaWN0aWNpbyJ9.ZmljdGljaW9maXJtYQ', 'Bearer ficticio-token-123'):
        for mala in (CredencialesMemoria('id', token, USR, CLAVE), CredencialesMemoria('id', SECRET, USR, token)):
            with pytest.raises(FormatoInvalido, match='UN_TOKEN_NO_ES_UNA_CREDENCIAL_PERMANENTE|FORMATO_DE_SECRETO_INVALIDO'):
                prov.guardar_revision(Referencia(1, 1, RUC_A, 'r9'), mala)
    with pytest.raises(FormatoInvalido):
        prov.vigente(1, 1, '../../x')


# 15 ---------- errores sin secretos visibles
def test_15_errores_sin_secretos(tmp_path, caplog, capsys):
    caplog.set_level(logging.DEBUG)
    prov, clave = montar(tmp_path); guardar_activa(prov, Referencia(1, 1, RUC_A, 'r1'))
    textos, errores = [repr(prov), repr(clave), repr(CRED), str(CRED)], []
    f = archivo(prov, 1, 1, RUC_A, 'r1'); b = bytearray(f.read_bytes()); b[-1] ^= 1; f.write_bytes(bytes(b))
    casos = [lambda: prov.leer(Referencia(1, 1, RUC_A, 'r1')), lambda: prov.leer(Referencia(1, 1, RUC_A, 'r7')),
             lambda: prov.guardar_revision(Referencia(1, 1, RUC_A, 'r1'), CRED), lambda: ClaveMaestraDpapi(tmp_path / 'z', 'ENSAYO').obtener(),
             lambda: CustodioCredenciales(prov).cargar(ident(), 'r1'), lambda: crear_respaldo(prov, clave, tmp_path / 'r' / 'a.kxbk', SECRET[:5])]
    for caso in casos:
        with pytest.raises(ErrorConector) as e:
            caso()
        errores.append(str(e.value)); textos.append(''.join(traceback.format_exception(e.value)))
    out = capsys.readouterr(); textos += [caplog.text, out.out, out.err]
    assert not any(c in t for t in textos for c in CANARIOS)
    assert all(CODIGO.match(x) or x == 'Gestor de secretos no disponible' for x in errores), errores
    assert str(tmp_path) not in ' '.join(errores)


def test_15b_cada_causa_tiene_su_codigo(tmp_path):
    """H5: absent key, invalid key, missing, revoked, wrong environment and integrity are distinguishable."""
    codigos = {c.codigo for c in (ClaveMaestraAusente, ClaveMaestraInvalida, CredencialInexistente, CredencialRevocada, EntornoIncorrecto, IntegridadCriptografica)}
    assert len(codigos) == 6 and all(issubclass(c, ErrorConector) for c in (ClaveMaestraAusente, IntegridadCriptografica))
    from app.services.gre5e.secretos_proveedor import ProveedorArchivoCifrado

    class Fija:
        def __init__(self, k): self.k = k
        def obtener(self): return self.k
    ProveedorArchivoCifrado(tmp_path / 'legado', Fija(b'' * 32)).guardar_revision(Referencia(1, 1, RUC_A, 'r1'), CRED)
    legado = ProveedorArchivoCifrado(tmp_path / 'legado', Fija(b'corta'))
    with pytest.raises(ErrorConector, match='CLAVE_MAESTRA_INVALIDA'):  # legacy no longer masks it as SECRETO_NO_DISPONIBLE
        legado.leer(Referencia(1, 1, RUC_A, 'r1'))


# 16-19 ---------- OAuth2 simulado sobre el proveedor v2
class TransporteFalso:
    simulado = True
    def __init__(self, *respuestas):
        self.respuestas = list(respuestas); self.posts = 0
    def post(self, sol):
        self.posts += 1; return self.respuestas.pop(0)


def ok(expires=3600):
    return 200, 'application/json', json.dumps(dict(access_token=TOKEN, token_type='JWT', expires_in=expires)).encode()


def hab(**kw):
    base = dict(ruc=RUC_A, modo='SOLO_TOKEN', perfil_token=PerfilToken.STANDARD_FORM, aprobado_por='Ficticio', aprobado_en=NOW - timedelta(hours=1),
                valido_hasta=NOW + timedelta(days=1), referencia='PREFLIGHT-V2-OFFLINE')
    base.update(kw); return Habilitacion(**base)


@pytest.fixture
def produccion(tmp_path):
    prov, _ = montar(tmp_path, 'PRODUCCION'); guardar_activa(prov, Referencia(1, 1, RUC_A, 'r1'))
    return prov, CustodioCredenciales(prov)


def test_16_oauth2_simulado_con_credencial_de_produccion(produccion):
    prov, cus = produccion; t = TransporteFalso(ok()); reloj = [NOW]
    c = ClienteSunatGre(t, hab(), credenciales_para_conexion_oficial(ident(), cus, prov), reloj=lambda: reloj[0])
    tok = c.token('SOLO_TOKEN'); assert t.posts == 1 and TOKEN not in repr(tok)
    with pytest.raises(ErrorConector, match='CREDENCIAL_DE_OTRO_RUC'):
        credenciales_para_conexion_oficial(ident(), cus, prov)(RUC_B)


def test_16b_ensayo_nunca_alimenta_una_conexion_oficial(tmp_path):
    prov, _ = montar(tmp_path, 'ENSAYO'); guardar_activa(prov, Referencia(1, 1, RUC_A, 'r1'))
    with pytest.raises(EntornoIncorrecto, match='ENSAYO_NO_ES_UN_AMBIENTE_SUNAT'):
        credenciales_para_conexion_oficial(ident(), CustodioCredenciales(prov), prov)


def test_17_token_vencido_se_renueva(produccion):
    prov, cus = produccion; t = TransporteFalso(ok(), ok()); reloj = [NOW]
    c = ClienteSunatGre(t, hab(), credenciales_para_conexion_oficial(ident(), cus, prov), reloj=lambda: reloj[0])
    a = c.token('SOLO_TOKEN'); assert c.token('SOLO_TOKEN') is a and t.posts == 1
    reloj[0] = NOW + timedelta(seconds=3600)
    c.token('SOLO_TOKEN'); assert t.posts == 2


@pytest.mark.parametrize('cuerpo', [dict(access_token='corto', token_type='JWT', expires_in=3600), dict(access_token=TOKEN, token_type='MAC', expires_in=3600),
                                    dict(access_token=TOKEN, token_type='JWT', expires_in=-5), 'no-json'], ids=['corto', 'mac', 'negativo', 'no_json'])
def test_18_token_malformado(produccion, cuerpo):
    prov, cus = produccion
    t = TransporteFalso((200, 'application/json', (json.dumps(cuerpo) if isinstance(cuerpo, dict) else cuerpo).encode()))
    with pytest.raises(ErrorOAuth, match='RESPUESTA_NO_DOCUMENTADA'):
        ClienteSunatGre(t, hab(), credenciales_para_conexion_oficial(ident(), cus, prov), reloj=lambda: NOW).token('SOLO_TOKEN')


@pytest.mark.parametrize('status,fallo', [(400, Fallo.SOLICITUD_INVALIDA), (401, Fallo.CREDENCIAL_RECHAZADA), (403, Fallo.SIN_AUTORIZACION),
                                          (415, Fallo.MEDIA_TYPE_NO_SOPORTADO), (500, Fallo.SERVICIO_NO_DISPONIBLE), (502, Fallo.SERVICIO_NO_DISPONIBLE),
                                          (503, Fallo.SERVICIO_NO_DISPONIBLE)])
def test_19_errores_http_un_solo_intento(produccion, status, fallo):
    prov, cus = produccion
    t = TransporteFalso((status, 'application/json', json.dumps(dict(cod='1001', msg=SECRET, exc=CLAVE)).encode()))
    with pytest.raises(ErrorOAuth) as e:
        ClienteSunatGre(t, hab(), credenciales_para_conexion_oficial(ident(), cus, prov), reloj=lambda: NOW).token('SOLO_TOKEN')
    assert e.value.fallo == fallo and t.posts == 1
    assert not any(c in ''.join(traceback.format_exception(e.value)) for c in CANARIOS)


# 20 ---------- prohibición de emisión real
def _fuente(rel):
    return (BACKEND / rel).read_text(encoding='utf-8')


def test_20_emision_real_prohibida():
    emitir = next(n for n in ast.parse(_fuente('app/services/gre.py')).body if isinstance(n, ast.FunctionDef) and n.name == 'emitir')
    final = emitir.body[-1]
    assert isinstance(final, ast.Raise) and 'HTTPException(409, EMISION_NO_CONFIGURADA)' in ast.unparse(final)
    assert not any(isinstance(n, (ast.Return, ast.Try)) for n in ast.walk(emitir))
    assert re.search(r'^DESPACHO_REAL_AUTORIZADO = False$', _fuente('app/services/gre_externa.py'), re.M)
    assert re.search(r'^MODO_REAL_HABILITABLE = False$', _fuente('app/services/gre_externa_habilitacion.py'), re.M)
    t = TransporteFalso(ok())
    c = ClienteSunatGre(t, hab(), lambda ruc: CRED, reloj=lambda: NOW)
    with pytest.raises(ErrorConector, match='HABILITACION_SOLO_TOKEN'):
        c.enviar(f'{RUC_A}-09-T001-1.xml', b'<x/>')
    assert t.posts == 0


PROHIBIDOS = ('sunat_real', 'oauth', 'worker', 'secretos_proveedor', 'secretos_proveedor_v2', 'custodia_clave_dpapi', 'secretos_respaldo',
              'secretos_errores', 'credenciales', 'auth')


def importaciones_gre5e(fuente):
    out = set()
    for n in ast.walk(ast.parse(fuente)):
        if isinstance(n, ast.ImportFrom) and n.module and ('gre5e' in n.module or n.level):
            out |= {n.module.rsplit('.', 1)[-1]} | {a.name for a in n.names}
        elif isinstance(n, ast.Import):
            out |= {a.name.rsplit('.', 1)[-1] for a in n.names if 'gre5e' in a.name}
    return out


def test_20b_ninguna_ruta_ni_main_importa_secretos_ni_transporte_real():
    fuentes = [p for p in (BACKEND / 'app' / 'api').rglob('*.py')] + [BACKEND / 'app' / 'main.py']
    malos = {p.name: sorted(importaciones_gre5e(p.read_text(encoding='utf-8')) & set(PROHIBIDOS)) for p in fuentes}
    assert not {k: v for k, v in malos.items() if v}, malos
    mutado = _fuente('app/api/gre.py') + '\nfrom app.services.gre5e.secretos_proveedor_v2 import proveedor_de_instalacion_v2\n'
    assert 'secretos_proveedor_v2' in importaciones_gre5e(mutado)  # the detector catches a reintroduced import


def test_20c_rutas_reales_de_la_app_sin_modulos_de_secretos(monkeypatch):
    """Route enumeration on the real app object. Fictitious settings: importing the app creates the engine lazily, it never connects."""
    monkeypatch.setenv('DATABASE_URL', 'postgresql+psycopg://ficticio:ficticio@127.0.0.1:1/ficticio')
    monkeypatch.setenv('JWT_SECRET_KEY', 'jwt-ficticio-solo-para-enumerar-rutas')
    from fastapi.routing import iter_route_contexts  # AGENTS.md: lazy routes, never infer absence from flat app.routes
    from app.main import app
    rutas = list(iter_route_contexts(app.routes))
    modulos = {getattr(r.endpoint, '__module__', '') for r in rutas}
    assert len(rutas) > 200 and not any(m.startswith('app.services.gre5e') or 'secretos' in m for m in modulos), modulos
    emitir = [r for r in rutas if r.path == '/api/gre/guias/{guia_id}/emitir' and 'POST' in (r.methods or ())]
    assert len(emitir) == 1 and emitir[0].endpoint.__module__ == 'app.api.gre'
    assert not [m for m in sys.modules if m.endswith(('secretos_proveedor_v2', 'custodia_clave_dpapi', 'secretos_respaldo', 'sunat_real'))
                and m.startswith('app.') and m not in ('app.services.gre5e.secretos_proveedor_v2', 'app.services.gre5e.custodia_clave_dpapi',
                                                       'app.services.gre5e.secretos_respaldo', 'app.services.gre5e.sunat_real')]


# ---------- H3: carga de secretos por el operador
def test_h3_cli_sin_secretos_en_argumentos_y_terminal_obligatoria(tmp_path, monkeypatch):
    sys.path.insert(0, str(BACKEND / 'scripts')); import secretos_emisor_v2 as cli
    opciones = [o for a in cli.parser()._subparsers._group_actions[0].choices.values() for x in a._actions for o in x.option_strings]
    assert not [o for o in opciones if re.search(r'secret(?!os-dir)|clave(?!s-dir)|password|token|-sol|frase', o, re.I)], opciones
    monkeypatch.setenv('KARDEX_GRE_SECRETOS_DIR', str(tmp_path / 's')); monkeypatch.setenv('KARDEX_GRE_CLAVES_DIR', str(tmp_path / 'k'))
    salida = []; base = ['--entorno', 'ENSAYO', '--tenant', '1', '--empresa', '1', '--ruc', RUC_A]
    assert cli.main(['iniciar-clave', '--entorno', 'ENSAYO'], salida=salida.append) == 0
    assert cli.main(['guardar', *base, '--revision', 'r1'], es_terminal=lambda: False, salida=salida.append) == 2
    respuestas = iter([SECRET, SECRET, USR, CLAVE, CLAVE])
    assert cli.main(['guardar', *base, '--revision', 'r1'], pedir=lambda _: next(respuestas), visible=lambda _: 'cliente-cli',
                    es_terminal=lambda: True, salida=salida.append) == 0
    respuestas = iter([SECRET, SECRET + 'x'])
    assert cli.main(['guardar', *base, '--revision', 'r2'], pedir=lambda _: next(respuestas), visible=lambda _: 'cliente-cli',
                    es_terminal=lambda: True, salida=salida.append) == 1
    respuestas = iter([SECRET, SECRET, USR, CLAVE, CLAVE])
    assert cli.main(['guardar', *base, '--revision', 'r1'], pedir=lambda _: next(respuestas), visible=lambda _: 'cliente-cli',
                    es_terminal=lambda: True, salida=salida.append) == 1
    assert cli.main(['activar', *base, '--revision', 'r1'], salida=salida.append) == 0
    assert cli.main(['estado', *base], salida=salida.append) == 0
    frases = iter([FRASE, FRASE])
    assert cli.main(['respaldar', '--entorno', 'ENSAYO', '--destino', str(tmp_path / 'r' / 'x.kxbk')], pedir=lambda _: next(frases),
                    es_terminal=lambda: True, salida=salida.append) == 0
    assert salida[0].startswith('CLAVE_MAESTRA_CREADA ENSAYO') and salida[1] == 'REQUIERE_TERMINAL_INTERACTIVA'
    assert salida[2].startswith('REVISION_GUARDADA r1 (inactiva') and salida[3] == 'CONFIRMACION_DISTINTA' and salida[4] == 'REVISION_EXISTENTE'
    assert salida[5] == 'REVISION_ACTIVADA r1 anterior=None' and json.loads(salida[6])['vigente'] == 'r1' and salida[7].startswith('RESPALDO_CREADO ')
    assert not any(c in s for s in salida for c in CANARIOS)
    assert not list((tmp_path / 's').rglob('*.json')) and not list(tmp_path.rglob('*entrada*'))


def test_h3_cargador_legado_retirado_no_lee_nada(tmp_path, monkeypatch, capsys):
    entrada = tmp_path / 'entrada.json'; entrada.write_text(json.dumps(dict(client_id='x', client_secret=SECRET)), encoding='utf-8')
    monkeypatch.setattr(sys, 'argv', ['secretos_emisor.py', '--entrada', str(entrada)])
    sys.path.insert(0, str(BACKEND / 'scripts')); import secretos_emisor as legado
    assert legado.main() == 2 and capsys.readouterr().out.strip() == 'SUSTITUIDO_POR_SECRETOS_EMISOR_V2' and entrada.exists()
    assert 'open(' not in _fuente('scripts/secretos_emisor.py') and 'read_text' not in _fuente('scripts/secretos_emisor.py')


# ---------- H4: Git no incluye secretos (git check-ignore and the tracked-file scan run in herramientas/v2_h4_git.py: pytest denies subprocesses)
def test_h4_gitignore_declara_las_exclusiones():
    reglas = {x.strip() for x in (BACKEND.parent / '.gitignore').read_text(encoding='utf-8').splitlines()}
    assert {'**/secretos/', '**/claves-gre/', '**/secretos-respaldo/', 'clave_maestra*', '**/clave_maestra*', '*.enc', '*.kxs2', '*.kxbk',
            '*.dpapi', '*.pem', '*.p8', '**/secrets/', '*.key', '*.p12', '*.pfx', '**/secretos_entrada*.json'} <= reglas


# ---------- H7: inventario de instalación, sin solapes
def test_h7_instalacion_sin_configurar_falla_cerrado_y_sin_solapes(tmp_path, monkeypatch):
    assert proveedor_de_instalacion_v2() is None
    for v, x in (('KARDEX_GRE_SECRETOS_DIR', tmp_path / 'storage' / 'secretos'), ('KARDEX_GRE_CLAVES_DIR', tmp_path / 'k'), ('KARDEX_GRE_ENTORNO', 'ENSAYO'),
                 ('KARDEX_STORAGE_ROOT', tmp_path / 'storage')):
        monkeypatch.setenv(v, str(x))
    with pytest.raises(ConfiguracionInsegura, match='SECRETOS_SOLAPAN_STORAGE_O_RESPALDOS'):
        proveedor_de_instalacion_v2()
    monkeypatch.setenv('KARDEX_STORAGE_ROOT', str(tmp_path / 'otro')); monkeypatch.setenv('KARDEX_SECRETOS_DIR', str(tmp_path / 'storage' / 'secretos'))
    with pytest.raises(ConfiguracionInsegura, match='SECRETOS_SOLAPAN_STORAGE_O_RESPALDOS'):  # never share the legacy plaintext-key directory
        proveedor_de_instalacion_v2()
