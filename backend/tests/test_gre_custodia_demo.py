"""Unit: envoltura DEMO de la clave maestra GRE (Linux/contenedores). Solo DEMO + ENSAYO; nunca producción; DPAPI intacto por defecto."""
import base64, os, sys
import pytest
from fastapi import HTTPException

from app.services.gre5e import configuracion_empresa
from app.services.gre5e.custodia_clave_demo import ENV_CLAVE_ENVOLTURA, EnvolturaDemoArchivo, envoltura_demo
from app.services.gre5e.custodia_clave_dpapi import ClaveMaestraDpapi, DpapiWindows
from app.services.gre5e.secretos_errores import ClaveMaestraInvalida, ConfiguracionInsegura, EntornoIncorrecto


def archivo_clave(tmp_path, nombre='envoltura', datos=None):
    f = tmp_path / nombre
    f.write_bytes(datos if datos is not None else base64.b64encode(os.urandom(32)) + b'\n')
    if sys.platform != 'win32':
        f.chmod(0o400)
    return f


@pytest.fixture
def sin_dpapi(monkeypatch):
    def prohibido(*a, **k): raise AssertionError('DPAPI no debe usarse con la envoltura DEMO')
    monkeypatch.setattr(DpapiWindows, 'proteger', prohibido); monkeypatch.setattr(DpapiWindows, 'desproteger', prohibido)


def test_ida_y_vuelta_y_huella_estable(tmp_path, sin_dpapi):
    env = EnvolturaDemoArchivo(archivo_clave(tmp_path))
    huella = ClaveMaestraDpapi(tmp_path / 'claves', 'ENSAYO', dpapi=env).crear(almacen_con_registros=False)
    otra = ClaveMaestraDpapi(tmp_path / 'claves', 'ENSAYO', dpapi=env)
    assert len(otra.obtener()) == 32 and otra.huella() == huella
    blob = (tmp_path / 'claves' / 'clave_maestra.ENSAYO.dpapi').read_bytes()
    assert blob[:5] == b'KXK1E' and otra.obtener() not in blob   # en disco nunca la clave en claro


def test_otra_envoltura_o_blob_alterado_fallan_cerrado(tmp_path, sin_dpapi):
    ClaveMaestraDpapi(tmp_path / 'claves', 'ENSAYO', dpapi=EnvolturaDemoArchivo(archivo_clave(tmp_path))).crear(almacen_con_registros=False)
    with pytest.raises(ClaveMaestraInvalida):
        ClaveMaestraDpapi(tmp_path / 'claves', 'ENSAYO', dpapi=EnvolturaDemoArchivo(archivo_clave(tmp_path, 'otra'))).obtener()
    ruta = tmp_path / 'claves' / 'clave_maestra.ENSAYO.dpapi'; b = bytearray(ruta.read_bytes()); b[-1] ^= 1; ruta.write_bytes(bytes(b))
    with pytest.raises(ClaveMaestraInvalida):
        ClaveMaestraDpapi(tmp_path / 'claves', 'ENSAYO', dpapi=EnvolturaDemoArchivo(archivo_clave(tmp_path, 'otra2'))).obtener()


def test_entropia_ata_el_entorno(tmp_path, sin_dpapi):
    env = EnvolturaDemoArchivo(archivo_clave(tmp_path))
    ClaveMaestraDpapi(tmp_path / 'claves', 'ENSAYO', dpapi=env).crear(almacen_con_registros=False)
    (tmp_path / 'claves' / 'clave_maestra.ENSAYO.dpapi').rename(tmp_path / 'claves' / 'clave_maestra.PRODUCCION.dpapi')
    with pytest.raises(EntornoIncorrecto):
        ClaveMaestraDpapi(tmp_path / 'claves', 'PRODUCCION', dpapi=env).obtener()


