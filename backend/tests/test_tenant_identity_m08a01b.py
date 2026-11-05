"""Real session auth with rollback-only A/B multi-company fixtures on verified QA."""
import os
import pytest
from sqlalchemy import text, event
from sqlalchemy.orm import Session
from app.database.connection import engine
from app.core.security import generar_hash_password, decodificar_access_token
from app.schemas.usuario import UsuarioRespuesta
from test_authorization_architecture import http

pytestmark=pytest.mark.skipif(os.environ.get('KARDEX_M08_IDENTITY_QA')!='1',reason='Requires verified isolated QA runner')
ROLES=('ADMIN','ALMACEN','HSE','CONTABILIDAD','CONSULTA','PROVEEDOR')
PASSWORD='M08-only-disposable-fixture-84'

@pytest.fixture
def identities():
    with engine.connect() as conn:
        info=conn.execute(text('SELECT current_database(),inet_server_port(),(SELECT system_identifier::text FROM pg_control_system())')).one()
        assert info==('kardex_rhidroperu_qa_m05',55435,'7699917516987747280'),'Refuse any unverified DB'
        conn.rollback();tx=conn.begin()
        password=generar_hash_password(PASSWORD);ids={}
        try:
            for side,tid in [('A',-928001),('B',-928002)]:
                conn.execute(text('INSERT INTO tenants(id,codigo,nombre,activo) VALUES(:tid,:code,:name,true)'),dict(tid=tid,code='M08_ID_'+side,name='Cliente identidad '+side))
                area=tid*10
                conn.execute(text("INSERT INTO areas_organizacionales(id,tenant_id,codigo,nombre,activo) VALUES(:id,:tid,'M08','Área aislada',true)"),dict(id=area,tid=tid))
                supplier=tid*10-1
                conn.execute(text("INSERT INTO proveedores(id,tenant_id,razon_social,estado) VALUES(:id,:tid,:name,'ACTIVO')"),dict(id=supplier,tid=tid,name='Proveedor fixture '+side))
                for i,role in enumerate(ROLES):
                    rid=tid*100-i;uid=tid*100-i-20
                    conn.execute(text('INSERT INTO roles(id,tenant_id,codigo,nombre,activo) VALUES(:id,:tid,:role,:role,true)'),dict(id=rid,tid=tid,role=role))
                    conn.execute(text('INSERT INTO usuarios(id,username,nombre,password_hash,rol,rol_id,tenant_id,area_organizacional_id,proveedor_id,activo) VALUES(:id,:name,:name,:password,:role,:rid,:tid,:area,:supplier,true)'),dict(id=uid,name='m08_id_'+side.lower()+'_'+role.lower(),password=password,role=role,rid=rid,tid=tid,area=area,supplier=supplier if role=='PROVEEDOR' else None))
                    ids[side,role]=uid
                for i in range(2 if side=='A' else 1):
                    conn.execute(text('INSERT INTO empresas_gestionadas(id,tenant_id,nombre,codigo,tipo,activo) VALUES(:id,:tid,:name,:code,:kind,true)'),dict(id=tid*10-i-100,tid=tid,name='Empresa legal '+side+str(i),code='LEG'+str(i),kind='PRINCIPAL' if i==0 else 'VINCULADA'))
            with Session(bind=conn,expire_on_commit=False,join_transaction_mode='create_savepoint') as db:
                yield db,ids,conn
        finally:
            from app.main import app
            app.dependency_overrides.clear()
            if tx.is_active:tx.rollback()

def request(resources,side='A',role='ADMIN',**kwargs):
    db,ids,_=resources
    return http((db,None,None),user_id=ids[side,role],full_app=True,path='/api/auth/me',**kwargs)

