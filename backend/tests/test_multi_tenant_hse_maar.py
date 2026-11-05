"""S05 MAAR lifecycle and exact evidence boundary with temporary filesystem."""
import json,hashlib,asyncio
from types import SimpleNamespace
import pytest
from sqlalchemy import text,event
from sqlalchemy.orm import Session
from fastapi import HTTPException
from fastapi.routing import iter_route_contexts
from app.main import app
from app.models.maar import MAAR,MAARSeguimiento,MAAREvidencia
from app.services.proyecto_scope import MT10_S05_ENDPOINTS
from test_multi_tenant_hse_assets import assets
from test_multi_tenant_hse_catalogues import hse,create as personnel
from test_multi_tenant_warehouse import companies,call,raw_call
from test_multi_tenant_purchasing import multipart

def route(name,**ids):
    c=next(c for c in iter_route_contexts(app.routes) if (c.endpoint.__module__,c.endpoint.__name__) in MT10_S05_ENDPOINTS and c.endpoint.__name__==name)
    path=c.path
    for k,v in ids.items():path=path.replace('{'+k+'}',str(v))
    assert '{' not in path
    return path,next(iter(c.methods-{'HEAD','OPTIONS'}))

def request(resources,name,side='A',role='ADMIN',body=None,query=b'',**ids):
    path,method=route(name,**ids)
    return call(resources,side,role,path=path,method=method,body=body,query=query)

def upload(resources,mid,side='A',role='ADMIN',kind='APERTURA',sid=None,content=b'%PDF-1.4\nS05 own evidence'):
    path,method=route('subir_evidencia_maar',maar_id=mid);fields=dict(tipo_evidencia=kind)
    if sid is not None:fields['seguimiento_id']=sid
    body,ctype=multipart(fields,content)
    status,raw,headers=raw_call(resources,side,role,method=method,path=path,body=body,content_type=ctype)
    return status,json.loads(raw)

def download(resources,mid,eid,side='A',role='ADMIN'):
    path,method=route('obtener_archivo_evidencia',maar_id=mid,evidencia_id=eid)
    return raw_call(resources,side,role,method=method,path=path)

@pytest.fixture
def maars(assets,monkeypatch,tmp_path):
    import app.services.maar_evidencia as files
    monkeypatch.setattr(files,'STORAGE_MAAR',tmp_path/'storage'/'maar')
    db,users,ids=assets
    for i,side in enumerate(('A','B')):
        for j,role in enumerate(('ADMIN','HSE')):
            for k,code in enumerate(sorted(set(MT10_S05_ENDPOINTS.values()))):
                db.execute(text("INSERT INTO asignaciones_permiso(id,usuario_id,permiso_id,scope_mode,activo) SELECT :id,:user,id,'GLOBAL',TRUE FROM permisos WHERE codigo=:code"),dict(id=-3059300-i*10000-j*1000-k,user=users[side,role].id,code=code))
    counter=[949000000]
    def assign(session,ctx,instances):
        if session.info.get('project_principal',(None,))[0] not in (-81001,-81002):return
        for obj in session.new:
            if isinstance(obj,(MAAR,MAARSeguimiento,MAAREvidencia)) and obj.id is None:counter[0]+=1;obj.id=counter[0]
    event.listen(Session,'before_flush',assign)
    try:yield assets
    finally:event.remove(Session,'before_flush',assign)

def body(resources,side,worker=None):
    return dict(fecha='2026-10-14',proyecto_id=resources[2][side]['project'],tipo_hallazgo='CONDICION_INSEGURA',nivel_riesgo='ALTO',descripcion_hallazgo='Synthetic unsafe condition',responsable_accion_id=worker)

def create(resources,side='A',role='ADMIN'):
    own=personnel(resources,side,role)
    status,data=request(resources,'registrar_maar',side,role,body=body(resources,side,own['worker']));assert status==201,data
    return dict(**own,maar=data['id'])

