"""Coordinator unit tests over actual local TLS; PostgreSQL security has its separate adapter suite."""
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import Mock
import base64
import hashlib
import uuid

import pytest
from lxml import etree as E

from app.services.gre_sunat import empaquetar
from app.services.gre5e.contracts import ErrorConector, Estado
from app.services.gre5e.worker import ClienteEnsayoHttps, WorkerEnsayo, main
from test_gre_sunat_real import env, sunat_pki, _reset, cliente, transporte, hab, CRED, IDN, M, cdr
from app.services.gre5e.sunat_real import ClienteSunatGre, TransporteHttpsSunat


@pytest.fixture
def stack(env):
    ns = {'cac': 'urn:oasis:names:specification:ubl:schema:xsd:CommonAggregateComponents-2',
          'cbc': 'urn:oasis:names:specification:ubl:schema:xsd:CommonBasicComponents-2'}
    root = E.Element('{urn:oasis:names:specification:ubl:schema:xsd:DespatchAdvice-2}DespatchAdvice', nsmap=ns)
    E.SubElement(root, '{%s}ID' % ns['cbc']).text = IDN.documento
    party = E.SubElement(E.SubElement(E.SubElement(root, '{%s}DespatchSupplierParty' % ns['cac']),
                                 '{%s}Party' % ns['cac']), '{%s}PartyIdentification' % ns['cac'])
    E.SubElement(party, '{%s}ID' % ns['cbc']).text = IDN.ruc
    xml = E.tostring(root)
    payload = empaquetar(IDN.nombre, xml)['archivo']
    row = dict(xml=xml, zip=base64.b64decode(payload['arcGreZip']), hash_xml=hashlib.sha256(xml).hexdigest(),
               hash_zip=payload['hashZip'], estado=Estado.PENDIENTE_ENVIO, ticket=None)
    repo = Mock()
    repo.obtener.side_effect = lambda *args: dict(row)
    claim = dict(token=str(uuid.uuid4()), version=1, tipo='ENVIO')
    repo.reclamar.return_value = claim
    def finalize(i, envio, claim, estado, **kwargs):
        row.update(estado=estado, issue=kwargs['issue'], recibo=kwargs['recibo'])
        row['ticket'] = kwargs['recibo'].get('ticket', row['ticket'])
        return dict(row)
    repo.finalizar.side_effect = finalize
    policy = Mock()
    worker = WorkerEnsayo(repo, cliente(env), policy, IDN)
    return SimpleNamespace(worker=worker, repo=repo, row=row, policy=policy, claim=claim)


def test_token_send_ticket_poll_and_duplicate_do_not_resend(stack):
    result = stack.worker.procesar('item')
    assert result['estado'] == Estado.ENVIADA_CON_TICKET and len(M.envios) == 1
    assert result['recibo']['origen'] == 'SIMULADOR_LOCAL'
    assert result['recibo']['aceptacion_sunat'] is False
    M.consulta = {'codRespuesta': '98'}
    result = stack.worker.procesar('item')
    assert result['estado'] == Estado.EN_PROCESAMIENTO and len(M.envios) == 1
    assert len(M.ct_token) == 1


@pytest.mark.parametrize('code', ['0', '2335'])
def test_synthetic_cdr_never_becomes_official_acceptance_or_rejection(stack, sunat_pki, code):
    stack.worker.procesar('item')
    response = cdr(sunat_pki, code=code)
    M.consulta = dict(codRespuesta='0', indCdrGenerado='1', arcCdr=base64.b64encode(response).decode())
    result = stack.worker.procesar('item')
    assert result['estado'] == Estado.RESULTADO_DESCONOCIDO
    assert result['issue'] == 'CDR_NO_CONFIABLE'
    assert result['recibo']['aceptacion_sunat'] is False
    assert stack.repo.finalizar.call_args.kwargs['cdr'] == response


def test_bad_cdr_is_not_saved_as_trusted(stack):
    stack.worker.procesar('item')
    M.consulta = dict(codRespuesta='0', indCdrGenerado='1', arcCdr=base64.b64encode(b'bad zip').decode())
    result = stack.worker.procesar('item')
    assert result['issue'] == 'CONSULTA_INCIERTA' and not result['recibo']['aceptacion_sunat']


def test_post_response_lost_never_resends(stack, monkeypatch):
    http = stack.worker.conector.cliente._cliente
    original = http.enviar
    def lost(*args):
        original(*args)
        raise TimeoutError('sensitive remote response')
    monkeypatch.setattr(http, 'enviar', lost)
    result = stack.worker.procesar('item')
    assert result['issue'] == 'ENVIO_INCIERTO' and result['ticket'] is None
    for _ in range(3): stack.worker.procesar('item')
    assert len(M.envios) == 1
    assert 'sensitive' not in str(result)


def test_auth_failure_never_claims_or_sends(stack):
    stack.worker.conector.cliente._cliente._cred = lambda r: replace(CRED, client_secret='wrong')
    result = stack.worker.procesar('item')
    assert result['estado'] == Estado.PENDIENTE_ENVIO and M.envios == []
    stack.repo.reclamar.assert_not_called()
    stack.repo.error_autenticacion.assert_called_once_with(IDN, 'item', 401)


def test_claim_lost_cannot_dispatch(stack):
    stack.repo.reclamar.return_value = None
    stack.worker.procesar('item')
    assert M.envios == []


def test_explicit_recovery_delegates_to_existing_fencing(stack):
    stack.worker.conector.recuperar(IDN, 'item')
    stack.repo.recuperar.assert_called_once_with(IDN, 'item')
    assert M.envios == []


def test_poll_failure_can_retry_without_sending_again(stack):
    stack.worker.procesar('item')
    M.consulta = {'codRespuesta': 'unexpected'}
    assert stack.worker.procesar('item')['issue'] == 'CONSULTA_INCIERTA'
    M.consulta = {'codRespuesta': '98'}
    assert stack.worker.procesar('item')['estado'] == Estado.EN_PROCESAMIENTO
    assert len(M.envios) == 1


def test_real_transport_rejected_before_network(env):
    with pytest.raises(ErrorConector, match='DESTINOS_LOCALES|CONFIGURACION_OFICIAL_NO_VINCULADA'):
        ClienteEnsayoHttps(ClienteSunatGre(TransporteHttpsSunat(), hab(), lambda r: CRED), IDN)
    adapter = ClienteEnsayoHttps(cliente(env), IDN)
    with pytest.raises(ErrorConector, match='FUERA_DE_AMBITO'):
        adapter.autenticar(replace(IDN, empresa_id=2))
    assert M.ct_token == []


def test_worker_entry_point_stays_disabled_without_loading_configuration(capsys):
    assert main() == 78
    assert 'GRE_WORKER_DESACTIVADO' in capsys.readouterr().out


def test_cooperative_start_stop_and_safe_observability(stack,monkeypatch):
    import threading
    stop=threading.Event()
    summary=dict(candidatos=1,procesados=1,recuperados=0,fallidos=0,requieren_revision=0)
    monkeypatch.setattr(stack.worker,'ciclo',lambda **kwargs:summary)
    observed=[]
    def observer(result):
        observed.append(result)
        stop.set()
    stack.worker.ejecutar(stop,intervalo=1,observar=observer)
    assert observed==[summary] and M.envios==[]
    with pytest.raises(ErrorConector,match='INTERVALO'):
        stack.worker.ejecutar(stop,intervalo=0)
