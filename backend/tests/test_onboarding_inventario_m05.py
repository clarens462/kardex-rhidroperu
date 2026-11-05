"""M05 writes require the private cluster harness, never the commercial DB."""
import asyncio
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from io import BytesIO
import json
import os
from pathlib import Path
import pytest
from openpyxl import Workbook, load_workbook
from sqlalchemy import select, text
from sqlalchemy.orm import Session
from app.database.connection import engine, get_db
from app.core.security import crear_access_token
from app.main import app
from app.services.onboarding_excel import HEADERS, leer_xlsx
from app.services.onboarding_productos import previsualizar, confirmar_productos
from app.services.apertura_inventario import registrar_apertura_inventario
from app.services.onboarding_autorizacion import autorizar
from app.services.integridad import validar_integridad_kardex
from app.models.stock import StockAlmacen
from app.models.lote import Lote

pytestmark=pytest.mark.skipif(os.environ.get('KARDEX_M05_ISOLATED')!='1',reason='M05 private cluster required')
BASE='/api/onboarding/productos'
A=710010
B=710020


def workbook(products=None, stocks=None):
    wb=Workbook()
    wb.remove(wb.active)
    for name,headers in HEADERS.items():
        ws=wb.create_sheet(name)
        ws.append(headers)
    for row in products if products is not None else [['0007','Perno de prueba','UND','Marca demo']]:
        wb['PRODUCTOS'].append(row)
    for row in stocks if stocks is not None else [['0007','ALM-001','10','2.125','2026-10-20']]:
        wb['EXISTENCIAS_INICIALES'].append(row)
    out=BytesIO()
    wb.save(out)
    return out.getvalue()


@pytest.fixture
def db():
    assert engine.url.database=='m05_isolated' and engine.url.port!=5432
    with engine.connect() as connection:
        transaction=connection.begin()
        session=Session(bind=connection,autoflush=False,expire_on_commit=False,join_transaction_mode='create_savepoint')
        session.connection()  # Keep the root fixture savepoint outside request workers.
        try:
            yield session
        finally:
            app.dependency_overrides.clear()
            session.close()
            transaction.rollback()


def http(db,method,path,body=None,raw=None,user=A):
    def dependency():
        with Session(bind=db.bind,autoflush=False,expire_on_commit=False,join_transaction_mode='create_savepoint') as request_db:
            yield request_db
    app.dependency_overrides[get_db]=dependency
    token=crear_access_token(user,'m05_test','JWT_ROLE_IS_NOT_AUTHORITY')[0]
    async def request():
        sent=False
        messages=[]
        async def receive():
            nonlocal sent
            if not sent:
                sent=True
                return dict(type='http.request',body=raw if raw is not None else json.dumps(body).encode() if body is not None else b'',more_body=False)
            return dict(type='http.disconnect')
        async def send(message):messages.append(message)
        await app(dict(type='http',asgi=dict(version='3.0',spec_version='2.3'),http_version='1.1',method=method,scheme='http',path=path,raw_path=path.encode(),query_string=b'',headers=[(b'content-type',b'application/octet-stream' if raw is not None else b'application/json'),(b'authorization',('Bearer '+token).encode())],client=('127.0.0.1',1),server=('testserver',80),root_path=''),receive,send)
        start=next(m for m in messages if m['type']=='http.response.start')
        data=b''.join(m.get('body',b'') for m in messages if m['type']=='http.response.body')
        contenttype=dict(start['headers']).get(b'content-type',b'')
        return start['status'],json.loads(data) if b'application/json' in contenttype else data
    return asyncio.run(request())


def prepare(db,products=None,stocks=None,user=A):
    assert http(db,'POST',BASE+'/unidades',dict(codigo='UND'),user=user)[0]==200
    status,batch=http(db,'POST',BASE+'/lotes',raw=workbook(products,stocks),user=user)
    assert status==201,batch
    return batch


def confirm(db,batch,phase='productos',user=A,**extra):
    return http(db,'POST',BASE+'/lotes/'+batch['id']+'/'+phase,
        dict(contenido_hash=batch['contenido_hash'],confirmar=True,**extra),user=user)


def counts(db):
    return {t:db.scalar(text('SELECT count(*) FROM '+t)) for t in ('productos','stock_almacen','lotes','movimientos','movimiento_detalles','consumos_fifo')}


def test_empty_tenant_template_and_authorized_unit(db):
    status,data=http(db,'GET',BASE+'/catalogos')
    assert status==200 and data['unidades']==[] and len(data['almacenes'])==3
    status,template=http(db,'GET',BASE+'/plantilla')
    assert status==200 and leer_xlsx(template)['PRODUCTOS']==[]
    assert counts(db)==dict.fromkeys(counts(db),0)
    assert http(db,'POST',BASE+'/unidades',dict(codigo=' kg '))[0]==200
    assert http(db,'GET',BASE+'/catalogos')[1]['unidades']==['KG']
    assert http(db,'GET',BASE+'/catalogos',user=B)[1]['unidades']==[]


