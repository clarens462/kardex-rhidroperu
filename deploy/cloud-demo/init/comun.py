"""Utilidades comunes de la DEMO en la nube: rutas, secretos (archivos, nunca argumentos ni logs) y conexiones.

Todo se toma del entorno para que los mismos scripts corran en los contenedores (valores por defecto) y en un ensayo local:
  KARDEX_DEMO_SECRETS  directorio de secretos (Docker: /run/secrets)          KARDEX_DEMO_DATA    datos persistentes (/var/lib/kardex)
  KARDEX_DEMO_PG_HOST  servidor PostgreSQL (db; 127.0.0.1 en el job init)     KARDEX_DEMO_PG_PORT 5432
  KARDEX_DEMO_DB       base de la DEMO (kardex_demo)                           KARDEX_DEMO_BACKEND código del backend (/opt/kardex/backend)
"""
from pathlib import Path
import os, re

SECRETOS = Path(os.environ.get('KARDEX_DEMO_SECRETS', '/run/secrets'))
DATOS = Path(os.environ.get('KARDEX_DEMO_DATA', '/var/lib/kardex'))
HOST = os.environ.get('KARDEX_DEMO_PG_HOST', 'db')
PUERTO = int(os.environ.get('KARDEX_DEMO_PG_PORT', '5432'))
BASE = os.environ.get('KARDEX_DEMO_DB', 'kardex_demo')
BACKEND = Path(os.environ.get('KARDEX_DEMO_BACKEND', '/opt/kardex/backend'))
DEPLOY = Path(os.environ.get('KARDEX_DEMO_DEPLOY', BACKEND.parent / 'deploy'))
AQUI = Path(__file__).resolve().parent
NOMBRES = ('postgres_superuser', 'kardex_app_db', 'gre_worker_db', 'jwt_secret', 'gre_envoltura', 'admin_demo')


def secreto(nombre):
    if nombre not in NOMBRES:
        raise SystemExit(f'SECRETO_DESCONOCIDO {nombre}')
    try:
        valor = (SECRETOS / nombre).read_text(encoding='utf-8').strip()
    except OSError:
        raise SystemExit(f'FALTA_SECRETO {nombre}: generarlo con scripts/instalar.sh') from None
    if not valor:
        raise SystemExit(f'SECRETO_VACIO {nombre}')
    return valor


def url(usuario, base=None, *, driver='postgresql+psycopg'):
    clave = secreto({'postgres': 'postgres_superuser', 'kardex_app': 'kardex_app_db', 'gre_official_worker': 'gre_worker_db'}[usuario])
    if not re.fullmatch(r'[A-Za-z0-9_-]+', clave):   # instalar.sh genera hex; así nunca hace falta escapar la URL
        raise SystemExit('SECRETO_CON_CARACTERES_NO_SEGUROS_PARA_URL')
    return f'{driver}://{usuario}:{clave}@{HOST}:{PUERTO}/{base or BASE}'


def entorno_backend(**extra):
    """Entorno de la API (el mismo que arma docker/api-entrypoint.sh): conexión, worker GRE y firma JWT desde archivos."""
    return dict(os.environ, DATABASE_URL=url('kardex_app'), KARDEX_GRE_WORKER_URL=url('gre_official_worker'),
                JWT_SECRET_KEY=secreto('jwt_secret'), PYTHONDONTWRITEBYTECODE='1', PYTHONIOENCODING='utf-8', **extra)


def conectar(base='postgres', usuario='postgres', autocommit=True):
    import psycopg
    clave = secreto({'postgres': 'postgres_superuser', 'kardex_app': 'kardex_app_db'}[usuario])
    return psycopg.connect(host=HOST, port=PUERTO, user=usuario, password=clave, dbname=base, autocommit=autocommit, connect_timeout=10)


def ocultar(texto):
    """Quita de un texto cualquier secreto conocido antes de mostrarlo o guardarlo."""
    for n in NOMBRES:
        try:
            v = (SECRETOS / n).read_text(encoding='utf-8').strip()
        except OSError:
            continue
        if v:
            texto = texto.replace(v, '[secreto]')
    return texto
