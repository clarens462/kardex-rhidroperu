"""Real PostgreSQL/ASGI attachment regression, using existing rolled-back A/B fixtures.

Only test-created files use tmp_path. No authorization or persistence adapter is mocked.
Run explicitly against the isolated pilot; synthetic objects use explicit IDs.
"""
from hashlib import sha256
from io import BytesIO
from itertools import count
import json
from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from PIL import Image
from sqlalchemy import event, text
from sqlalchemy.orm import Session
from test_multi_tenant_warehouse import companies, raw_call
from app.models.adjunto_operativo import AdjuntoOperativo
from app.models.auditoria import Auditoria
from app.services import adjunto_operativo as service


def image(color='blue', fmt='PNG'):
    out=BytesIO();Image.new('RGB',(64,48),color).save(out,format=fmt);return out.getvalue()


def multipart(content=None, filename='foto.png', replace=None):
    boundary='KardexAttachmentFixture'
    body=(f'--{boundary}\r\nContent-Disposition: form-data; name="archivo"; filename="{filename}"\r\nContent-Type: application/octet-stream\r\n\r\n').encode()
    body+=(image() if content is None else content)+b'\r\n'
    if replace is not None:body+=(f'--{boundary}\r\nContent-Disposition: form-data; name="reemplaza_id"\r\n\r\n{replace}\r\n').encode()
    return body+f'--{boundary}--\r\n'.encode(),f'multipart/form-data; boundary={boundary}'.encode()


@pytest.fixture
def attachments(companies,monkeypatch,tmp_path):
    db,users,ids=companies;conn=db.connection();target={};sequence=count(1_960_000_000)
    # The frozen module boundary intentionally disables these new routes for
    # other tenant codes. Exercise the authorized pilot's existing tenant,
    # with temporary identities/targets only; keep B foreign and blocked.
    pilot=conn.execute(text("SELECT id FROM tenants WHERE codigo='RHIDROPERU'")).scalar_one()
    warehouse=conn.execute(text("SELECT id FROM almacenes WHERE tenant_id=:tenant AND codigo='ALM-001'"),dict(tenant=pilot)).scalar_one()
    area=conn.execute(text('SELECT area_organizacional_id FROM usuarios WHERE tenant_id=:tenant ORDER BY id LIMIT 1'),dict(tenant=pilot)).scalar_one()
    for index,role in enumerate(['ADMIN','ALMACEN','CONSULTA']):
        uid=-8200100-index
        rid=conn.execute(text('SELECT id FROM roles WHERE tenant_id=:tenant AND codigo=:role'),dict(tenant=pilot,role=role)).scalar_one_or_none()
        if rid is None:
            rid=-8201000-index
            conn.execute(text('INSERT INTO roles(id,tenant_id,codigo,nombre,activo) VALUES(:id,:tenant,:role,:role,true)'),dict(id=rid,tenant=pilot,role=role))
        conn.execute(text("INSERT INTO usuarios(id,username,nombre,password_hash,rol,rol_id,tenant_id,area_organizacional_id,activo) VALUES(:id,:name,:name,'unused-test-password',:role,:rid,:tenant,:area,true)"),dict(id=uid,name='attachment_live_'+role,role=role,rid=rid,tenant=pilot,area=area))
        users['A',role]=SimpleNamespace(id=uid,rol=role,rol_id=rid,tenant_id=pilot,area_organizacional_id=area,activo=True)
    ids['A']={**ids['A'],'tenant':pilot,'warehouse':warehouse}
    for index,side in enumerate(['A','B']):
        product=1_950_000_100+index
        conn.execute(text("INSERT INTO productos(id,codigo,descripcion,unidad,tenant_id) VALUES(:id,:code,'Attachment fixture','UND',:tenant)"),dict(id=product,code='ATTACH-'+side,tenant=ids[side]['tenant']))
        target[side,'productos']=product
        for j,(name,kind) in enumerate([('compras','COMPRA'),('entregas','ENTREGA'),('devoluciones','DEVOLUCION')]):
            mid=1_950_000_200+index*10+j
            conn.execute(text("INSERT INTO movimientos(id,tipo,fecha,almacen_id,usuario_id) VALUES(:id,:kind,'2026-10-29',:warehouse,:actor)"),dict(id=mid,kind=kind,warehouse=ids[side]['warehouse'],actor=users[side,'ADMIN'].id))
            target[side,name]=mid
        for j,role in enumerate(['ADMIN','ALMACEN','CONSULTA']):
            for k,code in enumerate(['productos.ver']+(['productos.editar'] if role!='CONSULTA' else [])):
                conn.execute(text("INSERT INTO asignaciones_permiso(id,usuario_id,permiso_id,scope_mode,activo) VALUES(:id,:actor,(SELECT id FROM permisos WHERE codigo=:code),'GLOBAL',true)"),dict(id=-990_000_000+index*100+j*10+k,actor=users[side,role].id,code=code))
    def synthetic_ids(session,ctx,instances):
        for row in session.new:
            if isinstance(row,(AdjuntoOperativo,Auditoria)) and row.id is None:row.id=next(sequence)
    event.listen(Session,'before_flush',synthetic_ids)
    monkeypatch.setattr(service,'STORAGE_ADJUNTOS',tmp_path/'adjuntos')
    try:yield companies,target,tmp_path
    finally:event.remove(Session,'before_flush',synthetic_ids)


