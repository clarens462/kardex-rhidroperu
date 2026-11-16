"""Proveedores de secretos por emisor. Implementan credenciales.GestorSecretos sin atarse a un proveedor de nube.

Inerte: ninguna ruta ni worker lo instancia. Cada registro se cifra con AES-256-GCM y se autentica contra su ámbito
(organización, empresa, RUC, revisión, tipo): un archivo copiado a otra organización no se descifra.
"""
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from threading import RLock
from typing import Protocol
import base64, json, os, re, secrets, tempfile
from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from app.services.gre_cliente_offline import CredencialesMemoria
from .contracts import ErrorConector
from .credenciales import REVISION, EstadoRevision, MetadatosRevision, Referencia

TIPOS = frozenset({'CREDENCIAL_API', 'CERTIFICADO'})


@dataclass(frozen=True)
class CertificadoMemoria:
    pkcs12: bytes
    clave: bytes

    def __repr__(self):
        return 'CertificadoMemoria(<redacted>)'


class ClaveMaestraArchivo:
    """Archivo del directorio de la instalación; el despliegue puede sustituirlo por bóveda o HSM."""
    def __init__(self, ruta):
        self._ruta = Path(ruta)

    def __repr__(self):
        return 'ClaveMaestraArchivo(<redacted>)'

    def obtener(self):
        try:
            return self._ruta.read_bytes()
        except OSError:
            raise ErrorConector('CLAVE_MAESTRA_NO_DISPONIBLE') from None


def proveedor_de_instalacion():
    """El de esta instalación, o None si no tiene: quien lo necesite falla cerrado."""
    raiz = os.environ.get('KARDEX_SECRETOS_DIR')
    if not raiz:
        return None
    return ProveedorArchivoCifrado(raiz, ClaveMaestraArchivo(Path(raiz) / 'clave_maestra.bin'))


def credenciales_de_emisor(identidad, custodio):
    """Lo que recibe ClienteSunatGre: cada lectura vuelve a comprobar organización, empresa, RUC y revisión vigente."""
    def cargar(ruc):
        if ruc != identidad.ruc:
            raise ErrorConector('CREDENCIAL_DE_OTRO_RUC')
        return custodio.cargar(identidad, custodio.revision(identidad))
    return cargar


class ClaveMaestra(Protocol):
    """La aporta el despliegue (variable, bóveda o HSM); aquí nunca se elige ni se guarda."""
    def obtener(self) -> bytes: ...


def _aad(ref, tipo):
    return json.dumps([ref.tenant_id, ref.empresa_id, ref.ruc, ref.revision, tipo], separators=(',', ':')).encode()


def _ruta_segura(raiz, ref, tipo):
    if tipo not in TIPOS or not re.fullmatch(REVISION, ref.revision) or not re.fullmatch('[0-9]{11}', ref.ruc):
        raise ErrorConector('REFERENCIA_DE_SECRETO_INVALIDA')
    return raiz / f't{int(ref.tenant_id)}' / f'e{int(ref.empresa_id)}' / ref.ruc / f'{ref.revision}.{tipo}.enc'


