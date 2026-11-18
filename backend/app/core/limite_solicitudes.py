"""Límite de intentos de inicio de sesión por dirección IP, además del bloqueo por cuenta (app.services.cuentas).

El bloqueo por cuenta no frena a quien prueba una contraseña contra muchas cuentas; este límite sí. Se activa con
KARDEX_LOGIN_LIMITE_IP=1 (Cloud DEMO: compose.yaml); sin la variable la API se comporta como antes.
Vive en la memoria del proceso: la DEMO corre un solo proceso de uvicorn. Con varios procesos cada uno lleva su cuenta, por eso el
borde (Cloudflare) aplica además su propia regla de límite de solicitudes (deploy/cloud-demo/SEGURIDAD_INTERNET.md).
La IP sale de la conexión, o de la cabecera que indique KARDEX_IP_CLIENTE_CABECERA cuando el proxy propio (Caddy) la sobrescribe
siempre con la IP que verificó: el cliente no la elige.
"""
from collections import deque
import os, threading, time

from fastapi import HTTPException, Request

VENTANA_SEGUNDOS = int(os.environ.get('KARDEX_LOGIN_VENTANA_SEGUNDOS', '900'))
MAX_FALLOS_IP = int(os.environ.get('KARDEX_LOGIN_MAX_FALLOS_IP', '20'))
MAX_INTENTOS_IP = int(os.environ.get('KARDEX_LOGIN_MAX_INTENTOS_IP', '60'))
_MAX_IPS = 20000

_cerrojo = threading.Lock()
_intentos: dict[str, deque] = {}
_fallos: dict[str, deque] = {}


def activo():
    return os.environ.get('KARDEX_LOGIN_LIMITE_IP', '').strip() == '1'


def ip_cliente(request: Request) -> str:
    cabecera = os.environ.get('KARDEX_IP_CLIENTE_CABECERA', '').strip()
    if cabecera:
        valor = request.headers.get(cabecera, '').strip()
        if valor:
            return valor[:64]
    return request.client.host if request.client else 'desconocida'


def _vigentes(registro, ip, ahora):
    marcas = registro.setdefault(ip, deque())
    while marcas and marcas[0] <= ahora - VENTANA_SEGUNDOS:
        marcas.popleft()
    return marcas


def _podar(ahora):
    for registro in (_intentos, _fallos):
        if len(registro) > _MAX_IPS:
            for ip in [ip for ip, marcas in registro.items() if not marcas or marcas[-1] <= ahora - VENTANA_SEGUNDOS]:
                del registro[ip]


def exigir_dentro_del_limite(request: Request):
    """Antes de autenticar: 429 si la IP superó los intentos o los fallos de la ventana; si no, cuenta este intento."""
    if not activo():
        return None
    ip, ahora = ip_cliente(request), time.monotonic()
    with _cerrojo:
        _podar(ahora)
        intentos, fallos = _vigentes(_intentos, ip, ahora), _vigentes(_fallos, ip, ahora)
        if len(intentos) >= MAX_INTENTOS_IP or len(fallos) >= MAX_FALLOS_IP:
            raise HTTPException(429, 'Demasiados intentos de inicio de sesión desde tu conexión. Espera unos minutos.',
                                headers={'Retry-After': str(VENTANA_SEGUNDOS)})
        intentos.append(ahora)
    return ip


def registrar_fallo(ip):
    if ip is None:
        return
    ahora = time.monotonic()
    with _cerrojo:
        _vigentes(_fallos, ip, ahora).append(ahora)


def reiniciar():
    """Solo pruebas."""
    with _cerrojo:
        _intentos.clear(); _fallos.clear()
