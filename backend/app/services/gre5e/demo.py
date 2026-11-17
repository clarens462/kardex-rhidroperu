"""DEMO mode: the whole GRE flow from the browser with the in-process SUNAT simulator. Never official, never SUNAT.

Enabled ONLY by server environment (KARDEX_GRE_MODO=DEMO); no request, option or role can switch it. In DEMO:
  - TransporteHttpsSunat refuses to build an official (non-simulated) transport, the official configuration and the KXBK2
    custody are refused, so neither real credentials nor api-seguridad/api-cpe can be reached;
  - only simulado rows are processed, by the existing WorkerEnsayo with the simulator's loopback client;
  - the simulator's fictitious PKI lives in KARDEX_GRE_DEMO_DIR (never in custody nor in the official CDR trust anchors), so a
    stored synthetic CDR can be verified again after a restart: the verdict is labelled DEMO and never sets an official column.
"""
from pathlib import Path
import os, threading
from fastapi import HTTPException
from .contracts import ErrorConector

ENV_MODO, ENV_DIR, ENV_WORKER = 'KARDEX_GRE_MODO', 'KARDEX_GRE_DEMO_DIR', 'KARDEX_GRE_WORKER_URL'
# Optional, DEMO only: JSON file {"<tenant>:<empresa>": {"rol": ..., "clave": <file next to it>}}. gre5e_worker_scope binds ONE
# company per worker login, so a multi-company DEMO uses one scoped login per company; without the file, the single URL as before.
ENV_WORKERS = 'KARDEX_GRE_DEMO_WORKERS'
ESCENARIOS = ('ACEPTADA', 'OBSERVADA', 'RECHAZADA', 'ERROR_SIN_CDR', 'PENDIENTE:2')
_lock = threading.Lock(); _simuladores = {}; _clientes = {}; _motores = {}


def activo():
    return os.environ.get(ENV_MODO, '').strip() == 'DEMO'


def instancia_de_ensayo():
    """A signed test receipt or the test-exit switch marks a synthetic instance: it can never host a real dispatch."""
    return bool(os.environ.get('KARDEX_ENSAYO_RECIBO', '').strip()) or os.environ.get('KARDEX_GRE_ENSAYO_SALIDA') == '1'


def exigir_no_demo(motivo):
    """Called by every official entry point: in DEMO, or in any instance with a test receipt, the official adapter does not exist."""
    if activo():
        raise ErrorConector(f'{motivo}_DESHABILITADO_EN_DEMO')
    if instancia_de_ensayo():
        raise ErrorConector(f'{motivo}_DESHABILITADO_EN_INSTANCIA_DE_ENSAYO')


def _directorio():
    d = os.environ.get(ENV_DIR, '').strip()
    if not d:
        raise ErrorConector('KARDEX_GRE_DEMO_DIR_NO_CONFIGURADO')
    p = Path(d).resolve(); p.mkdir(parents=True, exist_ok=True)
    return p


def simulador(ruc):
    """One running simulator per RUC and process, with the persisted fictitious PKI of this DEMO instance."""
    from .simulador import SimuladorSunat
    if not activo():
        raise ErrorConector('SIMULADOR_SOLO_EN_DEMO')
    with _lock:
        s = _simuladores.get(ruc)
        if s is None:
            s = SimuladorSunat(ruc, pki_dir=_directorio() / 'pki').__enter__(); _simuladores[ruc] = s
            _clientes[ruc] = s.cliente()   # one client per RUC: the OAuth token is reused while valid, as the worker does
        return s


def ancla_demo():
    from .simulador import cargar_pki
    return cargar_pki(_directorio() / 'pki')['ancla_cdr_pem']


def _login_de_empresa(ambito):
    """(rol, clave) of the company's own worker login from the DEMO map, or None to use the single KARDEX_GRE_WORKER_URL."""
    import json
    archivo = os.environ.get(ENV_WORKERS, '').strip()
    if not archivo or not activo():
        return None
    base = Path(archivo).resolve().parent
    try:
        entrada = json.loads(Path(archivo).read_text(encoding='utf-8')).get(f'{ambito[0]}:{ambito[1]}')
        if entrada is None:
            raise ErrorConector('WORKER_DEMO_SIN_LOGIN_PARA_LA_EMPRESA')
        clave = (base / entrada['clave']).resolve()
        if not clave.is_relative_to(base):
            raise ValueError
        return entrada['rol'], clave.read_text(encoding='utf-8').strip()
    except ErrorConector:
        raise
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        raise ErrorConector('WORKERS_DEMO_MAL_CONFIGURADOS') from None


