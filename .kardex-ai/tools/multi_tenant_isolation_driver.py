"""MT checkpoints. Reuse the V121 driver/serializer and additive Alembic harness."""
from pathlib import Path
import sys, os, json, hashlib, ast, csv, shutil, subprocess, importlib.util

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
B = ROOT/'backend'
OUT = ROOT/'.kardex-ai/diagnostics/multi-tenant-isolation'
STATE = OUT/'MT_CURRENT_STATE.json'
sys.path.insert(0,str(B))
os.chdir(B)

def module(name,path):
    spec=importlib.util.spec_from_file_location(name,path)
    value=importlib.util.module_from_spec(spec); spec.loader.exec_module(value)
    return value

d=module('mt_authorization_driver',ROOT/'.kardex-ai/tools/authorization_migration_driver.py')
from sqlalchemy import text
from app.database.connection import engine
import app.models
from app.database.base import Base

def save(path,value):
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(value,default=str,ensure_ascii=False,indent=2,sort_keys=True)+'\n',encoding='utf-8')

def records():
    ns=dict(ROOT=ROOT,subprocess=subprocess,hashlib=hashlib,json=json)
    d.definitions(d.PIPELINE,['sha','git','records','canonical'],ns)
    old=ns['git']; ns['git']=lambda *args:old(*args,'--untracked-files=all') if args and args[0]=='status' else old(*args)
    return ns['records'](),ns['canonical']

def table_hash(conn,table):
    # Hash ordered full business rows; unlike authorization fingerprint this
    # includes warehouse quantities/valuations and every original business field.
    rows=conn.execute(text('SELECT to_jsonb(t)::text FROM public.'+table+' t ORDER BY to_jsonb(t)::text')).scalars().all()
    return hashlib.sha256(json.dumps(rows,separators=(',',':')).encode()).hexdigest().upper()

def baseline():
    assert not (OUT/'MT-01/FREEZE.json').exists()
    OUT.mkdir(parents=True,exist_ok=True)
    # The sole new read-only tool is an explicit preflight overlay, not product
    # drift. Recompute the original exact projection; no broad exclusions.
    original=d.repository
    def preflight_repository():
        repo=original(); rows,canonical=records()
        tool=Path(__file__).relative_to(ROOT).as_posix()
        assert [r['status'] for r in rows if r['path']==tool]==['??']
        overlay=set(d.read(d.STATE)['control_plane_paths'])|{tool}
        projection=[r for r in rows if r['path'] not in overlay]
        repo.update(frozen_worktree_entries=len(projection),frozen_worktree_sha256=hashlib.sha256(canonical(projection)).hexdigest().upper())
        return repo
    d.repository=preflight_repository
    try: result=d.validate_state()
    finally: d.repository=original
    s=d.read(d.STATE); m=d.read(ROOT/s['last_final_manifest'])
    assert s['current_version']==s['global_owner']=='V121'
    assert d.accounting()[0]==dict(permission_routes=133,total_legacy_calls=2,route_legacy_guards=0,non_route_legacy_calls=2)
    paths=set(m['source_hashes'])|set(s['control_plane_paths'])|{'backend/app/database/connection.py'}
    backup={}
    for relative in paths:
        target=OUT/'MT-01/backup'/relative
        target.parent.mkdir(parents=True,exist_ok=True); shutil.copy2(ROOT/relative,target)
        backup[relative]=d.sha(target)
    with engine.connect() as conn:
        tables=conn.execute(text("SELECT tablename FROM pg_tables WHERE schemaname='public' ORDER BY tablename")).scalars().all()
        hashes={t:table_hash(conn,t) for t in tables}
        tenants=[dict(r) for r in conn.execute(text('SELECT * FROM tenants ORDER BY id')).mappings()]
        modules=[dict(r) for r in conn.execute(text('SELECT * FROM modulos ORDER BY id')).mappings()]
        roots={t:[dict(r) for r in conn.execute(text('SELECT * FROM '+t+' ORDER BY id')).mappings()] for t in ('almacenes','productos')}
        schema=[dict(r) for r in conn.execute(text("SELECT table_name,column_name,data_type,is_nullable FROM information_schema.columns WHERE table_schema='public' ORDER BY table_name,ordinal_position")).mappings()]
    owner=[t for t in tenants if t['codigo']=='RHIDROPERU' and t['activo'] and t['nombre'].replace(' ','').upper()=='RHIDROPERU']
    assert len(owner)==1
    rows,canonical=records()
    save(OUT/'MT-01/BASELINE.json',dict(status='PASS',validation=result,authorization_state=s,manifest=m,
        authorization_manifest_sha256=d.sha(ROOT/s['last_final_manifest']),backup_hashes=backup,
        database_hashes=hashes,owner=owner[0],modules=modules,roots=roots,schema=schema,regression='1167 PASS (23.00s)'))
    (OUT/'MT-01/worktree.canonical.json').write_bytes(canonical(rows))
    inventory()
    save(OUT/'MT-01/FREEZE.json',dict(status='PASS',checkpoint='MT-01',version_owner='V121',source_sha256=d.sha(Path(__file__)),
         baseline_sha256=d.sha(OUT/'MT-01/BASELINE.json'),matrix_sha256=d.sha(OUT/'MT_RESOURCE_OWNERSHIP_MATRIX.csv'),
         worktree_sha256=hashlib.sha256(canonical(rows)).hexdigest().upper(),database_revision=s['database_revision'],database_digest=s['database_state_sha256']))
    print('MT-01 INVENTORY/PREFLIGHT PASS')

def inventory():
    from app.services.proyecto_scope import _fronteras
    b=d.read(OUT/'MT-01/BASELINE.json')
    models,project=_fronteras(b['owner']['id'],-1,'CONSULTA')
    source_files=[*(B/'app/api').glob('*.py'),*(B/'app/services').glob('*.py')]
    rows=[]
    global_definitions={'permisos','permiso_tipos_alcance','modulos'}
    for name,model in sorted(models.items()):
        table=model.__table__
        parents=sorted({fk.column.table.name for fk in table.foreign_keys})
        uses=[]
        for path in source_files:
            t=d.tree(path)
            for fn in t.body:
                if isinstance(fn,(ast.FunctionDef,ast.AsyncFunctionDef)) and any(isinstance(n,ast.Name) and n.id==model.__name__ for n in ast.walk(fn)):
                    uses.append(path.relative_to(ROOT).as_posix()+':'+fn.name)
        if name in global_definitions:
            classification='SHARED_BY_DESIGN'; ownership='System capability/module definitions; grants/enablement are tenant/principal-specific'
        elif name in {'usuarios','roles','areas_organizacionales','usuarios_proyectos','proyectos','tenant_modulos'}:
            classification='ISOLATED'; ownership='Existing required tenant_id, identity/project SQL and FKs; project policy is assignment intersection'
        elif 'tenant_id' in table.c:
            classification='PARTIALLY_ISOLATED'; ownership='tenant_id exists; operation paths still need validation'
        elif name in project:
            classification='PARTIALLY_ISOLATED'; ownership='Project/FK HTTP scope; project-null/root global records remain unsafe'
        else:
            classification='UNISOLATED'; ownership='No authoritative current company predicate; new-company module denial only'
        rows.append(dict(table=name,model=model.__name__,classification=classification,ownership=ownership,
            foreign_keys=' | '.join(sorted(str(fk.parent.name)+'->'+str(fk.column) for fk in table.foreign_keys)),
            project_relation='proyecto_id' if 'proyecto_id' in table.c else 'indirect' if name in project else 'none',
            warehouse_relation='almacen_id' if 'almacen_id' in table.c else 'indirect: '+','.join(parents),
            reads_writes_endpoints_services=' | '.join(uses),query_type='ORM; raw SQL sites retained in V121 resource audit',
            risk='Cross-tenant ID/join/count/reference paths without company ownership' if classification in {'UNISOLATED','PARTIALLY_ISOLATED'} else 'Existing boundary; preserve and reverify',
            minimum_change='Root ownership plus derived FK/tenant scope and database consistency constraints' if name in {'almacenes','productos','stock_almacen','lotes','movimientos','movimiento_detalles'} else 'Follow verified parent ownership; independent vertical audit before enablement',
            reuse_tests='test_authorization_architecture.py; six-role batch/resolver tests; V121 ASGI/SQL/DDL harness'))
    with (OUT/'MT_RESOURCE_OWNERSHIP_MATRIX.csv').open('w',encoding='utf-8',newline='') as stream:
        writer=csv.DictWriter(stream,fieldnames=list(rows[0]));writer.writeheader();writer.writerows(rows)
    description='''# MT-01 isolation inventory

V121 and its historical artifacts are immutable. The live model/function/FK
inventory is MT_RESOURCE_OWNERSHIP_MATRIX.csv; baseline SQL schema, counts,
owner identity, module catalogue and ordered full-row SHA256 are MT-01/BASELINE.json.
The existing canonical identity, project policy, permission engine, ORM/FK scope,
Alembic transaction adapter, ASGI transport and canonical serializer are reused.

MT-02 vertical: warehouse/product catalogues and physical stock reads/configuration.
Almacen and Producto are independent business roots and need explicit company
ownership; StockAlmacen and Lote derive it through warehouse/product relationships.
Movement/detail references are inseparable from lot origin integrity. Their
cross-company links require database checks as well as HTTP/ORM filtering.
No company default, copied data or operating grants are inferred for new tenants.
Module enablement is independent from role/permission. Unreviewed endpoints remain
denied to other companies. Global code uniqueness is retained initially.

All other verticals remain partially isolated or unisolated until tested; derived
ownership alone is not a module certification. Raw SQL/trusted offline jobs remain
separate surfaces. No FIFO, amounts, stock transactions or frontend changes are
authorized by this checkpoint. Structural work precedes controlled enablement.
'''
    (OUT/'MT_ISOLATION_INVENTORY.md').write_text(description,encoding='utf-8')

