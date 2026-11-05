"""New importer only; writes allowed exclusively in the E2E temporary cluster."""
import os
import pytest
from fastapi import HTTPException
from sqlalchemy import text
from sqlalchemy.orm import Session
from test_multi_tenant_warehouse import companies
from app.services.importacion_proyectos import ProyectoImportar, importar_proyectos_aprobados

pytestmark=pytest.mark.skipif(os.environ.get('KARDEX_IMPORT_ISOLATED')!='1',reason='Requires new isolated importer harness')


@pytest.fixture
def batch(companies):
    db,users,ids=companies
    for side,company in [('A',880001),('B',880002)]:
        db.execute(text("INSERT INTO empresas_gestionadas(id,tenant_id,nombre,tipo) VALUES(:id,:tenant,'Empresa sintética','PRINCIPAL')"),{'id':company,'tenant':ids[side]['tenant']})
    def item(name='Obra aprobada',ref='P1',company=880001,approved=True):
        return ProyectoImportar(referencia=ref,nombre=name,empresa_id=company,aprobado_propietario=approved,
            fuentes=[dict(archivo='synthetic.xlsx',hoja='maestros',fila=6,nombre_original='Original')],aliases=['Original'],decision='Synthetic explicit owner approval')
    def run(items,side='A',role='ADMIN',tenant=None):
        return importar_proyectos_aprobados(db,usuario_id=users[side,role].id,tenant_id=tenant or ids[side]['tenant'],
            lote_id='synthetic-batch',aprobacion='synthetic-owner-approval-sha',proyectos=items)
    return companies,item,run


def test_import_and_replay_preserve_ids_audits_and_assignments(batch):
    (db,users,ids),item,run=batch
    before=db.scalar(text('SELECT count(*) FROM usuarios_proyectos'))
    first=run([item()]);second=run([item()])
    assert first['creados']==1 and first['existentes']==0 and first['aliases_consolidados']==1
    assert second['creados']==0 and second['existentes']==1
    assert first['proyectos'][0]['id']==second['proyectos'][0]['id']
    assert db.scalar(text('SELECT count(*) FROM proyectos'))==1
    assert db.scalar(text("SELECT count(*) FROM auditoria WHERE accion='IMPORTAR_PROYECTO_MAESTRO'"))==1
    assert db.scalar(text('SELECT count(*) FROM usuarios_proyectos'))==before


def test_unapproved_batch_rejected_before_any_project_write(batch):
    (db,_,_),item,run=batch
    with pytest.raises(HTTPException) as error:run([item(),item('Unapproved','P2',approved=False)])
    assert error.value.status_code==422 and db.scalar(text('SELECT count(*) FROM proyectos'))==0


@pytest.mark.parametrize('role',['ALMACEN','CONSULTA'])
def test_import_requires_effective_write_capability(batch,role):
    (db,_,_),item,run=batch
    with pytest.raises(HTTPException) as error:run([item()],role=role)
    assert error.value.status_code==403 and db.scalar(text('SELECT count(*) FROM proyectos'))==0


def test_cross_tenant_company_and_batch_rejected(batch):
    (db,_,ids),item,run=batch
    with pytest.raises(HTTPException) as error:run([item(company=880002)])
    assert error.value.status_code==422
    with pytest.raises(HTTPException) as error:run([item()],tenant=ids['B']['tenant'])
    assert error.value.status_code==403
    assert db.scalar(text('SELECT count(*) FROM proyectos'))==0


def test_inactive_company_invalidates_entire_batch_before_writes(batch):
    (db,_,ids),item,run=batch
    db.execute(text("INSERT INTO empresas_gestionadas(id,tenant_id,nombre,activo) VALUES(880003,:tenant,'Inactive synthetic',FALSE)"),{'tenant':ids['A']['tenant']})
    with pytest.raises(HTTPException) as error:run([item(),item('Late invalid','P2',company=880003)])
    assert error.value.status_code==422 and db.scalar(text('SELECT count(*) FROM proyectos'))==0


def test_duplicate_normalized_names_rejected(batch):
    (db,_,_),item,run=batch
    with pytest.raises(HTTPException) as error:run([item('  Obra   aprobada '),item('obra aprobada','P2')])
    assert error.value.status_code==422 and db.scalar(text('SELECT count(*) FROM proyectos'))==0


def test_existing_project_wrong_company_is_not_reassigned(batch):
    (db,_,ids),item,run=batch
    first=run([item()])
    db.execute(text("INSERT INTO empresas_gestionadas(id,tenant_id,nombre) VALUES(880003,:tenant,'Other local company')"),{'tenant':ids['A']['tenant']})
    with pytest.raises(HTTPException) as error:run([item(company=880003)])
    assert error.value.status_code==409
    assert db.scalar(text('SELECT empresa_id FROM proyectos WHERE id=:id'),{'id':first['proyectos'][0]['id']})==880001


def test_same_name_other_tenant_remains_independent(batch):
    (db,users,ids),item,run=batch
    a=run([item()])
    # A new authenticated principal must have a fresh ORM session; reusing the
    # A-scoped session would correctly fail closed before inspecting B resources.
    with Session(bind=db.connection(),autoflush=False,expire_on_commit=False) as other:
        b=importar_proyectos_aprobados(other,usuario_id=users['B','ADMIN'].id,tenant_id=ids['B']['tenant'],
            lote_id='synthetic-batch',aprobacion='synthetic-owner-approval-sha',proyectos=[item(company=880002)])
    assert a['creados']==b['creados']==1
    assert a['proyectos'][0]['id']!=b['proyectos'][0]['id']
    assert db.scalar(text('SELECT count(*) FROM proyectos'))==2


def test_import_cannot_switch_authenticated_session_principal(batch):
    (_,_,_),item,run=batch
    run([item()])
    with pytest.raises(HTTPException) as error:run([item(company=880002)],side='B')
    assert error.value.status_code==403