def _worker_engine(ambito):
    from sqlalchemy import create_engine
    from sqlalchemy.engine import make_url
    from sqlalchemy.pool import NullPool
    url = os.environ.get(ENV_WORKER, '').strip()
    if not url:
        raise ErrorConector('KARDEX_GRE_WORKER_URL_NO_CONFIGURADA')
    login = _login_de_empresa(ambito)
    if login is not None:
        url = make_url(url).set(username=login[0], password=login[1])
    clave = login[0] if login else ''
    with _lock:
        motor = _motores.get(clave)
        if motor is None:
            motor = _motores[clave] = create_engine(url, poolclass=NullPool, connect_args={'options': '-c lock_timeout=5000 -c statement_timeout=15000'})
        return motor


def cerrar():
    """Stops this process's simulators and disposes the worker engines (shutdown and tests)."""
    with _lock:
        for s in _simuladores.values():
            s.__exit__(None, None, None)
        _simuladores.clear(); _clientes.clear()
        for motor in _motores.values():
            motor.dispose()
        _motores.clear()


def verificar(row, identidad):
    """DEMO-only check of a stored synthetic CDR against the fictitious DEMO authority. Informative, never official."""
    if not activo() or row is None or row.get('simulado') is not True or row.get('cdr') is None:
        return None
    from .cdr_real import verificar_cdr
    try:
        d = verificar_cdr(bytes(row['cdr']), identidad, anclas_pem=(ancla_demo(),), clasificacion_codigos={'2335': 'RECHAZADA'})
    except Exception as e:
        return dict(firma_verificada=False, estado='INVALIDA', motivo=type(e).__name__, autoridad='DEMO FICTICIA', validez_tributaria=False)
    return dict(firma_verificada=d.confiable, estado=d.estado, motivo=d.motivo, codigo=d.codigo, observaciones=list(d.observaciones)[:5],
                autoridad='DEMO FICTICIA (SIMULADOR KARDEX)', validez_tributaria=False)


def procesar(db, usuario_id, guia_id, escenario):
    """One simulated step for the guide: send (pending row) or poll (row with ticket). The request transaction is closed
    before the worker runs on its own scoped login, exactly like the separate worker process does."""
    from . import preparacion
    from .outbox_backend import OutboxPreparacion
    from .outbox_pg import OutboxTrabajadorPostgres
    from .worker import AutorizadorAmbito, WorkerEnsayo
    from app.services import gre
    if not activo():
        raise HTTPException(404, 'No disponible.')
    if escenario not in ESCENARIOS:
        raise HTTPException(422, 'Escenario de simulación no válido.')
    gre.autorizar(db, usuario_id, 'gre.preparar')
    ctx, row, i = preparacion._contexto(db, usuario_id, guia_id, 'gre.ver')
    envio = OutboxPreparacion(db).existente(i) if i else None
    if envio is None:
        raise HTTPException(409, 'Prepara el envío antes de simularlo.')
    if envio['simulado'] is not True:
        raise HTTPException(409, 'Solo se simulan envíos de ensayo.')
    db.rollback()   # release the request transaction; the worker uses its own dedicated, scoped login
    try:
        sim = simulador(i.ruc)
        if envio['estado'] == 'PENDIENTE_ENVIO':
            sim.escenarios[i.documento] = escenario
        WorkerEnsayo(OutboxTrabajadorPostgres(_worker_engine(i.ambito)), _clientes[i.ruc], AutorizadorAmbito(i.ambito), i).procesar(str(envio['id']))
    except ErrorConector as e:
        raise HTTPException(409, f'Simulación no disponible ({e}).') from None
    return preparacion.estado_envio(db, usuario_id, guia_id)
