"""D7 with historical EPP -> additive upgrade; independent empty client B; focused real API/UI."""
import json,os,subprocess,sys
from pathlib import Path
from epp_fixture_v10 import contexto,BASE,OUT,historial_hashes,data
from legacy_sources_v10 import prepare
m,a9=contexto('epp-return-focus');checks=[]
def check(name,value):
    checks.append(dict(name=name,passed=bool(value)));print('PASS' if value else 'FAIL',name,flush=True);assert value,name

clients=[];done=False;cleanup={}
try:
    for n in ('a','b'):assert not m.raiz(n).exists() and not m.abierto(m.PUERTO[n]),'OWNED_CLUSTER_BUSY'
    snapshot=prepare(revision='b261c42',files=('backend/app/api/epp.py','backend/app/services/entrega.py','backend/app/services/proyecto_scope.py','backend/scripts/install_clean.py'),output=OUT,purpose='D7 historical EPP fixture, approved additive E8 migration rehearsal')
    with (OUT/'PREPARE_D7.log').open('w',encoding='utf-8') as log:
        result=subprocess.run([sys.executable,str(Path(__file__).with_name('epp_prepare_d7_v10.py'))],cwd=BASE,env=dict(m.ENV0,PYTHONPATH=str(snapshot)),stdout=log,stderr=subprocess.STDOUT,timeout=600)
    assert result.returncode==0,'D7_FIXTURE_FAILED'
    c=a9.Cliente('a');fixture=json.loads((OUT/'D7_FIXTURE.json').read_text());clients.append(c)
    result=subprocess.run([sys.executable,'-m','alembic','upgrade','head'],cwd=BASE/'backend',env=dict(c.entorno(),DATABASE_URL=f'postgresql+psycopg://postgres:{c.leer("su.txt")}@127.0.0.1:{c.pg}/{c.db}'),capture_output=True,text=True,encoding='utf-8',timeout=180)
    (OUT/'UPGRADE_E8.log').write_text(result.stdout+result.stderr,encoding='utf-8');assert result.returncode==0,'UPGRADE_FAILED'
    check('d7_to_e8_exact_head',c.q('SELECT version_num FROM alembic_version')=='e8f9a0b1c2d3')
    check('eight_historical_tables_unchanged',historial_hashes(c)==fixture['historical_sha256'])
    c.arrancar();h=a9.entrar(c.api,c.cfg['administrador']['usuario'],c.leer('admin.txt'))
    from epp_returns_api_v10 import run
    run(c,h,a9,fixture,check)
    from epp_reintegration_api_v10 import run as reintegrar
    reintegrar(c,h,a9,check)
    assert m.instalar('b'),'B_INSTALLATION_FAILED'
    b=a9.Cliente('b');clients.append(b);b.arrancar();hb=a9.entrar(b.api,b.cfg['administrador']['usuario'],b.leer('admin.txt'))
    check('b_empty_database_migrates_e8',b.q('SELECT version_num FROM alembic_version')=='e8f9a0b1c2d3')
    check('b_no_return_residue',all(b.q(f'SELECT count(*) FROM {t}')=='0' for t in ('epp_devoluciones','epp_inspecciones_devolucion','epp_politicas_reuso','epp_reincorporaciones')))
    check('uncontracted_hse_denied',hb.get(f"/api/epp/trabajadores/{fixture['workers'][0]['id']}/devoluciones").status_code==403)
    check('a_token_cannot_reach_b_returns',a9.H(b.api,h.token).get('/api/epp/trabajadores/1/devoluciones').status_code==401)
    check('b_token_cannot_reach_a_returns',a9.H(c.api,hb.token).get('/api/epp/trabajadores/1/devoluciones').status_code==401)
    from epp_returns_browser_v10 import run as browser
    browser(c,h,a9,fixture,check)
    done=True
finally:
    for c in clients:c.parar()
    for n in ('a','b'):cleanup[n]=m.detener_y_borrar(n)
    (OUT/'RESULTADOS.json').write_text(json.dumps(dict(completed=done,checks=checks,PASS=sum(x['passed'] for x in checks),FAIL=sum(not x['passed'] for x in checks),cleanup=cleanup),indent=1),encoding='utf-8')