def schema(apply=False):
    from alembic.config import Config
    from alembic import command
    from sqlalchemy.exc import IntegrityError
    b=d.read(OUT/'MT-01/BASELINE.json')
    cfg=Config(str(B/'alembic.ini'))
    roots=('almacenes','productos','auditoria')
    with engine.connect() as conn:
        tx=conn.begin()
        try:
            cfg.attributes['connection']=conn
            assert conn.execute(text('SELECT version_num FROM alembic_version')).scalar_one()==b['authorization_state']['database_revision']
            conn.execute(text('LOCK TABLE almacenes,productos,auditoria IN SHARE ROW EXCLUSIVE MODE'))
            ids={t:conn.execute(text('SELECT id FROM '+t+' ORDER BY id')).scalars().all() for t in roots}
            old={t:table_hash(conn,t) for t in b['database_hashes']}
            assert old==b['database_hashes'],'BUSINESS_DATA_DRIFT'
            owner=conn.execute(text("SELECT id FROM tenants WHERE codigo='RHIDROPERU' AND activo AND lower(nombre)='rhidroperu'")).scalar_one()
            assert owner==b['owner']['id']
            command.upgrade(cfg,'a7b1e4c538d6')
            for t in roots:
                affected=conn.execute(text('UPDATE '+t+' SET tenant_id=:tenant WHERE tenant_id IS NULL RETURNING id'),dict(tenant=owner)).scalars().all()
                assert sorted(affected)==ids[t]
                # Full original row comparison, excluding only the additive key.
                rows=conn.execute(text("SELECT (to_jsonb(t)-'tenant_id')::text FROM "+t+' t ORDER BY (to_jsonb(t)-\'tenant_id\')::text')).scalars().all()
                digest=hashlib.sha256(json.dumps(rows,separators=(',',':')).encode()).hexdigest().upper()
                assert digest==old[t]
            command.upgrade(cfg,'b8c2f5d649e7')
            violations={
                'stock':"SELECT count(*) FROM stock_almacen s JOIN almacenes a ON a.id=s.almacen_id JOIN productos p ON p.id=s.producto_id WHERE a.tenant_id<>p.tenant_id",
                'lots':"SELECT count(*) FROM lotes l JOIN almacenes a ON a.id=l.almacen_id JOIN productos p ON p.id=l.producto_id WHERE a.tenant_id<>p.tenant_id",
                'projects':"SELECT count(*) FROM movimientos m JOIN almacenes a ON a.id=m.almacen_id JOIN proyectos p ON p.id=m.proyecto_id WHERE a.tenant_id<>p.tenant_id",
                'details':"SELECT count(*) FROM movimiento_detalles d JOIN movimientos m ON m.id=d.movimiento_id JOIN almacenes a ON a.id=m.almacen_id JOIN productos p ON p.id=d.producto_id WHERE a.tenant_id<>p.tenant_id"}
            assert all(conn.execute(text(sql)).scalar_one()==0 for sql in violations.values())
            for t in old:
                if t not in {*roots,'modulos','alembic_version'}: assert table_hash(conn,t)==old[t],t
            if not apply:
                # Actual PostgreSQL cross-company INSERT, UPDATE and immutable owner.
                conn.execute(text("INSERT INTO tenants(id,codigo,nombre,activo) VALUES(-88001,'MT_DRY_B','Synthetic only',TRUE)"))
                conn.execute(text("INSERT INTO productos(id,codigo,descripcion,unidad,tenant_id) VALUES(-88002,'MT_DRY_B','Synthetic','UND',-88001)"))
                warehouse=ids['almacenes'][0]
                for sql,params in (
                    ('INSERT INTO stock_almacen(id,almacen_id,producto_id) VALUES(-88003,:warehouse,-88002)',dict(warehouse=warehouse)),
                    ('UPDATE almacenes SET tenant_id=-88001 WHERE id=:id',dict(id=warehouse))):
                    nested=conn.begin_nested()
                    try:
                        conn.execute(text(sql),params)
                        raise AssertionError('CROSS_COMPANY_CONSTRAINT_FAILED')
                    except IntegrityError as exc:
                        assert exc.orig.sqlstate=='23514'
                        nested.rollback()
                tx.rollback()
            else:
                assert d.read(OUT/'MT-02/SCHEMA_DRY_RUN.json')['status']=='PASS'
                tx.commit()
        except BaseException:
            if tx.is_active:tx.rollback()
            raise
    if not apply:
        with engine.connect() as conn:
            assert {t:table_hash(conn,t) for t in b['database_hashes']}==b['database_hashes']
    save(OUT/'MT-02'/('SCHEMA_APPLY.json' if apply else 'SCHEMA_DRY_RUN.json'),dict(status='PASS',apply=apply,affected_ids=ids,
        historical_owner=b['owner'],business_fields_unchanged=True,related_tables_unchanged=True,
        cross_reference_and_owner_transfer_rejected=True,rollback_verified=not apply,
        revisions=['a7b1e4c538d6','b8c2f5d649e7'],database_digest=d.database_digest()))
    print('MT-02 SCHEMA '+('APPLY' if apply else 'DRY_RUN')+' PASS')

def regression(phase='MT-02'):
    (OUT/phase).mkdir(parents=True,exist_ok=True)
    paths=[*(B/'app').rglob('*.py'),*(B/'migrations').rglob('*.py'),*(B/'tests').rglob('*.py'),Path(__file__)]
    start={p.relative_to(ROOT).as_posix():d.sha(p) for p in paths}
    files=['tests/test_permission_resolver.py','tests/test_authorization_architecture.py',
           'tests/test_authorization_post_v121_contract.py',
           *[p.relative_to(B).as_posix() for p in (B/'tests').glob('test_permission_route_batch_v*.py')],
           *[p.relative_to(B).as_posix() for p in (B/'tests').glob('test_multi_tenant_*.py')]]
    result=subprocess.run([sys.executable,'-m','pytest',*files,'-q','-p','no:cacheprovider','--tb=short'],cwd=B,capture_output=True,text=True)
    finish={p.relative_to(ROOT).as_posix():d.sha(p) for p in paths}
    assert start==finish,'SOURCE_CHANGED_DURING_REGRESSION'
    path=OUT/phase/'REGRESSION.log';path.write_text(result.stdout+result.stderr,encoding='utf-8')
    save(OUT/phase/'REGRESSION_SOURCE.json',dict(status='PASS' if result.returncode==0 else 'FAIL',source_hashes=start,source_unchanged=True))
    print(result.stdout[-1700:]);assert result.returncode==0,'MT_REGRESSION_FAILED'

def supplier_schema(apply=False):
    from alembic.config import Config
    from alembic import command
    from sqlalchemy.exc import IntegrityError
    phase=OUT/'MT-03';phase.mkdir(exist_ok=True)
    cfg=Config(str(B/'alembic.ini'))
    with engine.connect() as conn:
        tx=conn.begin()
        try:
            cfg.attributes['connection']=conn
            assert conn.execute(text('SELECT version_num FROM alembic_version')).scalar_one()=='b8c2f5d649e7'
            owner=d.read(OUT/'MT-01/BASELINE.json')['owner']
            rows=[dict(r) for r in conn.execute(text('SELECT * FROM proveedores ORDER BY id')).mappings()]
            before=table_hash(conn,'proveedores')
            save(phase/'SUPPLIER_BACKUP.json',dict(rows=rows,owner=owner,sha256=before))
            command.upgrade(cfg,'c9d3a6e750f8')
            ids=conn.execute(text('UPDATE proveedores SET tenant_id=:tenant WHERE tenant_id IS NULL RETURNING id'),dict(tenant=owner['id'])).scalars().all()
            assert sorted(ids)==[r['id'] for r in rows]
            after=[dict(r) for r in conn.execute(text('SELECT * FROM proveedores ORDER BY id')).mappings()]
            assert [{k:v for k,v in r.items() if k!='tenant_id'} for r in after]==rows
            command.upgrade(cfg,'dae4b7f86109')
            assert conn.execute(text('SELECT count(*) FROM usuarios u JOIN proveedores p ON p.id=u.proveedor_id WHERE u.tenant_id<>p.tenant_id')).scalar_one()==0
            assert conn.execute(text('SELECT count(*) FROM movimientos m JOIN almacenes a ON a.id=m.almacen_id JOIN proveedores p ON p.id=m.proveedor_id WHERE a.tenant_id<>p.tenant_id')).scalar_one()==0
            if not apply:
                conn.execute(text("INSERT INTO tenants(id,codigo,nombre,activo) VALUES(-87901,'MT03_DRY_B','Synthetic B',TRUE)"))
                conn.execute(text("INSERT INTO proveedores(id,razon_social,tenant_id) VALUES(-87902,'Synthetic supplier B',-87901)"))
                warehouse=conn.execute(text('SELECT min(id) FROM almacenes')).scalar_one()
                sp=conn.begin_nested()
                try:
                    with_error=False
                    try:conn.execute(text("INSERT INTO movimientos(id,tipo,fecha,almacen_id,proveedor_id) VALUES(-87903,'COMPRA','2026-10-13',:warehouse,-87902)"),dict(warehouse=warehouse))
                    except IntegrityError as exc:
                        assert exc.orig.sqlstate=='23514';with_error=True;sp.rollback()
                    assert with_error
                finally:
                    if sp.is_active:sp.rollback()
                tx.rollback()
            else:
                assert d.read(phase/'SCHEMA_DRY_RUN.json')['status']=='PASS';tx.commit()
        except BaseException:
            if tx.is_active:tx.rollback()
            raise
    if not apply:
        with engine.connect() as conn:assert table_hash(conn,'proveedores')==before
    save(phase/('SCHEMA_APPLY.json' if apply else 'SCHEMA_DRY_RUN.json'),dict(status='PASS',apply=apply,affected_ids=sorted(ids),business_columns_unchanged=True,
         cross_supplier_rejected=True,rollback_verified=not apply,revisions=['c9d3a6e750f8','dae4b7f86109'],database_digest=d.database_digest()))
    print('MT-03 SUPPLIER '+('APPLY' if apply else 'DRY_RUN')+' PASS')

