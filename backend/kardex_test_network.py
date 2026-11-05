"""Test-only deny-by-default egress policy, loaded by pytest before test collection.

Audit hooks cover already-imported Python socket clients (including connect_ex,
asyncio, DNS and UDP), not just a patched HTTP client. Native libpq is checked
separately. Native child processes are denied except bounded local Git fixtures.
This is defense in depth; Linux network namespaces provide the OS boundary.
PYTEST_DONT_REWRITE (the policy intentionally loads before pytest itself).
"""
from collections import Counter
from contextlib import contextmanager
import ipaddress
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import threading


class SalidaDenegada(PermissionError):
    pass


_destinos = Counter()
_git_roots = Counter()
_lock = threading.RLock()
_installed = False
_native_ready = False
_launch = threading.local()
rechazos = Counter()
PROTECTED_PORTS = {5432, 55435, 55460}
_CONSOLE_SYMBOLS = {'GetStdHandle','GetConsoleMode','SetConsoleMode','WriteConsoleW',
                    'GetConsoleScreenBufferInfo','SetConsoleTextAttribute','SetConsoleCursorPosition',
                    'FillConsoleOutputCharacterA','FillConsoleOutputCharacterW','FillConsoleOutputAttribute',
                    'SetConsoleTitleW','GetLastError'}


def _deny(event):
    rechazos[event] += 1
    raise SalidaDenegada('TEST_EGRESS_DENIED: ' + event)


def _endpoint(host, port):
    try:
        ip = ipaddress.ip_address(host)
        number = int(port)
        if not ip.is_loopback or ip not in (ipaddress.ip_address('127.0.0.1'), ipaddress.ip_address('::1')):
            raise ValueError
        if type(port) is bool or not 1 <= number <= 65535 or number in PROTECTED_PORTS:
            raise ValueError
        return str(ip), number
    except (ValueError, TypeError):
        _deny('destination')


def exigir_destino(host, port):
    endpoint = _endpoint(host, port)
    with _lock:
        if not _destinos[endpoint]:
            _deny('unregistered_local_destination')


@contextmanager
def permitir_tcp_local(host, port):
    endpoint = _endpoint(host, port)
    with _lock:
        _destinos[endpoint] += 1
    try:
        yield
    finally:
        with _lock:
            _destinos[endpoint] -= 1


@contextmanager
def permitir_git_fixture(root):
    """Only local metadata commands in a test's disposable repository; never network Git verbs."""
    root = str(Path(root).resolve(strict=True))
    safe_env = dict(GIT_CONFIG_NOSYSTEM='1', GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_SYSTEM=os.devnull,
                    GIT_TERMINAL_PROMPT='0', GIT_ALLOW_PROTOCOL='', GIT_TEMPLATE_DIR='',
                    GIT_CONFIG_COUNT='2', GIT_CONFIG_KEY_0='core.hooksPath', GIT_CONFIG_VALUE_0=os.devnull,
                    GIT_CONFIG_KEY_1='core.fsmonitor', GIT_CONFIG_VALUE_1='false')
    previous = {k:os.environ.get(k) for k in safe_env}
    os.environ.update(safe_env)
    with _lock:
        _git_roots[root] += 1
    try:
        yield
    finally:
        with _lock:
            _git_roots[root] -= 1
        for key,value in previous.items():
            if value is None: os.environ.pop(key,None)
            else: os.environ[key]=value


def _local_git(argv):
    if isinstance(argv,str):
        import shlex
        argv=[a[1:-1] if a.startswith('"') and a.endswith('"') else a for a in shlex.split(argv,posix=False)]
    if not isinstance(argv, (tuple, list)) or len(argv) < 4 or Path(str(argv[0])).stem.lower() != 'git':
        return False
    if argv[1] != '-C': return False
    try: root = str(Path(argv[2]).resolve(strict=True))
    except OSError: return False
    if not _git_roots[root]: return False
    args = list(argv[3:])
    while args[:1] == ['-c'] and len(args) > 2:
        if not (args[1].startswith('user.name=') or args[1].startswith('user.email=')): return False
        args = args[2:]
    return bool(args) and args[0] in ('init', 'add', 'commit', 'status', 'rev-parse') and not any(
        str(a).startswith(('--upload-pack', '--exec-path', '--config-env')) for a in args)


