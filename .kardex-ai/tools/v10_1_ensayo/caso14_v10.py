"""Adaptación aislada de 14_almacen_opera (pruebas_v7): misma petición y misma aserción, en una base con una sola organización. En la suite, su paso 13 crea una segunda organización y el guardián cierra el ensayo, como debe."""
import datetime, json, os, subprocess, urllib.error, urllib.request, uuid
from pathlib import Path
S = Path('D:/KardexV2Dev/tmp/v10-reg/secrets'); API = 'http://127.0.0.1:8032'; BIN = r'C:\Program Files\PostgreSQL\18\bin\psql.exe'
def q(s): return subprocess.run([BIN, '-h', '127.0.0.1', '-p', '55491', '-U', 'postgres', '-w', '-d', 'kardex_v7_cand', '-At', '-c', s], env=dict(os.environ, PGPASSWORD=(S / 'postgres_superuser.txt').read_text().strip()), capture_output=True, text=True, stdin=subprocess.DEVNULL).stdout.strip()
def req(m, p, b, t=None):
    r = urllib.request.Request(API + p, data=json.dumps(b).encode(), method=m, headers={'Content-Type': 'application/json', **({'Authorization': 'Bearer ' + t} if t else {})})
    try:
        with urllib.request.urlopen(r, timeout=60) as x: return x.status, json.load(x)
    except urllib.error.HTTPError as e: return e.code, e.read().decode()[:200]
hoy = (datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(hours=5)).date().isoformat()
t = req('POST', '/api/auth/login', dict(username='almacen.demo', password=(S / 'almacen.txt').read_text().strip()))[1]['access_token']
pid = int(q("SELECT id FROM productos WHERE codigo='DEMO-GUA'")); obra = int(q("SELECT min(id) FROM proyectos WHERE estado='ACTIVO'")); stock = lambda: float(q(f'SELECT sum(cantidad) FROM stock_almacen WHERE producto_id={pid}')); s0 = stock()
st, r = req('POST', '/api/entregas', dict(fecha=hoy, proyecto_id=obra, detalles=[dict(producto_id=pid, cantidad=1)], clave_idempotencia=str(uuid.uuid4()), excepcion_gre=dict(codigo='SIN_TRASLADO_EXTERNO', motivo='Motivo de prueba de ensayo sintético')), t)
print('PASS' if st == 201 and stock() == s0 - 1 else 'FAIL', '14_almacen_opera', st, 'organizaciones', q('SELECT count(*) FROM tenants'))
