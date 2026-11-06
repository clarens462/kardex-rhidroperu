"""Final two-installation battery; reuse the certified driver and adapt approved fiscal assertions only."""
import hashlib,importlib.util,json,os,sys
from pathlib import Path
BASE=Path('D:/KardexIntegracionV10');OUT=Path('D:/KardexCierreFuncionalV10');driver=BASE/'.kardex-ai/tools/v10_consolidacion/instalacion_limpia_v10.py';sys.argv=[str(driver),'cierre-funcional-final'];spec=importlib.util.spec_from_file_location('final_clean',driver);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);m.ENV0['KARDEX_CABEZA']='d7e8f9a0b1c2'
original_verify=m.verificar_limpia
def verificar(n):
    result=original_verify(n)
    for table in ('recepciones_pago','recepcion_pago_detalles'):result['filas_de_negocio'][table]=int(m.q(n,f'SELECT count(*) FROM {table}'))
    functions=m.q(n,"SELECT string_agg(pg_get_functiondef(oid),chr(10) ORDER BY proname) FROM pg_proc WHERE pronamespace='public'::regnamespace AND proname IN ('kardex_recepcion_pago_guard','kardex_recepcion_cantidad_guard')")
    result['recepcion_functions_sha256']=hashlib.sha256(functions.encode()).hexdigest()
    result['esquema_md5']=result['esquema_md5']+':'+result['recepcion_functions_sha256']
    return result
m.verificar_limpia=verificar
original_suite=m.suite
def suite(name,cmd,cwd,env_extra=None,tiempo=900):
    cmd=[str(Path(__file__).resolve().parent/'ab_funcional_v10.py') if str(x)==str(m.H/'ab_v10.py') else x for x in cmd]
    return original_suite(name,cmd,cwd,env_extra,tiempo)
m.suite=suite
try:
    assert not m.abierto(8041) and not m.abierto(8042),'DISPOSABLE_API_BUSY'
    for n in ('a','b'):assert not m.raiz(n).exists(),'DISPOSABLE_CLUSTER_ALREADY_EXISTS'
    m.main()
    os.environ.update(m.ENV0)
    ns={'__name__':'final_fixture_adapter'};exec(compile((m.H/'ab_v10.py').read_text(encoding='utf-8').split('accion = sys.argv[1]')[0],str(m.H/'ab_v10.py'),'exec'),ns)
    from fiscal_versions_focus_v10 import run as fiscal
    from final_partial_ui_focus_v10 import run as partial
    extra={}
    extra['fiscal_versions']=fiscal(ns['a9'],OUT)
    (OUT/'FINAL_EXTRA.json').write_text(json.dumps(extra,indent=1),encoding='utf-8')
    extra['physical_ui_and_roles_a']=partial(ns['a9'],OUT,'a')
    (OUT/'FINAL_EXTRA.json').write_text(json.dumps(extra,indent=1),encoding='utf-8')
    extra['physical_ui_and_roles_b']=partial(ns['a9'],OUT,'b')
    (OUT/'FINAL_EXTRA.json').write_text(json.dumps(extra,indent=1),encoding='utf-8')
finally:
    for n in ('a','b'):
        m.CHK[n+'_limpieza_final']=m.detener_y_borrar(n)
    (OUT/'FINAL_CLEANUP.json').write_text(json.dumps({k:v for k,v in m.CHK.items() if 'limpieza' in k}),encoding='utf-8')