def snapshot(resources):
    import app.services.maar_evidencia as files
    db=resources[0]
    result={t:db.execute(text('SELECT to_jsonb(t)::text FROM '+t+' t ORDER BY id')).scalars().all() for t in ('maar_reportes','maar_seguimientos','maar_evidencias','auditoria','movimientos','stock_almacen','lotes')}
    root=files.STORAGE_MAAR.parent
    result['files']={p.relative_to(root).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in root.rglob('*') if p.is_file()}
    return result

@pytest.mark.parametrize('side,role',[('A','ADMIN'),('B','ADMIN'),('A','HSE'),('B','HSE')])
def test_all_ten_operations_legitimate_with_evidence_lifecycle(maars,side,role):
    own=create(maars,side,role);other='B' if side=='A' else 'A';create(maars,other)
    status,data=request(maars,'consultar_maars',side,role);assert status==200 and [r['id'] for r in data]==[own['maar']]
    assert request(maars,'consultar_maar',side,role,maar_id=own['maar'])[0]==200
    status,evidence=upload(maars,own['maar'],side,role);assert status==201,evidence
    status,raw,headers=download(maars,own['maar'],evidence['id'],side,role);assert status==200 and raw==b'%PDF-1.4\nS05 own evidence'
    assert headers[b'x-content-type-options']==b'nosniff'
    assert request(maars,'consultar_evidencias_maar',side,role,maar_id=own['maar'])[1]['total_evidencias']==1
    status,s=request(maars,'registrar_seguimiento',side,role,maar_id=own['maar'],body=dict(fecha='2026-10-14',comentario='Synthetic followup',responsable_id=own['worker'],porcentaje_avance=50));assert status==201,s
    assert request(maars,'consultar_seguimientos',side,role,maar_id=own['maar'])[0]==200
    assert upload(maars,own['maar'],side,role,kind='SEGUIMIENTO',sid=s['id'],content=b'%PDF-1.4\nS05 followup')[0]==201
    status,closed=request(maars,'cerrar_reporte_maar',side,role,maar_id=own['maar'],body=dict(fecha_cierre='2026-10-14',resultado_cierre='Synthetic corrected'));assert status==200,closed
    assert closed['maar']['estado']=='CERRADO'
    closure=next(s['id'] for s in closed['seguimientos'] if s['tipo']=='CIERRE')
    assert upload(maars,own['maar'],side,role,kind='CIERRE',sid=closure,content=b'%PDF-1.4\nS05 closure')[0]==201
    status,other_report=request(maars,'registrar_maar',side,role,body=body(maars,side));assert status==201
    assert request(maars,'anular_reporte_maar',side,role,maar_id=other_report['id'],body=dict(motivo_anulacion='Synthetic cancelled'))[0]==200
    before=snapshot(maars)
    assert request(maars,'cerrar_reporte_maar',side,role,maar_id=own['maar'],body=dict(fecha_cierre='2026-10-14',resultado_cierre='Retry'))[0]==409
    assert upload(maars,own['maar'],side,role)[0]==409
    assert snapshot(maars)==before
    assert all(p.startswith('maar/tenant_'+str(maars[2][side]['tenant'])+'/') for p in snapshot(maars)['files'])

CASES=[('consultar_maar',None),('consultar_seguimientos',None),('consultar_evidencias_maar',None),
 ('registrar_seguimiento',dict(fecha='2026-10-14',comentario='Forbidden')),
 ('cerrar_reporte_maar',dict(fecha_cierre='2026-10-14',resultado_cierre='Forbidden')),
 ('anular_reporte_maar',dict(motivo_anulacion='Forbidden'))]
@pytest.mark.parametrize('missing',[False,True])
@pytest.mark.parametrize('name,data',CASES)
def test_foreign_and_missing_maar_operations_have_no_side_effects(maars,name,data,missing):
    foreign=create(maars,'B');mid=999999999 if missing else foreign['maar'];before=snapshot(maars)
    status,payload=request(maars,name,maar_id=mid,body=data);assert status==404,payload;assert snapshot(maars)==before

