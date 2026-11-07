from epp_fixture_v10 import contexto,preparar,historial_hashes,OUT
import json
m,a9=contexto('epp-before-d7','d7e8f9a0b1c2');c=None;done=False
try:
    assert not m.raiz('a').exists() and not m.abierto(55481),'OWNED_CLUSTER_BUSY'
    assert m.instalar('a'),'D7_INSTALLATION_FAILED'
    assert m.q('a','SELECT version_num FROM alembic_version')=='d7e8f9a0b1c2'
    c=a9.Cliente('a');c.arrancar();fixture=preparar(c,a9);fixture['historical_sha256']=historial_hashes(c)
    (OUT/'D7_FIXTURE.json').write_text(json.dumps(fixture,indent=1),encoding='utf-8');done=True;print('D7_EPP_DELIVERY_PREPARED',flush=True)
finally:
    if c:c.parar()
    if not done:m.detener_y_borrar('a')