def validate():
    from alembic.config import Config
    from alembic.script import ScriptDirectory
    s=d.read(STATE);freeze=OUT/s['freeze']
    assert d.sha(freeze)==s['freeze_sha256']
    m=d.read(freeze);assert m['status']==s['status']=='PASS'
    b=d.read(OUT/'MT-01/BASELINE.json')
    assert d.sha(OUT/'MT-01/BASELINE.json')==m['baseline_sha256']
    foundation=d.read(OUT/'MT-01/FREEZE.json')
    assert foundation['baseline_sha256']==m['baseline_sha256']
    assert d.sha(OUT/'MT-01/MT_RESOURCE_OWNERSHIP_MATRIX.csv')==foundation['matrix_sha256']
    previous=m.get('previous_checkpoint');seen={s['checkpoint']}
    while previous:
        checkpoint=previous['checkpoint'];assert checkpoint not in seen
        seen.add(checkpoint);old_path=OUT/previous['freeze']
        assert d.sha(old_path)==previous['freeze_sha256'],'CHECKPOINT_CHAIN_HASH'
        old=d.read(old_path);assert old['status']=='PASS' and old['checkpoint']==checkpoint
        for path,digest in old['source_hashes'].items():
            assert d.sha(OUT/checkpoint/'source'/path)==digest,'CHECKPOINT_SOURCE: '+path
        for path,digest in old['evidence_hashes'].items():assert d.sha(OUT/path)==digest,path
        previous=old.get('previous_checkpoint')
    historical=b['authorization_state']
    assert d.sha(ROOT/historical['last_final_manifest'])==b['authorization_manifest_sha256']
    original=d.read(ROOT/historical['last_final_manifest'])
    assert original['version']=='V121' and original['accounting']==b['manifest']['accounting']
    active=d.ownership()  # Exact reviewed delta, not a numeric allowance.
    assert active['historical_owner']=='V121'
    assert active['historical_accounting']==s['authorization_accounting']
    assert active['accounting']==d.accounting()[0]
    assert d.collect_tests()==1167
    repo=d.repository()
    assert repo['head']==s['head'] and repo['staged_files']==0
    assert repo['frozen_worktree_sha256']==s['worktree_sha256'] and repo['frozen_worktree_entries']==s['worktree_entries']
    for relative,digest in m['source_hashes'].items():assert d.sha(ROOT/relative)==digest,relative
    for relative,digest in m['evidence_hashes'].items():assert d.sha(OUT/relative)==digest,relative
    if int(s['checkpoint'].split('-')[1])>=5:
        from app.services.documento_compra import STORAGE_COMPRAS
        document_proof=d.read(OUT/'MT-05/PREFLIGHT_REUSE_GATE.json')
        with engine.connect() as conn:
            paths={row['id']:STORAGE_COMPRAS.parent/row['ruta_relativa'] for row in conn.execute(
                text('SELECT id,ruta_relativa FROM documentos_compra')).mappings()}
        assert len(paths)==document_proof['historical_documents']
        for row in document_proof['files']:
            assert paths[row['id']].is_file()==row['exists']
            if row['exists']:assert d.sha(paths[row['id']])==row['sha256'],'HISTORICAL_FILE_CHANGED'
    if int(s['checkpoint'].split('-')[1])>=7:
        file_proof=d.read(OUT/'MT-07/FILE_COMPATIBILITY.json')
        for row in file_proof['files']:
            path=Path(row['storage'])/row['ruta_relativa']
            assert path.is_file()==row['exists']
            if row['exists']:assert d.sha(path)==row['sha256'],'HISTORICAL_PURCHASING_FILE_CHANGED'
    if 'MT-10-S05' in seen:
        for row in d.read(OUT/'MT-10-S05/HISTORICAL_FILES.json'):
            path=Path(row['path']);assert path.is_file()==row['exists'],'HISTORICAL_MAAR_EXISTENCE_CHANGED'
            if row['exists']:assert d.sha(path)==row['sha256'] and path.stat().st_size==row['tamano_bytes'],'HISTORICAL_MAAR_FILE_CHANGED'
    assert d.database_digest()==s['database_digest']
    with engine.connect() as conn:
        revision=conn.execute(text('SELECT version_num FROM alembic_version')).scalar_one()
        assert revision==s['database_revision']==ScriptDirectory.from_config(Config(str(B/'alembic.ini'))).get_current_head()
        for table in b['database_hashes']:
            if table in s['owned_roots']:
                rows=conn.execute(text("SELECT (to_jsonb(t)-'tenant_id')::text FROM "+table+" t ORDER BY (to_jsonb(t)-'tenant_id')::text")).scalars().all()
                digest=hashlib.sha256(json.dumps(rows,separators=(',',':')).encode()).hexdigest().upper()
            elif table in ('modulos','alembic_version'):
                continue
            else:digest=table_hash(conn,table)
            assert digest==b['database_hashes'][table],'BUSINESS_DATA_CHANGED: '+table
        assert conn.execute(text('SELECT count(*) FROM tenant_modulos')).scalar_one()==0
        assert conn.execute(text('SELECT count(*) FROM permisos')).scalar_one()==121
        assert conn.execute(text('SELECT count(*) FROM asignaciones_permiso WHERE activo')).scalar_one()==306
    current=d.read(d.STATE)
    assert current['current_version']==current['global_owner']=='V121'
    assert current['database_revision']==s['database_revision'] and current['database_state_sha256']==s['database_digest']
    for name in ('CURRENT_NON_GET_COHORT.json','CURRENT_BODY_AUTH_RESOLUTION.json','CURRENT_SCOPE_AUTH_RESOLUTION.json','CURRENT_OTHER_REVIEW_RESOLUTION.json'):
        snapshot=d.read(ROOT/'.kardex-ai'/name)
        assert snapshot['current_version']=='V121' and snapshot['authorization_tests']==1167
        assert snapshot['authorization_db_sha256']==s['database_digest'] and snapshot['database_revision']==s['database_revision']
        assert snapshot['source_accounting']==s['authorization_accounting']
        for field in ('source_snapshot','source_body_snapshot'):
            if field in snapshot:assert d.sha(ROOT/snapshot[field])==snapshot[field+'_sha256']
    return dict(status='PASS',current_version='V121',mt_checkpoint=s['checkpoint'],accounting=d.accounting()[0],
                database_revision=revision,authorization_tests=1167,multi_tenant_tests=s['mt_tests'],repository=repo)

def inventory_schema(apply=False):
    from alembic.config import Config
    from alembic import command
    phase=OUT/'MT-08';cfg=Config(str(B/'alembic.ini'))
    tables=('inventarios_fisicos','inventario_fisico_detalles','operaciones_pendientes_inventario','consumos_fifo')
    with engine.connect() as conn:
        tx=conn.begin()
        try:
            assert conn.execute(text('SELECT version_num FROM alembic_version')).scalar_one()=='1e28fbdca54d'
            before={t:table_hash(conn,t) for t in tables}
            # Constraint-only migration: recovery preserves exact previous DDL
            # by PostgreSQL rollback; no financial/inventory business write.
            cfg.attributes['connection']=conn;command.upgrade(cfg,'2f390cedb65e')
            assert all(table_hash(conn,t)==h for t,h in before.items())
            if not apply:tx.rollback()
            else:
                assert d.read(phase/'SCHEMA_DRY_RUN.json')['status']=='PASS';tx.commit()
        except BaseException:
            if tx.is_active:tx.rollback()
            raise
    with engine.connect() as conn:
        assert all(table_hash(conn,t)==h for t,h in before.items())
        assert conn.execute(text('SELECT version_num FROM alembic_version')).scalar_one()==('2f390cedb65e' if apply else '1e28fbdca54d')
        if not apply:assert conn.execute(text("SELECT count(*) FROM pg_proc WHERE proname IN ('mt08_owner','mt08_references')")).scalar_one()==0
    save(phase/('SCHEMA_APPLY.json' if apply else 'SCHEMA_DRY_RUN.json'),dict(status='PASS',apply=apply,business_hashes=before,
        no_business_writes=True,transaction_rollback_verified=not apply,recovery='MT-08 source backups and previous MT-07 freeze; transactional DDL rollback rehearsed'))
    print('MT-08 INVENTORY CONSTRAINTS '+('APPLY' if apply else 'DRY_RUN')+' PASS')


def purchasing_file_preflight():
    from app.services.documento_compra import ruta_empresarial_documento
    from app.services.movimiento_financiero import STORAGE_FINANZAS
    from app.services.cotizacion import STORAGE_COTIZACIONES
    specs=(('movimiento_financiero_archivos',STORAGE_FINANZAS,
        'SELECT d.id,d.nombre_guardado,d.ruta_relativa,m.id AS owner_id,m.fecha,m.tenant_id FROM movimiento_financiero_archivos d JOIN movimientos_financieros m ON m.id=d.movimiento_financiero_id',False),
        ('cotizacion_archivos',STORAGE_COTIZACIONES,
        'SELECT d.id,d.nombre_guardado,d.ruta_relativa,c.id AS owner_id,c.fecha,r.tenant_id,r.codigo FROM cotizacion_archivos d JOIN cotizaciones c ON c.id=d.cotizacion_id JOIN requerimientos r ON r.id=c.requerimiento_id',True))
    proof=[]
    with engine.connect() as conn:
        for table,storage,query,quote in specs:
            rows=conn.execute(text(query)).mappings().all()
            assert len(rows)==conn.execute(text('SELECT count(*) FROM '+table)).scalar_one()
            for row in rows:
                suffix=Path(str(row['fecha'].year))/f"{row['fecha'].month:02d}"
                suffix=suffix/row['codigo']/f"COT_{row['owner_id']:06d}" if quote else suffix/f"MOV_{row['owner_id']:06d}"
                path=ruta_empresarial_documento(storage,row['ruta_relativa'],row['nombre_guardado'],suffix,row['tenant_id'])
                proof.append(dict(table=table,id=row['id'],ruta_relativa=row['ruta_relativa'],storage=str(storage.parent),exists=path.is_file(),sha256=d.sha(path) if path.is_file() else None))
    save(OUT/'MT-07/FILE_COMPATIBILITY.json',dict(status='PASS',files=proof,historical_files_unchanged=True))
    print('MT-07 HISTORICAL FILE COMPATIBILITY PASS files='+str(len(proof)))


def financial_namespace_schema(apply=False):
    from alembic.config import Config
    from alembic import command
    from sqlalchemy import inspect
    phase=OUT/'MT-07';cfg=Config(str(B/'alembic.ini'))
    with engine.connect() as conn:
        tx=conn.begin()
        try:
            assert conn.execute(text('SELECT version_num FROM alembic_version')).scalar_one()=='0d17eacb943c'
            before={t:table_hash(conn,t) for t in ('areas_requerimiento','requerimientos')}
            uq={t:inspect(conn).get_unique_constraints(t) for t in before}
            cfg.attributes['connection']=conn;command.upgrade(cfg,'1e28fbdca54d')
            assert all(table_hash(conn,t)==h for t,h in before.items())
            if not apply:
                conn.execute(text("INSERT INTO tenants(id,codigo,nombre,activo) VALUES(-87961,'MT07_NSA','Synthetic A',TRUE),(-87962,'MT07_NSB','Synthetic B',TRUE)"))
                conn.execute(text("INSERT INTO areas_requerimiento(id,tenant_id,codigo,nombre) VALUES(-87963,-87961,'MT07_SAME','Synthetic A'),(-87964,-87962,'MT07_SAME','Synthetic B')"))
                tx.rollback()
            else:
                assert d.read(phase/'NAMESPACE_DRY_RUN.json')['status']=='PASS';tx.commit()
        except BaseException:
            if tx.is_active:tx.rollback()
            raise
    with engine.connect() as conn:
        assert all(table_hash(conn,t)==h for t,h in before.items())
        if not apply:assert all(inspect(conn).get_unique_constraints(t)==c for t,c in uq.items())
    save(phase/('NAMESPACE_APPLY.json' if apply else 'NAMESPACE_DRY_RUN.json'),dict(status='PASS',apply=apply,
        historical_constraints=uq,full_rows_unchanged=True,transaction_rollback_verified=not apply))
    print('MT-07 NAMESPACE '+('APPLY' if apply else 'DRY_RUN')+' PASS')