def test_two_phases_zero_code_value_replay_and_integrity(db):
    batch=prepare(db)
    assert not batch['validacion']['errores_productos'] and not batch['validacion']['errores_existencias']
    assert batch['validacion']['resumen']==[dict(almacen_codigo='ALM-001',filas=1,valor='21.2500',cantidades=[dict(unidad='UND',cantidad='10')])]
    assert confirm(db,batch,'apertura',motivo='Saldo al corte')[0]==409
    status,products=confirm(db,batch)
    assert status==200 and products['estado']=='PRODUCTOS' and products['productos'][0]['codigo']=='0007'
    assert counts(db)['productos']==1 and counts(db)['movimientos']==counts(db)['stock_almacen']==counts(db)['lotes']==0
    assert confirm(db,batch)[1]['productos']==products['productos']
    status,result=confirm(db,batch,'apertura',motivo='Saldo al corte')
    assert status==200,result
    assert result['estado']=='COMPLETADO'
    row=result['apertura'][0]
    assert Decimal(row['valor'])==Decimal('21.2500')
    assert counts(db)['movimientos']==counts(db)['lotes']==counts(db)['stock_almacen']==1
    assert db.scalar(text("SELECT tipo FROM movimientos"))=='APERTURA'
    assert confirm(db,batch,'apertura',motivo='Reintento')[1]['apertura']==result['apertura']
    before=counts(db)
    with Session(bind=db.bind) as scoped:
        autorizar(scoped,A)
        integrity=validar_integridad_kardex(scoped)
        assert integrity.model_dump().get('total_problemas',0)==0,integrity
    assert counts(db)==before


@pytest.mark.parametrize('unit,qty,valid',[('UND','0.5',False),('PAR','1.5',False),('KG','1.25',True),('KG','1.251',False),('KG','NaN',False),('KG','0',False),('KG','-1',False)])
def test_units_and_decimal_precision(db,unit,qty,valid):
    assert http(db,'POST',BASE+'/unidades',dict(codigo=unit))[0]==200
    batch=prepare(db,products=[['0007','Producto decimal',unit,None]],stocks=[['0007','ALM-001',qty,'2','2026-10-20']])
    assert bool(batch['validacion']['errores_existencias']) is not valid
    assert counts(db)['movimientos']==0


@pytest.mark.parametrize('change',[dict(code=7),dict(unit='NO_APROBADA'),dict(description='  '),dict(warehouse='AJENO'),dict(cost='-1'),dict(cost='0.1234567'),dict(day='2999-01-01')])
def test_invalid_rows_have_locations_and_no_writes(db,change):
    p=[change.get('code','0007'),change.get('description','Producto de prueba'),change.get('unit','UND'),None]
    stock=['0007',change.get('warehouse','ALM-001'),'1',change.get('cost','2'),change.get('day','2026-10-20')]
    batch=prepare(db,products=[p],stocks=[stock])
    errors=batch['validacion']['errores_productos']+batch['validacion']['errores_existencias']
    assert errors and all(e['fila']==2 for e in errors)
    assert counts(db)['productos']==counts(db)['movimientos']==0


def test_duplicates_identity_and_two_warehouses(db):
    batch=prepare(db,stocks=[['0007','ALM-001','1','2','2026-10-20'],['0007','ALM-001','2','2','2026-10-20']])
    assert batch['validacion']['errores_existencias'][0]['fila']==3
    duplicate=prepare(db,products=[['0007','Producto','UND',None],['0007','Producto','UND',None]])
    assert duplicate['validacion']['errores_productos'][0]['fila']==3
    good=prepare(db,stocks=[['0007','ALM-001','1','2','2026-10-20'],['0007','SECUNDARIO','2','3','2026-10-20']])
    assert confirm(db,good)[0]==200
    status,data=confirm(db,good,'apertura',motivo='Apertura dos almacenes')
    assert status==200 and len(data['apertura'])==2
    assert counts(db)['productos']==1 and counts(db)['stock_almacen']==2
    conflict=prepare(db,products=[['0007','Otra identidad','UND',None]],stocks=[])
    assert conflict['validacion']['errores_productos']


@pytest.mark.parametrize('offset',[2,3,4,5])
def test_six_role_boundary_nonoperators_denied(db,offset):
    assert http(db,'GET',BASE+'/catalogos',user=A+offset)[0]==403