class ProveedorArchivoCifrado:
    """Para desarrollo y clones. El mismo contrato sirve a un proveedor de bóveda en el despliegue elegido."""

    def __init__(self, raiz, clave_maestra, *, reloj=None):
        self._raiz = Path(raiz).resolve(); self._clave = clave_maestra; self._reloj = reloj or (lambda: datetime.now(timezone.utc)); self._lock = RLock()

    def __repr__(self):
        return 'ProveedorArchivoCifrado(<redacted>)'

    def _aes(self):
        k = self._clave.obtener()
        if type(k) is not bytes or len(k) != 32:
            raise ErrorConector('CLAVE_MAESTRA_INVALIDA')
        return AESGCM(k)

    def _indice(self, tenant_id, empresa_id, ruc):
        return self._raiz / f't{int(tenant_id)}' / f'e{int(empresa_id)}' / ruc / 'INDICE.json'

    def _escribir(self, destino, datos):
        destino.parent.mkdir(parents=True, exist_ok=True)
        fd, temporal = tempfile.mkstemp(dir=destino.parent)
        try:
            with os.fdopen(fd, 'wb') as f:
                f.write(datos)
            os.replace(temporal, destino)
        finally:
            if os.path.exists(temporal):
                os.unlink(temporal)

    def _guardar(self, ref, tipo, contenido):
        nonce = secrets.token_bytes(12)
        self._escribir(_ruta_segura(self._raiz, ref, tipo), nonce + self._aes().encrypt(nonce, contenido, _aad(ref, tipo)))

    def _leer(self, ref, tipo):
        try:
            datos = _ruta_segura(self._raiz, ref, tipo).read_bytes()
            return self._aes().decrypt(datos[:12], datos[12:], _aad(ref, tipo))
        except ErrorConector:
            raise  # H5: CLAVE_MAESTRA_* keeps its own code (ErrorConector is a ValueError)
        except (OSError, InvalidTag, ValueError):
            raise ErrorConector('SECRETO_NO_DISPONIBLE') from None

    def guardar_revision(self, ref, credencial, *, certificado=None, valido_hasta=None, activar=True):
        """Solo operador. Una rotación escribe otra revisión; la anterior se conserva cifrada hasta retirarla."""
        if type(credencial) is not CredencialesMemoria or (certificado is not None and type(certificado) is not CertificadoMemoria):
            raise ErrorConector('SECRETO_CON_TIPO_NO_ADMITIDO')
        with self._lock:
            self._guardar(ref, 'CREDENCIAL_API', json.dumps(dict(c=credencial.client_id, s=credencial.client_secret, u=credencial.usuario_sol, k=credencial.clave_sol)).encode())
            if certificado is not None:
                self._guardar(ref, 'CERTIFICADO', json.dumps(dict(p=base64.b64encode(certificado.pkcs12).decode(), k=base64.b64encode(certificado.clave).decode())).encode())
            indice = self._cargar_indice(ref.tenant_id, ref.empresa_id, ref.ruc)
            indice['revisiones'][ref.revision] = dict(estado=EstadoRevision.ACTIVA.value, valido_hasta=valido_hasta.isoformat() if valido_hasta else None)
            if activar:
                indice['vigente'] = ref.revision
            self._escribir(self._indice(ref.tenant_id, ref.empresa_id, ref.ruc), json.dumps(indice).encode())

    def _cargar_indice(self, tenant_id, empresa_id, ruc):
        try:
            return json.loads(self._indice(tenant_id, empresa_id, ruc).read_text(encoding='utf-8'))
        except OSError:
            return dict(vigente=None, revisiones={})

    def revocar(self, ref):
        with self._lock:
            indice = self._cargar_indice(ref.tenant_id, ref.empresa_id, ref.ruc)
            if ref.revision not in indice['revisiones']:
                raise ErrorConector('REVISION_INEXISTENTE')
            indice['revisiones'][ref.revision]['estado'] = EstadoRevision.REVOCADA.value
            self._escribir(self._indice(ref.tenant_id, ref.empresa_id, ref.ruc), json.dumps(indice).encode())

    def vigente(self, tenant_id, empresa_id, ruc):
        indice = self._cargar_indice(tenant_id, empresa_id, ruc); rev = indice.get('vigente')
        if not rev:
            raise ErrorConector('SIN_CREDENCIAL_PARA_EL_EMISOR')
        dato = indice['revisiones'][rev]
        estado = EstadoRevision(dato['estado'])
        if dato.get('valido_hasta') and datetime.fromisoformat(dato['valido_hasta']) <= self._reloj():
            estado = EstadoRevision.REVOCADA
        return MetadatosRevision(Referencia(tenant_id, empresa_id, ruc, rev), estado)

    def leer(self, referencia):
        d = json.loads(self._leer(referencia, 'CREDENCIAL_API'))
        return CredencialesMemoria(d['c'], d['s'], d['u'], d['k'])

    def leer_certificado(self, referencia):
        d = json.loads(self._leer(referencia, 'CERTIFICADO'))
        return CertificadoMemoria(base64.b64decode(d['p']), base64.b64decode(d['k']))
