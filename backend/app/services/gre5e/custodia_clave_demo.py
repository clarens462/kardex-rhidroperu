"""Envoltura DEMO de la clave maestra GRE para instalaciones sin DPAPI (Linux, contenedores). Solo modo DEMO y custodia de ENSAYO.

Sustituye a DPAPI ÚNICAMENTE cuando el servidor está en KARDEX_GRE_MODO=DEMO, la custodia es de ENSAYO y el operador indica
KARDEX_GRE_DEMO_CLAVE_ENVOLTURA: un archivo propio de la instalación (p. ej. un secreto de Docker en /run/secrets) con 32 bytes
aleatorios en base64. La clave maestra se envuelve con AES-256-GCM y la entropía de ClaveMaestraDpapi como datos asociados, en el
mismo archivo KXK1: un blob DPAPI no se abre con esta envoltura ni al revés (falla cerrado con ClaveMaestraInvalida).
PRODUCCION y cualquier instalación sin la variable siguen con DPAPI (OWNER no cambia). En DEMO la custodia solo guarda datos de
ensayo: el adaptador oficial, la configuración oficial y la custodia de producción están deshabilitados (demo.py).
"""
from pathlib import Path
import base64, binascii, os, stat, sys
from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from .secretos_errores import ClaveMaestraInvalida, ConfiguracionInsegura

ENV_CLAVE_ENVOLTURA = 'KARDEX_GRE_DEMO_CLAVE_ENVOLTURA'


class EnvolturaDemoArchivo:
    """Misma interfaz que DpapiWindows (proteger/desproteger). La clave de envoltura se lee del archivo en cada uso; nunca se guarda en el objeto."""

    def __init__(self, archivo):
        self._archivo = Path(archivo)

    def __repr__(self):
        return 'EnvolturaDemoArchivo(<redacted>)'

    def _clave(self):
        try:
            info = self._archivo.stat()
            datos = self._archivo.read_bytes()
        except OSError:
            raise ConfiguracionInsegura('ENVOLTURA_DEMO_NO_LEGIBLE') from None
        if sys.platform != 'win32' and stat.S_IMODE(info.st_mode) & 0o077:
            raise ConfiguracionInsegura('ENVOLTURA_DEMO_PERMISOS_ABIERTOS')
        try:
            clave = base64.b64decode(datos.strip(), validate=True)
        except (binascii.Error, ValueError):
            raise ConfiguracionInsegura('ENVOLTURA_DEMO_FORMATO') from None
        if len(clave) != 32:
            raise ConfiguracionInsegura('ENVOLTURA_DEMO_FORMATO')
        return clave

    def proteger(self, datos, entropia):
        nonce = os.urandom(12)
        return nonce + AESGCM(self._clave()).encrypt(nonce, datos, entropia)

    def desproteger(self, blob, entropia):
        if len(blob) < 12 + 16:
            raise ClaveMaestraInvalida()
        try:
            return AESGCM(self._clave()).decrypt(blob[:12], blob[12:], entropia)
        except InvalidTag:
            raise ClaveMaestraInvalida() from None


def envoltura_demo(modo, entorno):
    """None si el operador no la configuró (DPAPI, como siempre). Si la configuró fuera de DEMO+ENSAYO, se rechaza: nunca protege producción."""
    archivo = os.environ.get(ENV_CLAVE_ENVOLTURA, '').strip()
    if not archivo:
        return None
    if modo != 'DEMO' or entorno != 'ENSAYO':
        raise ConfiguracionInsegura('ENVOLTURA_DEMO_SOLO_EN_DEMO_Y_ENSAYO')
    return EnvolturaDemoArchivo(archivo)