def test_warehouse_operator_and_catalogue_only_permission(db):
    batch=prepare(db,user=A+1)
    db.execute(text("UPDATE asignaciones_permiso SET activo=FALSE WHERE usuario_id=:u AND permiso_id=(SELECT id FROM permisos WHERE codigo='stock.apertura.crear')"),dict(u=A+1))
    assert confirm(db,batch,user=A+1)[0]==200
    assert confirm(db,batch,'apertura',user=A+1,motivo='Permiso separado')[0]==403
    assert counts(db)['productos']==1 and counts(db)['stock_almacen']==0


def test_warehouse_restricted_permission_foreign_batch_hash_expiry(db):
    batch=prepare(db)
    assert http(db,'GET',BASE+'/lotes/'+batch['id'],user=B)[0]==404
    assert http(db,'GET',BASE+'/lotes/'+batch['id'],user=A+1)[0]==404
    assert http(db,'POST',BASE+'/lotes/'+batch['id']+'/productos',dict(confirmar=True,contenido_hash='0'*64))[0]==409
    assert http(db,'POST',BASE+'/lotes/'+batch['id']+'/productos',dict(confirmar=True,contenido_hash=batch['contenido_hash'],tenant_id=71002))[0]==422
    with Session(bind=db.bind) as scoped:
        with pytest.raises(Exception) as error:autorizar(scoped,A,'stock.apertura.crear',710020)
        assert error.value.status_code==403
    assert confirm(db,batch)[0]==200
    db.execute(text("UPDATE asignaciones_permiso SET activo=FALSE WHERE usuario_id=:u AND permiso_id=(SELECT id FROM permisos WHERE codigo='stock.apertura.crear')"),dict(u=A))
    assert confirm(db,batch,'apertura',motivo='Sin permiso')[0]==403
    assert counts(db)['movimientos']==0
    db.execute(text("UPDATE onboarding_inventario SET vence_en=now()-interval '1 hour' WHERE id=:id"),dict(id=batch['id']))
    assert http(db,'GET',BASE+'/lotes/'+batch['id'])[0]==410


def test_existing_operation_zero_cost_and_generic_reversal_blocked(db):
    batch=prepare(db,stocks=[['0007','ALM-001','3','0','2026-10-20']])
    assert confirm(db,batch)[0]==200
    assert confirm(db,batch,'apertura',motivo='Costo cero')[0]==422
    status,data=confirm(db,batch,'apertura',motivo='Costo cero',aceptar_costo_cero=True)
    assert status==200
    second=prepare(db,stocks=[['0007','ALM-001','3','0','2026-10-20']])
    assert second['validacion']['errores_existencias']
    assert confirm(db,second)[0]==200
    assert confirm(db,second,'apertura',motivo='Duplicado',aceptar_costo_cero=True)[0]==422
    from app.services.anulacion_movimiento import anular_movimiento,AnulacionMovimientoError
    from unittest.mock import patch
    # Existing permission contract is already independently tested. This checks
    # its explicit APERTURA safety branch without granting any global capability.
    with Session(bind=db.bind) as scoped,patch('app.services.anulacion_movimiento.contexto_operativo_verificado',side_effect=lambda *a,**k:autorizar(scoped,A)):
        with pytest.raises(AnulacionMovimientoError,match='no admite anulación'):
            anular_movimiento(scoped,data['apertura'][0]['movimiento_id'],A,'Prueba')
    assert counts(db)['movimientos']==1


def test_atomic_rollback_leaves_confirmed_products(db,monkeypatch):
    batch=prepare(db)
    assert confirm(db,batch)[0]==200
    import app.services.apertura_inventario as service
    def fail(*a,**k):raise RuntimeError('injected late audit failure')
    monkeypatch.setattr(service,'registrar_auditoria',fail)
    with pytest.raises(RuntimeError,match='injected'):
        confirm(db,batch,'apertura',motivo='Fallo tardío')
    assert counts(db)['productos']==1
    assert counts(db)['movimientos']==counts(db)['stock_almacen']==counts(db)['lotes']==0
    assert db.scalar(text('SELECT estado FROM onboarding_inventario WHERE id=:id'),dict(id=batch['id']))=='PRODUCTOS'


def test_active_inventory_blocks_opening(db):
    batch=prepare(db)
    assert confirm(db,batch)[0]==200
    db.execute(text("INSERT INTO inventarios_fisicos(codigo,almacen_id,estado,fecha_ajuste,responsable_nombre,creado_por_id) VALUES('M05-CONTEO',710010,'EN_CONTEO','2026-10-20','Prueba',710010)"))
    assert confirm(db,batch,'apertura',motivo='Inventario ocupado')[0]==422
    assert counts(db)['movimientos']==0


