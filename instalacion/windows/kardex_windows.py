"""GANVEXA KARDEX V10 — instalación local en Windows, sin Docker.

  instalar [--perfil EMPRESA|DEMO] [--config ORG.json] [--clave-archivo F] [--bundle DIR] [--sin-acceso-directo] [--no-abrir]
                         requisitos, dependencias, PostgreSQL propio, base nueva y primer administrador. Si ya está instalada, no la toca.
  abrir [--no-navegador] usa lo que ya funciona, inicia lo que falta (PostgreSQL -> API -> web), comprueba y abre el navegador.
  detener                detiene SOLO los procesos de esta instalación (web, API y su PostgreSQL).
  estado
  dependencias           entorno de Python, paquetes de la web y compilación (no toca datos).
  respaldar [--destino DIR]
  verificar-respaldo DIR restaura el respaldo en una base temporal, compara los conteos y elimina esa base temporal.
  restaurar DIR --confirmo
                         restaura en una base NUEVA y pasa la instalación a ella; la base anterior se conserva intacta.
  actualizar [--sin-git] respaldo, versión nueva (solo avance rápido, sin migraciones pendientes), dependencias y reinicio.
  acceso-directo         crea «GANVEXA KARDEX V10» en el escritorio.

Estructura: <BASE>\\Kardex (este código), <BASE>\\Datos, <BASE>\\Respaldos y <BASE>\\Logs, donde <BASE> es la carpeta que contiene
al código (o la variable KARDEX_BASE). Los secretos se generan en <BASE>\\Datos\\secrets y nunca van en argumentos, salida ni registros.
Solo usa la biblioteca estándar: la base de datos la preparan los scripts del backend (deploy/cloud-demo/init, backend/scripts).
"""
from pathlib import Path
import argparse, base64, datetime, getpass, glob, hashlib, json, os, re, secrets, shutil, socket, subprocess, sys, time
import urllib.error, urllib.request, zipfile

CODIGO = Path(__file__).resolve().parents[2]
BASE = Path(os.environ.get('KARDEX_BASE') or CODIGO.parent).resolve()
DATOS, RESPALDOS, LOGS = BASE / 'Datos', BASE / 'Respaldos', BASE / 'Logs'
INSTANCIA = DATOS / 'instancia.json'
PGDATA, SECRETOS, APP, PRIVADOS, RUN = (DATOS / n for n in ('pgdata', 'secrets', 'aplicacion', 'archivos-privados', 'run'))
BACKEND, FRONT, DEMO = CODIGO / 'backend', CODIGO / 'frontend', CODIGO / 'deploy' / 'cloud-demo'
VENV_PY = BACKEND / '.venv' / 'Scripts' / 'python.exe'
ENLACE_PRIVADOS = BACKEND / '.private_uploads'          # logos de la organización: el código los busca aquí (tenant_profile.py)
PUERTOS = dict(web=60787, api=60788, pg=60789)
SECRETOS_APP = ('postgres_superuser', 'kardex_app_db', 'gre_worker_db', 'jwt_secret', 'gre_envoltura')
DESACOPLADO = 0x00000008 | 0x00000200 | 0x08000000     # DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP | CREATE_NO_WINDOW
SIN_VENTANA = 0x08000000
PG_MINIMO = 16
NOMBRE_ACCESO = 'GANVEXA KARDEX V10'


class Falla(Exception):
    def __init__(self, mensaje, ayuda=''):
        super().__init__(mensaje); self.mensaje, self.ayuda = mensaje, ayuda


# ---------------------------------------------------------------- salida y registro (sin secretos)

def ocultar(texto):
    for n in (*SECRETOS_APP, 'admin_demo'):
        try:
            v = (SECRETOS / n).read_text(encoding='utf-8').strip()
        except OSError:
            continue
        if v:
            texto = texto.replace(v, '[secreto]')
    return texto


def registrar(texto):
    try:
        LOGS.mkdir(parents=True, exist_ok=True)
        with (LOGS / 'kardex-windows.log').open('a', encoding='utf-8') as f:
            f.write(f'{datetime.datetime.now():%Y-%m-%d %H:%M:%S} {ocultar(str(texto))}\n')
    except OSError:
        pass


def decir(texto):
    print(texto, flush=True); registrar(texto)


def ejecutar(nombre, cmd, *, env=None, cwd=None, timeout=1800, interactivo=False):
    """Ejecuta y guarda la salida (sin secretos) en Logs\\<nombre>.log. Devuelve (código, salida)."""
    LOGS.mkdir(parents=True, exist_ok=True)
    if interactivo:
        r = subprocess.run([str(x) for x in cmd], env=env, cwd=cwd, timeout=timeout)
        return r.returncode, ''
    r = subprocess.run([str(x) for x in cmd], env=env, cwd=cwd, capture_output=True, text=True, encoding='utf-8', errors='replace',
                       stdin=subprocess.DEVNULL, timeout=timeout, creationflags=SIN_VENTANA)
    salida = ocultar(r.stdout + r.stderr)
    with (LOGS / f'{nombre}.log').open('a', encoding='utf-8') as f:
        f.write(f'\n===== {datetime.datetime.now():%Y-%m-%d %H:%M:%S} código={r.returncode}\n{salida}')
    return r.returncode, salida


# ---------------------------------------------------------------- instancia

def leer_instancia(exigir_lista=True):
    if not INSTANCIA.exists():
        raise Falla(f'Kardex todavía no está instalado en {BASE}.', 'Ejecute Instalar-Kardex.cmd.')
    c = json.loads(INSTANCIA.read_text(encoding='utf-8'))
    if exigir_lista and c.get('estado') != 'LISTA':
        raise Falla('La instalación quedó incompleta.', 'Vuelva a ejecutar Instalar-Kardex.cmd: continúa donde quedó, sin borrar datos.')
    return c


def guardar_instancia(c):
    DATOS.mkdir(parents=True, exist_ok=True)
    temporal = INSTANCIA.with_suffix('.tmp')
    temporal.write_text(json.dumps(c, indent=1, ensure_ascii=False), encoding='utf-8'); temporal.replace(INSTANCIA)


def secreto(n):
    try:
        v = (SECRETOS / n).read_text(encoding='utf-8').strip()
    except OSError:
        raise Falla(f'Falta el secreto «{n}» en {SECRETOS}.', 'Restaure la carpeta Datos\\secrets desde su copia de seguridad.') from None
    if not v:
        raise Falla(f'El secreto «{n}» está vacío.')
    return v


def url_bd(c, usuario, base=None):
    clave = secreto({'postgres': 'postgres_superuser', 'kardex_app': 'kardex_app_db', 'gre_official_worker': 'gre_worker_db'}[usuario])
    return f"postgresql+psycopg://{usuario}:{clave}@127.0.0.1:{c['puertos']['pg']}/{base or c['base_datos']}"