def upload(ctx,entity='productos',side='A',role='ADMIN',**kwargs):
    companies,target,_=ctx;body,ctype=multipart(**kwargs)
    status,data,headers=raw_call(companies,side=side,role=role,method='POST',path=f'/api/adjuntos/{entity}/{target[side,entity]}',body=body,content_type=ctype)
    return status,json.loads(data),headers


@pytest.mark.parametrize('entity',['productos','compras','entregas','devoluciones'])
def test_real_upload_download_hash_audit_and_foreign_tenant(attachments,entity):
    companies,target,root=attachments;db=companies[0]
    status,row,_=upload(attachments,entity);assert status==201,row
    path=f'/api/adjuntos/{entity}/archivo/{row["id"]}'
    status,content,headers=raw_call(companies,path=path)
    assert status==200 and content==image()
    assert headers[b'x-content-type-options']==b'nosniff' and b'private' in headers[b'cache-control']
    stored=db.connection().execute(text('SELECT sha256,tamano_bytes,ruta_relativa FROM adjuntos_operativos WHERE id=:id'),dict(id=row['id'])).one()
    assert stored[0]==sha256(content).hexdigest() and stored[1]==len(content)
    assert (root/stored[2]).is_file()
    assert db.connection().execute(text("SELECT count(*) FROM auditoria WHERE accion='SUBIR_ADJUNTO' AND entidad_id=:id"),dict(id=target['A',entity])).scalar()==1
    assert raw_call(companies,side='B',path=path)[0] in (403,404)
    assert raw_call(companies,side='B',path=f'/api/adjuntos/{entity}/{target["A",entity]}')[0] in (403,404)
    assert upload(attachments,entity,side='B',replace=row['id'])[0] in (403,409)
    assert raw_call(companies,path='/storage/'+stored[2])[0]==404


def test_replace_retains_history_original_file_and_rejects_stale_replace(attachments):
    companies,target,_=attachments
    status,old,_=upload(attachments);assert status==201
    status,new,_=upload(attachments,content=image('red'),replace=old['id']);assert status==201
    status,body,_=raw_call(companies,path=f'/api/adjuntos/productos/{target["A","productos"]}',query=b'historial=true')
    history=json.loads(body)['items'];assert status==200 and len(history)==2
    assert next(x for x in history if x['id']==old['id'])['activo'] is False
    assert new['reemplaza_id']==old['id']
    assert raw_call(companies,path=f'/api/adjuntos/productos/archivo/{old["id"]}')[1]==image()
    assert upload(attachments,replace=old['id'])[0]==409


@pytest.mark.parametrize('content,filename,status',[(b'','empty.png',422),(b'not an image','fake.png',415),(b'\x89PNG\r\n\x1a\nnot-an-image','truncated.png',415),(b'%PDF-1.4\nfixture','fake.png',415),(image(),'fake.pdf',415),(image()+b'<script>bad</script>','appended.png',415),(b'x'*(10*1024*1024+1),'large.png',413)],ids=['empty','fake-png','truncated-png','mime-mismatch','extension-mismatch','appended-image','oversize'])
def test_invalid_content_has_no_attachment_or_file_effects(attachments,content,filename,status):
    companies,_,root=attachments
    result,_,_=upload(attachments,content=content,filename=filename);assert result==status
    assert companies[0].connection().execute(text('SELECT count(*) FROM adjuntos_operativos WHERE entidad_id=:id'),dict(id=attachments[1]['A','productos'])).scalar()==0
    assert not list(root.rglob('*.png'))