def test_opening_lot_is_consumed_by_existing_fifo(db):
    batch=prepare(db)
    assert confirm(db,batch)[0]==200
    assert confirm(db,batch,'apertura',motivo='Apertura FIFO')[0]==200
    from app.services.ajuste import _registrar_ajuste_negativo_verificado
    from app.schemas.ajuste import AjusteNegativoCrear
    # Same trusted worker used by physical-inventory closure after its gate.
    with Session(bind=db.bind,join_transaction_mode='create_savepoint') as scoped:
        autorizar(scoped,A)
        product=db.scalar(text("SELECT id FROM productos WHERE codigo='0007' AND tenant_id=71001"))
        result=_registrar_ajuste_negativo_verificado(scoped,AjusteNegativoCrear(fecha=date.today(),motivo='Consumo de prueba',numero_documento='M05-FIFO',detalles=[dict(producto_id=product,cantidad=3)]),A)
        assert Decimal(str(result['costo_total']))==Decimal('6.3750')
        scoped.flush()
        assert scoped.scalar(select(StockAlmacen.cantidad))==7
        assert scoped.scalar(select(Lote.cantidad_disponible))==7
        assert validar_integridad_kardex(scoped).model_dump().get('total_problemas',0)==0


@pytest.mark.parametrize('kind',['formula','header','sheets','macro','invalid'])
def test_xlsx_security(db,kind):
    data=workbook()
    wb=load_workbook(BytesIO(data))
    if kind=='formula':wb['PRODUCTOS']['A2']='=HYPERLINK("https://example.com")'
    if kind=='header':wb['PRODUCTOS']['A1']='OTRO'
    if kind=='sheets':wb.create_sheet('OCULTA')
    if kind=='macro':
        import zipfile
        out=BytesIO()
        with zipfile.ZipFile(out,'w') as z:
            z.writestr('xl/vbaProject.bin',b'active')
        data=out.getvalue()
    elif kind=='invalid':data=b'not excel'
    else:
        out=BytesIO();wb.save(out);data=out.getvalue()
    assert http(db,'POST',BASE+'/lotes',raw=data)[0]==422
    assert counts(db)['movimientos']==0


@pytest.mark.parametrize('same',[True,False])
def test_concurrent_confirmations_no_double_accounting(same):
    assert engine.url.database=='m05_isolated' and engine.url.port!=5432
    suffix='SAME' if same else 'DIFFERENT'
    code='RACE-'+suffix
    with Session(engine) as s:
        s.execute(text("INSERT INTO almacenes(tenant_id,codigo,nombre,activo) VALUES(71002,:c,:c,TRUE)"),dict(c=code))
        wid=s.scalar(text('SELECT id FROM almacenes WHERE codigo=:c AND tenant_id=71002'),dict(c=code))
        aid=s.scalar(text("SELECT a.id FROM asignaciones_permiso a JOIN permisos p ON p.id=a.permiso_id WHERE a.usuario_id=710020 AND p.codigo='stock.apertura.crear'"))
        pid=s.scalar(text("SELECT id FROM permisos WHERE codigo='stock.apertura.crear'"))
        s.execute(text("INSERT INTO alcances_permiso(asignacion_permiso_id,permiso_id,tipo_recurso,recurso_clave) VALUES(:aid,:pid,'almacen',:key)"),dict(aid=aid,pid=pid,key=str(wid)))
        s.commit()
    batches=[]
    for _ in range(1 if same else 2):
        with Session(engine,autoflush=False) as s:
            from app.services.onboarding_productos import aprobar_unidad
            aprobar_unidad(s,B,'UND')
            batch=previsualizar(s,B,workbook([[code,'Producto concurrente','UND',None]],[[code,code,'5','3','2026-10-20']]))
            confirmar_productos(s,B,batch['id'],batch['contenido_hash'])
            s.commit()
            batches.append(batch)
    def worker(i):
        b=batches[0 if same else i]
        with Session(engine,autoflush=False) as s:
            try:
                result=registrar_apertura_inventario(s,B,b['id'],b['contenido_hash'],'Prueba concurrente')
                s.commit()
                return result['apertura'][0]['movimiento_id']
            except Exception as e:
                s.rollback()
                assert getattr(e,'status_code',None) in (409,422),e
                return None
    with ThreadPoolExecutor(2) as pool:results=list(pool.map(worker,[0,1]))
    with engine.connect() as c:
        assert c.execute(text('SELECT count(*) FROM movimientos WHERE almacen_id=:id'),dict(id=wid)).scalar_one()==1
        assert c.execute(text('SELECT cantidad FROM stock_almacen WHERE almacen_id=:id'),dict(id=wid)).scalar_one()==5
    assert (results[0]==results[1]) if same else (results.count(None)==1)