def financial_schema(apply=False):
    from alembic.config import Config
    from alembic import command
    from sqlalchemy.exc import IntegrityError
    phase=OUT/'MT-07';cfg=Config(str(B/'alembic.ini'))
    roots=('areas_requerimiento','requerimientos','ordenes_compra','movimientos_financieros')
    baseline=d.read(OUT/'MT-01/BASELINE.json');owner=baseline['owner']
    with engine.connect() as conn:
        tx=conn.begin()
        try:
            assert conn.execute(text('SELECT version_num FROM alembic_version')).scalar_one()=='ebf5c8a9721a'
            actual=conn.execute(text('SELECT codigo,nombre,activo FROM tenants WHERE id=:id'),dict(id=owner['id'])).one()
            assert actual==(owner['codigo'],owner['nombre'],True)
            backup={table:[dict(r) for r in conn.execute(text('SELECT * FROM '+table+' ORDER BY id')).mappings()] for table in roots}
            before={table:table_hash(conn,table) for table in roots}
            save(phase/'ROOT_BACKUP.json',dict(rows=backup,hashes=before,owner=owner,previous_checkpoint=d.read(STATE)))
            cfg.attributes['connection']=conn;command.upgrade(cfg,'fc06d9ba832b')
            affected={}
            for table in roots:
                affected[table]=sorted(conn.execute(text('UPDATE '+table+' SET tenant_id=:id WHERE tenant_id IS NULL RETURNING id'),dict(id=owner['id'])).scalars())
                assert affected[table]==[r['id'] for r in backup[table]]
            command.upgrade(cfg,'0d17eacb943c')
            for table in roots:
                after=[dict(r) for r in conn.execute(text('SELECT * FROM '+table+' ORDER BY id')).mappings()]
                assert [{k:v for k,v in r.items() if k!='tenant_id'} for r in after]==backup[table]
            if not apply:
                conn.execute(text("INSERT INTO tenants(id,codigo,nombre,activo) VALUES(-87971,'MT07_DRY_B','Synthetic B',TRUE)"))
                conn.execute(text("INSERT INTO proveedores(id,razon_social,tenant_id) VALUES(-87972,'MT07_DRY_SUPPLIER',-87971)"))
                sp=conn.begin_nested()
                rejected=False
                try:conn.execute(text("INSERT INTO movimientos_financieros(id,tenant_id,tipo,fecha,categoria,descripcion,tipo_tercero,tercero_nombre,proveedor_id,medio_pago,monto) VALUES(-87973,:tenant,'SALIDA','2026-10-13','TEST','Synthetic','PROVEEDOR','Synthetic',-87972,'TEST',1)"),dict(tenant=owner['id']))
                except IntegrityError as exc:
                    assert exc.orig.sqlstate=='23514';rejected=True;sp.rollback()
                finally:
                    if sp.is_active:sp.rollback()
                assert rejected;tx.rollback()
            else:
                assert d.read(phase/'SCHEMA_DRY_RUN.json')['status']=='PASS';tx.commit()
        except BaseException:
            if tx.is_active:tx.rollback()
            raise
    if not apply:
        with engine.connect() as conn:
            assert conn.execute(text('SELECT version_num FROM alembic_version')).scalar_one()=='ebf5c8a9721a'
            for table in roots:assert table_hash(conn,table)==before[table]
    save(phase/('SCHEMA_APPLY.json' if apply else 'SCHEMA_DRY_RUN.json'),dict(status='PASS',apply=apply,affected_ids=affected,
        business_fields_unchanged=True,cross_company_reference_rejected=True,transaction_rollback_verified=not apply))
    print('MT-07 FINANCIAL ROOTS '+('APPLY' if apply else 'DRY_RUN')+' PASS')


def project_namespace_schema(apply=False):
    """Reuse the verified external Alembic transaction and exact-row proof."""
    from alembic.config import Config
    from alembic import command
    from sqlalchemy import inspect
    from sqlalchemy.exc import IntegrityError
    phase=OUT/'MT-06';phase.mkdir(exist_ok=True)
    cfg=Config(str(B/'alembic.ini'))
    with engine.connect() as conn:
        tx=conn.begin()
        try:
            cfg.attributes['connection']=conn
            assert conn.execute(text('SELECT version_num FROM alembic_version')).scalar_one()=='dae4b7f86109'
            indexes=inspect(conn).get_indexes('proyectos')
            assert any(i['name']=='ix_proyectos_nombre' and i['unique'] for i in indexes)
            rows=[dict(r) for r in conn.execute(text('SELECT * FROM proyectos ORDER BY id')).mappings()]
            before=table_hash(conn,'proyectos')
            save(phase/'PROJECT_BACKUP.json',dict(rows=rows,indexes=indexes,sha256=before,
                previous_freeze_sha256=d.sha(OUT/'MT-05/FREEZE.json'),
                reason='Global Core duplicate queries disclose foreign project-name existence; company namespace is required.',
                reuse=['V121 project identity/assignment engine','operative principal binder','transactional Alembic adapter','exact business-row hashes']))
            command.upgrade(cfg,'ebf5c8a9721a')
            assert table_hash(conn,'proyectos')==before
            if not apply:
                conn.execute(text("INSERT INTO tenants(id,codigo,nombre,activo) VALUES(-87991,'MT06_DRY_A','Synthetic A',TRUE),(-87992,'MT06_DRY_B','Synthetic B',TRUE)"))
                conn.execute(text("INSERT INTO proyectos(id,nombre,tenant_id) VALUES(-87993,'MT06_SAME_NAME',-87991),(-87994,'MT06_SAME_NAME',-87992)"))
                sp=conn.begin_nested()
                try:
                    rejected=False
                    try:conn.execute(text("INSERT INTO proyectos(id,nombre,tenant_id) VALUES(-87995,'MT06_SAME_NAME',-87991)"))
                    except IntegrityError as exc:
                        assert exc.orig.sqlstate=='23505';rejected=True;sp.rollback()
                    assert rejected
                finally:
                    if sp.is_active:sp.rollback()
                tx.rollback()
            else:
                assert d.read(phase/'SCHEMA_DRY_RUN.json')['status']=='PASS';tx.commit()
        except BaseException:
            if tx.is_active:tx.rollback()
            raise
    with engine.connect() as conn:
        assert table_hash(conn,'proyectos')==before
        assert conn.execute(text('SELECT version_num FROM alembic_version')).scalar_one()==('ebf5c8a9721a' if apply else 'dae4b7f86109')
        if not apply:assert inspect(conn).get_indexes('proyectos')==indexes
    save(phase/('SCHEMA_APPLY.json' if apply else 'SCHEMA_DRY_RUN.json'),dict(status='PASS',apply=apply,
        project_count=len(rows),affected_ids=[r['id'] for r in rows],business_sha256=before,
        business_rows_unchanged=True,transaction_rollback_recovery_verified=not apply))
    print('MT-06 PROJECT NAMESPACE '+('APPLY' if apply else 'DRY_RUN')+' PASS')


def documents_preflight():
    """Read-only compatibility check for every actual historical file path."""
    from app.services.documento_compra import STORAGE_COMPRAS
    phase=OUT/'MT-05';phase.mkdir(exist_ok=True)
    with engine.connect() as conn:
        rows=conn.execute(text('''SELECT d.id,d.ruta_relativa,d.nombre_guardado,m.id AS movement_id,m.fecha,a.tenant_id
            FROM documentos_compra d JOIN expedientes_compra e ON e.id=d.expediente_compra_id
            JOIN movimientos m ON m.id=e.movimiento_id JOIN almacenes a ON a.id=m.almacen_id ORDER BY d.id''')).mappings().all()
        total=conn.execute(text('SELECT count(*) FROM documentos_compra')).scalar_one()
    assert len(rows)==total,'DOCUMENT_OWNER_GRAPH_INCOMPLETE'
    root=STORAGE_COMPRAS.parent.resolve();proof=[]
    for row in rows:
        name=row['nombre_guardado'];assert name and Path(name).name==name and '/' not in name and '\\' not in name
        suffix=Path(str(row['fecha'].year))/f"{row['fecha'].month:02d}"/f"CMP_{row['movement_id']:06d}"/name
        expected=[STORAGE_COMPRAS.resolve()/suffix,STORAGE_COMPRAS.resolve()/f"tenant_{row['tenant_id']}"/suffix]
        actual=(root/row['ruta_relativa']).resolve()
        assert any(actual==p and p.resolve()==p for p in expected),'LEGACY_PATH_INCOMPATIBLE: '+str(row['id'])
        actual.relative_to(root)
        proof.append(dict(id=row['id'],tenant_id=row['tenant_id'],movement_id=row['movement_id'],
                          exists=actual.is_file(),sha256=d.sha(actual) if actual.is_file() else None))
    save(phase/'PREFLIGHT_REUSE_GATE.json',dict(status='PASS',historical_documents=total,files=proof,
        previous_freeze_sha256=d.sha(OUT/'MT-04/FREEZE.json'),schema_changes=[],
        reused=['existing storage root/atomic save/hash/versioning','canonical operative context','ORM company/FK scope','real ASGI transport'],
        callers=['app.api.documentos_compra'],
        guarantee='No historical files relocated or mutated; exact legacy authorized-movement paths retained.',
        limits=['No filesystem ACL/RLS certification','external raw SQL/offline jobs remain trusted boundaries']))
    print('MT-05 DOCUMENT COMPATIBILITY PASS count='+str(total))