def test_read_only_actor_cannot_upload_even_with_known_resource(attachments):
    companies,target,_=attachments
    status,body,_=raw_call(companies,role='CONSULTA',path=f'/api/adjuntos/productos/{target["A","productos"]}')
    assert status==200 and json.loads(body)['puede_subir'] is False
    assert upload(attachments,role='CONSULTA')[0]==403


@pytest.mark.parametrize('attack',['missing','tampered','traversal'])
def test_missing_corrupt_or_unsafe_file_does_not_leak_paths(attachments,attack):
    companies,_,root=attachments
    status,row,_=upload(attachments);assert status==201
    conn=companies[0].connection()
    relative=conn.execute(text('SELECT ruta_relativa FROM adjuntos_operativos WHERE id=:id'),dict(id=row['id'])).scalar()
    path=root/relative
    if attack=='missing':path.unlink()
    elif attack=='tampered':path.write_bytes(b'not-the-original')
    else:conn.execute(text("UPDATE adjuntos_operativos SET ruta_relativa='../escape.png' WHERE id=:id"),dict(id=row['id']))
    status,body,_=raw_call(companies,path=f'/api/adjuntos/productos/archivo/{row["id"]}')
    assert status==(404 if attack=='missing' else 500)
    assert str(root).encode() not in body


@pytest.mark.parametrize('role',['ADMIN','ALMACEN','HSE','CONTABILIDAD','CONSULTA','PROVEEDOR'])
def test_six_roles_cannot_bypass_explicit_attachment_permission(companies,role):
    db,users,ids=companies;conn=db.connection()
    if ('A',role) not in users:
        rid=-8110900;uid=-8110901
        conn.execute(text('INSERT INTO roles(id,tenant_id,codigo,nombre,activo) VALUES(:id,:tenant,:role,:role,true)'),dict(id=rid,tenant=ids['A']['tenant'],role=role))
        conn.execute(text("INSERT INTO usuarios(id,username,nombre,password_hash,rol,rol_id,tenant_id,area_organizacional_id,proveedor_id,activo) VALUES(:id,:name,:name,'unused-fixture-password',:role,:rid,:tenant,:area,:supplier,true)"),dict(id=uid,name='attachment_'+role,role=role,rid=rid,tenant=ids['A']['tenant'],area=ids['A']['tenant']*10,supplier=ids['A']['supplier'] if role=='PROVEEDOR' else None))
        users['A',role]=SimpleNamespace(id=uid,rol=role)
    status,_,_=raw_call(companies,role=role,path='/api/adjuntos/productos/1950000100')
    assert status==403


@pytest.mark.parametrize('fmt,mime',[('PNG','image/png'),('JPEG','image/jpeg')])
def test_image_validation_preserves_valid_original_bytes(fmt,mime):
    data=image(fmt=fmt);before=sha256(data).hexdigest();service._validar_imagen(data,mime)
    assert sha256(data).hexdigest()==before


def test_excessive_image_dimensions_rejected_before_decompression():
    output=BytesIO();Image.new('1',(5000,4001)).save(output,format='PNG')
    with pytest.raises(HTTPException) as error:service._validar_imagen(output.getvalue(),'image/png')
    assert error.value.status_code==413


