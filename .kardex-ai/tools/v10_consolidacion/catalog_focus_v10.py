"""135 active products, bounded SQL pages, restricted catalogues, real browser selection."""
import importlib.util,json,os,sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
OUT=Path('D:/KardexCierreFuncionalV10');BASE=Path('D:/KardexIntegracionV10');script=BASE/'.kardex-ai/tools/v10_consolidacion/instalacion_limpia_v10.py';sys.argv=[str(script),'catalog-focus'];spec=importlib.util.spec_from_file_location('catalog_clean',script);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);m.ENV0['KARDEX_CABEZA']='c6d7e8f9a0b1';os.environ.update(m.ENV0)
ns={'__name__':'catalog_fixture_adapter'};exec(compile((m.H/'ab_v10.py').read_text(encoding='utf-8').split('accion = sys.argv[1]')[0],str(m.H/'ab_v10.py'),'exec'),ns);a9=ns['a9'];checks=[];c=None;completed=False
def check(name,value,detail=''):checks.append(dict(name=name,passed=bool(value),detail=detail));print('PASS' if value else 'FAIL',name,flush=True);assert value,name
def data(r):assert r.status_code in (200,201),(r.status_code,r.text[:250]);return r.json()
try:
 assert not m.raiz('a').exists() and not m.abierto(55481);assert m.instalar('a')
 c=a9.Cliente('a');c.arrancar();h=a9.entrar(c.api,c.cfg['administrador']['usuario'],c.leer('admin.txt'));warehouse=next(x['codigo'] for x in c.cfg['almacenes'] if x['rol_operativo']=='PRINCIPAL');area=c.cfg['areas_requerimiento'][0]['codigo']
 first=data(h.post('/api/compras/catalogos/productos',dict(codigo='CAT-001',descripcion='Catálogo sintético 1',unidad='UND')))
 def create(i):return data(h.post('/api/compras/catalogos/productos',dict(codigo=f'CAT-{i:03}',descripcion=f'Catálogo sintético {i}',unidad='UND')))
 with ThreadPoolExecutor(max_workers=4) as pool:list(pool.map(create,range(2,136)))
 pages=[data(h.get(f'/api/compras/catalogos/productos?paginado=true&pagina={i}&limite=50&buscar=CAT-')) for i in (1,2,3)]
 check('server_pages_50_50_35',[len(x['items']) for x in pages]==[50,50,35]);check('correct_total_135',all(x['total']==135 for x in pages));ids=[p['id'] for page in pages for p in page['items']];check('no_duplicates_or_missing_products',len(set(ids))==135)
 check('page3_stable_product101',pages[2]['items'][0]['codigo']=='CAT-101');check('legacy_array_contract',isinstance(data(h.get('/api/compras/catalogos/productos')),list))
 check('query_validation_page0',h.get('/api/compras/catalogos/productos?paginado=true&pagina=0').status_code==422);check('max_page_size_100',h.get('/api/compras/catalogos/productos?limite=101').status_code==422)
 check('search_product_outside_first_page',data(h.get('/api/compras/catalogos/productos?paginado=true&buscar=CAT-135'))['items'][0]['codigo']=='CAT-135')
 check('empty_page',data(h.get('/api/compras/catalogos/productos?paginado=true&pagina=5'))['items']==[]);check('server_unit_filter',data(h.get('/api/compras/catalogos/productos?paginado=true&unidad=KG'))['total']==0)
 req=data(h.get(f'/api/requerimientos/catalogos/productos?paginado=true&pagina=3&area_codigo={area}&almacen_codigo={warehouse}'));check('requirement_page3_same_products',[x['id'] for x in req['items']]==[x['id'] for x in pages[2]['items']] and req['total']==135)
 areas=data(h.get('/api/almacenes/areas-requerimiento'));actual_area=next(x for x in areas if x['codigo']==area);wid=next(x['almacen_id'] for x in actual_area['almacenes'] if x['codigo']==warehouse)
 data(h.put(f"/api/almacenes/areas-requerimiento/{actual_area['id']}/almacenes/{wid}",dict(activo=True,catalogo_abierto=False)))
 res=data(h.get(f'/api/requerimientos/catalogos/productos?paginado=true&area_codigo={area}&almacen_codigo={warehouse}'));check('restricted_total_and_items_empty',res['items']==[] and res['total']==0)
 data(h.put(f"/api/almacenes/areas-requerimiento/{actual_area['id']}/almacenes/{wid}",dict(activo=True,catalogo_abierto=True)))
 from catalog_browser_v10 import run
 run(c,h,check,area,warehouse);completed=True
finally:
 if c:c.parar()
 cleanup=m.detener_y_borrar('a');(OUT/'CATALOG_FOCUS.json').write_text(json.dumps(dict(completed=completed,checks=checks,pass_count=sum(x['passed'] for x in checks),fail_count=sum(not x['passed'] for x in checks),cleanup=cleanup),ensure_ascii=False,indent=1),encoding='utf-8');print('CLEANUP',cleanup,flush=True)
