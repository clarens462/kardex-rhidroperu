"""DEV_UAT004: inicia la API de la instancia desechable con un audit hook de Python que registra TODO intento de conexión de red o resolución
DNS del proceso (socket.connect, socket.getaddrinfo, socket.gethostbyname, socket.sendto) en logs/red_api.jsonl. La evidencia de
SUNAT_NETWORK_ISOLATION sale de ese registro: ningún destino fuera de 127.0.0.1/::1. PostgreSQL usa libpq nativo y no aparece aquí.
Uso: python lanzar_api_auditada.py <puerto> (cwd = backend del worktree)."""
import json, sys, threading, time
from pathlib import Path

REGISTRO = Path(__file__).resolve().parents[1] / 'logs' / 'red_api.jsonl'
EVENTOS = {'socket.connect', 'socket.getaddrinfo', 'socket.gethostbyname', 'socket.gethostbyaddr', 'socket.sendto', 'socket.sendmsg'}
_lock = threading.Lock()


def _gancho(evento, args):
    if evento not in EVENTOS:
        return
    try:
        destino = args[1] if evento in ('socket.connect', 'socket.sendto', 'socket.sendmsg') and len(args) > 1 else args[0] if args else None
        linea = json.dumps(dict(t=time.strftime('%Y-%m-%dT%H:%M:%S'), evento=evento, destino=repr(destino)[:200]), ensure_ascii=False)
        with _lock, REGISTRO.open('a', encoding='utf-8') as f:
            f.write(linea + '\n')
    except Exception:
        pass


REGISTRO.parent.mkdir(exist_ok=True)
sys.addaudithook(_gancho)
sys.path.insert(0, str(Path.cwd()))
import uvicorn  # noqa: E402

uvicorn.run('app.main:app', host='127.0.0.1', port=int(sys.argv[1]), log_level='warning')
