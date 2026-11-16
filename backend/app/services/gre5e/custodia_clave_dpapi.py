"""Clave maestra de los secretos GRE protegida con DPAPI de Windows (H1). Sustituye a clave_maestra.bin en claro.

- Alcance de USUARIO: la cuenta de servicio que ejecuta Kardex. No se usa CRYPTPROTECT_LOCAL_MACHINE, que permitiría descifrar a
  cualquier proceso del equipo. Si la cuenta pierde su perfil o su contraseña se restablece, la clave deja de poder descifrarse: la
  recuperación es el respaldo cifrado de secretos_respaldo.py (H7), nunca crear otra clave en silencio.
- Una clave por entorno (ENSAYO, PRODUCCION) con entropía DPAPI distinta: un archivo copiado o renombrado no sirve en el otro entorno.
- Vive en su propio directorio de custodia, separado del de los registros cifrados, con ACL de un solo usuario y sin herencia.
- En disco solo existe el blob DPAPI; la clave en claro no se escribe nunca.
"""
from pathlib import Path
import hashlib, hmac, os, secrets, sys, tempfile
from .secretos_errores import AlmacenSinClave, ClaveMaestraAusente, ClaveMaestraInvalida, ConfiguracionInsegura, EntornoIncorrecto

ENTORNOS = ('ENSAYO', 'PRODUCCION')
CODIGO_ENTORNO = {'ENSAYO': b'E', 'PRODUCCION': b'P'}
MAGIA = b'KXK1'
CRYPTPROTECT_UI_FORBIDDEN = 0x1
DESCRIPCION = 'kardex-gre-clave-maestra'


def exigir_entorno(entorno):
    if entorno not in ENTORNOS:
        raise EntornoIncorrecto()
    return entorno


class DpapiWindows:
    """CryptProtectData de la cuenta que ejecuta el proceso (mismo uso que las herramientas .kardex-ai: win32crypt, flags de usuario)."""

    def __repr__(self):
        return 'DpapiWindows()'

    @staticmethod
    def _api():
        if sys.platform != 'win32':
            raise ConfiguracionInsegura('DPAPI_NO_DISPONIBLE')
        import win32crypt
        return win32crypt

    def proteger(self, datos, entropia):
        return self._api().CryptProtectData(datos, DESCRIPCION, entropia, None, None, CRYPTPROTECT_UI_FORBIDDEN)

    def desproteger(self, blob, entropia):
        try:
            return self._api().CryptUnprotectData(blob, entropia, None, None, CRYPTPROTECT_UI_FORBIDDEN)[1]
        except ConfiguracionInsegura:
            raise
        except Exception:
            raise ClaveMaestraInvalida() from None


def identidad_actual():
    """(DOMINIO\\usuario, SID) del proceso. Solo Windows."""
    if sys.platform != 'win32':
        raise ConfiguracionInsegura('DPAPI_NO_DISPONIBLE')
    import win32api, win32con, win32security
    token = win32security.OpenProcessToken(win32api.GetCurrentProcess(), win32con.TOKEN_QUERY)
    sid = win32security.GetTokenInformation(token, win32security.TokenUser)[0]
    nombre, dominio, _ = win32security.LookupAccountSid(None, sid)
    return f'{dominio}\\{nombre}', win32security.ConvertSidToStringSid(sid)


def restringir_acl(ruta):
    """DACL protegida (sin herencia) con un único ACE: control total para la cuenta del proceso."""
    import ntsecuritycon, win32security
    sid = win32security.ConvertStringSidToSid(identidad_actual()[1])
    dacl = win32security.ACL()
    herencia = (win32security.OBJECT_INHERIT_ACE | win32security.CONTAINER_INHERIT_ACE) if Path(ruta).is_dir() else 0
    dacl.AddAccessAllowedAceEx(win32security.ACL_REVISION, herencia, ntsecuritycon.FILE_ALL_ACCESS, sid)
    win32security.SetNamedSecurityInfo(str(ruta), win32security.SE_FILE_OBJECT,
                                       win32security.DACL_SECURITY_INFORMATION | win32security.PROTECTED_DACL_SECURITY_INFORMATION, None, None, dacl, None)


