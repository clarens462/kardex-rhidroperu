"""Transaction-bound clean installation; ordinary Alembic remains LEGACY."""
from contextlib import contextmanager
from dataclasses import dataclass
from alembic import context
from sqlalchemy import text

_KEY = 'kardex_clean_installation'


def database_identity(conn):
    if conn.dialect.name != 'postgresql':
        raise RuntimeError('CLEAN_INSTALL requires PostgreSQL')
    return tuple(conn.execute(text(
        "SELECT current_database(), host(inet_server_addr()), inet_server_port(), "
        "(SELECT system_identifier::text FROM pg_control_system()), "
        "(SELECT oid FROM pg_database WHERE datname=current_database())"
    )).one())


@dataclass(frozen=True)
class _Proof:
    connection: object
    transaction: object
    identity: tuple
    transaction_id: int


@contextmanager
def verified_clean_installation(conn, *, expected_database, expected_host,
                                expected_port, expected_server):
    identity = database_identity(conn)
    if identity[:4] != (expected_database, expected_host, expected_port, expected_server):
        raise RuntimeError('CLEAN_INSTALL destination identity mismatch')
    if expected_host not in ('127.0.0.1', '::1'):
        raise RuntimeError('Local installer requires a loopback server')
    if conn.get_transaction() is None or _KEY in conn.info:
        raise RuntimeError('CLEAN_INSTALL requires a new controlled transaction')
    if not conn.execute(text('SELECT pg_try_advisory_xact_lock(148912311, :oid)'),
                        {'oid': identity[4]}).scalar_one():
        raise RuntimeError('Another installer holds this database')
    nonempty = conn.execute(text("""
        SELECT EXISTS(SELECT 1 FROM pg_namespace
                      WHERE nspname NOT IN ('public','information_schema')
                        AND nspname NOT LIKE 'pg_%')
            OR EXISTS(SELECT 1 FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
                      WHERE n.nspname='public')
            OR EXISTS(SELECT 1 FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace
                      WHERE n.nspname='public')
            OR EXISTS(SELECT 1 FROM pg_type t JOIN pg_namespace n ON n.oid=t.typnamespace
                      WHERE n.nspname='public')
            OR EXISTS(SELECT 1 FROM pg_extension WHERE extname <> 'plpgsql')
    """)).scalar_one()
    if nonempty:
        raise RuntimeError('CLEAN_INSTALL refuses nonempty or partially migrated databases')
    proof = _Proof(conn, conn.get_transaction(), identity,
                   conn.execute(text('SELECT txid_current()')).scalar_one())
    conn.info[_KEY] = proof
    try:
        yield proof
    finally:
        conn.info.pop(_KEY, None)


def generic_empty_installation(conn):
    proof = context.config.attributes.get('verified_empty_installation')
    if proof is None:
        if _KEY in conn.info:
            raise RuntimeError('Missing installer mode')
        return False
    if (not isinstance(proof, _Proof) or conn.info.get(_KEY) is not proof
            or proof.connection is not conn or proof.transaction is not conn.get_transaction()
            or not proof.transaction.is_active or proof.identity != database_identity(conn)
            or proof.transaction_id != conn.execute(text('SELECT txid_current()')).scalar_one()):
        raise RuntimeError('Invalid or expired CLEAN_INSTALL proof')
    if conn.exec_driver_sql("SELECT to_regclass('public.tenants')").scalar_one():
        if conn.exec_driver_sql('SELECT EXISTS(SELECT 1 FROM public.tenants)').scalar_one():
            raise RuntimeError('Provision tenants only after migrations reach head')
    return True