@pytest.mark.parametrize('field',['proyecto_id','trabajador_observado_id','supervisor_id','responsable_accion_id','seguimiento_responsable'])
def test_cross_company_references_preserve_business_and_audit(maars,field):
    own=create(maars);foreign=create(maars,'B');before=snapshot(maars)
    if field=='seguimiento_responsable':status,data=request(maars,'registrar_seguimiento',maar_id=own['maar'],body=dict(fecha='2026-10-14',comentario='Forbidden',responsable_id=foreign['worker']))
    else:
        data=body(maars,'A');data[field]=maars[2]['B']['project'] if field=='proyecto_id' else foreign['worker'];status,data=request(maars,'registrar_maar',body=data)
    assert status==404,data;assert snapshot(maars)==before

@pytest.mark.parametrize('name,data',CASES)
def test_own_maar_without_operation_permission_denied(maars,name,data):
    own=create(maars);db,users,_=maars;code=next(v for k,v in MT10_S05_ENDPOINTS.items() if k[1]==name)
    db.execute(text('UPDATE asignaciones_permiso SET activo=FALSE WHERE usuario_id=:id AND permiso_id=(SELECT id FROM permisos WHERE codigo=:code)'),dict(id=users['A','ADMIN'].id,code=code))
    before=snapshot(maars);assert request(maars,name,maar_id=own['maar'],body=data)[0]==403;assert snapshot(maars)==before

@pytest.mark.parametrize('cause',['tenant','area','grant','assignment','module'])
def test_revocation_denies_upload_before_any_file_or_audit_effect(maars,cause):
    own=create(maars);db,users,ids=maars;role='HSE' if cause=='assignment' else 'ADMIN';user=users['A',role]
    if cause=='tenant':db.execute(text('UPDATE tenants SET activo=FALSE WHERE id=:id'),dict(id=user.tenant_id))
    elif cause=='area':db.execute(text('UPDATE areas_organizacionales SET activo=FALSE WHERE id=:id'),dict(id=user.area_organizacional_id))
    elif cause=='module':db.execute(text('UPDATE tenant_modulos SET habilitado=FALSE WHERE tenant_id=:id'),dict(id=user.tenant_id))
    elif cause=='assignment':db.execute(text('UPDATE usuarios_proyectos SET activo=FALSE WHERE usuario_id=:id'),dict(id=user.id))
    else:db.execute(text("UPDATE asignaciones_permiso SET activo=FALSE WHERE usuario_id=:id AND permiso_id=(SELECT id FROM permisos WHERE codigo='maar.evidencias.crear')"),dict(id=user.id))
    before=snapshot(maars);status,data=upload(maars,own['maar'],role=role);assert status==(404 if cause=='assignment' else 403),data;assert snapshot(maars)==before

def test_foreign_file_and_foreign_upload_denied_without_cross_deletion(maars):
    own=create(maars);foreign=create(maars,'B');status,e=upload(maars,foreign['maar'],'B');assert status==201
    before=snapshot(maars)
    assert download(maars,foreign['maar'],e['id'])[0]==404
    assert download(maars,own['maar'],e['id'])[0]==404
    assert upload(maars,foreign['maar'])[0]==404
    assert snapshot(maars)==before
    assert download(maars,foreign['maar'],e['id'],'B')[0]==200

@pytest.mark.parametrize('attack',['traversal','foreign_path','hash','size','code_traversal'])
def test_db_file_reference_corruption_rejected_and_other_files_unchanged(maars,attack):
    own=create(maars);foreign=create(maars,'B');status,a=upload(maars,own['maar']);assert status==201
    status,b=upload(maars,foreign['maar'],'B',content=b'%PDF-1.4\nForeign protected content');assert status==201
    db=maars[0]
    if attack=='traversal':db.execute(text("UPDATE maar_evidencias SET ruta_relativa='../../outside.pdf' WHERE id=:id"),dict(id=a['id']))
    elif attack=='foreign_path':db.execute(text('UPDATE maar_evidencias SET ruta_relativa=(SELECT ruta_relativa FROM maar_evidencias WHERE id=:foreign) WHERE id=:own'),dict(foreign=b['id'],own=a['id']))
    elif attack=='hash':db.execute(text("UPDATE maar_evidencias SET sha256=repeat('0',64) WHERE id=:id"),dict(id=a['id']))
    elif attack=='size':db.execute(text('UPDATE maar_evidencias SET tamano_bytes=tamano_bytes+1 WHERE id=:id'),dict(id=a['id']))
    else:db.execute(text("UPDATE maar_reportes SET codigo='../foreign' WHERE id=:id"),dict(id=own['maar']))
    before=snapshot(maars);assert download(maars,own['maar'],a['id'])[0]==500;assert snapshot(maars)==before
    if attack=='code_traversal':assert upload(maars,own['maar'],content=b'%PDF-1.4\nTraversal write')[0]==500;assert snapshot(maars)==before
    assert download(maars,foreign['maar'],b['id'],'B')[1]==b'%PDF-1.4\nForeign protected content'