def acl_minima(ruta):
    """True si la DACL está protegida y solo concede acceso a la cuenta del proceso."""
    import win32security
    sd = win32security.GetNamedSecurityInfo(str(ruta), win32security.SE_FILE_OBJECT, win32security.DACL_SECURITY_INFORMATION)
    dacl = sd.GetSecurityDescriptorDacl(); propio = identidad_actual()[1]
    aces = [dacl.GetAce(i) for i in range(dacl.GetAceCount())]
    protegida = bool(sd.GetSecurityDescriptorControl()[0] & win32security.SE_DACL_PROTECTED)
    return protegida and len(aces) == 1 and win32security.ConvertSidToStringSid(aces[0][2]) == propio


class ClaveMaestraDpapi:
    """Implementa secretos_proveedor.ClaveMaestra. `identidad_servicio`, si se indica, debe ser la cuenta que ejecuta el proceso."""

    def __init__(self, directorio, entorno, *, dpapi=None, instalacion='kardex', identidad_servicio=None):
        self.entorno = exigir_entorno(entorno)
        self.directorio = Path(directorio).resolve()
        self._dpapi = dpapi or DpapiWindows()
        self._entropia = f'kardex-gre|{entorno}|{instalacion}'.encode()
        self._identidad = identidad_servicio

    def __repr__(self):
        return f'ClaveMaestraDpapi({self.entorno}, <redacted>)'

    @property
    def ruta(self):
        return self.directorio / f'clave_maestra.{self.entorno}.dpapi'

    def _exigir_identidad(self):
        if self._identidad is not None and self._identidad.lower() not in (x.lower() for x in identidad_actual()):
            raise ConfiguracionInsegura('IDENTIDAD_DE_SERVICIO_DISTINTA')

    def existe(self):
        return self.ruta.is_file()

    def obtener(self):
        self._exigir_identidad()
        try:
            blob = self.ruta.read_bytes()
        except OSError:
            raise ClaveMaestraAusente() from None
        if blob[:4] != MAGIA:
            raise ClaveMaestraInvalida()
        if blob[4:5] != CODIGO_ENTORNO[self.entorno]:
            raise EntornoIncorrecto()
        clave = self._dpapi.desproteger(blob[5:], self._entropia)
        if type(clave) is not bytes or len(clave) != 32:
            raise ClaveMaestraInvalida()
        return clave

    def huella(self, clave=None):
        """Identificador no secreto de la clave (8 bytes de HMAC): distingue 'otra clave' de 'registro alterado'."""
        return hmac.new(clave or self.obtener(), b'kardex-gre-huella-v1', hashlib.sha256).digest()[:8]

    def crear(self, *, almacen_con_registros):
        """Solo si no existe clave NI registros cifrados en el almacén del entorno: nunca se reemplaza una clave en silencio."""
        if almacen_con_registros:
            raise AlmacenSinClave()
        return self.instalar(secrets.token_bytes(32))

    def instalar(self, clave):
        """Protege una clave dada (restauración H7) con la DPAPI de la cuenta actual. Rechaza si ya hay clave."""
        self._exigir_identidad()
        if type(clave) is not bytes or len(clave) != 32:
            raise ClaveMaestraInvalida()
        if self.existe():
            raise ConfiguracionInsegura('CLAVE_MAESTRA_YA_EXISTE')
        self.directorio.mkdir(parents=True, exist_ok=True)
        if sys.platform == 'win32':
            restringir_acl(self.directorio)
        blob = MAGIA + CODIGO_ENTORNO[self.entorno] + self._dpapi.proteger(clave, self._entropia)
        fd, temporal = tempfile.mkstemp(dir=self.directorio)
        try:
            with os.fdopen(fd, 'wb') as f:
                f.write(blob)
            os.replace(temporal, self.ruta)
        finally:
            if os.path.exists(temporal):
                os.unlink(temporal)
        if sys.platform == 'win32':
            restringir_acl(self.ruta)
        return self.huella(clave)
