"""DEV_UAT010B_REQUERIMIENTOS (copia adaptada de DEV_UAT010_AREAS): instancia DESECHABLE de revisión de UAT-010B (alcance de requerimientos por área).
Datos 100 % ficticios. Solo actúa sobre los recursos identificados en RECEIPT.json (directorio, clúster, puertos y base). Nunca toca
OWNER_UAT 5230, DEV_UAT009B 5291, DEMO 5195, 5210, piloto, QA ni principal. Las contraseñas solo existen cifradas con DPAPI del usuario de Windows
y pasan a los procesos hijos por entorno, nunca por argumentos ni por la salida.
Dos fases: (1) UAT010B_FASE=BASE restaura y opera con el código certificado 5bd889d (UAT-010, worktree D:/KardexFixUAT010, sin cambios);
(2) sin la variable, la API y la web corren con la rama feat/uat-010b-areas-requerimientos tras aplicar la migración aditiva sobre esos datos."""
import json, os, socket, subprocess, sys, time
from pathlib import Path
import win32crypt

RAIZ = Path('D:/KardexDevUAT010B'); FASE_BASE = os.environ.get('UAT010B_FASE') == 'BASE'
BASE_HEAD = '5bd889d75e20496fa015c25680934a7ca6c10aae'
WT = Path('D:/KardexFixUAT010') if FASE_BASE else Path('D:/KardexFixUAT010B'); BACK = WT / 'backend'; FRONT = WT / 'frontend'
BIN = Path(r'C:\Program Files\PostgreSQL\18\bin'); HERR = RAIZ / 'herramientas'
PG, API, WEB = 55711, 8131, 5311; DB = 'kardex_dev_uat010b'; DB_VERIFICACION = 'kardex_dev_uat010b_verificacion'
SOURCE_CODE_HEAD = BASE_HEAD; RAMA = 'feat/uat-010b-areas-requerimientos'; ORG = 'UAT_PROPIETARIO_V10'
PGD, SEC, LOGS, RUN, STORAGE = RAIZ / 'pgdata', RAIZ / 'secrets', RAIZ / 'logs', RAIZ / 'run', RAIZ / 'storage'
RESPALDOS, VERIF = RAIZ / 'respaldos', RAIZ / 'verificacion-restauracion'
RECIBO, RECIBO_ENSAYO = RAIZ / 'RECEIPT.json', RAIZ / 'ENSAYO_RECIBO.json'
PY = sys.executable; VITE_CFG = HERR / 'vite.uat.config.mjs'; MARCA = 'DEV_UAT010B_REQUERIMIENTOS'
INTERNOS = ('postgres_superuser', 'kardex_app', 'jwt')
LIMPIAR = ('DATABASE_URL', 'JWT_SECRET_KEY', 'PGPASSWORD', 'PGHOST', 'PGPORT', 'PGUSER', 'PGDATABASE', 'PYTHONPATH')
sys.stdout.reconfigure(encoding='utf-8', errors='replace')


def guardar(nombre, valor):
    SEC.mkdir(parents=True, exist_ok=True); (SEC / f'{nombre}.dpapi').write_bytes(win32crypt.CryptProtectData(valor.encode(), 'kardex-dev-uat008', None, None, None, 0))


def leer(nombre):
    return win32crypt.CryptUnprotectData((SEC / f'{nombre}.dpapi').read_bytes(), None, None, None, 0)[1].decode()


def ocultar(texto):
    for p in SEC.glob('*.dpapi'):
        try: texto = texto.replace(leer(p.stem), '***')
        except Exception: pass
    return texto


def abierto(p):
    with socket.socket() as s:
        s.settimeout(.5); return s.connect_ex(('127.0.0.1', p)) == 0


def base_env(**extra):
    e = {k: v for k, v in os.environ.items() if k not in LIMPIAR and not k.startswith('KARDEX_')}
    return dict(e, PGCLIENTENCODING='UTF8', PYTHONDONTWRITEBYTECODE='1', PYTHONIOENCODING='utf-8', **extra)


def env_su(): return base_env(PGPASSWORD=leer('postgres_superuser'))


def url_su(db=DB): return f"postgresql+psycopg://postgres:{leer('postgres_superuser')}@127.0.0.1:{PG}/{db}"


def env_api(db=DB, storage=STORAGE):
    """Modo de ensayo rotulado (diseño certificado del Gate 2B). DESPACHO_REAL_AUTORIZADO y MODO_REAL_HABILITABLE siguen False en el código."""
    return base_env(DATABASE_URL=f"postgresql+psycopg://kardex_app:{leer('kardex_app')}@127.0.0.1:{PG}/{db}", JWT_SECRET_KEY=leer('jwt'),
                    KARDEX_STORAGE_ROOT=str(storage), KARDEX_SECRETOS_DIR=str(RAIZ / 'secretos'), KARDEX_ENTREGA_LEGADO='0',
                    KARDEX_GRE_ENSAYO_SALIDA='1', KARDEX_GRE_EXTERNA_ENSAYO='1', KARDEX_ENSAYO_RECIBO=str(RECIBO_ENSAYO),
                    KARDEX_INSTANCIA=MARCA)  # UAT-004: identidad de instancia ligada por firma al alcance del simulador