def test_legacy_owned_directory_remains_readable_only_by_owner(maars):
    import app.services.maar_evidencia as files
    own=create(maars);status,a=upload(maars,own['maar']);assert status==201;db=maars[0]
    row=db.execute(text('SELECT ruta_relativa,nombre_guardado FROM maar_evidencias WHERE id=:id'),dict(id=a['id'])).one()
    code=db.scalar(text('SELECT codigo FROM maar_reportes WHERE id=:id'),dict(id=own['maar']))
    original=files.STORAGE_MAAR.parent/row.ruta_relativa;legacy=files.STORAGE_MAAR/'2026'/'10'/code/row.nombre_guardado;legacy.parent.mkdir(parents=True);original.rename(legacy)
    db.execute(text('UPDATE maar_evidencias SET ruta_relativa=:path WHERE id=:id'),dict(path=legacy.relative_to(files.STORAGE_MAAR.parent).as_posix(),id=a['id']))
    assert download(maars,own['maar'],a['id'])[0]==200
    before=snapshot(maars);assert download(maars,own['maar'],a['id'],'B')[0]==404;assert snapshot(maars)==before

def test_publication_collision_does_not_overwrite_or_delete_existing_files(maars,monkeypatch):
    import app.services.maar_evidencia as files
    own=create(maars);foreign=create(maars,'B');monkeypatch.setattr(files,'uuid4',lambda:SimpleNamespace(hex='a'*32))
    assert upload(maars,own['maar'])[0]==201
    assert upload(maars,foreign['maar'],'B',content=b'%PDF-1.4\nB protected')[0]==201
    before=snapshot(maars);assert upload(maars,own['maar'],content=b'%PDF-1.4\nCollision')[0]==500;assert snapshot(maars)==before

def test_upload_late_database_failure_recovers_only_new_own_file(maars,monkeypatch):
    import app.services.maar_evidencia as files
    own=create(maars);foreign=create(maars,'B');assert upload(maars,foreign['maar'],'B')[0]==201;before=snapshot(maars)
    def fail(*args,**kwargs):raise HTTPException(status_code=409,detail='Synthetic late audit failure')
    monkeypatch.setattr(files,'registrar_auditoria',fail)
    assert upload(maars,own['maar'])[0]==409;assert snapshot(maars)==before

def test_inconsistent_same_company_followup_and_invalid_file_format_preserve_rules(maars):
    own=create(maars);status,other=request(maars,'registrar_maar',body=body(maars,'A'));assert status==201
    status,s=request(maars,'registrar_seguimiento',maar_id=other['id'],body=dict(fecha='2026-10-14',comentario='Other report followup'));assert status==201
    before=snapshot(maars)
    assert upload(maars,own['maar'],kind='SEGUIMIENTO',sid=s['id'])[0]==409
    assert upload(maars,own['maar'],content=b'not a PDF')[0]==415
    assert request(maars,'cerrar_reporte_maar',maar_id=own['maar'],body=dict(fecha_cierre='2026-10-13',resultado_cierre='Invalid date'))[0]==400
    assert snapshot(maars)==before

