"""Unit: DEMO isolation is enforced by the server environment, not by the interface."""
import pytest
from app.services.gre5e import demo, operacion_oficial
from app.services.gre5e.contracts import ErrorConector
from app.services.gre5e.secretos_errores import ConfiguracionInsegura
from app.services.gre5e.simulador import SimuladorSunat, cargar_pki
from app.services.gre5e.sunat_real import ConfiguracionConexionOficial, TransporteHttpsSunat


@pytest.fixture
def en_demo(monkeypatch, tmp_path):
    monkeypatch.setenv('KARDEX_GRE_MODO', 'DEMO'); monkeypatch.setenv('KARDEX_GRE_DEMO_DIR', str(tmp_path))
    yield tmp_path
    demo.cerrar()


def test_fuera_de_demo_inactivo(monkeypatch):
    monkeypatch.delenv('KARDEX_GRE_MODO', raising=False)
    assert not demo.activo()
    with pytest.raises(ErrorConector, match='SIMULADOR_SOLO_EN_DEMO'):
        demo.simulador('20000000001')
    monkeypatch.setenv('KARDEX_GRE_MODO', 'demo')            # only the exact server value enables it
    assert not demo.activo()


def test_en_demo_no_existe_adaptador_oficial(en_demo):
    with pytest.raises(ErrorConector, match='ADAPTADOR_OFICIAL_DESHABILITADO_EN_DEMO'):
        TransporteHttpsSunat()
    with SimuladorSunat('20000000001') as sim:
        assert sim.transporte().simulado is True               # the simulated (loopback) transport stays possible
    with pytest.raises(ErrorConector, match='ADAPTADOR_OFICIAL_DESHABILITADO_EN_DEMO'):
        TransporteHttpsSunat(configuracion_oficial=ConfiguracionConexionOficial(1, 1, sim.habilitacion(), 'x', 'x', 'x'))


def test_en_demo_sin_configuracion_oficial_ni_custodia(en_demo, monkeypatch, tmp_path):
    from app.services.gre5e.secretos_proveedor_v2 import proveedor_de_instalacion_v2
    monkeypatch.delenv('KARDEX_GRE_OFICIAL_CONFIG', raising=False)
    assert operacion_oficial.cargar() is None
    monkeypatch.setenv('KARDEX_GRE_OFICIAL_CONFIG', str(tmp_path / 'oficial.json'))
    with pytest.raises(ErrorConector, match='CONFIGURACION_OFICIAL_DESHABILITADO_EN_DEMO'):
        operacion_oficial.cargar()
    with pytest.raises(ErrorConector, match='CUSTODIA_DESHABILITADO_EN_DEMO'):
        operacion_oficial._custodia()
    with pytest.raises(ConfiguracionInsegura, match='CUSTODIA_DESHABILITADA_EN_DEMO'):
        proveedor_de_instalacion_v2()


@pytest.mark.parametrize('variable,valor', [('KARDEX_ENSAYO_RECIBO', 'C:/cualquier/recibo.json'), ('KARDEX_GRE_ENSAYO_SALIDA', '1')])
def test_recibo_de_ensayo_nunca_habilita_despacho_real(monkeypatch, tmp_path, variable, valor):
    """Even outside DEMO and with an official configuration present, a test receipt keeps every official entry point closed."""
    from app.services.gre5e.secretos_proveedor_v2 import proveedor_de_instalacion_v2
    monkeypatch.delenv('KARDEX_GRE_MODO', raising=False); monkeypatch.setenv(variable, valor)
    monkeypatch.setenv('KARDEX_GRE_OFICIAL_CONFIG', str(tmp_path / 'oficial.json'))
    with pytest.raises(ErrorConector, match='CONFIGURACION_OFICIAL_DESHABILITADO_EN_INSTANCIA_DE_ENSAYO'):
        operacion_oficial.cargar()
    with pytest.raises(ErrorConector, match='CUSTODIA_DESHABILITADO_EN_INSTANCIA_DE_ENSAYO'):
        operacion_oficial._custodia()
    with pytest.raises(ErrorConector, match='ADAPTADOR_OFICIAL_DESHABILITADO_EN_INSTANCIA_DE_ENSAYO'):
        TransporteHttpsSunat()
    monkeypatch.setenv('KARDEX_GRE_ENTORNO', 'PRODUCCION'); monkeypatch.setenv('KARDEX_GRE_SECRETOS_DIR', str(tmp_path / 's'))
    monkeypatch.setenv('KARDEX_GRE_CLAVES_DIR', str(tmp_path / 'c')); monkeypatch.setenv('KARDEX_GRE_IDENTIDAD_SERVICIO', 'x')
    with pytest.raises(Exception):
        proveedor_de_instalacion_v2()


def test_pki_ficticia_persistente(en_demo):
    a = cargar_pki(en_demo / 'pki'); b = cargar_pki(en_demo / 'pki')
    assert a == b and b'SIMULADOR' not in a['srv_key']
    s1 = SimuladorSunat('20000000001', pki_dir=en_demo / 'pki'); s2 = SimuladorSunat('20000000001', pki_dir=en_demo / 'pki')
    assert s1.ancla_cdr_pem == s2.ancla_cdr_pem == demo.ancla_demo()


def test_escenarios_demo_validos():
    assert set(demo.ESCENARIOS) == {'ACEPTADA', 'OBSERVADA', 'RECHAZADA', 'ERROR_SIN_CDR', 'PENDIENTE:2'}
    s = SimuladorSunat('20000000001')
    for e in demo.ESCENARIOS:
        s.escenario = e; s._escenario('T001-1')