@pytest.mark.parametrize('side',['A','B'])
@pytest.mark.parametrize('role',ROLES)
def test_authenticated_identity_six_roles_and_two_tenants(identities,side,role):
    _,_,conn=identities
    assignments=conn.execute(text('SELECT count(*) FROM asignaciones_permiso')).scalar_one()
    status,data=request(identities,side,role)
    assert status==200
    assert data['identidad_tenant']==dict(tenant_id=data['tenant_id'],nombre_mostrado='Cliente identidad '+side)
    assert data['rol']==role and data['id']==identities[1][side,role]
    assert set(UsuarioRespuesta.model_fields).issubset(data)
    assert 'logo_url' not in data['identidad_tenant']
    assert 'Empresa legal' not in str(data) and 'Cliente identidad '+('B' if side=='A' else 'A') not in str(data)
    assert conn.execute(text('SELECT count(*) FROM asignaciones_permiso')).scalar_one()==assignments

def test_multi_company_does_not_change_tenant_or_legal_context(identities):
    _,_,conn=identities
    rows=conn.execute(text('SELECT id,tenant_id,nombre,tipo FROM empresas_gestionadas WHERE tenant_id IN (-928001,-928002) ORDER BY id')).all()
    assert len(rows)==3 and sum(r.tenant_id==-928001 for r in rows)==2
    original=[tuple(r) for r in rows]
    a=request(identities)[1]['identidad_tenant']
    b=request(identities,'B')[1]['identidad_tenant']
    assert a!=b and a['tenant_id']==-928001 and b['tenant_id']==-928002
    assert request(identities,query=b'tenant_id=-928002&empresa_id=-9280110')[1]['identidad_tenant']==a
    assert [tuple(r) for r in conn.execute(text('SELECT id,tenant_id,nombre,tipo FROM empresas_gestionadas WHERE tenant_id IN (-928001,-928002) ORDER BY id')).all()]==original

def test_missing_auth_and_inactive_membership_are_denied(identities):
    db,ids,conn=identities
    assert http((db,None,None),full_app=True,path='/api/auth/me')[0]==401
    conn.execute(text('UPDATE usuarios SET activo=false WHERE id=:id'),dict(id=ids['A','ADMIN']))
    assert request(identities)[0]==403
    conn.execute(text('UPDATE usuarios SET activo=true WHERE id=:id'),dict(id=ids['A','ADMIN']))
    conn.execute(text('UPDATE tenants SET activo=false WHERE id=-928001'))
    assert request(identities)[0]==403

def test_no_new_business_permission_from_identity(identities):
    db,ids,_=identities
    assert request(identities)[0]==200
    assert http((db,None,None),user_id=ids['A','ADMIN'],full_app=True,path='/api/empresas-gestionadas')[0]==403
    assert http((db,None,None),user_id=ids['A','ADMIN'],full_app=True,path='/api/onboarding/productos/catalogos')[0]==403

def test_invalid_bearer_token_is_denied(identities,monkeypatch):
    import app.core.security as security
    monkeypatch.setattr(security,'crear_access_token',lambda *args:('invalid-token',0))
    assert request(identities)[0]==401

def test_login_identity_matches_me_and_jwt_has_no_branding(identities):
    db,ids,_=identities
    status,data=http((db,None,None),full_app=True,path='/api/auth/login',method='POST',body={'username':'m08_id_a_admin','password':PASSWORD})
    assert status==200
    assert data['usuario']==request(identities)[1]
    payload=decodificar_access_token(data['access_token'])
    assert not {'identidad_tenant','logo_url','nombre_mostrado','tenant_id'}&payload.keys()
    assert payload['sub']==str(ids['A','ADMIN'])
    assert http((db,None,None),full_app=True,path='/api/auth/login',method='POST',body={'username':'m08_id_a_admin','password':'incorrect'})[0]==401

def test_identity_load_is_bounded_and_avoids_managed_company_reads(identities):
    sql=[]
    def capture(conn,cursor,statement,*args):sql.append(statement.lower())
    event.listen(engine,'before_cursor_execute',capture)
    try:assert request(identities)[0]==200
    finally:event.remove(engine,'before_cursor_execute',capture)
    assert len([q for q in sql if 'tenants.nombre' in q])==1
    assert not any('from empresas_gestionadas' in q for q in sql)
