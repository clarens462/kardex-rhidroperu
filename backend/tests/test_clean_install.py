"""Safety gates on an explicitly isolated clean-head database, never the ERP DB."""
import os
import pytest
from alembic.config import Config
from alembic.runtime.environment import EnvironmentContext
from alembic.script import ScriptDirectory
from pathlib import Path

pytestmark=pytest.mark.skipif(os.environ.get('KARDEX_CLEAN_GATE')!='1',
                             reason='Requires the isolated clean-install harness')


@pytest.fixture
def controlled():
    from app.database.connection import engine
    from migrations.installation_mode import database_identity
    with engine.begin() as conn:
        identity=database_identity(conn)
        assert identity[0]=='clean_a' and identity[1]=='127.0.0.1' and identity[2]!=5432
        yield conn,identity


def test_reinstallation_and_wrong_server_refused_before_writes(controlled):
    from scripts.install_clean import install
    c,i=controlled
    args=dict(expected_database=i[0],expected_host=i[1],expected_port=i[2],expected_server=i[3])
    with pytest.raises(RuntimeError,match='nonempty or partially migrated'):
        install(c,**args)
    with pytest.raises(RuntimeError,match='identity mismatch'):
        install(c,**(args|{'expected_server':'not-this-server'}))
    assert c.exec_driver_sql('SELECT count(*) FROM tenants').scalar_one()==0
    assert c.exec_driver_sql('SELECT count(*) FROM usuarios').scalar_one()==0
    cfg=Config(str(Path(__file__).resolve().parents[1]/'alembic.ini'))
    assert c.exec_driver_sql('SELECT version_num FROM alembic_version').scalar_one()==ScriptDirectory.from_config(cfg).get_current_head()=='d0e5f1a2026'


def test_environment_cannot_activate_clean_and_forged_proof_refused(controlled,monkeypatch):
    from migrations.installation_mode import generic_empty_installation
    c,i=controlled
    monkeypatch.setenv('KARDEX_INSTALLATION_MODE','CLEAN_INSTALL')
    cfg=Config(str(Path(__file__).resolve().parents[1]/'alembic.ini'))
    with EnvironmentContext(cfg,ScriptDirectory.from_config(cfg)):
        assert generic_empty_installation(c) is False
        cfg.attributes['verified_empty_installation']={'mode':'generic-empty',
            'identity':i[:3],'initial_public_schema_empty':True}
        with pytest.raises(RuntimeError,match='Invalid or expired'):
            generic_empty_installation(c)


def test_catalogue_arrives_in_its_own_revision_and_partial_resume_refused(controlled):
    from sqlalchemy import create_engine
    from app.database.connection import engine
    from alembic import command
    from scripts.install_clean import install,staged_upgrade
    from migrations.installation_mode import verified_clean_installation,generic_empty_installation
    _,i=controlled
    maintenance=create_engine(engine.url.set(database='postgres'),isolation_level='AUTOCOMMIT')
    with maintenance.connect() as c:
        # Fixed names exist only in this newly created isolated cluster; never replace.
        c.exec_driver_sql('CREATE DATABASE clean_stages TEMPLATE template0 OWNER kardex_app')
        c.exec_driver_sql('CREATE DATABASE clean_partial TEMPLATE template0 OWNER kardex_app')
    def cfg(conn):
        value=Config(str(Path(__file__).resolve().parents[1]/'alembic.ini'))
        value.attributes['connection']=conn
        return value
    db=create_engine(engine.url.set(database='clean_stages'))
    with db.begin() as c:
        configuration=cfg(c)
        with verified_clean_installation(c,expected_database='clean_stages',expected_host=i[1],
                expected_port=i[2],expected_server=i[3]) as proof:
            configuration.attributes['verified_empty_installation']=proof
            # Pre-GRE revisions belong to kardex_app; 'head' is the staged GRE sequence (superuser steps included).
            for revision,count in (('d3f7a1c9e6b2',104),('e8b2c6a105d9',107),
                    ('f9c3d7b216e0',116),('c2d7a9e41180',119),('f6a0d3b427c5',121),('head',139)):
                if revision=='head':staged_upgrade(c,configuration)
                else:c.exec_driver_sql('SET ROLE kardex_app');command.upgrade(configuration,revision);c.exec_driver_sql('RESET ROLE')
                assert c.exec_driver_sql('SELECT count(*) FROM permisos').scalar_one()==count
                assert c.exec_driver_sql('SELECT count(*) FROM tenants').scalar_one()==0
                assert c.exec_driver_sql('SELECT count(*) FROM asignaciones_permiso').scalar_one()==0
        with EnvironmentContext(configuration,ScriptDirectory.from_config(configuration)):
            with pytest.raises(RuntimeError,match='Invalid or expired'):
                generic_empty_installation(c)
    partial=create_engine(engine.url.set(database='clean_partial'))
    with partial.begin() as c:
        command.upgrade(cfg(c),'5811d289611e')
    with partial.begin() as c:
        with pytest.raises(RuntimeError,match='nonempty or partially migrated'):
            install(c,expected_database='clean_partial',expected_host=i[1],expected_port=i[2],expected_server=i[3])
        assert c.exec_driver_sql('SELECT version_num FROM alembic_version').scalar_one()=='5811d289611e'
    db.dispose();partial.dispose();maintenance.dispose()


def test_hidden_admin_continuation_is_idempotent_and_does_not_create_other_accounts(controlled,monkeypatch):
    import builtins
    import getpass
    import secrets
    import sys
    from types import SimpleNamespace
    from scripts.install_clean import initialize_admin
    c,_=controlled
    answers=iter(('clean_owner','Synthetic owner','clean_owner','Synthetic owner'))
    temporary_password=secrets.token_urlsafe(24)
    monkeypatch.setattr(sys,'stdin',SimpleNamespace(isatty=lambda:True))
    monkeypatch.setattr(builtins,'input',lambda prompt:next(answers))
    monkeypatch.setattr(getpass,'getpass',lambda prompt:temporary_password)
    initialize_admin(c,codigo='CLEAN_ORG',nombre_organizacion='Organizacion sintetica')
    initialize_admin(c,codigo='CLEAN_ORG',nombre_organizacion='Organizacion sintetica')
    assert c.exec_driver_sql("SELECT username,rol FROM usuarios").all()==[('clean_owner','ADMIN')]
    # P0-1: the canonical system roles exist (approved matrices), so ADMIN can create operational users.
    assert sorted(c.exec_driver_sql('SELECT codigo FROM roles').scalars().all())==['ADMIN','ALMACEN','CONSULTA','CONTABILIDAD','HSE','PROVEEDOR']
    for table in ('stock_almacen','movimientos','requerimientos','cotizaciones','ordenes_compra'):
        assert c.exec_driver_sql('SELECT count(*) FROM '+table).scalar_one()==0