# The B-side checks above are denied by the frozen fail-closed company boundary
# before the attachment service runs. These controls keep the actor inside the
# enabled pilot tenant so the service's own tenant and permission checks decide.
@pytest.mark.parametrize('entity',['productos','compras','entregas','devoluciones'])
def test_enabled_tenant_actor_cannot_reach_foreign_records_or_files(attachments,entity):
    companies,target,root=attachments;conn=companies[0].connection()
    own=f'/api/adjuntos/{entity}/{target["A",entity]}'
    assert raw_call(companies,path=own)[0]==200
    status,body,_=raw_call(companies,path=f'/api/adjuntos/{entity}/{target["B",entity]}')
    assert status==404 and b'aislamiento' not in body
    body,ctype=multipart()
    status,_,_=raw_call(companies,method='POST',path=f'/api/adjuntos/{entity}/{target["B",entity]}',body=body,content_type=ctype)
    assert status==404 and not list(root.rglob('*.png'))
    kind={'productos':'PRODUCTO','compras':'COMPRA','entregas':'ENTREGA','devoluciones':'DEVOLUCION'}[entity]
    foreign=1_960_999_000+len(entity)
    conn.execute(text("INSERT INTO adjuntos_operativos(id,tenant_id,entidad,entidad_id,categoria,nombre_original,nombre_guardado,ruta_relativa,mime_type,tamano_bytes,sha256,activo,subido_por_id) VALUES(:id,:tenant,:kind,:eid,:cat,'foreign.png','foreign.png','tenant_b/foreign.png','image/png',1,:sha,true,:actor)"),
                 dict(id=foreign,tenant=companies[2]['B']['tenant'],kind=kind,cat='FOTO' if kind=='PRODUCTO' else 'EVIDENCIA',eid=target['B',entity],sha='0'*64,actor=companies[1]['B','ADMIN'].id))
    status,body,_=raw_call(companies,path=f'/api/adjuntos/{entity}/archivo/{foreign}')
    assert status==404 and b'foreign' not in body
    assert upload(attachments,entity,replace=foreign)[0]==409


@pytest.mark.parametrize('role',['ADMIN','ALMACEN','HSE','CONTABILIDAD','CONSULTA','PROVEEDOR'])
def test_enabled_tenant_roles_follow_explicit_attachment_grants(attachments,role):
    """Inside the enabled tenant, access follows explicit role/user grants only; the role name alone grants nothing."""
    companies,target,_=attachments;db,users,ids=companies;conn=db.connection();pilot=ids['A']['tenant']
    area=users['A','ADMIN'].area_organizacional_id
    rid=conn.execute(text('SELECT id FROM roles WHERE tenant_id=:tenant AND codigo=:role'),dict(tenant=pilot,role=role)).scalar_one_or_none()
    if rid is None:
        rid=-8202000;conn.execute(text('INSERT INTO roles(id,tenant_id,codigo,nombre,activo) VALUES(:id,:tenant,:role,:role,true)'),dict(id=rid,tenant=pilot,role=role))
    supplier=None
    if role=='PROVEEDOR':
        supplier=-8202200;conn.execute(text("INSERT INTO proveedores(id,razon_social,ruc,tenant_id) VALUES(:id,'ATTACH_SUPPLIER','20999999998',:tenant)"),dict(id=supplier,tenant=pilot))
    uid=-8202100
    conn.execute(text("INSERT INTO usuarios(id,username,nombre,password_hash,rol,rol_id,tenant_id,area_organizacional_id,proveedor_id,activo) VALUES(:id,:name,:name,'unused-test-password',:role,:rid,:tenant,:area,:supplier,true)"),dict(id=uid,name='attachment_grant_'+role,role=role,rid=rid,tenant=pilot,area=area,supplier=supplier))
    users['A','PROBE']=SimpleNamespace(id=uid,rol=role)
    granted=lambda code:conn.execute(text("SELECT count(*) FROM asignaciones_permiso ap JOIN permisos p ON p.id=ap.permiso_id WHERE ap.activo AND p.codigo=:code AND (ap.rol_id=:rid OR ap.usuario_id=:uid)"),dict(code=code,rid=rid,uid=uid)).scalar()>0
    path=f'/api/adjuntos/productos/{target["A","productos"]}'
    status,body,_=raw_call(companies,role='PROBE',path=path)
    assert b'aislamiento' not in body and status==(200 if granted('productos.ver') else 403)
    assert upload(attachments,role='PROBE')[0]==(201 if granted('productos.editar') else 403)
    if granted('productos.ver'):return
    conn.execute(text("INSERT INTO asignaciones_permiso(id,usuario_id,permiso_id,scope_mode,activo) VALUES(-990009999,:actor,(SELECT id FROM permisos WHERE codigo='productos.ver'),'GLOBAL',true)"),dict(actor=uid))
    # Supplier principals stay confined to the supplier portal even with a direct grant.
    assert raw_call(companies,role='PROBE',path=path)[0]==(403 if role=='PROVEEDOR' else 200)
    assert upload(attachments,role='PROBE')[0]==403
