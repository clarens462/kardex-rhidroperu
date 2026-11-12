"""UAT-010B: la misma prueba determinista de la carrera «crear requerimiento / desactivar área» contra el código certificado de UAT-010
(5bd889d, worktree D:/KardexFixUAT010, sin cambios) y contra la rama. Una transacción de prueba retiene la fila de la configuración como lo
hace la desactivación (FOR UPDATE), la cierra (habilitada=false) y confirma:
- 5bd889d: la creación espera solo por la comprobación de la clave foránea y, al liberarse, inserta igual: deja un requerimiento pendiente
  en una configuración cerrada (riesgo residual documentado en UAT-010);
- rama: la creación espera, ve el cierre y responde 422 sin escribir nada.
La API de 5bd889d se lanza solo durante la prueba en 127.0.0.1:8132 sobre la misma base (sus modelos ignoran la columna nueva) y se detiene
al final. Destructiva: después se restaura respaldos/migrada_uat010b.dump. Resultado: resultados/CARRERA_ANTES_DESPUES_UAT010B.json."""
import json, sys, threading, time
from pathlib import Path
import psycopg
sys.path.insert(0, str(Path(__file__).parent))
from uat import *
import cliente_http
from cliente_http import entrar

BASE_API, BASE_BACK = 8132, Path('D:/KardexFixUAT010/backend'); R = {}
assert not FASE_BASE and not abierto(BASE_API), 'PUERTO_8132_OCUPADO'
head = subprocess.run(['git', '-C', str(BASE_BACK.parent), 'rev-parse', 'HEAD'], capture_output=True, text=True).stdout.strip()
sucio = subprocess.run(['git', '-C', str(BASE_BACK.parent), 'status', '--porcelain', '--untracked-files=no'], capture_output=True, text=True).stdout.strip()
assert head == BASE_HEAD and not sucio, f'BASE_NO_ESPERADA {head[:7]}'
codigo_certificado(); iniciar_pg(); verificar_identidad(); iniciar_api()
HOY = time.strftime('%Y-%m-%d'); ALM = psql("SELECT id FROM almacenes WHERE codigo='ALM-GEN'"); PROD = psql('SELECT min(id) FROM productos WHERE activo')


def probar(puerto, etiqueta):
    cliente_http.API = puerto
    adm, alm = entrar('admin.uat'), entrar('almacen.uat'); codigo = f'CARRERA-{etiqueta}'
    area = adm.post('/api/areas', dict(codigo=codigo, nombre=f'Carrera {etiqueta}')).json()['id']
    cfg = adm.post(f'/api/areas/{area}/configuracion', dict(codigo=codigo)).json()['id']
    adm.put(f'/api/almacenes/areas-requerimiento/{cfg}/almacenes/{ALM}', dict(activo=True, catalogo_abierto=True))
    salida = {}
    with psycopg.connect(f"postgresql://postgres:{leer('postgres_superuser')}@127.0.0.1:{PG}/{DB}", autocommit=False) as cx:
        cx.execute(f'SELECT 1 FROM areas_requerimiento WHERE id={cfg} FOR UPDATE')
        t = threading.Thread(target=lambda: salida.setdefault('r', alm.post('/api/requerimientos', dict(area_codigo=codigo, almacen_codigo='ALM-GEN', fecha=HOY,
                                                                                                       detalles=[dict(producto_id=int(PROD), cantidad='1')]))))
        t.start(); time.sleep(1.5); espero = t.is_alive()
        cx.execute(f'UPDATE areas_requerimiento SET habilitada=false WHERE id={cfg}'); cx.commit()
    t.join(60); r = salida['r']
    huerfanos = int(psql(f"SELECT count(*) FROM requerimientos WHERE area_requerimiento_id={cfg} AND estado_actual='BORRADOR'"))
    return dict(espero_al_bloqueo=espero, estado_http=r.status_code, pendientes_en_configuracion_cerrada=huerfanos)


proc = None
try:
    log = open(LOGS / 'api_base_5bd889d.log', 'ab')
    proc = subprocess.Popen([PY, str(HERR / 'lanzar_api_auditada.py'), str(BASE_API)], cwd=str(BASE_BACK), env=env_api(), stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT,
                            creationflags=0x08000000 | 0x00000200)
    esperar(BASE_API, 'API_BASE', 180)
    R['uat010_5bd889d'] = probar(BASE_API, 'ANTES')
    R['uat010b_rama'] = probar(API, 'DESPUES')
finally:
    if proc is not None:
        subprocess.run(['taskkill', '/T', '/F', '/PID', str(proc.pid)], capture_output=True, stdin=subprocess.DEVNULL)
    for _ in range(40):
        if not abierto(BASE_API): break
        time.sleep(.5)
    R['api_base_detenida'] = not abierto(BASE_API)
antes, despues = R['uat010_5bd889d'], R['uat010b_rama']
R['reproduce_en_5bd889d'] = antes['estado_http'] == 201 and antes['pendientes_en_configuracion_cerrada'] == 1
R['corregido_en_rama'] = despues['espero_al_bloqueo'] and despues['estado_http'] == 422 and despues['pendientes_en_configuracion_cerrada'] == 0
(RAIZ / 'resultados').mkdir(exist_ok=True)
(RAIZ / 'resultados' / 'CARRERA_ANTES_DESPUES_UAT010B.json').write_text(json.dumps(R, ensure_ascii=False, indent=1), encoding='utf-8')
print(json.dumps(R, ensure_ascii=False, indent=1))