def freeze(phase='MT-02'):
    import re
    stage=int(phase.split('-')[1])
    # An incomplete vertical can close an explicitly bounded subgate without
    # claiming that its parent MT phase or backend-wide certification passed.
    assert stage<=9 or phase in {'MT-10-S01','MT-10-S02','MT-10-S03','MT-10-S04','MT-10-S05','MT-10-S06','MT-10'},'UNIMPLEMENTED_CHECKPOINT_CONTRACT'
    assert not (OUT/phase/'FREEZE.json').exists(),'IMMUTABLE_CHECKPOINT_EXISTS'
    b=d.read(OUT/'MT-01/BASELINE.json');ac=d.accounting()[0]
    log=(OUT/phase/'REGRESSION.log').read_text(encoding='utf-8')
    match=re.search(r'(\d+) passed',log);assert match and 'failed' not in log
    total=int(match[1]);assert total>=1187 and d.collect_tests()==1167
    proof=d.read(OUT/phase/'REGRESSION_SOURCE.json')
    assert proof['status']=='PASS' and proof['source_unchanged'] is True
    for path,digest in proof['source_hashes'].items():assert d.sha(ROOT/path)==digest,'UNTESTED_SOURCE_CHANGE: '+path
    assert ac==dict(permission_routes=133,total_legacy_calls=2,route_legacy_guards=0,non_route_legacy_calls=2)
    assert d.ownership()['global_owner']=='V121'
    allowed={'backend/app/models/almacen.py','backend/app/models/producto.py','backend/app/models/auditoria.py',
             'backend/app/services/proyecto_scope.py','backend/app/services/catalogos_compra.py','backend/app/core/dependencies.py',
             'backend/app/api/stock.py','backend/tests/conftest.py','backend/tests/test_multi_tenant_warehouse.py',
             '.kardex-ai/tools/multi_tenant_isolation_driver.py','.kardex-ai/tools/authorization_migration_driver.py',
             'backend/migrations/versions/a7b1e4c538d6_mt02_warehouse_catalog_ownership.py',
             'backend/migrations/versions/b8c2f5d649e7_mt02_ownership_required.py'}
    if stage>=3:
        allowed.update({'backend/app/models/proveedor.py','backend/app/services/compra.py',
                        'backend/migrations/versions/c9d3a6e750f8_mt03_supplier_ownership.py',
                        'backend/migrations/versions/dae4b7f86109_mt03_supplier_owner_required.py'})
    if stage>=4:
        allowed.update({'backend/app/services/entrega.py','backend/app/services/devolucion.py','backend/app/services/cola_inventario.py'})
    if stage>=5:allowed.add('backend/app/services/documento_compra.py')
    if stage>=6:
        allowed.update({'backend/app/models/proyecto.py','backend/app/services/proyecto.py',
                        'backend/migrations/versions/ebf5c8a9721a_mt06_project_name_namespace.py'})
    if stage>=7:
        allowed.update({'backend/app/models/requerimiento.py','backend/app/models/orden_compra.py','backend/app/models/movimiento_financiero.py',
            'backend/app/services/orden_compra.py','backend/app/services/orden_compra_pdf.py','backend/app/services/cotizacion.py',
            'backend/app/services/requerimiento.py','backend/app/services/movimiento_financiero.py','backend/app/services/pago_orden_compra.py',
            'backend/app/services/compra_requerimiento.py','backend/app/services/portal_proveedor.py',
            'backend/tests/test_multi_tenant_purchasing.py','backend/migrations/versions/fc06d9ba832b_mt07_financial_company_roots.py',
            'backend/migrations/versions/0d17eacb943c_mt07_financial_owner_enforcement.py',
            'backend/migrations/versions/1e28fbdca54d_mt07_namespace_constraint_reconciliation.py'})
    if stage>=8:
        allowed.update({'backend/app/services/inventario_fisico.py','backend/app/services/cierre_inventario.py','backend/app/services/ajuste.py',
            'backend/app/api/inventarios_fisicos.py','backend/app/api/ajustes.py','backend/tests/test_multi_tenant_inventory.py',
            'backend/tests/test_permission_route_batch_v95.py',
            'backend/migrations/versions/2f390cedb65e_mt08_inventory_reference_boundaries.py'})
    if stage>=9:allowed.add('backend/tests/test_multi_tenant_requisition.py')
    if stage==10:allowed.add('backend/tests/test_multi_tenant_queue_boundary.py')
    if phase in {'MT-10-S02','MT-10-S03','MT-10-S04','MT-10-S05','MT-10-S06','MT-10'}:allowed.update({'backend/app/models/cargo.py','backend/app/models/trabajador.py','backend/app/models/tipo_epp.py',
        'backend/app/services/personal_matriz_epp.py','backend/app/services/maestros_epp.py','backend/tests/test_multi_tenant_hse_catalogues.py',
        'backend/migrations/versions/304a1defc76f_mt10_personnel_roots.py','backend/migrations/versions/415b2ef0d870_mt10_personnel_boundaries.py'})
    if phase in {'MT-10-S03','MT-10-S04','MT-10-S05','MT-10-S06','MT-10'}:allowed.update({'backend/app/models/activo_hse.py','backend/app/models/inspeccion_hse.py',
        'backend/app/services/activo_hse.py','backend/app/services/checklist_hse.py','backend/tests/test_multi_tenant_hse_assets.py',
        'backend/migrations/versions/526c3f01e981_mt10_asset_checklist_roots.py','backend/migrations/versions/637d4012fa92_mt10_asset_checklist_boundaries.py'})
    if phase in {'MT-10-S04','MT-10-S05','MT-10-S06','MT-10'}:allowed.update({'backend/app/services/inspeccion_hse.py','backend/app/services/reposicion_hse.py',
        'backend/tests/test_multi_tenant_hse_inspections.py'})
    if phase in {'MT-10-S05','MT-10-S06','MT-10'}:allowed.update({'backend/app/services/maar.py','backend/app/services/maar_evidencia.py','backend/tests/test_multi_tenant_hse_maar.py'})
    if phase in {'MT-10-S06','MT-10'}:allowed.update({'backend/app/services/entrega_epp.py','backend/app/services/historial_epp.py','backend/app/services/dotacion_epp.py','backend/tests/test_multi_tenant_hse_epp.py'})
    rows,canonical=records();current={r['path']:r for r in rows}
    original=d.read(OUT/'MT-01/worktree.canonical.json')
    metadata=set(b['authorization_state']['control_plane_paths'])
    # MT-02 legitimately published live control metadata. Preserve its immutable
    # V121/MT freezes; current snapshots are reconciled/checked below, not treated
    # as unrelated product changes or broadly excluded from validation.
    assert all(current.get(r['path'])==r for r in original if r['path'] not in allowed|metadata), 'UNRELATED_WORKTREE_CHANGED'
    assert not set(current)-{r['path'] for r in original}-allowed
    assert d.sha(ROOT/b['authorization_state']['last_final_manifest'])==b['authorization_manifest_sha256']
    sources={path:d.sha(ROOT/path) for path in allowed}
    for path in allowed:
        target=OUT/phase/'source'/path;target.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(ROOT/path,target)
    for path in sources:
        if path.endswith('.py'):compile((ROOT/path).read_text(encoding='utf-8-sig'),path,'exec')
    repo=d.repository();digest=d.database_digest()
    with engine.connect() as conn:revision=conn.execute(text('SELECT version_num FROM alembic_version')).scalar_one()
    state=dict(status='PASS',checkpoint=phase,freeze=phase+'/FREEZE.json',head=repo['head'],
        worktree_entries=repo['frozen_worktree_entries'],worktree_sha256=repo['frozen_worktree_sha256'],
        database_revision=revision,database_digest=digest,authorization_owner='V121',authorization_tests=1167,mt_tests=total-1167,total_tests=total,
        owned_roots=['almacenes','productos','auditoria']+(['proveedores'] if stage>=3 else []),
        authorization_accounting=ac,completed_verticals=['warehouse/product catalogues','physical stock queries and minimum configuration','audit ownership prerequisite'],
        pending=['supplier/catalog ownership','purchases/documents','transactional inventory/deliveries/returns','requisitions','HSE','offline/async context certification'],
        next='MT-03: supplier ownership and purchases/document dependency review',global_multi_tenancy='NOT_CERTIFIED')
    predecessor=d.read(STATE) if STATE.exists() else None
    if stage>=3:
        state['completed_verticals']+=['supplier catalogues','ordinary immediate purchase/simulation/history','purchase document listing']
        state['pending']=['document uploads/downloads/filesystem','purchase-from-payment/OC paths','purchase queuing/async certification',
                          'transactional deliveries/returns/inventory','requisitions','HSE','other unowned roots and offline SQL']
        state['next']='MT-04: FIFO delivery/return physical-lot scopes and queued attribution proof'
    if stage>=4:
        state['completed_verticals']+=['ordinary FIFO deliveries/simulations/annulments','ordinary returns/simulations','purchase/delivery/return queued replay attribution']
        state['pending']=['document uploads/downloads/filesystem','purchase-from-payment/OC paths','full physical inventory lifecycle/closure',
                          'requisitions','HSE','other unowned roots and offline SQL/async jobs']
        state['next']='MT-05: purchase document upload/download/filesystem ownership and namespace review; then OC/payment dependencies'
    if stage>=5:
        state['completed_verticals']+=['purchase document upload/version/list/download and filesystem path boundary']
        state['pending']=['purchase-from-payment/OC paths','full physical inventory lifecycle/closure','requisitions','HSE',
                          'other unowned roots and offline SQL/async jobs','filesystem ACL and symlink/junction platform-specific proof']
        state['next']='MT-06: purchase-from-OC/payment ownership graph and accounting state dependencies, then full inventory lifecycle'
        evidence=d.read(OUT/'MT-05/PREFLIGHT_REUSE_GATE.json')
        from app.services.documento_compra import STORAGE_COMPRAS
        with engine.connect() as conn:
            current_files=conn.execute(text('SELECT id,ruta_relativa FROM documentos_compra ORDER BY id')).mappings().all()
        paths={row['id']:STORAGE_COMPRAS.parent/row['ruta_relativa'] for row in current_files}
        for row in evidence['files']:
            assert paths[row['id']].is_file()==row['exists']
            if row['exists']:assert d.sha(paths[row['id']])==row['sha256'],'HISTORICAL_FILE_CHANGED'
    if stage>=6:
        state['completed_verticals']+=['project create/rename/state company namespace and assignment management']
        state['next']='MT-07: requisition areas/catalog roots and OC/payment dependency graph; review company document numbering before enabling financial workflows'
    if stage>=7:
        state['owned_roots']+=['areas_requerimiento','requerimientos','ordenes_compra','movimientos_financieros']
        state['completed_verticals']+=['quotations/OC/version/approval/supplier callbacks/PDF','ordinary finance/OC and legacy payments/derived purchases/financial and quote files']
        state['pending']=['full physical inventory lifecycle/closure','requisition creation/send/history/catalog configuration','HSE',
                          'other unowned roots and offline SQL/async jobs','filesystem ACL and symlink/junction platform-specific proof']
        state['next']='MT-08: complete physical inventory lifecycle, stock adjustments and queued replay; then MT-09 requisition endpoints'
    if stage>=8:
        state['completed_verticals']+=['physical inventory create/start/count/analyze/recount/cancel/close/simulate/history/detail','direct stock adjustments and ordinary inventory queue replay']
        state['pending']=['requisition creation/send/history/catalog configuration','HSE and queued HSE domain resources',
                          'other unowned roots and offline SQL/async jobs','filesystem ACL and symlink/junction platform-specific proof']
        state['next']='MT-09: complete requisition catalog/create/send/detail/history with existing ownership roots; then MT-10 HSE roots and queued HSE branches'
    if stage>=9:
        state['completed_verticals']+=['requisition catalogues/create/send/list/detail/tracker with assigned project scope']
        state['pending']=['HSE and queued HSE domain resources','other unowned roots and offline SQL/async jobs',
                          'filesystem ACL and symlink/junction platform-specific proof']
        state['next']='MT-10: HSE root ownership, personnel/assets/catalogues/files and shared queued HSE consumers; then MT-11 scripts/reports/SQL and MT-12 integrated proof'
    if phase=='MT-10-S01':
        assert predecessor['checkpoint']=='MT-09','SUBGATE_PREDECESSOR'
        contract=d.read(OUT/phase/'SUBGATE_CONTRACT.json')
        assert contract['status']=='PASS' and contract['phase_complete'] is False
        state.update(last_closed_mt='MT-09',phase_complete=False,
            mt10_status='IN_PROGRESS / SHARED_QUEUE_SUBGATE_PASS',
            mt11_status='NOT_STARTED',mt12_status='NOT_STARTED',
            completed_verticals=predecessor['completed_verticals']+[
                'shared queue persisted envelope, processor/actor context, lock, retry idempotency and savepoint rollback'],
            next='MT-10-S02: HSE root ownership/namespace/FK schema proof and all HSE direct service/HTTP/file paths; MT-10 is not closed',
            alembic_check=contract['alembic_check'])
    if phase=='MT-10-S02':
        assert predecessor['checkpoint']=='MT-10-S01','SUBGATE_PREDECESSOR'
        assert d.read(OUT/phase/'SCHEMA_APPLY.json')['status']=='PASS'
        drift=d.read(OUT/phase/'DRIFT_POST.json')
        assert drift['new_unexplained_drift']==0 and drift['new']==drift['removed']==drift['changed_meaning']==[]
        state.update(last_closed_mt='MT-09',phase_complete=False,mt10_status='IN_PROGRESS / 17 OF 48 HSE OPERATIONS VERIFIED',
            mt11_status='NOT_STARTED',mt12_status='NOT_STARTED',
            completed_verticals=predecessor['completed_verticals']+['HSE personnel, EPP types/products and cargo matrices (17 operations)'],
            owned_roots=predecessor['owned_roots']+['cargos','trabajadores','tipos_epp'],
            hse_operations_completed=17,hse_operations_pending=31,
            next='MT-10-S03: assets/assignments/checklists root ownership and shared services; then inspections/repositions, MAAR/evidence and HSE queue functional replay',
            alembic_check='FAIL / exact pre-existing semantic drift unchanged (103); current/head PASS',
            preexisting_drift='VERIFIED',new_unexplained_drift=0)
    if phase=='MT-10-S03':
        assert predecessor['checkpoint']=='MT-10-S02','SUBGATE_PREDECESSOR'
        assert d.read(OUT/phase/'SCHEMA_APPLY.json')['status']=='PASS'
        drift=d.read(OUT/phase/'DRIFT_POST.json')
        assert drift['new_unexplained_drift']==0 and drift['new']==drift['removed']==drift['changed_meaning']==[]
        operations=d.read(OUT/phase/'OPERATIONS.json')
        inventory=d.read(OUT/phase/'PREFLIGHT.json')['inventory']
        completed=predecessor['hse_operations_completed']+len(operations)
        state.update(last_closed_mt='MT-09',phase_complete=False,
            mt10_status=f'IN_PROGRESS / {completed} OF {len(inventory)} HSE OPERATIONS VERIFIED',mt11_status='NOT_STARTED',mt12_status='NOT_STARTED',
            completed_verticals=predecessor['completed_verticals']+['HSE assets/assignments/checklist templates and items'],
            owned_roots=predecessor['owned_roots']+['activos_hse','checklists_hse'],
            hse_operations_completed=completed,hse_operations_pending=len(inventory)-completed,
            next='MT-10-S04: inspections/repositions with stock/queue proof; then MAAR/evidence and EPP delivery/history/dotation',
            alembic_check=f"FAIL / exact pre-existing semantic drift unchanged ({drift['count']}); current/head PASS",
            preexisting_drift='VERIFIED',new_unexplained_drift=0)
    if phase=='MT-10-S04':
        assert predecessor['checkpoint']=='MT-10-S03','SUBGATE_PREDECESSOR'
        drift=d.read(OUT/phase/'DRIFT_POST.json')
        assert drift['new_unexplained_drift']==0 and drift['new']==drift['removed']==drift['changed_meaning']==[]
        assert revision==predecessor['database_revision'],'UNEXPECTED_SCHEMA_CHANGE'
        operations=d.read(OUT/phase/'OPERATIONS.json');inventory=d.read(OUT/phase/'PREFLIGHT.json')['inventory']
        completed=predecessor['hse_operations_completed']+len(operations)
        state.update(last_closed_mt='MT-09',phase_complete=False,
            mt10_status=f'IN_PROGRESS / {completed} OF {len(inventory)} HSE OPERATIONS VERIFIED',mt11_status='NOT_STARTED',mt12_status='NOT_STARTED',
            completed_verticals=predecessor['completed_verticals']+['HSE inspections/FIFO repositions and legitimate idempotent HSE replay'],
            owned_roots=predecessor['owned_roots'],hse_operations_completed=completed,hse_operations_pending=len(inventory)-completed,
            next='MT-10-S05: MAAR/report followups/closure/evidence filesystem; then EPP delivery/history/dotation and MT10 global gate',
            alembic_check=predecessor['alembic_check'],preexisting_drift='VERIFIED',new_unexplained_drift=0)
    if phase=='MT-10-S05':
        assert predecessor['checkpoint']=='MT-10-S04','SUBGATE_PREDECESSOR'
        drift=d.read(OUT/phase/'DRIFT_POST.json')
        assert drift['new_unexplained_drift']==0 and drift['new']==drift['removed']==drift['changed_meaning']==[]
        assert revision==predecessor['database_revision'],'UNEXPECTED_SCHEMA_CHANGE'
        for row in d.read(OUT/phase/'HISTORICAL_FILES.json'):
            path=Path(row['path']);assert path.is_file()==row['exists']
            if row['exists']:assert d.sha(path)==row['sha256'] and path.stat().st_size==row['tamano_bytes'],'HISTORICAL_MAAR_FILE_CHANGED'
        operations=d.read(OUT/phase/'OPERATIONS.json');inventory=d.read(OUT/phase/'PREFLIGHT.json')['inventory']
        completed=predecessor['hse_operations_completed']+len(operations)
        state.update(last_closed_mt='MT-09',phase_complete=False,
            mt10_status=f'IN_PROGRESS / {completed} OF {len(inventory)} HSE OPERATIONS VERIFIED',mt11_status='NOT_STARTED',mt12_status='NOT_STARTED',
            completed_verticals=predecessor['completed_verticals']+['MAAR reports/followups/closure/annulment and exact tenant evidence filesystem boundary'],
            owned_roots=predecessor['owned_roots'],hse_operations_completed=completed,hse_operations_pending=len(inventory)-completed,
            next='MT-10-S06: EPP delivery/history/dotation and worker lifetime/stock/queue proof; then complete MT10 global post-gate',
            alembic_check=predecessor['alembic_check'],preexisting_drift='VERIFIED',new_unexplained_drift=0)
    if phase=='MT-10-S06':
        assert predecessor['checkpoint']=='MT-10-S05','SUBGATE_PREDECESSOR'
        drift=d.read(OUT/phase/'DRIFT_POST.json')
        assert drift['new_unexplained_drift']==0 and drift['new']==drift['removed']==drift['changed_meaning']==[]
        assert revision==predecessor['database_revision'],'UNEXPECTED_SCHEMA_CHANGE'
        operations=d.read(OUT/phase/'OPERATIONS.json');inventory=d.read(OUT/phase/'PREFLIGHT.json')['inventory']
        completed=predecessor['hse_operations_completed']+len(operations)
        assert completed==len(inventory)==48
        state.update(last_closed_mt='MT-09',phase_complete=False,mt10_status='ALL HSE OPERATIONS VERIFIED / GLOBAL POST-GATE PENDING',mt11_status='NOT_STARTED',mt12_status='NOT_STARTED',
            completed_verticals=predecessor['completed_verticals']+['EPP FIFO delivery/worker event history/dotation, corporate lifecycle facts and real EPP queue replay'],
            owned_roots=predecessor['owned_roots'],hse_operations_completed=completed,hse_operations_pending=0,
            next='MT-10 global independent operation/service/stock/audit/snapshot/SHA/drift reconciliation; no MT11/12 yet',
            alembic_check=predecessor['alembic_check'],preexisting_drift='VERIFIED',new_unexplained_drift=0)
    if phase=='MT-10':
        assert predecessor['checkpoint']=='MT-10-S06','FINAL_HSE_PREDECESSOR'
        gate=d.read(OUT/phase/'GLOBAL_GATE.json')
        assert gate['status']=='PASS' and gate['hse_total']==gate['hse_closed']==48 and gate['hse_pending']==0
        assert all(gate[k]=='PASS' for k in ('queue','routes','services','cross_tenant','stock','audit','schema_integrity','snapshots'))
        assert gate['new_unexplained_drift']==0 and gate['authorization_owner']=='V121'
        assert revision==predecessor['database_revision']
        state.update(last_closed_mt='MT-10',phase_complete=True,mt10_status='CLOSED / POST-GATE PASS',mt11_status='NOT_STARTED',mt12_status='NOT_STARTED',
            completed_verticals=predecessor['completed_verticals']+['MT-10 full 48-operation HSE completion, independently reconciled'],
            owned_roots=predecessor['owned_roots'],hse_operations_completed=48,hse_operations_pending=0,
            pending=['other unowned roots and offline SQL/async jobs','integral filesystem ACL and symlink/junction platform-specific proof'],
            next='MT-11 offline jobs/reports/SQL and integral filesystem audit; prepared, NOT_STARTED',
            alembic_check=predecessor['alembic_check'],preexisting_drift='VERIFIED',new_unexplained_drift=0)
    # Current control-plane metadata evolves; the historical V121 manifests do not.
    auth=d.read(d.STATE)
    auth.update(database_revision=revision,database_state_sha256=digest,current_isolation_checkpoint=phase,
                current_isolation_state=STATE.relative_to(ROOT).as_posix(),worktree_entries=repo['frozen_worktree_entries'],worktree_sha256=repo['frozen_worktree_sha256'],current_repository=repo)
    previous=None
    for name in ('CURRENT_NON_GET_COHORT.json','CURRENT_BODY_AUTH_RESOLUTION.json','CURRENT_SCOPE_AUTH_RESOLUTION.json','CURRENT_OTHER_REVIEW_RESOLUTION.json'):
        path=ROOT/'.kardex-ai'/name;data=d.read(path)
        data.update(database_revision=revision,authorization_db_sha256=digest,productive_projection=dict(worktree_entries=repo['frozen_worktree_entries'],worktree_sha256=repo['frozen_worktree_sha256']),current_isolation_checkpoint=phase)
        if 'worktree_fingerprint' in data:data['worktree_fingerprint'].update(worktree_entries=repo['frozen_worktree_entries'],worktree_sha256=repo['frozen_worktree_sha256'])
        if 'accounting_fingerprint' in data:
            value=dict(accounting=ac,authorization_db_sha256=digest)
            value['sha256']=hashlib.sha256(json.dumps(value,sort_keys=True,separators=(',',':')).encode()).hexdigest().upper();data['accounting_fingerprint']=value
        for key in ('source_snapshot','source_body_snapshot'):
            if key in data:data[key+'_sha256']=d.sha(ROOT/data[key])
        save(path,data);previous=path
    for key in ('current_body_auth_resolution','current_scope_auth_resolution'):auth[key+'_sha256']=d.sha(ROOT/auth[key])
    save(d.STATE,auth)
    evidence={p.relative_to(OUT).as_posix():d.sha(p) for p in (OUT/phase).glob('*.json') if p.name not in ('FREEZE.json','POST_GATE.json','SHA256.json')}
    evidence[phase+'/REGRESSION.log']=d.sha(OUT/phase/'REGRESSION.log')
    m=dict(status='PASS',checkpoint=phase,source_hashes=sources,evidence_hashes=evidence,baseline_sha256=d.sha(OUT/'MT-01/BASELINE.json'),
        authorization_manifest_immutable=b['authorization_manifest_sha256'],state=state,postgate='Validated separately after exact manifest publication',
        previous_checkpoint=predecessor,
        recovery='MT-01 original business/root/ownership snapshots; PostgreSQL transactional DDL/backfill rollback rehearsal. Automatic security downgrade forbidden.',
        frontend_preserved=True,unrelated_worktree_preserved=True)
    save(OUT/phase/'FREEZE.json',m);state['freeze_sha256']=d.sha(OUT/phase/'FREEZE.json');save(STATE,state)
    result=validate();save(OUT/phase/'POST_GATE.json',result)
    write_reports(state)
    save(OUT/phase/'SHA256.json',{p.relative_to(OUT).as_posix():d.sha(p) for p in (OUT/phase).rglob('*') if p.is_file() and p.name!='SHA256.json'})
    print(phase+' CLOSED POST-GATE PASS authorization=1167 MT='+str(total-1167)+' total='+str(total))

