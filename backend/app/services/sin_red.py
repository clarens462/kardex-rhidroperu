"""UAT-004: dentro de `sin_red()` ningún código Python del proceso puede abrir conexiones ni resolver nombres.

El simulador de GRE corre siempre dentro de este bloque: si algo intentara contactar a SUNAT o a cualquier otro servicio, la operación
falla, se cuenta el intento y no se genera nada. Fuera del bloque, el resto de la API no cambia. La base de datos usa libpq (código nativo
con conexiones ya abiertas), que no pasa por estos sockets de Python.
"""
import socket
import threading
from contextlib import contextmanager
from contextvars import ContextVar

_activo: ContextVar[bool] = ContextVar('kardex_sin_red', default=False)
_lock = threading.Lock()
intentos: list[str] = []  # destino de cada intento bloqueado (acotado), para pruebas y auditoría


class ConexionProhibida(RuntimeError):
    pass


def _bloquear(nombre, original):
    def guardado(*args, **kwargs):
        if _activo.get():
            destino = next((repr(a)[:120] for a in args if isinstance(a, (tuple, str, bytes))), '?')
            with _lock:
                intentos.append(f'{nombre}:{destino}'); del intentos[:-50]
            raise ConexionProhibida('El simulador de GRE no se conecta a ningún servicio externo.')
        return original(*args, **kwargs)
    guardado.__wrapped__ = original
    guardado.kardex_sin_red = True
    return guardado


def _instalar():
    for clase, nombre in ((socket.socket, 'connect'), (socket.socket, 'connect_ex'), (socket.socket, 'sendto')):
        actual = getattr(clase, nombre)
        if not getattr(actual, 'kardex_sin_red', False):
            setattr(clase, nombre, _bloquear(nombre, actual))
    for nombre in ('create_connection', 'getaddrinfo', 'gethostbyname', 'gethostbyname_ex'):
        actual = getattr(socket, nombre)
        if not getattr(actual, 'kardex_sin_red', False):
            setattr(socket, nombre, _bloquear(nombre, actual))


_instalar()


def instalado() -> bool:
    return all(getattr(getattr(socket.socket, n), 'kardex_sin_red', False) for n in ('connect', 'connect_ex', 'sendto')) and \
        all(getattr(getattr(socket, n), 'kardex_sin_red', False) for n in ('create_connection', 'getaddrinfo', 'gethostbyname', 'gethostbyname_ex'))


@contextmanager
def sin_red():
    if not instalado():
        raise ConexionProhibida('El bloqueo de red del simulador no está activo: no se opera.')
    token = _activo.set(True)
    try:
        yield
    finally:
        _activo.reset(token)