def entorno_base(c):
    """El mismo entorno que x-entorno-api de deploy/cloud-demo/compose.yaml, con las rutas de esta instalación."""
    p = c['puertos']
    limpio = {k: v for k, v in os.environ.items() if not k.startswith('KARDEX_') and k not in ('DATABASE_URL', 'JWT_SECRET_KEY', 'PGPASSWORD')}
    e = dict(limpio, PYTHONDONTWRITEBYTECODE='1', PYTHONIOENCODING='utf-8', TZ='America/Lima',
             KARDEX_DEMO_SECRETS=str(SECRETOS), KARDEX_DEMO_DATA=str(APP), KARDEX_DEMO_PG_HOST='127.0.0.1', KARDEX_DEMO_PG_PORT=str(p['pg']),
             KARDEX_DEMO_DB=c['base_datos'], KARDEX_DEMO_BACKEND=str(BACKEND), KARDEX_DEMO_DEPLOY=str(CODIGO / 'deploy'),
             KARDEX_DEMO_API_PUERTO=str(p['api']), KARDEX_STORAGE_ROOT=str(APP / 'storage'), KARDEX_SECRETOS_DIR=str(APP / 'secretos'),
             KARDEX_ENTREGA_LEGADO='0', KARDEX_GRE_PREPARACION_DIR=str(APP / 'gre-material'), KARDEX_GRE_ENTORNO='ENSAYO',
             KARDEX_GRE_SECRETOS_DIR=str(APP / 'gre-custodia' / 'registros'), KARDEX_GRE_CLAVES_DIR=str(APP / 'gre-custodia' / 'claves'),
             KARDEX_LOGIN_LIMITE_IP='1', KARDEX_CLAVE_TEMPORAL_HORAS='24', KARDEX_CORS_ORIGENES='', KARDEX_OCULTAR_DOCS='1')
    if c['perfil'] == 'DEMO':   # GRE solo DEMO: simulador local, instancia rotulada de ensayo con recibo firmado
        e.update(KARDEX_GRE_ENSAYO_SALIDA='1', KARDEX_GRE_EXTERNA_ENSAYO='1', KARDEX_ENSAYO_RECIBO=str(APP / 'recibo_ensayo.json'),
                 KARDEX_GRE_MODO='DEMO', KARDEX_GRE_DEMO_DIR=str(APP / 'gre-demo'), KARDEX_GRE_DEMO_CLAVE_ENVOLTURA=str(SECRETOS / 'gre_envoltura'),
                 KARDEX_GRE_DEMO_WORKERS=str(APP / 'gre-workers' / 'workers.json'))
    return e


def entorno_api(c):
    return dict(entorno_base(c), DATABASE_URL=url_bd(c, 'kardex_app'), KARDEX_GRE_WORKER_URL=url_bd(c, 'gre_official_worker'),
                JWT_SECRET_KEY=secreto('jwt_secret'))


# ---------------------------------------------------------------- PostgreSQL

def buscar_postgresql():
    candidatos = []
    for p in glob.glob(os.path.join(os.environ.get('ProgramFiles', r'C:\Program Files'), 'PostgreSQL', '*', 'bin', 'pg_ctl.exe')):
        m = re.search(r'PostgreSQL[\\/](\d+)[\\/]', p)
        if m and int(m.group(1)) >= PG_MINIMO:
            candidatos.append((int(m.group(1)), Path(p).parent))
    if not candidatos:
        raise Falla(f'No se encontró PostgreSQL {PG_MINIMO} o superior.',
                    'Instálelo (requiere permisos de administrador) con:\n    winget install PostgreSQL.PostgreSQL.18\n'
                    'y vuelva a ejecutar Instalar-Kardex.cmd. Kardex usa sus propios datos y puerto; no necesita el servicio 5432.')
    return max(candidatos)


def bin_pg(c):
    b = Path(c['postgresql_bin'])
    if not (b / 'pg_ctl.exe').exists():
        raise Falla(f'No se encuentra PostgreSQL en {b}.', f'Reinstale PostgreSQL {c.get("postgresql_version", "")} (winget install PostgreSQL.PostgreSQL.18).')
    return b


def pg(c, herramienta, *args, env=None, salida=None):
    with (LOGS / 'postgresql-herramientas.log').open('ab') as f:   # el servidor hereda los descriptores: a archivo, nunca a una tubería
        return subprocess.run([str(bin_pg(c) / herramienta), *[str(a) for a in args]], stdout=salida or f, stderr=subprocess.STDOUT,
                              stdin=subprocess.DEVNULL, env=env, creationflags=SIN_VENTANA).returncode


def env_su(c):
    return dict(os.environ, PGPASSWORD=secreto('postgres_superuser'), PGCONNECT_TIMEOUT='10')


def psql(c, sql, base='postgres'):
    r = subprocess.run([str(bin_pg(c) / 'psql.exe'), '-h', '127.0.0.1', '-p', str(c['puertos']['pg']), '-U', 'postgres', '-d', base, '-v', 'ON_ERROR_STOP=1',
                        '-At', '-c', sql], env=env_su(c), capture_output=True, text=True, encoding='utf-8', errors='replace', creationflags=SIN_VENTANA)
    if r.returncode:
        raise Falla('PostgreSQL rechazó una consulta de mantenimiento.', ocultar(r.stderr.strip())[-600:])
    return r.stdout.strip()


def pg_activo(c):
    return pg(c, 'pg_ctl.exe', 'status', '-D', PGDATA) == 0


def iniciar_pg(c):
    puerto = c['puertos']['pg']
    if pg_activo(c):
        if not esperar(lambda: escucha(puerto), 30):
            raise Falla(f'El PostgreSQL de Kardex está iniciado pero no atiende en el puerto {puerto}.', f'Revise {LOGS / "postgresql.log"}')
        decir(f'  PostgreSQL ({puerto}): ya estaba funcionando'); return
    if escucha(puerto):
        raise Falla(f'El puerto {puerto} (PostgreSQL de Kardex) lo usa otro programa.',
                    'Kardex no cierra programas ajenos. Libere el puerto o cambie "pg" en Datos\\instancia.json.')
    if not (PGDATA / 'PG_VERSION').exists():
        raise Falla(f'No existen los datos de PostgreSQL en {PGDATA}.', 'Si es una instalación nueva, ejecute Instalar-Kardex.cmd.')
    decir(f'  PostgreSQL ({puerto}): iniciando...')
    r = pg(c, 'pg_ctl.exe', 'start', '-D', PGDATA, '-l', LOGS / 'postgresql.log', '-w', '-t', '120',
           '-o', f'-h 127.0.0.1 -p {puerto} -c shared_buffers=128MB -c max_connections=40')
    if r or not pg_activo(c):
        raise Falla('PostgreSQL no pudo iniciar.', f'Revise {LOGS / "postgresql.log"} (por ejemplo, disco lleno o permisos de la carpeta Datos).')
    if not esperar(lambda: pg(c, 'pg_isready.exe', '-h', '127.0.0.1', '-p', puerto) == 0, 60):
        raise Falla('PostgreSQL inició pero no acepta conexiones.', f'Revise {LOGS / "postgresql.log"}')
    decir('  PostgreSQL: listo')


def detener_pg(c):
    if not pg_activo(c):
        decir('  PostgreSQL: ya estaba detenido'); return
    pg(c, 'pg_ctl.exe', 'stop', '-D', PGDATA, '-m', 'fast', '-w', '-t', '120')
    if pg_activo(c):
        raise Falla('PostgreSQL no se detuvo.', f'Revise {LOGS / "postgresql.log"}')
    decir('  PostgreSQL: detenido')


# ---------------------------------------------------------------- procesos propios (API y web)

def escucha(puerto):
    with socket.socket() as s:
        s.settimeout(1)
        return s.connect_ex(('127.0.0.1', int(puerto))) == 0


def esperar(condicion, segundos):
    fin = time.monotonic() + segundos
    while time.monotonic() < fin:
        try:
            if condicion():
                return True
        except Exception:
            pass
        time.sleep(0.5)
    return False


def proceso(pid=None, puerto=None):
    """PID y línea de comando de un proceso, o del que escucha en el puerto. None si no existe."""
    if puerto is not None:
        sel = (f'$c=Get-NetTCPConnection -LocalPort {int(puerto)} -State Listen -ErrorAction SilentlyContinue|Select-Object -First 1;'
               'if(-not $c){exit};$id=$c.OwningProcess;')
    else:
        sel = f'$id={int(pid)};'
    ps = sel + ('$p=Get-CimInstance Win32_Process -Filter "ProcessId=$id" -ErrorAction SilentlyContinue;'
                'if($p){[pscustomobject]@{pid=$id;cmd=[string]$p.CommandLine}|ConvertTo-Json -Compress}')
    r = subprocess.run(['powershell.exe', '-NoProfile', '-NonInteractive', '-Command', ps], capture_output=True, text=True,
                       encoding='utf-8', errors='replace', creationflags=SIN_VENTANA, timeout=60)
    return json.loads(r.stdout) if r.stdout.strip() else None