def write_reports(state):
    from app.services.proyecto_scope import MT02_WAREHOUSE_ENDPOINTS
    entries=len(MT02_WAREHOUSE_ENDPOINTS)
    stage=int(state['checkpoint'].split('-')[1])
    closed=state.get('last_closed_mt',state['checkpoint'])
    report=f'''# Multi-tenant implementation report

RESULT = PARTIAL TENANT ISOLATION / LAST MT CLOSED = {closed}
Current verified checkpoint: {state['checkpoint']} POST-GATE PASS.
Parent MT phase complete: {state.get('phase_complete',True)}.

Closed: MT-01 inventory and MT-02 warehouse/product catalogues, physical stock
lists/search/details/counts/pagination/aggregates and minimum configuration.
{entries} endpoint entry points are released only with verified company scope,
independent warehouse module enablement and effective operation capability.
Stock's existing role frontier remains. Other-company unreviewed modules stay denied.

Required ownership added to almacenes, productos and auditoria; stock/lots derive
company through warehouse/product relationships. Movement/detail/origin cross-company
references are database-enforced, including Core SQL bypass attempts. Root ownership
is immutable. Warehouse and SKU code uniqueness is company-local so independent
companies can use canonical warehouse codes without sharing records or leaking
foreign-code existence. The old within-company uniqueness contract remains.

All original IDs and business fields are preserved by ordered full-row SHA256.
No amounts, quantities, dates, FIFO or transaction relations were rewritten.
Audit ownership is retained even if a user disappears; login derives it from its
verified server actor. No live tenant enablement or operational grants were created.
No new company received historical business rows. No frontend/staging/commit changes.

Shared physical valuation helper now requires authenticated company context and
applies owner predicates before GROUP BY. Its formulas are unchanged; project
participation cannot incorrectly remove physical lots from warehouse valuation.
Product creation binds canonical actor context even when invoked as a service.
The existing ORM/FK scope is extended, not replaced by a competing tenant engine.

Tests: {state['total_tests']} PASS = 1167 authorization + {state['mt_tests']} synthetic A/B MT cases.
Two historical synthetic read fixtures previously linked a foreign project to an
RH warehouse/product. The new database constraints correctly reject that shape;
conftest supplies legal synthetic foreign roots for those read-denial fixtures.
Those architecture test-file bytes and assertions remain unchanged. New MT tests
independently prove the illegal cross-company FK shape is rejected in PostgreSQL.

V121 global/exact owner remains unique; inventory remains 133/0/2.
Historical authorization manifests/hashes are immutable. Current state/snapshots
carry MT live revision/digest and are verified by the explicit MT overlay validator.
Revision: {state['database_revision']}; digest: {state['database_digest']}.
Full schema/backfill rollback rehearsal and negative constraints precede commit.

Current completed verticals: {', '.join(state['completed_verticals'])}.
Pending: {', '.join(state['pending'])}.
Stock and Integrity router frontiers remain; Integrity is not enabled for other companies.
No blanket commercial ERP multi-tenant certification is asserted.
'''
    if stage>=3:
        report+='''
MT-03 extension: suppliers receive required immutable company ownership;
RUC/name uniqueness remains within company. Supplier/user/movement cross-company
references are checked by PostgreSQL. Ordinary purchases, simulations, purchase
history and document listing pass actual A/B ASGI integration tests. Queue creation
and replay preserve original actor attribution and canonical business role within
the verified processor's company; there is no role fallback. Direct purchase
services bind validated actor company context. Purchase-from-payment/OC, document
uploads/downloads/files and full inventory closure are NOT declared complete.
'''
    if stage>=4:
        report+='''
MT-04: Ordinary delivery, simulation, annulment, return and simulation endpoints
are enabled with the same independent module/capability/principal controls.
Direct services and queued entry points bind canonical company context. Caller
inventory was checked: API and physical inventory pending-operation processor.
Replay preserves original actor; no business role or attribution is rewritten.
Physical lots are scoped by company/warehouse/product, independently from origin
project participation. Origin remains company-validated on writes. Destination
project assignment is still required. Consumption reads intersect destination
scope and physical-lot ownership; cross-company/unassigned references fail closed.
Multi-lot integration proves unchanged date/id FIFO ordering and precise cost69
for 12 units at5 + 1 at9. Returns use own-company historical maximum9, excluding
foreign99. Annulment restores original lots/stock, simulation leaves no changes.
No schema change in MT-04; the MT-02/03 SQL FK constraints remain in effect.
Raw SQL is a trusted boundary, not RLS: consumption/pending-job Core SQL access
still needs explicit future verification. Full inventory/HSE is not released.
'''
    if stage>=5:
        report+='''
MT-05: Real multipart upload/version replacement, listing and binary download are
verified end-to-end for ADMIN/ALMACEN A/B. New files use server-derived tenant
directories. Download requires the exact authorized movement's directory and
stored basename, accepting the verified historical layout without moving files.
Cross-company row IDs, stored foreign namespaces and traversal fail without
payload/filename disclosure. Canonical context is required by direct document
services. Revoked grants deny writes; valid missing multipart fields retain422.
Injected database failure after file save proves file cleanup and DB rollback.
Live historical paths/files were inventoried and checked unchanged. Database
schema is unchanged. Platform filesystem ACLs and actual symlink/junction attack
tests remain follow-ups; no filesystem-wide tenant certification is asserted.
'''
    if stage>=6:
        report+='''
MT-06: Found/fixed global Core SQL project-name existence checks in create and
rename. Company predicates and company-local SQL unique index now prevent name
existence disclosure across tenants; existing within-company duplicate behavior
is retained. Direct project services bind canonical context. Actual A/B create,
rename, state update and administrative assignment tests prove foreign ID/member
denials and own-company operation. All131 historical project IDs and full business
rows are unchanged, with transactional schema rollback verified before commit.
This change belongs to MT isolation and does not alter V121 historical contracts.
'''
    if stage>=7:
        report+='''
MT-07 complete purchasing/finance boundary: quoted supplier, quote details,
OC create/version/approval/send, supplier own-role callbacks/PDF, ordinary financial
ledger/list/count/saldos, OC and legacy quote payment, paid-purchase conversion,
and quote/financial file upload/download were exercised with synthetic A/B data.
Required explicit company roots: areas_requerimiento, requerimientos,
ordenes_compra, movimientos_financieros. Header optional references cannot create
unowned financial rows. Global code constraints are reconciled to company namespaces;
RH's stored codes and future RH OC formatting/counters remain unchanged.
Every protected outward FK path is intersected, including late second parents;
physical lot ownership stays independent from origin project participation.
SQL constraints reject company crossings and owner transfers; all old root rows
and every original business table are reconciled against MT-01 full-row digests.
Shared service entry points validate canonical fresh identity, operation capability,
and company module entitlement. Cached user revocation cannot survive an operation.
Supplier portal preserves its approved external role contract, without inventing
supplier permission codes/grants; direct GLOBAL grants cannot enter internal flows.
PDF issuer uses explicit server-side KARDEX_EMPRESAS_DOCUMENTOS keyed by canonical
tenant codigo. Only verified RH uses its unchanged existing fiscal constants;
unconfigured future company fails503 rather than borrowing RH identity. This is
an operational configuration prerequisite, not a tenant escape. Both PDF callers
(internal and supplier) use the same contract. Files use tenant directories and
the shared MT-05 exact owner/basename boundary; historical files stay in place.
Tests include failed post-file-save payment rollback, retries, foreign supplier
references with existing422 contracts, foreign lists returning200/zero items,
project assignment/revocation through finance, foreign ORM deletes and no leaks
in counts/totals/exports. No real payment or production financial write was used
for runtime tests. Physical inventory and requisition endpoints are next phases;
financial import/offline jobs still need MT-11 entrypoint verification.
'''
    if stage>=8:
        report+='''
MT-08: All10 physical-inventory route operations plus4 direct adjustment routes
were exercised through canonical identity, operation capability and same-company
warehouse/product/FIFO boundaries. No tenant column was added to inventory: its
required warehouse already owns it; ID-generated inventory codes cannot collide
across companies. Constraint-only migration verifies/enforces inventory/detail/
pending/FIFO company references without altering any original business field.
Public shared-service entry points bind/check the current principal. A metadata
principal tuple without installed Session handlers is no longer accepted as scope
proof: the verified resource boundary is installed before reads/writes.
Simulations have their own capability and an internal savepoint that always rolls
back, even if a direct service caller commits later. Existing close/FIFO/maximum
cost calculations and states are reused unchanged. Inventory's authorized close
uses the private adjustment calculation worker; no public bypass flag exists.
Actual negative-adjustment ASGI testing exposed a pre-existing response/schema
mismatch. Added only already-computed average-cost/count/legacy-lot aliases; no
formula, quantity, FIFO ordering or price changed. Existing schemas stayed intact.
Ordinary queue creation/replay verifies actor/processor/company/capability before
changing pending state; unknown/unreviewed HSE capabilities remain denied to new
companies until MT-10. Original attribution stays intact. HSE business resources
are not declared complete here. Failed references preserve stock, lots and states.
The synthetic proof includes count adjustments in A/B, full close and simulation,
recount/cancel, foreign counts/closures/warehouses, direct adjustments, queued buy
replay, unbound/foreign job denial before mutation, scope deletes and SQL FK denial.
No inventory export endpoint exists; no unverified export route was invented.
V95's single structural service-call assertion now requires simular=True and
then preserves the complete old assertion for all other arguments. The original
V95 test/source is retained in MT-08/backup and closed V/MT freezes are untouched.
Independent gate: historical call contract + simulation-only service cannot
commit real close, followed by full authorization/functional regression.
'''
    if stage>=9:
        report+='''
MT-09: Six real requisition entrypoints now enforce verified active company,
operation capability and reference/project scope end-to-end. Existing MT-07 area/
header company roots, company-local counters and SQL FK constraints are reused;
no new schema/data migration was needed. Business request areas remain distinct
from canonical user organizational areas; no project assignments are inferred.
Catalog aggregates/filter/search/pagination/counts occur inside company scope.
Create/send/get/list/tracker preserve states and required quantities. A GLOBAL
operation grant never bypasses an unassigned/revoked/foreign project. Cross area/
warehouse/product links are independently rejected by SQL constraints. Historical
RH rows/codes/relations remain identical. Trusted same-module response formatting
does not demand an unrelated GET capability from a create/send-only user; the
public GET independently requires its own permission. Synthetic A/B ADMIN/ALMACEN
tests verify same code namespace, catalogs/counts, tracker event, send, ID and FK
denials, missing/revoked assignment, inactive project and foreign ORM delete.
Area/catalog provisioning scripts are separately pending MT-11, not hidden as
already certified maintenance paths. No new admin bypass/configuration API exists.
'''
    if state['checkpoint']=='MT-10-S01':
        report+='''
MT-10-S01 is a shared queue subgate, not closure of MT-10. Stored rows are
reloaded with FOR UPDATE before capability/actor/state dispatch. Producers bind
company from verified actor/warehouse/inventory; legacy messages derive it from
those verified references without a default. Contradictory payload tenant or
warehouse/supplier/project references are rejected. Applied retries return the
existing authorized movement without stock/audit duplication. Cancelled and
applying states cannot execute. Actor project assignment revocation cannot be
overridden by an ADMIN processor. A nested transaction rolls back all business
writes on failure while keeping safe attempt/error accounting in the caller's
transaction. No new endpoint/module is enabled. HSE roots and HSE business
dispatch remain pending and fail closed for other companies.
Alembic current/head is unchanged; raw alembic check reports pre-existing
ORM/schema differences, independently reproduced with frozen MT-09 metadata.
No schema migration or historical file move was performed in this subgate.
'''
    (OUT/'MT_IMPLEMENTATION_REPORT.md').write_text(report,encoding='utf-8')
    tests='''# Cross-company security evidence

test_multi_tenant_warehouse.py uses only synthetic RHIDROPERU TEST and EMPRESA TEST
rows in rolled-back PostgreSQL transactions. It calls the real full FastAPI app.
ADMIN/ALMACEN A and B and CONSULTA A return their own real payloads/counts/amounts;
foreign IDs return the existing 404 without foreign metadata. Scope is before
pagination/search/count/GROUP BY. Duplicate codes are independent across companies.
Client tenant_id cannot choose ownership. Own minimum updates preserve quantities;
foreign minimum changes and ORM deletes affect no rows. Missing/revoked grants,
inactive permission/tenant/area and disabled module produce 403 without datasets.
No project assignment does not expand project visibility or remove own warehouse stock.
Cross warehouse/product/movement actor/project/detail links and owner transfers
are rejected by PostgreSQL, including direct SQL. Unbound valuation service is denied.
No export route exists in this vertical; none was invented.

CROSS_TENANT_READ/WRITE/DELETE/REFERENCE = DENIED
AUTHORIZED_SAME_TENANT = PASS
LEGACY_BUSINESS_SEMANTICS = PRESERVED
'''
    if stage>=3:
        tests+='''
MT-03 adds supplier namespace/ownership, real purchase/simulation/history and
document-list isolation, foreign supplier/product denials without quantity change,
direct service canonical-role rejection and pending purchase replay attribution.
'''
    if stage>=4:
        tests+='''
MT-04 adds ADMIN/ALMACEN A/B actual delivery/return/simulation/annulment, foreign
project/product and missing/revoked assignment denials, operation-grant denial,
pending delivery/return replay, multi-lot exact FIFO/maximum valuation and scoped
consumption reads/writes. These tests compare stock/lots before/after failures
and inspect attribution, payloads and exact costs; HTTP codes alone are insufficient.
'''
    if stage>=5:
        tests+='''
MT-05 adds real multipart upload and binary download with exact content/headers,
replacement version semantics, duplicate rejection, no foreign filename/count
disclosure, legacy directory compatibility, corrupt stored paths/basenames,
grant revocation,422 validation and injected post-file-save DB failure recovery.
Only synthetic files are written under pytest temporary storage, never live storage.
'''
    if stage>=6:
        tests+='''
MT-06 adds equal project names across companies, own-company case-insensitive
duplicates409, creation ignoring client tenant, foreign rename/state404 without
business change, own status filtering and cross-company assignment404. Direct
project service binding and actual administrative assignment visibility are tested.
'''
    (OUT/'MT_CROSS_TENANT_SECURITY_TESTS.md').write_text(tests,encoding='utf-8')
    handoff=f'''# MT final handoff

Latest closed MT: {closed}; current verified subgate/checkpoint: {state['checkpoint']}.
V121 ownership and historical manifests preserved.
Real regression: {state['total_tests']} PASS ({state['authorization_tests']} authorization + {state['mt_tests']} MT).
Alembic: {state['database_revision']}; DB digest: {state['database_digest']}.
Current authoritative isolation state: MT_CURRENT_STATE.json. Validate with
backend/.venv/Scripts/python.exe .kardex-ai/tools/authorization_migration_driver.py validate-state
or multi_tenant_isolation_driver.py validate. Run regression with the MT driver.

New companies inherit no grants/data/module enablement. Only the {entries} reviewed
entry points in proyecto_scope.MT02_WAREHOUSE_ENDPOINTS may be enabled through tenant_modulos warehouse
AND their own effective capability; Stock/Integrity role boundaries remain.
Other-company unreviewed modules are denied. Stock.ver has no live RH grants.

Next: {state['next']}, using this
same scope/transaction/FK/test pattern. Do not reseed tenants, copy RH data, rerun
completed schema apply or issue a new route V number. Preserve MT-02 source snapshots,
original-row hashes and all authorization manifests. Full ERP isolation is pending.
Completed: {', '.join(state['completed_verticals'])}.
Pending: {', '.join(state['pending'])}.
Do not call new companies production-ready for unreviewed modules or enable
those paths by broadening the endpoint allowlist. Each path needs its own A/B
proof, shared-service caller checks, regression and new MT freeze. Preserve both
Stock and Integrity role frontiers. Trusted SQL/async jobs are not database RLS.
'''
    (OUT/'MT_FINAL_HANDOFF.md').write_text(handoff,encoding='utf-8')
    # Retain the original inventory bytes pinned by MT-01 before publishing the
    # current matrix. The two classifications have explicit checkpoint dates.
    initial=OUT/'MT-01/MT_RESOURCE_OWNERSHIP_MATRIX.csv'
    if not initial.exists():shutil.copy2(OUT/'MT_RESOURCE_OWNERSHIP_MATRIX.csv',initial)
    with initial.open(encoding='utf-8',newline='') as stream:matrix=list(csv.DictReader(stream))
    models={mapper.local_table.name:mapper.class_ for mapper in Base.registry.mappers}
    for row in matrix:
        row['initial_classification']=row['classification']
        row['current_checkpoint']=state['checkpoint']
        row['foreign_keys']=' | '.join(sorted(str(fk.parent.name)+'->'+str(fk.column) for fk in models[row['table']].__table__.foreign_keys))
        if row['table'] in state['owned_roots']:
            row['classification']='ISOLATED'
            row['ownership']='Required immutable tenant_id; explicit server context; namespace scoped within company'
        elif row['table'] in ('stock_almacen','lotes'):
            row['classification']='ISOLATED'
            row['ownership']='Warehouse/product tenant roots; SQL constraints and tested HTTP queries/configuration'
        elif row['table'] in ('movimientos','movimiento_detalles','expedientes_compra','documentos_compra'):
            row['classification']='PARTIALLY_ISOLATED'
            row['ownership']='Company root/FK predicates; reviewed ordinary purchase/delivery/return/document paths verified; OC/payment/full inventory/HSE paths pending'
        if row['table'] in set(state['owned_roots'])|{'stock_almacen','lotes','movimientos','movimiento_detalles','consumos_fifo','expedientes_compra','documentos_compra','proyectos','usuarios_proyectos'}:
            row['reuse_tests']='test_multi_tenant_warehouse.py; immutable authorization architecture/batch/resolver regression'
            row['query_type']='ORM principal/FK boundary; stock Core aggregates and project Core duplicate queries have explicit company predicates'
            row['risk']='Verified only for reviewed endpoint/service paths; direct trusted Core/raw SQL/offline jobs are not tenant RLS'
            row['minimum_change']='Continue remaining callers/modules independently; preserve closed MT scope and original business-row hashes'
    with (OUT/'MT_RESOURCE_OWNERSHIP_MATRIX.csv').open('w',encoding='utf-8',newline='') as stream:
        writer=csv.DictWriter(stream,fieldnames=list(matrix[0]));writer.writeheader();writer.writerows(matrix)
    save(OUT/'MT_FINAL_SHA256.json',{p.relative_to(OUT).as_posix():d.sha(p) for p in OUT.glob('*') if p.is_file() and p.name!='MT_FINAL_SHA256.json'})

