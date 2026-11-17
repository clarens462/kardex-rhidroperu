"""Unit: the user-facing stage never presents an acceptance without a policy-verified official CDR."""
import pytest
from app.services.gre5e.resultado import resumen_resultado


def fila(**kw):
    base = dict(estado='PENDIENTE_ENVIO', issue=None, simulado=True, cdr_confiable=False, hash_cdr=None, recibo={})
    base.update(kw); return base


def test_sin_preparar():
    assert resumen_resultado(None)['etapa'] == 'SIN_PREPARAR'


@pytest.mark.parametrize('estado', ['ACEPTADA', 'ACEPTADA_CON_OBSERVACIONES', 'RECHAZADA'])
def test_veredicto_oficial_solo_con_cdr_verificada(estado):
    verificada = resumen_resultado(fila(estado=estado, simulado=False, cdr_confiable=True, hash_cdr='a' * 64, recibo={'codigo_cdr_observado': '0'}))
    assert verificada['etapa'] == estado and verificada['valido_sunat'] and verificada['fuente'] == 'SUNAT'
    sin_verificar = resumen_resultado(fila(estado=estado, simulado=False, cdr_confiable=False, hash_cdr='a' * 64))
    assert sin_verificar['etapa'] == 'REQUIERE_REVISION' and not sin_verificar['valido_sunat']


@pytest.mark.parametrize('cdr_estado', ['ACEPTADA', 'ACEPTADA_CON_OBSERVACIONES', 'RECHAZADA'])
def test_veredicto_simulado_rotulado_y_sin_validez(cdr_estado):
    r = resumen_resultado(fila(estado='RESULTADO_DESCONOCIDO', issue='CDR_NO_CONFIABLE', hash_cdr='a' * 64, recibo={'cdr_estado': cdr_estado}))
    assert r['etapa'] == cdr_estado and r['fuente'] == 'SIMULACION' and r['valido_sunat'] is False
    # an apparent verdict without a stored CDR, or a simulated flag that is not strictly False, never counts as official
    assert resumen_resultado(fila(estado='RESULTADO_DESCONOCIDO', recibo={'cdr_estado': cdr_estado}))['etapa'] == 'REQUIERE_REVISION'
    assert resumen_resultado(fila(estado=cdr_estado, simulado=None, cdr_confiable=True, hash_cdr='a' * 64))['valido_sunat'] is False


@pytest.mark.parametrize('estado,issue,etapa', [
    ('PENDIENTE_ENVIO', None, 'EN_COLA'), ('PENDIENTE_ENVIO', 'AUTH_PREENVIO_FALLIDA', 'ERROR_AUTENTICACION'),
    ('ENVIADA_CON_TICKET', 'TICKET_RECIBIDO', 'ENVIADA'), ('EN_PROCESAMIENTO', 'REST_98', 'PENDIENTE_SUNAT'),
    ('ERROR_TRANSPORTE', 'REST_99_NO_ES_RECHAZO_CDR', 'ERROR_SUNAT'), ('ERROR_TRANSPORTE', 'CONSULTA_INCIERTA', 'ERROR_TRANSPORTE'),
    ('RESULTADO_DESCONOCIDO', 'ENVIO_INCIERTO', 'REQUIERE_REVISION'), ('RESULTADO_DESCONOCIDO', 'TRABAJADOR_INTERRUMPIDO', 'REQUIERE_REVISION')])
def test_etapas_tecnicas(estado, issue, etapa):
    assert resumen_resultado(fila(estado=estado, issue=issue, simulado=False))['etapa'] == etapa


def test_codigos_saneados():
    r = resumen_resultado(fila(estado='ERROR_TRANSPORTE', issue='REST_99_NO_ES_RECHAZO_CDR', recibo={'codigos_negocio': ['1033', 7, None] + ['1'] * 30}))
    assert r['codigos'][:1] == ['1033'] and len(r['codigos']) == 20 and all(isinstance(c, str) for c in r['codigos'])


def test_simulador_valida_escenarios_y_ruc():
    from app.services.gre5e.contracts import ErrorConector
    from app.services.gre5e.simulador import SimuladorSunat
    with pytest.raises(ErrorConector):
        SimuladorSunat('123')
    s = SimuladorSunat('20000000001', escenario='PENDIENTE:2')
    assert s._escenario('T001-1') == ('PENDIENTE', 2)
    for malo in ('PENDIENTE', 'PENDIENTE:x', 'ACEPTADA:1', 'OTRO'):
        s.escenario = malo
        with pytest.raises(ErrorConector):
            s._escenario('T001-1')
    assert s.credenciales.client_id.startswith('SIMULADOR-') and 'SIMULADOR KARDEX' in s.habilitacion().referencia
    assert s.habilitacion().modo == 'EMISION' and s.ancla_cdr_pem.startswith(b'-----BEGIN CERTIFICATE-----')


def test_configuracion_oficial_ausente_y_dentro_del_repositorio(tmp_path, monkeypatch):
    from app.services.gre5e import operacion_oficial
    from app.services.gre5e.contracts import ErrorConector
    monkeypatch.delenv(operacion_oficial.ENV, raising=False)
    assert operacion_oficial.cargar() is None
    with pytest.raises(ErrorConector, match='DENTRO_DEL_REPOSITORIO'):
        operacion_oficial.cargar(str(operacion_oficial.REPOSITORIO / 'oficial.json'))
    (tmp_path / 'x.json').write_text('{no json', encoding='utf-8')
    with pytest.raises(ErrorConector, match='ILEGIBLE'):
        operacion_oficial.cargar(str(tmp_path / 'x.json'))


def test_worker_sin_modo_sigue_desactivado(capsys):
    from app.services.gre5e.worker import main
    assert main() == 78 and main([]) == 78 and 'GRE_WORKER_DESACTIVADO' in capsys.readouterr().out
