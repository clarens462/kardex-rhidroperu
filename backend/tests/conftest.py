"""Explicit ownership adaptation of two historical synthetic V121 fixtures.

Assertions/test files stay immutable. Their former foreign-project/RH warehouse
combination is now forbidden by DB constraints; use legal synthetic foreign
warehouse/product rows for the read/ORM-denial test. New MT tests separately
assert that the old illegal FK combination is rejected by PostgreSQL.
"""
import pytest
from sqlalchemy import event, text


@pytest.fixture(autouse=True)
def v121_synthetic_fixture_ownership(request):
    names={'test_movement_reference_and_count_filtered_and_foreign_write_denied',
           'test_inherited_project_child_fk_scope_and_bulk_orm_update'}
    if request.node.name not in names or request.node.path.name!='test_authorization_architecture.py':
        yield
        return
    db,user,other=request.getfixturevalue('resources')
    conn=db.connection()
    conn.execute(text("SELECT set_config('kardex.tenant_id',:tenant,true)"),dict(tenant=str(user.tenant_id)))
    conn.execute(text("INSERT INTO almacenes(id,codigo,nombre,tenant_id) VALUES(900000001,'AUTH_SCOPE_OTHER','Synthetic foreign warehouse',:tenant)"),dict(tenant=other.tenant_id))
    conn.execute(text("INSERT INTO productos(id,codigo,descripcion,unidad,tenant_id) VALUES(900000002,'AUTH_SCOPE_PRODUCT','Synthetic foreign product','UND',:tenant)"),dict(tenant=other.tenant_id))
    def legal_fixture(connection,statement,multiparams,params,options):
        if getattr(statement,'is_insert',False):
            values={key if isinstance(key,str) else key.key:getattr(value,'value',None)
                    for key,value in (getattr(statement,'_values',None) or {}).items()}
            if statement.table.name=='movimientos' and values.get('proyecto_id')==-94013:
                statement=statement.values(almacen_id=900000001)
            if statement.table.name=='movimiento_detalles' and values.get('movimiento_id')==-94022:
                statement=statement.values(producto_id=900000002)
        return statement,multiparams,params
    event.listen(conn,'before_execute',legal_fixture,retval=True)
    try:
        yield
    finally:
        event.remove(conn,'before_execute',legal_fixture)