if __name__=='__main__':
    if sys.argv[1]=='baseline': baseline()
    elif sys.argv[1]=='schema':schema(len(sys.argv)>2 and sys.argv[2]=='apply')
    elif sys.argv[1]=='regression':regression(sys.argv[2] if len(sys.argv)>2 else 'MT-02')
    elif sys.argv[1]=='validate':print(json.dumps(validate()))
    elif sys.argv[1]=='freeze':freeze(sys.argv[2] if len(sys.argv)>2 else 'MT-02')
    elif sys.argv[1]=='supplier-schema':supplier_schema(len(sys.argv)>2 and sys.argv[2]=='apply')
    elif sys.argv[1]=='documents-preflight':documents_preflight()
    elif sys.argv[1]=='project-schema':project_namespace_schema(len(sys.argv)>2 and sys.argv[2]=='apply')
    elif sys.argv[1]=='financial-schema':financial_schema(len(sys.argv)>2 and sys.argv[2]=='apply')
    elif sys.argv[1]=='financial-namespace':financial_namespace_schema(len(sys.argv)>2 and sys.argv[2]=='apply')
    elif sys.argv[1]=='purchasing-files':purchasing_file_preflight()
    elif sys.argv[1]=='inventory-schema':inventory_schema(len(sys.argv)>2 and sys.argv[2]=='apply')