@pytest.mark.parametrize('datos', [b'no-es-base64!!', base64.b64encode(os.urandom(16)), b''])
def test_formato_de_envoltura_invalido(tmp_path, datos):
    with pytest.raises(ConfiguracionInsegura, match='ENVOLTURA_DEMO_FORMATO'):
        EnvolturaDemoArchivo(archivo_clave(tmp_path, datos=datos)).proteger(b'x' * 32, b'e')
    with pytest.raises(ConfiguracionInsegura, match='ENVOLTURA_DEMO_NO_LEGIBLE'):
        EnvolturaDemoArchivo(tmp_path / 'no-existe').proteger(b'x' * 32, b'e')


@pytest.mark.skipif(sys.platform == 'win32', reason='permisos POSIX')
def test_envoltura_legible_por_otros_se_rechaza(tmp_path):
    f = archivo_clave(tmp_path); f.chmod(0o644)
    with pytest.raises(ConfiguracionInsegura, match='PERMISOS_ABIERTOS'):
        EnvolturaDemoArchivo(f).proteger(b'x' * 32, b'e')


def test_seleccion_solo_en_demo_y_ensayo(tmp_path, monkeypatch):
    monkeypatch.delenv(ENV_CLAVE_ENVOLTURA, raising=False)
    assert envoltura_demo('DEMO', 'ENSAYO') is None and envoltura_demo('PRODUCCION', 'PRODUCCION') is None   # sin variable: DPAPI como siempre
    monkeypatch.setenv(ENV_CLAVE_ENVOLTURA, str(archivo_clave(tmp_path)))
    assert isinstance(envoltura_demo('DEMO', 'ENSAYO'), EnvolturaDemoArchivo)
    for modo, entorno in (('PRODUCCION', 'PRODUCCION'), ('PRODUCCION', 'ENSAYO'), ('ENSAYO', 'ENSAYO'), ('DEMO', 'PRODUCCION')):
        with pytest.raises(ConfiguracionInsegura, match='SOLO_EN_DEMO_Y_ENSAYO'):
            envoltura_demo(modo, entorno)


@pytest.fixture
def custodia(tmp_path, monkeypatch):
    for v in ('KARDEX_ENSAYO_RECIBO', 'KARDEX_GRE_ENSAYO_SALIDA', 'KARDEX_GRE_IDENTIDAD_SERVICIO', 'KARDEX_STORAGE_ROOT', 'KARDEX_BACKUP_DIR', 'KARDEX_SECRETOS_DIR'):
        monkeypatch.delenv(v, raising=False)
    monkeypatch.setenv('KARDEX_GRE_ENTORNO', 'ENSAYO'); monkeypatch.setenv('KARDEX_GRE_SECRETOS_DIR', str(tmp_path / 'registros'))
    monkeypatch.setenv('KARDEX_GRE_CLAVES_DIR', str(tmp_path / 'claves')); monkeypatch.setenv(ENV_CLAVE_ENVOLTURA, str(archivo_clave(tmp_path)))
    monkeypatch.setattr(configuracion_empresa, '_proveedores', {})
    return tmp_path


def test_proveedor_de_empresas_en_demo_usa_la_envoltura(custodia, monkeypatch, sin_dpapi):
    monkeypatch.setenv('KARDEX_GRE_MODO', 'DEMO')
    prov = configuracion_empresa.proveedor()
    assert prov is configuracion_empresa.proveedor() and not prov.tiene_registros()
    assert (custodia / 'claves' / 'clave_maestra.ENSAYO.dpapi').read_bytes()[:5] == b'KXK1E'


def test_proveedor_fuera_de_demo_rechaza_la_envoltura(custodia, monkeypatch, sin_dpapi):
    monkeypatch.delenv('KARDEX_GRE_MODO', raising=False)   # producción con la variable DEMO puesta: se rechaza, no se usa
    with pytest.raises(HTTPException) as e:
        configuracion_empresa.proveedor()
    assert e.value.status_code == 409 and not (custodia / 'claves').exists()