def psql(sql, d=DB):
    r = subprocess.run([str(BIN / 'psql.exe'), '-h', '127.0.0.1', '-p', str(PG), '-U', 'postgres', '-w', '-d', d, '-v', 'ON_ERROR_STOP=1', '-At'], input=sql, env=env_su(), capture_output=True, text=True, encoding='utf-8')
    if r.returncode: raise SystemExit('PSQL_FALLO: ' + ocultar(r.stderr[:300]))
    return r.stdout.strip()


def esperar(p, nombre, t=120):
    fin = time.monotonic() + t
    while time.monotonic() < fin:
        if abierto(p): return
        time.sleep(.5)
    raise SystemExit(f'{nombre}_NO_ABRIO puerto {p}: ver {LOGS}')


def codigo_certificado():
    """El backend y el frontend servidos deben ser byte a byte los de SOURCE_CODE_HEAD (commits y árbol de trabajo)."""
    if FASE_BASE:  # fase de históricos: exactamente 5bd889d (UAT-010 certificado), sin cambios locales
        head = subprocess.run(['git', '-C', str(WT), 'rev-parse', 'HEAD'], capture_output=True, text=True).stdout.strip()
        sucio = subprocess.run(['git', '-C', str(WT), '-c', 'core.autocrlf=false', 'status', '--porcelain', '--untracked-files=no'], capture_output=True, text=True).stdout.strip()
        if head != SOURCE_CODE_HEAD or sucio: raise SystemExit(f'BASE_NO_ESPERADA {head[:7]}: se esperaba {SOURCE_CODE_HEAD[:7]} limpio; no se inicia')
        return
    rama = subprocess.run(['git', '-C', str(WT), 'branch', '--show-current'], capture_output=True, text=True).stdout.strip()
    if rama != RAMA: raise SystemExit(f'RAMA_NO_ESPERADA {rama}: se esperaba {RAMA}; no se inicia')
    # Instancia de revisión: rama aislada de UAT-010B (sobre 5bd889d); solo se exige esa rama.


def iniciar_pg():
    if abierto(PG): return
    LOGS.mkdir(exist_ok=True)
    args = f"-D {PGD} -l {LOGS / 'postgres.log'} -w -t 120 start"
    # DEV_UAT007: pg_ctl directo y desacoplado (en este equipo PowerShell tardaba más de 60 s en arrancar). El postmaster queda fuera del terminal.
    subprocess.Popen([str(BIN / 'pg_ctl.exe'), '-D', str(PGD), '-l', str(LOGS / 'postgres.log'), '-w', '-t', '300', 'start'], stdin=subprocess.DEVNULL,
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=0x08000000 | 0x00000200 | 0x01000000)
    esperar(PG, 'POSTGRES', 360)
    for _ in range(60):
        r = subprocess.run([str(BIN / 'pg_isready.exe'), '-h', '127.0.0.1', '-p', str(PG), '-d', 'postgres'], capture_output=True, stdin=subprocess.DEVNULL)
        if r.returncode == 0: return
        time.sleep(1)
    raise SystemExit('POSTGRES_NO_ACEPTA_CONEXIONES: ver logs/postgres.log')


def verificar_identidad():
    """Se detiene si el clúster del puerto no es el del recibo: nunca opera contra otro servidor."""
    r = json.loads(RECIBO.read_text(encoding='utf-8')); s = psql('SELECT system_identifier::text FROM pg_control_system()', 'postgres')
    if r.get('marca') != MARCA or s != r['system_identifier'] or r['port'] != PG or r['database'] != DB: raise SystemExit('IDENTIDAD_DE_CLUSTER_DISTINTA: operación cancelada')
    return s


def lanzar(nombre, cmd, cwd, env):
    """Sin consola y fuera del trabajo del terminal; PID registrado para detenerlo sin tocar procesos ajenos."""
    RUN.mkdir(exist_ok=True); LOGS.mkdir(exist_ok=True); log = open(LOGS / f'{nombre}.log', 'ab')
    p = subprocess.Popen(cmd, cwd=str(cwd), env=env, stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT, creationflags=0x08000000 | 0x00000200 | 0x01000000)
    (RUN / f'{nombre}.pid').write_text(str(p.pid)); return p


def iniciar_api():
    if not abierto(API):
        # UAT-004: con audit hook de red (logs/red_api.jsonl) para comprobar cero contactos externos.
        lanzar('api', [PY, str(HERR / 'lanzar_api_auditada.py'), str(API)], BACK, env_api())
    esperar(API, 'API', 180)


def iniciar_web():
    if not abierto(WEB):
        lanzar('web', ['node', 'node_modules/vite/bin/vite.js', 'preview', '--config', str(VITE_CFG), '--configLoader', 'native'], FRONT, base_env())
    esperar(WEB, 'WEB')


