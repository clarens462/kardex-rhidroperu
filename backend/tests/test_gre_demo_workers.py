"""Unit: en DEMO multiempresa cada empresa usa su propio login de worker (gre5e_worker_scope: una empresa por login)."""
import json
import pytest
from app.services.gre5e import demo
from app.services.gre5e.contracts import ErrorConector


@pytest.fixture
def mapa(tmp_path, monkeypatch):
    d = tmp_path / 'gre-workers'; d.mkdir()
    (d / 'gre_demo_w_1_1.clave').write_text('clave-a\n'); (d / 'gre_demo_w_1_2.clave').write_text('clave-b')
    (d / 'workers.json').write_text(json.dumps({'1:1': {'rol': 'gre_demo_w_1_1', 'clave': 'gre_demo_w_1_1.clave'},
                                                '1:2': {'rol': 'gre_demo_w_1_2', 'clave': 'gre_demo_w_1_2.clave'}}))
    monkeypatch.setenv('KARDEX_GRE_MODO', 'DEMO'); monkeypatch.setenv(demo.ENV_WORKERS, str(d / 'workers.json'))
    monkeypatch.setenv(demo.ENV_WORKER, 'postgresql+psycopg://gre_official_worker:x@db:5432/kardex_demo')
    yield d
    demo.cerrar()


def test_cada_empresa_su_login(mapa):
    assert demo._login_de_empresa((1, 1, '20999990003')) == ('gre_demo_w_1_1', 'clave-a')
    assert demo._login_de_empresa((1, 2, '20999990011')) == ('gre_demo_w_1_2', 'clave-b')
    a, b = demo._worker_engine((1, 1, 'x')), demo._worker_engine((1, 2, 'y'))
    assert a is not b and a.url.username == 'gre_demo_w_1_1' and b.url.username == 'gre_demo_w_1_2' and a.url.host == 'db'
    assert demo._worker_engine((1, 1, 'x')) is a


def test_empresa_sin_login_no_usa_otro(mapa):
    with pytest.raises(ErrorConector, match='SIN_LOGIN_PARA_LA_EMPRESA'):
        demo._worker_engine((1, 3, 'z'))


def test_clave_fuera_del_directorio_rechazada(mapa):
    (mapa / 'workers.json').write_text(json.dumps({'1:1': {'rol': 'r', 'clave': '../fuera.clave'}}))
    (mapa.parent / 'fuera.clave').write_text('x')
    with pytest.raises(ErrorConector, match='MAL_CONFIGURADOS'):
        demo._login_de_empresa((1, 1, 'x'))


def test_sin_mapa_o_fuera_de_demo_url_unica(mapa, monkeypatch):
    monkeypatch.delenv(demo.ENV_WORKERS)
    assert demo._login_de_empresa((1, 2, 'y')) is None and demo._worker_engine((1, 2, 'y')).url.username == 'gre_official_worker'
    monkeypatch.setenv(demo.ENV_WORKERS, str(mapa / 'workers.json')); monkeypatch.delenv('KARDEX_GRE_MODO')
    assert demo._login_de_empresa((1, 2, 'y')) is None   # el mapa solo existe para DEMO
