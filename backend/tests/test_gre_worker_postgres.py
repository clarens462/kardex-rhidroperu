"""Run ONLY through the disposable-clone runner; actual PostgreSQL adapter + local HTTPS."""
from dataclasses import replace
import base64
import os
import time
import uuid

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.pool import NullPool

from app.services.gre5e.contracts import Identidad, Estado, Conflicto, ErrorConector
from app.services.gre5e.outbox_pg import OutboxTrabajadorPostgres
from app.services.gre5e.worker import WorkerEnsayo
from app.services.gre5e.sunat_real import ClienteSunatGre
from test_gre_sunat_real import env, sunat_pki, _reset, transporte, hab, CRED, M, cdr

pytestmark = pytest.mark.skipif(
    not os.environ.get('KARDEX_WORKER_CLONE_SU_URL'),
    reason='Requires run_worker_clone.py and its disposable database identity receipt',
)


@pytest.fixture(scope='module')
def database():
    # No default URL, fixture or connection to a shared database.
    url = os.environ['KARDEX_WORKER_CLONE_SU_URL']
    su = create_engine(url, poolclass=NullPool)
    assert su.url.host == '127.0.0.1' and su.url.port not in (5432, 55435, 55460)
    with su.connect() as c:
        assert c.exec_driver_sql('SELECT system_identifier::text FROM pg_control_system()').scalar_one() == os.environ['KARDEX_WORKER_CLONE_ID']
        assert c.exec_driver_sql('SELECT current_database()').scalar_one() == 'kardex_worker_clone'
    with su.begin() as c:
        row = c.exec_driver_sql('SELECT * FROM gre_outbox_5e WHERE guia_id=106').mappings().one()
        assert row['simulado'] and not row['aceptacion_sunat'] and row['estado'] == 'PENDIENTE_ENVIO'
        i = Identidad(row['tenant_id'], row['empresa_id'], row['guia_id'], row['actor_id'], row['ruc'], row['serie'], row['correlativo'])
        c.exec_driver_sql('CREATE TABLE worker_seed_outbox AS TABLE gre_outbox_5e')
        c.exec_driver_sql('CREATE TABLE worker_seed_events AS TABLE gre_outbox_eventos_5e')
    engine = create_engine(os.environ['KARDEX_WORKER_CLONE_URL'], poolclass=NullPool,
                           connect_args={'options': '-c lock_timeout=5000 -c statement_timeout=15000'})
    yield su, engine, i, str(row['id'])
    engine.dispose()
    su.dispose()


@pytest.fixture
def stack(database, env):
    su, engine, i, envio = database
    with su.begin() as c:
        # Clone-only fixture reset; worker transactions keep every trigger and RLS enabled.
        c.exec_driver_sql('SET LOCAL session_replication_role=replica')
        c.exec_driver_sql('DELETE FROM gre_outbox_eventos_5e')
        c.exec_driver_sql('DELETE FROM gre_outbox_5e')
        c.exec_driver_sql('INSERT INTO gre_outbox_5e SELECT * FROM worker_seed_outbox')
        c.exec_driver_sql('INSERT INTO gre_outbox_eventos_5e OVERRIDING SYSTEM VALUE SELECT * FROM worker_seed_events')
    repo = OutboxTrabajadorPostgres(engine, lease_seconds=.05)
    class Policy:
        def exigir(self, identidad, permiso):
            assert identidad == i and permiso == 'gre.preparar'
    client = ClienteSunatGre(transporte(env), hab(ruc=i.ruc), lambda r: CRED)
    worker = WorkerEnsayo(repo, client, Policy(), i)
    return worker, repo, i, envio


def assert_audit(repo, i, envio):
    row = repo.obtener(i, envio)
    assert len(repo.eventos(i, envio)) == row['version'] + 1
    assert row['simulado'] and row['aceptacion_sunat'] is False and row['cdr_confiable'] is False
    return row


def test_send_poll_restart_persistence_and_audit(stack, database):
    worker, repo, i, envio = stack
    assert worker.procesar(envio)['estado'] == Estado.ENVIADA_CON_TICKET
    M.consulta = {'codRespuesta': '98'}
    assert worker.procesar(envio)['estado'] == Estado.EN_PROCESAMIENTO
    restarted = OutboxTrabajadorPostgres(database[1])
    row = assert_audit(restarted, i, envio)
    assert row['ticket'] and len(M.envios) == 1


@pytest.mark.parametrize('code', ['0', '2335'])
def test_signed_synthetic_cdr_is_stored_without_official_verdict(stack, sunat_pki, code):
    worker, repo, i, envio = stack
    worker.procesar(envio)
    data = cdr(sunat_pki, ruc=i.ruc, doc=i.documento, name='R-' + i.nombre, code=code)
    M.consulta = dict(codRespuesta='0', indCdrGenerado='1', arcCdr=base64.b64encode(data).decode())
    result = worker.procesar(envio)
    assert result['issue'] == 'CDR_NO_CONFIABLE' and bytes(result['cdr']) == data
    assert_audit(repo, i, envio)