def _audit(event, args):
    if event in ('socket.connect', 'socket.sendto', 'socket.sendmsg'):
        if event == 'socket.connect': address = args[1]
        elif event == 'socket.sendto': address = args[-1]
        else: address = args[-1]
        if not isinstance(address, tuple) or len(address) < 2: _deny(event)
        exigir_destino(address[0], address[1])
    elif event == 'socket.getaddrinfo':
        exigir_destino(args[0], args[1])  # Hostnames, including proxy hostnames, are denied before DNS.
    elif event in ('socket.gethostbyname', 'socket.gethostbyaddr', 'socket.getnameinfo'):
        _deny(event)
    elif event == 'subprocess.Popen':
        _launch.approved=False
        if not _local_git(args[1]): _deny(event)
        _launch.approved=True
    elif event == '_winapi.CreateProcess':
        # Some instrumented Python builds redact this event's command line. Consume
        # the approval of the original Popen event, only from Popen's actual frame.
        approved=getattr(_launch,'approved',False)
        _launch.approved=False
        caller=sys._getframe(1)
        if not approved or caller.f_code is not subprocess.Popen._execute_child.__code__:
            _deny(event)
    elif event in ('os.system', 'os.exec', 'os.posix_spawn', 'os.posix_spawnp'):
        _deny(event)
    elif _native_ready and event == 'ctypes.dlopen':
        if not isinstance(args[0],str) or args[0].lower() not in ('kernel32','kernel32.dll'):
            _deny(event)
    elif _native_ready and event == 'ctypes.dlsym':
        # Colorama's bounded console functions are needed by pytest on Windows.
        if Path(str(getattr(args[0],'_name',''))).stem.lower()!='kernel32' or args[1] not in _CONSOLE_SYMBOLS:
            _deny(event)


def _libpq_kwargs(conninfo, kwargs):
    from psycopg.conninfo import conninfo_to_dict
    values = conninfo_to_dict(conninfo, **{k: v for k, v in kwargs.items() if k in ('host', 'hostaddr', 'port', 'service')})
    if values.get('service') or os.environ.get('PGSERVICE'): _deny('libpq.service')
    host = values.get('hostaddr') or values.get('host')
    port = values.get('port')
    if not host or not port: _deny('libpq.implicit_destination')
    exigir_destino(host, port)
    # Pin the address to prevent native libpq DNS/PGHOST indirection.
    return {**kwargs, 'hostaddr': host, 'port': port}


def install():
    global _installed, _native_ready
    if _installed: return
    _installed = True
    sys.addaudithook(_audit)
    import psycopg
    original = psycopg.Connection.connect
    original_async = psycopg.AsyncConnection.connect
    def connect(cls, conninfo='', **kwargs):
        return original(conninfo, **_libpq_kwargs(conninfo, kwargs))
    async def connect_async(cls, conninfo='', **kwargs):
        return await original_async(conninfo, **_libpq_kwargs(conninfo, kwargs))
    psycopg.Connection.connect = classmethod(connect)
    psycopg.AsyncConnection.connect = classmethod(connect_async)
    psycopg.connect = psycopg.Connection.connect
    _native_ready = True


install()


def pytest_configure(config):
    # Explicit receipt from the clone runner, numeric loopback only. Environment cannot enable external hosts.
    raw = os.environ.get('KARDEX_TEST_ALLOWED_TCP', '[]')
    endpoints = json.loads(raw)
    for host, port in endpoints:
        _destinos[_endpoint(host, port)] += 1