def firma(servicio, c):
    """Texto que solo aparece en la línea de comando de los procesos de ESTA instalación."""
    norm = lambda p: str(p).replace('\\', '/').lower()
    if servicio == 'api':
        return [norm(BACKEND), 'uvicorn', f"--port {c['puertos']['api']}"]
    return [norm(RUN / 'vite.kardex.mjs'), 'vite']


def es_propio(info, servicio, c):
    cmd = (info or {}).get('cmd', '').replace('\\', '/').replace('"', '').lower()
    return bool(cmd) and all(t in cmd for t in firma(servicio, c))


def pids_guardados():
    try:
        return json.loads((RUN / 'procesos.json').read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return {}


def guardar_pid(servicio, pid):
    d = pids_guardados(); d[servicio] = pid
    RUN.mkdir(parents=True, exist_ok=True); (RUN / 'procesos.json').write_text(json.dumps(d), encoding='utf-8')


def matar(pid):
    subprocess.run(['taskkill', '/PID', str(pid), '/T', '/F'], capture_output=True, creationflags=SIN_VENTANA)


def detener_servicio(servicio, c):
    puerto = c['puertos'][servicio]; nombre = {'api': 'API', 'web': 'Web'}[servicio]
    candidatos = [proceso(puerto=puerto)]
    if pids_guardados().get(servicio):
        candidatos.append(proceso(pid=pids_guardados()[servicio]))
    detenidos = 0
    for info in candidatos:
        if info and es_propio(info, servicio, c):     # nunca un proceso ajeno, aunque haya heredado un PID guardado
            matar(info['pid']); detenidos += 1
    ocupado = proceso(puerto=puerto)
    if ocupado and not es_propio(ocupado, servicio, c):
        decir(f'  {nombre} ({puerto}): el puerto lo usa otro programa (PID {ocupado["pid"]}); no se cierra.')
    elif not esperar(lambda: not escucha(puerto), 20):
        raise Falla(f'{nombre} no se detuvo en el puerto {puerto}.')
    else:
        decir(f'  {nombre} ({puerto}): ' + ('detenida' if detenidos else 'ya estaba detenida'))


def http(url, timeout=5):
    try:
        with urllib.request.urlopen(url, timeout=timeout) as r:
            return r.status, r.read(4096)
    except urllib.error.HTTPError as e:
        return e.code, b''
    except (urllib.error.URLError, OSError):
        return 0, b''                       # nadie escucha todavía (o ya se detuvo)


def api_sana(puerto):
    # Una ruta protegida responde 401 sin credenciales: la API está viva y nunca sirve datos sin token (deploy/cloud-demo/init/salud.py).
    return http(f'http://127.0.0.1:{puerto}/api/almacenes/operativos')[0] == 401


def web_sana(c):
    estado, cuerpo = http(f"http://127.0.0.1:{c['puertos']['web']}/")
    return estado == 200 and b'id="root"' in cuerpo and api_sana(c['puertos']['web'])   # la web y su paso /api hacia la API


def asegurar_privados():
    """Los logos subidos viven en Datos; el backend los busca en backend\\.private_uploads (enlace de directorio, sin tocar el código)."""
    PRIVADOS.mkdir(parents=True, exist_ok=True)
    if ENLACE_PRIVADOS.is_junction():
        if os.path.normcase(os.path.realpath(ENLACE_PRIVADOS)) == os.path.normcase(str(PRIVADOS.resolve())):
            return
        os.rmdir(ENLACE_PRIVADOS)          # quita solo el enlace (apuntaba a otra carpeta Datos); su contenido no se toca
    elif ENLACE_PRIVADOS.exists():
        if any(ENLACE_PRIVADOS.iterdir()):
            decir(f'  Aviso: {ENLACE_PRIVADOS} tiene archivos propios; no se modifica (cópielos a {PRIVADOS} cuando pueda).')
            return
        ENLACE_PRIVADOS.rmdir()            # carpeta vacía: se reemplaza por el enlace a Datos
    r = subprocess.run(['cmd', '/c', 'mklink', '/J', str(ENLACE_PRIVADOS), str(PRIVADOS)], capture_output=True, creationflags=SIN_VENTANA)
    if r.returncode:
        raise Falla('No se pudo enlazar la carpeta de archivos privados.', f'{ENLACE_PRIVADOS} -> {PRIVADOS}')


def iniciar_api(c):
    puerto = c['puertos']['api']; info = proceso(puerto=puerto)
    if info:
        if not es_propio(info, 'api', c):
            raise Falla(f'El puerto {puerto} (API de Kardex) lo usa otro programa (PID {info["pid"]}).',
                        'Kardex no cierra programas ajenos. Libere el puerto o cambie "api" en Datos\\instancia.json.')
        if esperar(lambda: api_sana(puerto), 60):
            decir(f'  API ({puerto}): ya estaba funcionando'); return
        raise Falla(f'La API de Kardex está iniciada pero no responde.', f'Ejecute Detener-Kardex.cmd y vuelva a abrir. Revise {LOGS / "api.log"}')
    if not VENV_PY.exists():
        raise Falla('Falta el entorno de Python de Kardex.', 'Ejecute Instalar-Kardex.cmd.')
    asegurar_privados()
    decir(f'  API ({puerto}): iniciando...')
    with (LOGS / 'api.log').open('ab') as log:
        p = subprocess.Popen([str(VENV_PY), '-m', 'uvicorn', 'app.main:app', '--app-dir', str(BACKEND), '--host', '127.0.0.1', '--port', str(puerto),
                              '--workers', '1', '--no-server-header'], cwd=str(BACKEND), env=entorno_api(c), stdout=log, stderr=subprocess.STDOUT,
                             stdin=subprocess.DEVNULL, creationflags=DESACOPLADO)
    guardar_pid('api', p.pid)
    if not esperar(lambda: api_sana(puerto), 180):
        raise Falla('La API no respondió en 3 minutos.', f'Revise {LOGS / "api.log"}')
    decir('  API: lista')


def iniciar_web(c):
    puerto = c['puertos']['web']; info = proceso(puerto=puerto)
    if info:
        if not es_propio(info, 'web', c):
            raise Falla(f'El puerto {puerto} (web de Kardex) lo usa otro programa (PID {info["pid"]}).',
                        'Kardex no cierra programas ajenos. Libere el puerto o cambie "web" en Datos\\instancia.json.')
        if esperar(lambda: web_sana(c), 30):
            decir(f'  Web ({puerto}): ya estaba funcionando'); return
        raise Falla('La web de Kardex está iniciada pero no responde.', f'Ejecute Detener-Kardex.cmd y vuelva a abrir. Revise {LOGS / "web.log"}')
    node = shutil.which('node')
    if not node:
        raise Falla('No se encontró Node.js.', 'Instálelo con:  winget install OpenJS.NodeJS.LTS')
    if not (FRONT / 'dist' / 'index.html').exists() or not (FRONT / 'node_modules' / 'vite' / 'bin' / 'vite.js').exists():
        raise Falla('Falta compilar la web de Kardex.', 'Ejecute Instalar-Kardex.cmd.')
    RUN.mkdir(parents=True, exist_ok=True); cfg = RUN / 'vite.kardex.mjs'
    cfg.write_text("export default { root: %s, build: { outDir: 'dist' }, preview: { host: '127.0.0.1', port: %d, strictPort: true, "
                   "proxy: { '/api': { target: 'http://127.0.0.1:%d', changeOrigin: true } } } };\n"
                   % (json.dumps(FRONT.as_posix()), puerto, c['puertos']['api']), encoding='utf-8')
    decir(f'  Web ({puerto}): iniciando...')
    env = {k: v for k, v in os.environ.items() if not k.startswith('KARDEX_') and k not in ('DATABASE_URL', 'JWT_SECRET_KEY', 'PGPASSWORD')}
    with (LOGS / 'web.log').open('ab') as log:
        p = subprocess.Popen([node, 'node_modules/vite/bin/vite.js', 'preview', '--config', str(cfg), '--configLoader', 'native'], cwd=str(FRONT),
                             env=env, stdout=log, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, creationflags=DESACOPLADO)
    guardar_pid('web', p.pid)
    if not esperar(lambda: web_sana(c), 90):
        raise Falla('La web no respondió en 90 segundos.', f'Revise {LOGS / "web.log"}')
    decir('  Web: lista')


# ---------------------------------------------------------------- comandos de uso diario

def bloqueo():
    RUN.mkdir(parents=True, exist_ok=True); ruta = RUN / 'abrir.lock'
    if ruta.exists() and time.time() - ruta.stat().st_mtime > 600:
        ruta.unlink(missing_ok=True)     # quedó de un intento interrumpido hace más de 10 minutos
    try:
        os.close(os.open(ruta, os.O_CREAT | os.O_EXCL)); return ruta
    except FileExistsError:
        raise Falla('Kardex ya se está abriendo en otra ventana.', 'Espere unos segundos; si no termina, vuelva a intentarlo en 10 minutos.') from None


def abrir(a):
    c = leer_instancia(); candado = bloqueo()
    try:
        decir(f'GANVEXA KARDEX V10 — {BASE}')
        iniciar_pg(c); iniciar_api(c); iniciar_web(c)
    finally:
        candado.unlink(missing_ok=True)
    url = f"http://127.0.0.1:{c['puertos']['web']}"
    decir(f'Kardex está listo: {url}')
    if not getattr(a, 'no_navegador', False):
        os.startfile(url)


def detener(a=None):
    c = leer_instancia(exigir_lista=False)
    decir('Deteniendo GANVEXA KARDEX V10 (solo los procesos de esta instalación)...')
    detener_servicio('web', c); detener_servicio('api', c); detener_pg(c)
    decir('Kardex quedó detenido. Sus datos se conservan en ' + str(DATOS))


def estado(a=None):
    c = leer_instancia(exigir_lista=False)
    r = dict(instalacion=str(BASE), perfil=c['perfil'], base_datos=c['base_datos'], postgresql=pg_activo(c), api=api_sana(c['puertos']['api']),
             web=web_sana(c), url=f"http://127.0.0.1:{c['puertos']['web']}", version=version_codigo())
    decir(json.dumps(r, ensure_ascii=False))
    return r


def version_codigo():
    r = subprocess.run(['git', '-C', str(CODIGO), 'rev-parse', '--short', 'HEAD'], capture_output=True, text=True, creationflags=SIN_VENTANA)
    return r.stdout.strip() or 'desconocida'


# ---------------------------------------------------------------- dependencias

def huella(*rutas):
    h = hashlib.sha256()
    for r in rutas:
        h.update(Path(r).read_bytes())
    return h.hexdigest()


def comprobar_requisitos():
    problemas = []
    if sys.version_info < (3, 12):
        problemas.append('Python 3.12 o superior (recomendado 3.14):  winget install Python.Python.3.14')
    if not shutil.which('node') or not shutil.which('npm'):
        problemas.append('Node.js 20 o superior:  winget install OpenJS.NodeJS.LTS')
    else:
        v = subprocess.run([shutil.which('node'), '--version'], capture_output=True, text=True).stdout.strip().lstrip('v')
        if int((v.split('.') or ['0'])[0] or 0) < 20:
            problemas.append(f'Node.js 20 o superior (tiene {v}):  winget upgrade OpenJS.NodeJS.LTS')
    try:
        buscar_postgresql()
    except Falla as f:
        problemas.append(f'PostgreSQL {PG_MINIMO} o superior:  winget install PostgreSQL.PostgreSQL.18  (pide permisos de administrador)')
    libre = shutil.disk_usage(BASE).free / 2**30
    if libre < 2:
        problemas.append(f'Al menos 2 GB libres en el disco de {BASE} (hay {libre:.1f} GB)')
    if problemas:
        raise Falla('Faltan requisitos para instalar Kardex:\n    - ' + '\n    - '.join(problemas),
                    'Instálelos (los comandos winget se ejecutan en una ventana de PowerShell o Símbolo del sistema), cierre esta ventana '
                    'y vuelva a ejecutar Instalar-Kardex.cmd.')
    decir(f'  Requisitos: Python {sys.version.split()[0]}, Node {subprocess.run([shutil.which("node"), "--version"], capture_output=True, text=True).stdout.strip()}, '
          f'PostgreSQL {buscar_postgresql()[0]}: correctos')


def perfil_actual(defecto='EMPRESA'):
    return leer_instancia(exigir_lista=False).get('perfil', defecto) if INSTANCIA.exists() else defecto


def dependencias(a=None, forzar_compilacion=False, perfil=None):
    perfil = perfil or perfil_actual()
    decir('Preparando dependencias (puede tardar unos minutos la primera vez)...')
    if not VENV_PY.exists():
        decir('  Python: creando entorno virtual')
        if ejecutar('instalacion-python', [sys.executable, '-m', 'venv', BACKEND / '.venv'])[0]:
            raise Falla('No se pudo crear el entorno de Python.', f'Revise {LOGS / "instalacion-python.log"}')
    marca = BACKEND / '.venv' / 'kardex-dependencias.json'
    previa = json.loads(marca.read_text()) if marca.exists() else {}
    req = huella(BACKEND / 'requirements.txt')
    if previa.get('requirements') != req:
        decir('  Python: instalando paquetes del backend')
        if ejecutar('instalacion-python', [VENV_PY, '-m', 'pip', 'install', '--disable-pip-version-check', '--no-input', '-r',
                                           BACKEND / 'requirements.txt'], timeout=3600)[0]:
            raise Falla('No se pudieron instalar los paquetes de Python.', f'Revise {LOGS / "instalacion-python.log"} (¿conexión a Internet?).')
    if ejecutar('instalacion-python', [VENV_PY, '-c', 'import fastapi, uvicorn, sqlalchemy, psycopg, alembic, cryptography, lxml'])[0]:
        raise Falla('El entorno de Python está incompleto.', f'Revise {LOGS / "instalacion-python.log"}')
    previa['requirements'] = req; marca.write_text(json.dumps(previa))
    npm = shutil.which('npm')
    if not npm:
        raise Falla('No se encontró npm (Node.js).', 'Instálelo con:  winget install OpenJS.NodeJS.LTS')
    lock = huella(FRONT / 'package-lock.json')
    marca_web = FRONT / 'node_modules' / '.kardex-dependencias.json'
    if not marca_web.exists() or json.loads(marca_web.read_text()).get('lock') != lock:
        decir('  Web: instalando paquetes (npm ci)')
        if ejecutar('instalacion-web', [npm, 'ci', '--no-audit', '--no-fund'], cwd=FRONT, timeout=3600)[0]:
            raise Falla('No se pudieron instalar los paquetes de la web.', f'Revise {LOGS / "instalacion-web.log"}')
        marca_web.write_text(json.dumps(dict(lock=lock))); forzar_compilacion = True
    version = version_codigo(); marca_dist = FRONT / 'dist' / '.kardex-compilacion.json'
    previa_dist = json.loads(marca_dist.read_text()) if marca_dist.exists() else {}
    if forzar_compilacion or previa_dist != dict(version=version, perfil=perfil) or not (FRONT / 'dist' / 'index.html').exists():
        decir(f'  Web: compilando (perfil {perfil})')
        env = {k: v for k, v in os.environ.items() if not k.startswith('VITE_')}
        if perfil == 'DEMO':
            env['VITE_KARDEX_DEMO'] = '1'       # aviso «DEMO · datos ficticios», como deploy/cloud-demo/docker/web.Dockerfile
        if ejecutar('instalacion-web', [npm, 'run', 'build'], cwd=FRONT, env=env, timeout=3600)[0]:
            raise Falla('No se pudo compilar la web.', f'Revise {LOGS / "instalacion-web.log"}')
        marca_dist.write_text(json.dumps(dict(version=version, perfil=perfil)))
    decir('  Dependencias: listas')


# ---------------------------------------------------------------- instalación nueva

def ruc_valido(ruc):
    """Igual que app/services/gre_catalogos.ruc_valido: 11 dígitos, prefijo válido y dígito verificador módulo 11."""
    if not (len(ruc) == 11 and ruc.isdigit() and ruc[:2] in ('10', '15', '16', '17', '20')):
        return False
    resto = sum(int(d) * w for d, w in zip(ruc[:10], (5, 4, 3, 2, 7, 6, 5, 4, 3, 2))) % 11
    return int(ruc[10]) == (11 - resto) % 10


def pedir(etiqueta, defecto='', valido=None, error='Valor no válido.'):
    while True:
        v = input(f'  {etiqueta}' + (f' [{defecto}]' if defecto else '') + ': ').strip() or defecto
        if v and (valido is None or valido(v)):
            return v
        print(f'    {error}' if v else '    Este dato es obligatorio.')


def si_no(etiqueta, defecto=True):
    v = input(f'  {etiqueta} [{"S/n" if defecto else "s/N"}]: ').strip().lower()
    return defecto if not v else v in ('s', 'si', 'sí', 'y', 'yes')


def preguntar_organizacion():
    print('\nDatos de SU organización (no se cargan datos de ejemplo). Podrá completar el resto dentro de Kardex.')
    nombre = pedir('Nombre comercial de la organización')
    sugerido = re.sub(r'[^A-Z0-9_]', '', re.sub(r'\s+', '_', nombre.upper()))[:30] or 'MI_EMPRESA'
    if not sugerido[0].isalpha():
        sugerido = 'ORG_' + sugerido
    codigo = pedir('Código interno (MAYÚSCULAS, sin espacios)', sugerido, lambda v: re.fullmatch(r'[A-Z][A-Z0-9_]{1,49}', v),
                   'Use letras mayúsculas, números o _; empiece con una letra.')
    razon = pedir('Razón social', nombre.upper())
    ruc = pedir('RUC (11 dígitos)', '', ruc_valido, 'RUC no válido (revise los 11 dígitos).')
    domicilio = pedir('Domicilio fiscal')
    direccion = pedir('Dirección que aparecerá en los documentos', domicilio)
    almacen = pedir('Nombre del almacén principal', 'Almacén Principal')
    ubigeo = pedir('Ubigeo de esa dirección (6 dígitos INEI; p. ej. 150101 = Lima, Lima, Lima)', '',
                   lambda v: re.fullmatch(r'(0[1-9]|1[0-9]|2[0-5])[0-9]{4}', v), 'Escriba los 6 dígitos del ubigeo INEI.')
    usuario = pedir('Usuario del administrador', 'admin', lambda v: re.fullmatch(r'[a-z0-9._-]{3,50}', v),
                    'Use 3 a 50 letras minúsculas, números, punto, guion o guion bajo.')
    nombre_admin = pedir('Nombre completo del administrador', f'Administrador {nombre}')
    modulos = ['adjuntos', 'inventario_fisico']
    if si_no('¿Activar Guías de remisión (GRE)? La emisión real ante SUNAT queda DESACTIVADA hasta habilitarla aparte'):
        modulos.append('gre')
    # Un almacén con dirección exige su ubigeo (ck_almacenes_ubicacion_completa); la GRE lo usa como punto de partida.
    almacenes = [dict(codigo='ALM-PRINCIPAL', nombre=almacen, direccion=direccion, ubigeo=ubigeo, rol_operativo='PRINCIPAL')]
    if si_no('¿Activar Seguridad y Salud (HSE: EPP, inspecciones)? Crea también un almacén de EPP', False):
        modulos.append('hse'); almacenes.append(dict(codigo='ALM-EPP', nombre='Almacén EPP', direccion=direccion, ubigeo=ubigeo, rol_operativo='EPP'))
    if si_no('¿Activar el portal de proveedores?', False):
        modulos.append('portal_proveedores')
    return dict(operador='instalador-windows', organizacion=dict(codigo=codigo, nombre=nombre, razon_social=razon, ruc=ruc,
                domicilio_fiscal=domicilio, direccion_documentos=direccion), administrador=dict(usuario=usuario, nombre=nombre_admin),
                almacenes=almacenes, proyectos=[], areas_requerimiento=[dict(codigo='GENERAL', nombre='General', almacenes=['ALM-PRINCIPAL'],
                catalogo='TODOS_ACTIVOS')], modulos=modulos)


def pedir_clave(usuario):
    print(f'\nContraseña del administrador «{usuario}» (no se muestra al escribir; mínimo 10 caracteres).')
    while True:
        c1 = getpass.getpass('  Contraseña: ')
        if not 10 <= len(c1) <= 128:
            print('    Debe tener entre 10 y 128 caracteres.'); continue
        if c1.lower() in (usuario.lower(), 'admin12345', '1234567890', 'contraseña', 'password12'):
            print('    Elija una contraseña menos predecible.'); continue
        if getpass.getpass('  Repita la contraseña: ') != c1:
            print('    No coinciden; inténtelo de nuevo.'); continue
        return c1


def generar_secretos(perfil):
    SECRETOS.mkdir(parents=True, exist_ok=True)
    for n in ('postgres_superuser', 'kardex_app_db', 'gre_worker_db', 'jwt_secret'):   # hex: nunca hay que escapar la URL (comun.url)
        if not (SECRETOS / n).exists():
            (SECRETOS / n).write_text(secrets.token_hex(32), encoding='utf-8')
    if not (SECRETOS / 'gre_envoltura').exists():
        (SECRETOS / 'gre_envoltura').write_text(base64.b64encode(os.urandom(32)).decode(), encoding='utf-8')
    if perfil == 'DEMO' and not (SECRETOS / 'admin_demo').exists():
        (SECRETOS / 'admin_demo').write_text('Demo-' + secrets.token_urlsafe(14), encoding='utf-8')
    subprocess.run(['icacls', str(SECRETOS), '/inheritance:r', '/grant:r', f'{os.environ.get("USERNAME", "")}:(OI)(CI)F',
                    '*S-1-5-18:(OI)(CI)F'], capture_output=True, creationflags=SIN_VENTANA)   # solo esta cuenta y SYSTEM


def crear_cluster(c):
    if (PGDATA / 'PG_VERSION').exists():
        return
    if PGDATA.exists() and any(PGDATA.iterdir()):
        raise Falla(f'{PGDATA} existe y no es un clúster de PostgreSQL.', 'Revíselo a mano: Kardex no borra carpetas de datos.')
    decir('  PostgreSQL: creando el clúster de datos de Kardex')
    clave = RUN / 'pw.tmp'; RUN.mkdir(parents=True, exist_ok=True); clave.write_text(secreto('postgres_superuser'), encoding='utf-8')
    try:
        r = pg(c, 'initdb.exe', '-D', PGDATA, '-U', 'postgres', '--auth-local=scram-sha-256', '--auth-host=scram-sha-256', '--pwfile', clave,
               '-E', 'UTF8', '--locale=C', '--no-instructions')
    finally:
        clave.unlink(missing_ok=True)
    if r:
        raise Falla('No se pudo crear el clúster de PostgreSQL.', f'Revise {LOGS / "postgresql-herramientas.log"}')


def init_demo(c, *args, extra=None, interactivo=False):
    nombre = 'instalacion-base'
    codigo, salida = ejecutar(nombre, [VENV_PY, '-B', DEMO / 'init' / 'init_demo.py', *args], env=dict(entorno_base(c), **(extra or {})),
                              cwd=BACKEND, interactivo=interactivo)
    if codigo:
        raise Falla(f'Falló el paso de base de datos «{args[0]}».', salida.strip()[-800:] + f'\nDetalle: {LOGS / (nombre + ".log")}')
    return salida


def instalar_base_empresa(c, a):
    base = c['base_datos']
    existe = psql(c, f"SELECT count(*) FROM pg_database WHERE datname='{base}'") == '1'
    if existe and psql(c, "SELECT to_regclass('public.alembic_version') IS NOT NULL", base) == 't':
        organizaciones, usuarios = (int(x) for x in psql(c, 'SELECT (SELECT count(*) FROM tenants), (SELECT count(*) FROM usuarios)', base).split('|'))
        if usuarios:
            decir('  Base de datos: ya instalada (se conserva)'); return
        if organizaciones:
            raise Falla(f'La base {base} tiene organizaciones pero ningún usuario.', 'Revísela a mano: Kardex no borra bases con datos.')
        # instalar_cliente.py migra en una transacción y crea la organización en otra: si la segunda falló, la base solo tiene el
        # esquema y los catálogos técnicos que este mismo instalador acaba de crear (cero organizaciones y cero usuarios).
        decir('  Base de datos: quedó a medio instalar (sin organización ni usuarios); se vuelve a crear vacía')
        psql(c, f'DROP DATABASE {base} WITH (FORCE)'); existe = False
    if not existe:
        init_demo(c, 'permisos', '--solo-roles')                       # kardex_app, grupos GRE y worker oficial con sus contraseñas
        psql(c, f'CREATE DATABASE {base} OWNER kardex_app'); psql(c, f'REVOKE ALL ON DATABASE {base} FROM PUBLIC')
    servidor = psql(c, 'SELECT system_identifier::text FROM pg_control_system()')
    org = DATOS / 'organizacion-inicial.json'
    if a.config:
        cfg = json.loads(Path(a.config).read_text(encoding='utf-8'))
    elif org.exists() and si_no(f'Se encontró {org} de un intento anterior. ¿Usarlo?'):
        cfg = json.loads(org.read_text(encoding='utf-8'))
    else:
        cfg = preguntar_organizacion()
    if not ruc_valido(cfg['organizacion']['ruc']):
        raise Falla('El RUC de la organización no es válido.')
    org.write_text(json.dumps(cfg, indent=1, ensure_ascii=False), encoding='utf-8')
    clave = RUN / 'clave_admin.tmp'
    clave.write_text(Path(a.clave_archivo).read_text(encoding='utf-8').strip() if a.clave_archivo else pedir_clave(cfg['administrador']['usuario']),
                     encoding='utf-8')
    decir('  Base de datos: creando esquema completo, roles, permisos, catálogos técnicos y su organización (sin datos de ejemplo)')
    try:
        codigo, salida = ejecutar('instalacion-base', [VENV_PY, '-B', BACKEND / 'scripts' / 'instalar_cliente.py', '--config', org,
                                  '--expected-db', base, '--expected-host', '127.0.0.1', '--expected-port', c['puertos']['pg'],
                                  '--expected-server', servidor, '--clave-archivo', clave, '--secretos-dir', APP / 'secretos'],
                                  env=dict(entorno_api(c), KARDEX_INSTALL_DATABASE_URL=url_bd(c, 'postgres')), cwd=BACKEND)
    finally:
        clave.unlink(missing_ok=True)
    if codigo or 'INSTALACION' not in salida:
        raise Falla('No se pudo instalar la base de datos de Kardex.', salida.strip()[-800:])
    c['organizacion'] = cfg['organizacion']['codigo']; c['administrador'] = cfg['administrador']['usuario']
    decir('  Base de datos: lista')


def instalar_base_demo(c, a):
    extra = dict(KARDEX_DEMO_CONFIG=str(DEMO / 'config' / 'organizacion_demo.json'))
    salida = init_demo(c, 'base', extra=extra)                          # mismo instalador; organización y datos 100 % ficticios
    decir('  ' + (salida.strip().splitlines() or ['Base DEMO'])[-1])
    c['organizacion'] = 'GANVEXA_DEMO'; c['administrador'] = 'admin.demo'
    guardar_instancia(c); iniciar_api(c)
    marca = APP / 'SEMILLA_DEMO.json'
    if not marca.exists():
        decir('  DEMO: cargando datos ficticios por la API')
        codigo, salida = ejecutar('instalacion-demo', [VENV_PY, '-B', DEMO / 'init' / 'sembrar_demo.py'],
                                  env=dict(entorno_base(c), **extra, KARDEX_DEMO_API=f"http://127.0.0.1:{c['puertos']['api']}",
                                           KARDEX_DEMO_SALIDA=str(DATOS / 'credenciales-demo')), cwd=BACKEND)
        if codigo:
            raise Falla('No se pudieron cargar los datos DEMO.', salida.strip()[-800:])
    if a.bundle:
        decir('  DEMO: material GRE DEMO (paquete XSD público y certificados sintéticos)')
        init_demo(c, 'gre', '--bundle', a.bundle)
    else:
        decir('  DEMO: sin --bundle no se prepara el material GRE DEMO (ver INSTALACION_WINDOWS.md).')
    (DATOS / 'credenciales-demo').mkdir(exist_ok=True)
    shutil.copyfile(SECRETOS / 'admin_demo', DATOS / 'credenciales-demo' / 'admin.demo.txt')


def instalar(a):
    decir(f'== Instalación de GANVEXA KARDEX V10 en {BASE} ==')
    if INSTANCIA.exists() and leer_instancia(exigir_lista=False).get('estado') == 'LISTA':
        decir('Kardex ya está instalado aquí: no se modifica ningún dato. Se revisan dependencias y se abre.')
        comprobar_requisitos(); dependencias()
        if not a.sin_acceso_directo:
            acceso_directo()
        if not a.no_abrir:
            abrir(a)
        return
    comprobar_requisitos()
    for d in (DATOS, RESPALDOS, LOGS, RUN, APP, PRIVADOS):
        d.mkdir(parents=True, exist_ok=True)
    dependencias(perfil=perfil_actual(a.perfil))
    if INSTANCIA.exists():
        c = leer_instancia(exigir_lista=False); decir('  Continuando una instalación anterior incompleta (no se borra nada)')
    else:
        version, binario = buscar_postgresql()
        if a.perfil == 'DEMO':
            decir('  Perfil DEMO: organización y datos 100 % FICTICIOS, GRE solo simulada. No usar con datos reales.')
        puertos = dict(PUERTOS)
        if a.puertos:
            puertos = dict(zip(('web', 'api', 'pg'), (int(x) for x in a.puertos.split(','))))
        for n, p in puertos.items():
            if escucha(p):
                raise Falla(f'El puerto {p} ({n}) ya está en uso.', 'Indique otros con --puertos WEB,API,PG (por ejemplo 61787,61788,61789).')
        c = dict(version=1, estado='INSTALANDO', perfil=a.perfil, base_datos='kardex_demo' if a.perfil == 'DEMO' else 'kardex',
                 puertos=puertos, postgresql_bin=str(binario), postgresql_version=version,
                 creada=datetime.datetime.now().isoformat(timespec='seconds'), codigo_instalado=version_codigo())
        guardar_instancia(c)
    generar_secretos(c['perfil']); crear_cluster(c)
    iniciar_pg(c)
    (instalar_base_demo if c['perfil'] == 'DEMO' else instalar_base_empresa)(c, a)
    c['estado'] = 'LISTA'; guardar_instancia(c)
    if not a.sin_acceso_directo:
        acceso_directo()
    decir('Instalación terminada. Los datos quedan en ' + str(DATOS) + '; haga respaldos con «kardex_windows.py respaldar».')
    if c['perfil'] == 'EMPRESA':
        decir(f"Ingrese con el usuario «{c.get('administrador', 'administrador')}» y la contraseña que eligió.")
    else:
        decir(f"Usuario DEMO «admin.demo»: su contraseña está en {DATOS / 'credenciales-demo'}.")
    if not a.no_abrir:
        abrir(a)
    else:
        iniciar_api(c); iniciar_web(c)


def acceso_directo(a=None):
    destino_cmd = CODIGO / 'Abrir-Kardex.cmd'
    env = dict(os.environ, K_DESTINO=str(destino_cmd), K_CARPETA=str(CODIGO), K_NOMBRE=NOMBRE_ACCESO)
    ps = ("$d=[Environment]::GetFolderPath('Desktop');$l=(New-Object -ComObject WScript.Shell).CreateShortcut((Join-Path $d ($env:K_NOMBRE+'.lnk')));"
          "$l.TargetPath=$env:K_DESTINO;$l.WorkingDirectory=$env:K_CARPETA;$l.Description='Abrir GANVEXA KARDEX V10';"
          "$l.IconLocation=\"$env:SystemRoot\\System32\\imageres.dll,186\";$l.Save();Write-Output (Join-Path $d ($env:K_NOMBRE+'.lnk'))")
    r = subprocess.run(['powershell.exe', '-NoProfile', '-NonInteractive', '-Command', ps], env=env, capture_output=True, text=True,
                       encoding='utf-8', errors='replace', creationflags=SIN_VENTANA)
    decir(f'  Acceso directo: {r.stdout.strip()}' if r.returncode == 0 else '  Aviso: no se pudo crear el acceso directo del escritorio.')


# ---------------------------------------------------------------- respaldos

def conteos(c, base):
    tablas = psql(c, "SELECT string_agg(tablename, ',' ORDER BY tablename) FROM pg_tables WHERE schemaname='public'", base).split(',')
    sql = ' UNION ALL '.join(f"SELECT '{t}', count(*) FROM public.\"{t}\"" for t in tablas if re.fullmatch(r'[a-z0-9_]+', t))
    return {k: int(v) for k, v in (fila.split('|') for fila in psql(c, sql, base).splitlines())}


def sha256(ruta):
    h = hashlib.sha256()
    with open(ruta, 'rb') as f:
        for bloque in iter(lambda: f.read(1 << 20), b''):
            h.update(bloque)
    return h.hexdigest()


def comprimir(origen, destino):
    with zipfile.ZipFile(destino, 'w', zipfile.ZIP_DEFLATED) as z:
        for raiz, dirs, archivos in os.walk(origen, followlinks=False):
            for n in archivos:
                p = Path(raiz) / n; z.write(p, p.relative_to(origen))


def respaldar(a=None, c=None):
    c = c or leer_instancia(); iniciar_pg(c)
    destino = Path(getattr(a, 'destino', None) or RESPALDOS) / f"kardex-{c['base_datos']}-{datetime.datetime.now():%Y%m%d-%H%M%S}"
    destino.mkdir(parents=True)
    decir(f'Respaldando en {destino} ...')
    if pg(c, 'pg_dump.exe', '-h', '127.0.0.1', '-p', c['puertos']['pg'], '-U', 'postgres', '-d', c['base_datos'], '-Fc', '-f', destino / 'db.dump', env=env_su(c)):
        raise Falla('pg_dump falló.', f'Revise {LOGS / "postgresql-herramientas.log"}')
    with (destino / 'globales.sql').open('wb') as f:
        if pg(c, 'pg_dumpall.exe', '-h', '127.0.0.1', '-p', c['puertos']['pg'], '-U', 'postgres', '--globals-only', '--no-role-passwords', env=env_su(c), salida=f):
            raise Falla('pg_dumpall falló.')
    info = dict(base_datos=c['base_datos'], migracion=psql(c, 'SELECT version_num FROM alembic_version', c['base_datos']), codigo=version_codigo(),
                fecha=datetime.datetime.now().isoformat(timespec='seconds'), conteos=conteos(c, c['base_datos']))
    (destino / 'conteos.json').write_text(json.dumps(info, indent=1), encoding='utf-8')
    comprimir(APP, destino / 'datos-aplicacion.zip'); comprimir(PRIVADOS, destino / 'archivos-privados.zip')
    shutil.copyfile(INSTANCIA, destino / 'instancia.json')
    (destino / 'secretos.sha256').write_text(''.join(f'{sha256(SECRETOS / n)}  {n}\n' for n in sorted(os.listdir(SECRETOS))), encoding='utf-8')
    (destino / 'SHA256SUMS').write_text(''.join(f'{sha256(destino / n)}  {n}\n' for n in sorted(os.listdir(destino)) if n != 'SHA256SUMS'), encoding='utf-8')
    decir(f"Respaldo listo: {destino} ({sum(f.stat().st_size for f in destino.iterdir()) / 2**20:.1f} MB, {sum(info['conteos'].values())} filas). "
          'Contiene datos de la empresa: guárdelo también fuera de este equipo. Los secretos NO se incluyen (copie Datos\\secrets aparte).')
    return destino


def comprobar_respaldo(d):
    if not (d / 'SHA256SUMS').exists():
        raise Falla(f'{d} no parece un respaldo de Kardex (falta SHA256SUMS).')
    for linea in (d / 'SHA256SUMS').read_text(encoding='utf-8').splitlines():
        h, n = linea.split('  ', 1)
        if sha256(d / n) != h:
            raise Falla(f'El respaldo está dañado: {n} no coincide con su huella.')
    return json.loads((d / 'conteos.json').read_text(encoding='utf-8'))


def restaurar_en(c, d, base):
    if not re.fullmatch(r'[a-z_][a-z0-9_]{0,62}', base):
        raise Falla('Nombre de base no válido.')
    psql(c, f'CREATE DATABASE {base} OWNER kardex_app'); psql(c, f'REVOKE ALL ON DATABASE {base} FROM PUBLIC')
    r = pg(c, 'pg_restore.exe', '-h', '127.0.0.1', '-p', c['puertos']['pg'], '-U', 'postgres', '-d', base, '--exit-on-error', d / 'db.dump', env=env_su(c))
    if r:
        raise Falla(f'pg_restore falló al restaurar en {base}.', f'Revise {LOGS / "postgresql-herramientas.log"}')


def verificar_respaldo(a):
    c = leer_instancia(); iniciar_pg(c); d = Path(a.directorio); info = comprobar_respaldo(d)
    temporal = f"kardex_verificacion_{datetime.datetime.now():%Y%m%d%H%M%S}"
    decir(f'Verificando {d.name}: restauración de prueba en la base temporal {temporal} ...')
    try:
        restaurar_en(c, d, temporal)
        obtenidos = conteos(c, temporal)
    finally:
        if psql(c, f"SELECT count(*) FROM pg_database WHERE datname='{temporal}'") == '1':
            psql(c, f'DROP DATABASE {temporal} WITH (FORCE)')
    diferencias = {t: (n, obtenidos.get(t)) for t, n in info['conteos'].items() if obtenidos.get(t) != n}
    if diferencias:
        raise Falla('La restauración de prueba no reproduce los conteos del respaldo.', json.dumps(diferencias)[:800])
    decir(f"Respaldo VERIFICADO: {len(obtenidos)} tablas y {sum(obtenidos.values())} filas iguales al momento del respaldo. Base temporal eliminada.")


def restaurar(a):
    if not a.confirmo:
        raise Falla('Agregue --confirmo para restaurar.', 'La restauración crea una base NUEVA y deja la actual intacta como respaldo.')
    c = leer_instancia(); iniciar_pg(c); d = Path(a.directorio); info = comprobar_respaldo(d)
    nueva = f"{info['base_datos'][:30]}_rest_{datetime.datetime.now():%Y%m%d%H%M%S}"
    anterior = c['base_datos']
    decir(f'Restaurando {d.name} en la base nueva {nueva}; la base actual {anterior} se conserva sin cambios.')
    restaurar_en(c, d, nueva)
    if conteos(c, nueva) != info['conteos']:
        raise Falla('La base restaurada no coincide con los conteos del respaldo; la instalación sigue usando ' + anterior)
    c2 = dict(c, base_datos=nueva); init_demo(c2, 'permisos', '--base', nueva)     # CONNECT de los logins de worker GRE (pg_restore no lo recupera)
    detener_servicio('web', c); detener_servicio('api', c)
    c['bases_anteriores'] = [*c.get('bases_anteriores', []), anterior]; c['base_datos'] = nueva; guardar_instancia(c)
    iniciar_api(c); iniciar_web(c)
    decir(f'Restauración terminada: Kardex usa {nueva}. La base {anterior} sigue en PostgreSQL por si necesita volver (Datos\\instancia.json).')


# ---------------------------------------------------------------- actualización

def git(*args, comprobar=True):
    r = subprocess.run(['git', '-C', str(CODIGO), *args], capture_output=True, text=True, encoding='utf-8', errors='replace', creationflags=SIN_VENTANA)
    if comprobar and r.returncode:
        raise Falla(f'git {args[0]} falló.', r.stderr.strip()[-600:])
    return r.stdout.strip()


def cabeza_alembic():
    codigo, salida = ejecutar('actualizacion', [VENV_PY, '-c', 'from alembic.config import Config; from alembic.script import ScriptDirectory; '
                                                 'print(ScriptDirectory.from_config(Config("alembic.ini")).get_current_head())'], cwd=BACKEND)
    if codigo:
        raise Falla('No se pudo leer la versión de base de datos que espera el código.', salida[-600:])
    return salida.strip().splitlines()[-1]


def actualizar(a):
    c = leer_instancia(); anterior = version_codigo(); nuevos = 0
    decir(f'Actualización de GANVEXA KARDEX V10 (versión instalada {anterior})')
    if not a.sin_git:
        if git('status', '--porcelain', '--untracked-files=no'):
            raise Falla('El código tiene cambios locales.', 'Kardex no los sobrescribe. Revíselos (git status) antes de actualizar.')
        git('fetch', '--quiet')
        if not git('rev-parse', '--abbrev-ref', '@{u}', comprobar=False):
            raise Falla('La rama actual no sigue una rama de GitHub.', 'Use: git switch master')
        nuevos = int(git('rev-list', '--count', 'HEAD..@{u}'))
        if int(git('rev-list', '--count', '@{u}..HEAD')):
            raise Falla('La copia local tiene commits que no están en GitHub.', 'Kardex solo actualiza por avance rápido; revíselo a mano.')
        cambios_bd = git('diff', '--name-only', 'HEAD', '@{u}', '--', 'backend/migrations', 'deploy/migrations', 'deploy/sql')
        if cambios_bd:
            raise Falla('La versión nueva trae cambios de base de datos (migraciones).',
                        'No se cambió nada. Siga el procedimiento revisado de ACTUALIZACION.md (sección Migraciones).')
    respaldo = respaldar(c=c)
    if nuevos:
        git('merge', '--ff-only', '@{u}')
        (RUN / 'version_anterior.txt').write_text(anterior, encoding='utf-8')
        decir(f'  Código: {anterior} -> {version_codigo()} ({nuevos} cambios)')
    else:
        decir('  Código: ya estaba en la última versión')
    dependencias(forzar_compilacion=bool(nuevos))
    esperada, actual = cabeza_alembic(), psql(c, 'SELECT version_num FROM alembic_version', c['base_datos'])
    if esperada != actual:
        raise Falla(f'La base está en {actual} y el código espera {esperada}.',
                    f'No se reiniciaron los servicios. Para volver al código anterior: git -C "{CODIGO}" reset --keep {anterior}')
    antes = conteos(c, c['base_datos'])
    detener_servicio('web', c); detener_servicio('api', c); iniciar_api(c); iniciar_web(c)
    if conteos(c, c['base_datos']) != antes:
        raise Falla('Los conteos cambiaron durante el reinicio; revise el registro.')
    decir(f'Actualización terminada sin cambios en los datos ({sum(antes.values())} filas). Respaldo previo: {respaldo}')


# ---------------------------------------------------------------- principal

def main():
    try:
        sys.stdout.reconfigure(encoding='utf-8'); sys.stderr.reconfigure(encoding='utf-8')
    except Exception:
        pass
    p = argparse.ArgumentParser(description='GANVEXA KARDEX V10 en Windows'); s = p.add_subparsers(dest='orden', required=True)
    i = s.add_parser('instalar'); i.add_argument('--perfil', choices=('EMPRESA', 'DEMO'), default='EMPRESA'); i.add_argument('--config')
    i.add_argument('--clave-archivo', help='Solo pruebas automáticas: archivo con la contraseña del administrador.')
    i.add_argument('--bundle', help='Solo DEMO: paquete XSD público de SUNAT (carpeta con MANIFEST.json).')
    i.add_argument('--puertos', help='WEB,API,PG (por defecto 60787,60788,60789).')
    i.add_argument('--sin-acceso-directo', action='store_true'); i.add_argument('--no-abrir', action='store_true')
    i.add_argument('--no-navegador', action='store_true')
    s.add_parser('abrir').add_argument('--no-navegador', action='store_true')
    for n in ('detener', 'estado', 'dependencias', 'acceso-directo'):
        s.add_parser(n)
    s.add_parser('respaldar').add_argument('--destino')
    s.add_parser('verificar-respaldo').add_argument('directorio')
    r = s.add_parser('restaurar'); r.add_argument('directorio'); r.add_argument('--confirmo', action='store_true')
    s.add_parser('actualizar').add_argument('--sin-git', action='store_true')
    a = p.parse_args()
    ordenes = dict(instalar=instalar, abrir=abrir, detener=detener, estado=estado, dependencias=dependencias, respaldar=respaldar,
                   acceso_directo=acceso_directo, verificar_respaldo=verificar_respaldo, restaurar=restaurar, actualizar=actualizar)
    registrar(f'--- {a.orden}')
    try:
        ordenes[a.orden.replace('-', '_')](a)
    except Falla as f:
        decir(f'\nERROR: {f.mensaje}')
        if f.ayuda:
            decir(f'Qué hacer: {f.ayuda}')
        decir(f'Registro de diagnóstico: {LOGS / "kardex-windows.log"}')
        sys.exit(1)
    except KeyboardInterrupt:
        decir('\nCancelado por el usuario. No se borró ningún dato.'); sys.exit(130)


if __name__ == '__main__':
    main()
