"""Resume only affected reintegration cases after a diagnostic SQL fixture failure."""
import json
from epp_fixture_v10 import contexto,preparar,OUT,data
m,a9=contexto('epp-final-focus');checks=[];clients=[];done=False;cleanup={}
def check(name,value):
    checks.append(dict(name=name,passed=bool(value)));print('PASS' if value else 'FAIL',name,flush=True);assert value,name
try:
    for n in ('a','b'):assert not m.raiz(n).exists() and not m.abierto(m.PUERTO[n]),'DISPOSABLE_BUSY'
    assert m.instalar('a');c=a9.Cliente('a');clients.append(c);c.arrancar();f=preparar(c,a9);h=a9.entrar(c.api,c.cfg['administrador']['usuario'],c.leer('admin.txt'))
    check('final_a_empty_install_e8',c.q('SELECT version_num FROM alembic_version')=='e8f9a0b1c2d3')
    from epp_reintegration_api_v10 import run
    run(c,h,a9,check)
    assert m.instalar('b');b=a9.Cliente('b');clients.append(b);b.arrancar();hb=a9.entrar(b.api,b.cfg['administrador']['usuario'],b.leer('admin.txt'))
    check('final_b_empty_install_e8',b.q('SELECT version_num FROM alembic_version')=='e8f9a0b1c2d3')
    check('final_b_all_four_epp_ledgers_empty',all(b.q(f'SELECT count(*) FROM {t}')=='0' for t in ('epp_devoluciones','epp_inspecciones_devolucion','epp_politicas_reuso','epp_reincorporaciones')))
    check('uncontracted_hse_stays_forbidden',hb.get(f"/api/epp/trabajadores/{f['workers'][0]['id']}/devoluciones").status_code==403)
    check('a_token_rejected_by_b_epp',a9.H(b.api,h.token).get('/api/epp/trabajadores/1/devoluciones').status_code==401)
    check('b_token_rejected_by_a_epp',a9.H(c.api,hb.token).get('/api/epp/trabajadores/1/devoluciones').status_code==401)
    from epp_returns_browser_v10 import run as browser
    browser(c,h,a9,f,check)
    done=True
finally:
    for c in clients:c.parar()
    for n in ('a','b'):cleanup[n]=m.detener_y_borrar(n)
    (OUT/'FINAL_FOCUS.json').write_text(json.dumps(dict(completed=done,checks=checks,PASS=sum(x['passed'] for x in checks),FAIL=sum(not x['passed'] for x in checks),cleanup=cleanup),indent=1),encoding='utf-8')
