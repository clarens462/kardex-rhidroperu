"""Instancia local V10 aislada: rutas, secretos DPAPI y procesos. Nunca toca D:/KardexDemo, piloto, QA ni principal.
Las contraseñas solo existen cifradas con DPAPI del usuario de Windows; pasan a procesos hijos por entorno, nunca por argumentos ni salida."""
import json, os, socket, subprocess, sys, time
from pathlib import Path
import win32crypt

RAIZ = Path('D:/KardexV10Local'); WT = Path('D:/KardexIntegracionV10'); BACK = WT / 'backend'; FRONT = WT / 'frontend'; BIN = Path(r'C:\Program Files\PostgreSQL\18\bin')
PG, API, WEB = 55510, 8060, 5210; DB = 'kardex_v10_demo_sint'; HEAD = '0223e2eb08b0c74cdeac6d50af398234ec94fbf5'; RAMA = 'work/v10-entregas-gre-externa'
PGD, SEC, LOGS, RUN = RAIZ / 'pgdata', RAIZ / 'secrets', RAIZ / 'logs', RAIZ / 'run'; RECIBO = RAIZ / 'RECEIPT.json'; RECIBO_ENSAYO = RAIZ / 'ENSAYO_RECIBO.json'; HERR = RAIZ / 'herramientas'
PY = sys.executable; VITE_CFG = HERR / 'vite.v10local.config.mjs'
# Se eliminan del entorno heredado para que nada apunte a otra instalación.
LIMPIAR = ('DATABASE_URL', 'JWT_SECRET_KEY', 'PGPASSWORD', 'PGHOST', 'PGPORT', 'PGUSER', 'PGDATABASE', 'PYTHONPATH')


def guardar(nombre, valor):
    SEC.mkdir(parents=True, exist_ok=True); (SEC / f'{nombre}.dpapi').write_bytes(win32crypt.CryptProtectData(valor.encode(), 'kardex-v10-local', None, None, None, 0))


def leer(nombre):
    return win32crypt.CryptUnprotectData((SEC / f'{nombre}.dpapi').read_bytes(), None, None, None, 0)[1].decode()


def abierto(p):
    with socket.socket() as s:
        s.settimeout(.5); return s.connect_ex(('127.0.0.1', p)) == 0


def base_env(**extra):
    e = {k: v for k, v in os.environ.items() if k not in LIMPIAR and not k.startswith('KARDEX_')}
    return dict(e, PGCLIENTENCODING='UTF8', PYTHONDONTWRITEBYTECODE='1', PYTHONIOENCODING='utf-8', **extra)


def env_su(): return base_env(PGPASSWORD=leer('postgres_superuser'))


def url_su(): return f"postgresql+psycopg://postgres:{leer('postgres_superuser')}@127.0.0.1:{PG}/{DB}"


def env_api():
    """Modo de ensayo explícito. Sin salida legada; DESPACHO_REAL_AUTORIZADO sigue False en el código."""
    return base_env(DATABASE_URL=f"postgresql+psycopg://kardex_app:{leer('kardex_app')}@127.0.0.1:{PG}/{DB}", JWT_SECRET_KEY=leer('jwt'), KARDEX_STORAGE_ROOT=str(RAIZ / 'storage'), KARDEX_SECRETOS_DIR=str(RAIZ / 'secretos'), KARDEX_GRE_PREPARACION_DIR=str(RAIZ / 'gre'), KARDEX_ENTREGA_LEGADO='0', KARDEX_GRE_ENSAYO_SALIDA='1', KARDEX_GRE_EXTERNA_ENSAYO='1', KARDEX_ENSAYO_RECIBO=str(RECIBO_ENSAYO))


def psql(sql, d=DB):
    r = subprocess.run([str(BIN / 'psql.exe'), '-h', '127.0.0.1', '-p', str(PG), '-U', 'postgres', '-w', '-d', d, '-v', 'ON_ERROR_STOP=1', '-At'], input=sql, env=env_su(), capture_output=True, text=True, encoding='utf-8')
    if r.returncode: raise SystemExit('PSQL_FALLO: ' + r.stderr[:300])
    return r.stdout.strip()


def esperar(p, nombre, t=120):
    fin = time.monotonic() + t
    while time.monotonic() < fin:
        if abierto(p): return
        time.sleep(.5)
    raise SystemExit(f'{nombre}_NO_ABRIO puerto {p}: ver {LOGS}')


def iniciar_pg():
    if abierto(PG): return
    args = f"-D {PGD} -l {LOGS / 'postgres.log'} -w -t 120 start"
    subprocess.run(['powershell', '-NoProfile', '-c', f"Start-Process -WindowStyle Hidden -FilePath '{BIN / 'pg_ctl.exe'}' -ArgumentList \"{args}\""], check=True, stdin=subprocess.DEVNULL, capture_output=True, timeout=60)
    esperar(PG, 'POSTGRES'); time.sleep(1)


def verificar_identidad():
    """Se detiene si el clúster del puerto no es el del recibo: nunca opera contra otro servidor."""
    r = json.loads(RECIBO.read_text(encoding='utf-8')); s = psql('SELECT system_identifier::text FROM pg_control_system()', 'postgres')
    if s != r['system_identifier'] or r['port'] != PG or r['database'] != DB: raise SystemExit('IDENTIDAD_DE_CLUSTER_DISTINTA: operación cancelada')
    return s


def lanzar(nombre, cmd, cwd, env):
    """Sin consola y fuera del trabajo del terminal; PID registrado para detenerlo sin dejar huérfanos."""
    RUN.mkdir(exist_ok=True); LOGS.mkdir(exist_ok=True); log = open(LOGS / f'{nombre}.log', 'ab')
    p = subprocess.Popen(cmd, cwd=str(cwd), env=env, stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT, creationflags=0x08000000 | 0x00000200 | 0x01000000)
    (RUN / f'{nombre}.pid').write_text(str(p.pid)); return p


def iniciar_api():
    if not abierto(API):
        lanzar('api', [PY, '-m', 'uvicorn', 'app.main:app', '--host', '127.0.0.1', '--port', str(API), '--log-level', 'warning'], BACK, env_api())
    esperar(API, 'API', 180)


def iniciar_web():
    if not abierto(WEB):
        lanzar('web', ['node', 'node_modules/vite/bin/vite.js', 'preview', '--config', str(VITE_CFG), '--configLoader', 'native'], FRONT, base_env())
    esperar(WEB, 'WEB')


def dueno_puerto(p):
    x = subprocess.run(['netstat', '-ano', '-p', 'TCP'], capture_output=True, text=True).stdout.splitlines()
    return sorted({l.split()[-1] for l in x if f'127.0.0.1:{p} ' in l and 'LISTENING' in l})


def parar_proceso(nombre, puerto):
    pid = RUN / f'{nombre}.pid'; pids = set(dueno_puerto(puerto))
    if pid.exists(): pids.add(pid.read_text().strip())
    for x in pids: subprocess.run(['taskkill', '/T', '/F', '/PID', x], capture_output=True, stdin=subprocess.DEVNULL)
    pid.unlink(missing_ok=True)
    for _ in range(40):
        if not abierto(puerto): return True
        time.sleep(.5)
    return False


def parar_pg():
    if (PGD / 'postmaster.pid').exists():
        subprocess.run([str(BIN / 'pg_ctl.exe'), '-D', str(PGD), '-m', 'fast', '-w', '-t', '60', 'stop'], capture_output=True, timeout=90, stdin=subprocess.DEVNULL)
    return not abierto(PG) and not (PGD / 'postmaster.pid').exists()