def test_unbound_reads_and_revoked_direct_upload_denied_before_reading_stream(maars):
    import app.services.maar_evidencia as files
    from app.services.maar import listar_maars
    own=create(maars);db,users,_=maars
    with pytest.raises(HTTPException) as e:listar_maars(db)
    assert e.value.status_code==403
    with pytest.raises(HTTPException) as e:files.listar_evidencias_maar(db,own['maar'],'ADMIN')
    assert e.value.status_code==403
    db.execute(text("UPDATE asignaciones_permiso SET activo=FALSE WHERE usuario_id=:id AND permiso_id=(SELECT id FROM permisos WHERE codigo='maar.evidencias.crear')"),dict(id=users['A','ADMIN'].id))
    class NeverRead:
        async def read(self,*args):raise AssertionError('Unauthorized stream read')
    before=snapshot(maars)
    with pytest.raises(HTTPException) as e:asyncio.run(files.guardar_evidencia_maar(db,own['maar'],'APERTURA',None,NeverRead(),users['A','ADMIN'].id,'ADMIN'))
    assert e.value.status_code==403;assert snapshot(maars)==before

@pytest.mark.parametrize('role',['ADMIN','HSE','ALMACEN','CONSULTA','CONTABILIDAD','PROVEEDOR'])
def test_six_role_maar_capability_and_evidence_business_role_boundary(maars,role):
    db,users,ids=maars;own=create(maars)
    if ('A',role) not in users:
        rid=-3490001;uid=-3490002;provider=None
        db.execute(text('INSERT INTO roles(id,tenant_id,codigo,nombre,activo) VALUES(:id,:tenant,:role,:role,TRUE)'),dict(id=rid,tenant=ids['A']['tenant'],role=role))
        if role=='PROVEEDOR':
            provider=949500000
            db.execute(text("INSERT INTO proveedores(id,razon_social,tenant_id) VALUES(:id,'Synthetic external supplier',:tenant)"),dict(id=provider,tenant=ids['A']['tenant']))
        db.execute(text("INSERT INTO usuarios(id,username,nombre,password_hash,rol,rol_id,tenant_id,area_organizacional_id,proveedor_id,activo) VALUES(:id,:role,:role,'fixture',:role,:rid,:tenant,:area,:provider,TRUE)"),dict(id=uid,role=role,rid=rid,tenant=ids['A']['tenant'],area=users['A','ADMIN'].area_organizacional_id,provider=provider))
        users['A',role]=SimpleNamespace(id=uid,rol=role,rol_id=rid,tenant_id=ids['A']['tenant'],area_organizacional_id=users['A','ADMIN'].area_organizacional_id,activo=True)
    if role not in ('ADMIN','HSE'):
        for i,code in enumerate(('maar.ver','maar.evidencias.ver')):
            db.execute(text("INSERT INTO asignaciones_permiso(id,usuario_id,permiso_id,scope_mode,activo) SELECT :id,:user,id,'GLOBAL',TRUE FROM permisos WHERE codigo=:code"),dict(id=-3490100-i,user=users['A',role].id,code=code))
        if role!='PROVEEDOR':db.execute(text('INSERT INTO usuarios_proyectos(tenant_id,usuario_id,proyecto_id,activo) VALUES(:tenant,:user,:project,TRUE)'),dict(tenant=ids['A']['tenant'],user=users['A',role].id,project=ids['A']['project']))
    before=snapshot(maars)
    assert request(maars,'consultar_maar',role=role,maar_id=own['maar'])[0]==(403 if role=='PROVEEDOR' else 200)
    assert request(maars,'consultar_evidencias_maar',role=role,maar_id=own['maar'])[0]==(200 if role in ('ADMIN','HSE') else 403)
    assert snapshot(maars)==before

@pytest.mark.parametrize('name',['registrar_maar','consultar_maars','obtener_archivo_evidencia'])
def test_create_list_and_download_capabilities_are_independently_required(maars,name):
    own=create(maars);status,e=upload(maars,own['maar']);assert status==201
    db,users,_=maars;code=next(v for k,v in MT10_S05_ENDPOINTS.items() if k[1]==name)
    db.execute(text('UPDATE asignaciones_permiso SET activo=FALSE WHERE usuario_id=:id AND permiso_id=(SELECT id FROM permisos WHERE codigo=:code)'),dict(id=users['A','ADMIN'].id,code=code))
    before=snapshot(maars)
    if name=='obtener_archivo_evidencia':assert download(maars,own['maar'],e['id'])[0]==403
    else:assert request(maars,name,body=body(maars,'A') if name=='registrar_maar' else None)[0]==403
    assert snapshot(maars)==before