def test_response_lost_after_post_survives_worker_restart_without_resend(stack, env, monkeypatch):
    worker, repo, i, envio = stack
    client = worker.conector.cliente._cliente
    send = client.enviar
    def lost(*args):
        send(*args)
        raise TimeoutError('lost')
    monkeypatch.setattr(client, 'enviar', lost)
    assert worker.procesar(envio)['estado'] == Estado.RESULTADO_DESCONOCIDO
    restarted = WorkerEnsayo(OutboxTrabajadorPostgres(repo.engine), ClienteSunatGre(transporte(env), hab(ruc=i.ruc), lambda r: CRED), worker.conector.autorizador, i)
    restarted.procesar(envio)
    assert len(M.envios) == 1 and assert_audit(repo, i, envio)['ticket'] is None


def test_expired_claim_is_fenced_and_never_requeued(stack):
    worker, repo, i, envio = stack
    claim = repo.reclamar(i, envio, 'ENVIO')
    time.sleep(.08)
    worker.conector.recuperar(i, envio)
    with pytest.raises(Conflicto):
        repo.finalizar(i, envio, claim, Estado.ENVIADA_CON_TICKET, issue='TICKET_SIMULADO',
                       recibo=dict(ticket=str(uuid.uuid4()), fecha='2026-10-29T10:00:00', origen='SIMULADOR_LOCAL', aceptacion_sunat=False))
    worker.procesar(envio)
    assert M.envios == [] and assert_audit(repo, i, envio)['estado'] == Estado.RESULTADO_DESCONOCIDO


def test_foreign_company_refused_and_auth_failure_stays_pending(stack):
    worker, repo, i, envio = stack
    with pytest.raises(ErrorConector, match='IDENTIDAD'):
        repo.obtener(replace(i, empresa_id=i.empresa_id + 1000), envio)
    worker.conector.cliente._cliente._cred = lambda r: replace(CRED, client_secret='bad')
    assert worker.procesar(envio)['estado'] == Estado.PENDIENTE_ENVIO
    row = assert_audit(repo, i, envio)
    assert row['issue'] == 'AUTH_PREENVIO_FALLIDA' and row['intentos'] == 0 and M.envios == []


def test_scheduler_reads_scoped_pending_and_obeys_retry_limit(stack):
    worker, repo, i, envio = stack
    assert [c['envio'] for c in worker.candidatos(espera_segundos=0)] == [envio]
    summary=worker.ciclo(espera_segundos=0)
    assert summary['procesados']==1 and summary['fallidos']==0
    assert worker.candidatos(max_intentos=1,espera_segundos=0)==[]
    assert_audit(repo,i,envio)


def test_scheduler_recovers_expired_claim_without_sending(stack):
    worker, repo, i, envio = stack
    repo.reclamar(i,envio,'ENVIO')
    time.sleep(.08)
    result=worker.ciclo(espera_segundos=0)
    assert result['recuperados']==1 and result['requieren_revision']==1
    assert worker.candidatos(espera_segundos=0)==[] and M.envios==[]
    assert_audit(repo,i,envio)


def test_scheduler_excludes_retained_untrusted_cdr(stack,sunat_pki):
    worker, repo, i, envio = stack
    worker.procesar(envio)
    data=cdr(sunat_pki,ruc=i.ruc,doc=i.documento,name='R-'+i.nombre)
    M.consulta=dict(codRespuesta='0',indCdrGenerado='1',arcCdr=base64.b64encode(data).decode())
    worker.procesar(envio)
    assert worker.candidatos(espera_segundos=0)==[]
    assert_audit(repo,i,envio)


def test_two_schedulers_have_one_dispatch_winner(stack):
    from concurrent.futures import ThreadPoolExecutor
    worker, repo, i, envio=stack
    other=WorkerEnsayo(OutboxTrabajadorPostgres(repo.engine),worker.conector.cliente._cliente,worker.conector.autorizador,i)
    with ThreadPoolExecutor(max_workers=2) as pool:
        list(pool.map(lambda w:w.ciclo(espera_segundos=0),(worker,other)))
    assert len(M.envios)==1
    assert assert_audit(repo,i,envio)['estado']==Estado.ENVIADA_CON_TICKET


def test_scheduler_delay_does_not_repeat_failed_auth_immediately(stack):
    worker,repo,i,envio=stack
    worker.conector.cliente._cliente._cred=lambda r:replace(CRED,client_secret='bad')
    worker.ciclo(espera_segundos=0)
    assert worker.candidatos(espera_segundos=5)==[] and M.envios==[]
    assert worker.candidatos(espera_segundos=0)==[]  # Invalid credentials require explicit operator retry.
    metrics=worker.estado_operativo()
    assert metrics['credenciales_bloqueadas']==1 and metrics['pendientes']==1
    assert all(type(value) is int for value in metrics.values())
    assert_audit(repo,i,envio)