def pids_puerto(p):
    x = subprocess.run(['netstat', '-ano', '-p', 'TCP'], capture_output=True, text=True).stdout.splitlines()
    return sorted({l.split()[-1] for l in x if f'127.0.0.1:{p} ' in l and 'LISTENING' in l})


def linea_comando(pid):
    r = subprocess.run(['powershell', '-NoProfile', '-c', f'(Get-CimInstance Win32_Process -Filter "ProcessId={int(pid)}").CommandLine'], capture_output=True, text=True, encoding='utf-8', errors='replace')
    return r.stdout.strip()


def parar_proceso(nombre, puerto, firma):
    """Solo termina el proceso registrado por esta instancia o el que escucha en su puerto con su propia línea de comando."""
    archivo = RUN / f'{nombre}.pid'; candidatos = set(pids_puerto(puerto))
    if archivo.exists(): candidatos.add(archivo.read_text().strip())
    for pid in candidatos:
        cmd = linea_comando(pid)
        if cmd and firma in cmd: subprocess.run(['taskkill', '/T', '/F', '/PID', pid], capture_output=True, stdin=subprocess.DEVNULL)
        elif cmd: print(f'AVISO: el PID {pid} no pertenece a OWNER_UAT_V10; no se termina')
    archivo.unlink(missing_ok=True)
    for _ in range(40):
        if not abierto(puerto): return True
        time.sleep(.5)
    return False


def parar_api(): return parar_proceso('api', API, 'lanzar_api_auditada.py')


def parar_web(): return parar_proceso('web', WEB, str(VITE_CFG).replace('/', '\\')) or parar_proceso('web', WEB, 'vite.uat.config.mjs')


def parar_pg():
    if (PGD / 'postmaster.pid').exists():
        subprocess.run([str(BIN / 'pg_ctl.exe'), '-D', str(PGD), '-m', 'fast', '-w', '-t', '60', 'stop'], capture_output=True, timeout=90, stdin=subprocess.DEVNULL)
    return not abierto(PG) and not (PGD / 'postmaster.pid').exists()


def instalar_base(db=DB):
    """Base vacía de kardex_app en el clúster propio e instalador normal de la rama con la configuración ficticia."""
    psql(f'CREATE DATABASE {db} OWNER kardex_app', 'postgres'); psql(f'REVOKE ALL ON DATABASE {db} FROM PUBLIC', 'postgres')
    servidor = psql('SELECT system_identifier::text FROM pg_control_system()', 'postgres')
    adm = SEC / 'adm.tmp'; adm.write_text(leer('admin.uat'))
    try:
        r = subprocess.run([PY, 'scripts/instalar_cliente.py', '--config', str(HERR / 'cliente_uat.json'), '--expected-db', db, '--expected-host', '127.0.0.1', '--expected-port', str(PG),
                            '--expected-server', servidor, '--clave-archivo', str(adm), '--secretos-dir', str(RAIZ / 'secretos')], cwd=str(BACK),
                           env=env_api(db) | dict(KARDEX_INSTALL_DATABASE_URL=url_su(db)), capture_output=True, text=True, encoding='utf-8', errors='replace', stdin=subprocess.DEVNULL, timeout=600)
    finally:
        adm.unlink(missing_ok=True)
    LOGS.mkdir(exist_ok=True); (LOGS / 'instalacion.log').open('a', encoding='utf-8').write(ocultar(r.stdout + r.stderr)[-4000:] + '\n')
    if r.returncode: raise SystemExit('INSTALACION_FALLO: ver logs/instalacion.log')


def crear_recibo_ensayo():
    """Recibo firmado con el secreto de esta instalación: habilita solo modos rotulados de ensayo, nunca un despacho real."""
    r = subprocess.run([PY, 'scripts/recibo_ensayo.py', '--salida', str(RECIBO_ENSAYO), '--organizacion', ORG, '--confirmo-datos-sinteticos'], cwd=str(BACK), env=env_api(),
                       capture_output=True, text=True, encoding='utf-8', errors='replace', stdin=subprocess.DEVNULL, timeout=120)
    if r.returncode: raise SystemExit('RECIBO_ENSAYO_FALLO: ' + ocultar(r.stderr[-300:]))
    # UAT-004: alcance firmado del simulador de GRE (vigencia corta, ligado a esta instancia). Sin él, el simulador queda cerrado.
    r = subprocess.run([PY, 'scripts/recibo_simulador_gre.py', '--instancia', MARCA, '--dias', '14', '--confirmo-datos-sinteticos'], cwd=str(BACK), env=env_api(),
                       capture_output=True, text=True, encoding='utf-8', errors='replace', stdin=subprocess.DEVNULL, timeout=120)
    if r.returncode: raise SystemExit('ALCANCE_SIMULADOR_FALLO: ' + ocultar((r.stdout + r.stderr)[-300:]))
