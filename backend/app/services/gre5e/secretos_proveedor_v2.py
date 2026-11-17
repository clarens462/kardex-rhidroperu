"""Proveedor de secretos GRE v2 (H1, H2, H3 y H5). Implementa credenciales.GestorSecretos; ProveedorArchivoCifrado queda como legado.

Diferencias con el legado:
- La clave maestra la custodia ClaveMaestraDpapi en otro directorio; se rechaza un clave_maestra.bin junto a los registros.
- Entorno (ENSAYO o PRODUCCION) en la ruta, en la cabecera versionada del registro y en el AAD: copiar un archivo de un entorno a
  otro no lo hace legible. Cada entorno tiene su propia clave. ENSAYO es material sintético: nunca es un servidor beta de SUNAT
  (no existe, FAQ GRE18) y nunca alimenta una conexión oficial.
- PRODUCCION se niega a cargar en una instancia de ensayo.
- El índice de revisiones también está cifrado y autenticado: no se puede reactivar ni 'desrevocar' editándolo.
- Una revisión existente no se sobrescribe; rotar es guardar otra revisión y activarla de forma explícita. Revertir es volver a
  activar una revisión anterior no revocada. La revocación es definitiva. Una revisión revocada o vencida no se descifra.
- Errores con causa propia (secretos_errores), sin rutas ni contenido.
- Auditoría local de metadatos (acción, ámbito, revisión, fecha); nunca secretos.
"""
from datetime import datetime, timezone
from pathlib import Path
from threading import RLock
import base64, json, os, re, secrets, tempfile
from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from app.services.gre_catalogos import ruc_valido
from app.services.gre_cliente_offline import CredencialesMemoria
from .custodia_clave_dpapi import CODIGO_ENTORNO, ClaveMaestraDpapi, exigir_entorno
from .contracts import ErrorConector
from .credenciales import REVISION, EstadoRevision, MetadatosRevision, Referencia, _valida
from .secretos_errores import (ClaveMaestraInvalida, ConfiguracionInsegura, CredencialInexistente, CredencialRevocada, CredencialVencida,
                               EntornoIncorrecto, FormatoInvalido, IntegridadCriptografica, RevisionExistente)
from .secretos_proveedor import CertificadoMemoria

MAGIA = b'KXS2'
VERSION = b'\x01'
TIPOS = frozenset({'CREDENCIAL_API', 'CERTIFICADO', 'INDICE'})
ENV_SECRETOS, ENV_CLAVES, ENV_ENTORNO, ENV_IDENTIDAD = 'KARDEX_GRE_SECRETOS_DIR', 'KARDEX_GRE_CLAVES_DIR', 'KARDEX_GRE_ENTORNO', 'KARDEX_GRE_IDENTIDAD_SERVICIO'
SOLAPES_PROHIBIDOS = ('KARDEX_STORAGE_ROOT', 'KARDEX_BACKUP_DIR', 'KARDEX_SECRETOS_DIR')


def instancia_de_ensayo(db=None):
    """Ensayo si hay recibo o salida de ensayo configurados, o si la base es la sintética comprobada. Ante la duda, ensayo."""
    if os.environ.get('KARDEX_ENSAYO_RECIBO', '').strip() or os.environ.get('KARDEX_GRE_ENSAYO_SALIDA') == '1':
        return True
    if db is not None:
        from app.services.instancia_ensayo import instancia_sintetica
        return instancia_sintetica(db)
    return False


def _solapan(a, b):
    a, b = Path(a).resolve(), Path(b).resolve()
    return a == b or a.is_relative_to(b) or b.is_relative_to(a)


def validar_separacion(raiz, directorio_claves, otros=()):
    if _solapan(raiz, directorio_claves):
        raise ConfiguracionInsegura('CLAVE_EN_EL_DIRECTORIO_DE_SECRETOS')
    for otro in otros:
        if otro and (_solapan(raiz, otro) or _solapan(directorio_claves, otro)):
            raise ConfiguracionInsegura('SECRETOS_SOLAPAN_STORAGE_O_RESPALDOS')
    if any(Path(raiz).resolve().rglob('clave_maestra*')):
        raise ConfiguracionInsegura('CLAVE_EN_EL_DIRECTORIO_DE_SECRETOS')


TOKEN = re.compile(r'(?i:bearer\s+).+|[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}')


def _validar_credencial(credencial):
    """Formato de credenciales._valida y, además, ningún token (JWT o 'Bearer ...') guardado como secreto permanente."""
    try:
        _valida(credencial)
    except ErrorConector:
        raise FormatoInvalido() from None
    if any(TOKEN.fullmatch(v) for v in (credencial.client_secret, credencial.clave_sol)):
        raise FormatoInvalido('UN_TOKEN_NO_ES_UNA_CREDENCIAL_PERMANENTE')


def _validar_ref(ref):
    if type(ref) is not Referencia or any(type(v) is not int or v <= 0 for v in (ref.tenant_id, ref.empresa_id)):
        raise FormatoInvalido()
    if not isinstance(ref.revision, str) or not re.fullmatch(REVISION, ref.revision):
        raise FormatoInvalido()
    if not isinstance(ref.ruc, str) or not re.fullmatch('[0-9]{11}', ref.ruc) or not ruc_valido(ref.ruc):
        raise FormatoInvalido()


class ProveedorArchivoCifradoV2:
    def __init__(self, raiz, clave, *, reloj=None, db=None, otros_directorios=()):
        if not isinstance(clave, ClaveMaestraDpapi) and not hasattr(clave, 'entorno'):
            raise ConfiguracionInsegura('CLAVE_SIN_ENTORNO')
        self.entorno = exigir_entorno(clave.entorno)
        if self.entorno == 'PRODUCCION' and instancia_de_ensayo(db):
            raise EntornoIncorrecto('PRODUCCION_EN_INSTANCIA_DE_ENSAYO')
        self._base = Path(raiz).resolve()
        if hasattr(clave, 'directorio'):
            validar_separacion(self._base, clave.directorio, otros_directorios)
        self._raiz = self._base / self.entorno
        self._clave = clave; self._reloj = reloj or (lambda: datetime.now(timezone.utc)); self._lock = RLock()

    def __repr__(self):
        return f'ProveedorArchivoCifradoV2({self.entorno}, <redacted>)'

    # ---------- formato
    def _cabecera(self, huella):
        return MAGIA + VERSION + CODIGO_ENTORNO[self.entorno] + huella

    def _aad(self, cabecera, ambito, revision, tipo):
        return cabecera + json.dumps([self.entorno, *ambito, revision, tipo], separators=(',', ':')).encode()

    def _clave_y_huella(self):
        k = self._clave.obtener()
        if type(k) is not bytes or len(k) != 32:
            raise ClaveMaestraInvalida()
        return k, self._clave.huella(k)

    def _cifrar(self, ambito, revision, tipo, contenido):
        k, h = self._clave_y_huella(); cab = self._cabecera(h); nonce = secrets.token_bytes(12)
        return cab + nonce + AESGCM(k).encrypt(nonce, contenido, self._aad(cab, ambito, revision, tipo))

    def _descifrar(self, datos, ambito, revision, tipo):
        if len(datos) < 4 + 1 + 1 + 8 + 12 + 16 or datos[:4] != MAGIA or datos[4:5] != VERSION:
            raise IntegridadCriptografica()
        if datos[5:6] != CODIGO_ENTORNO[self.entorno]:
            raise EntornoIncorrecto()
        k, h = self._clave_y_huella()
        if datos[6:14] != h:
            raise ClaveMaestraInvalida('CLAVE_MAESTRA_DISTINTA')
        cab = datos[:14]
        try:
            return AESGCM(k).decrypt(datos[14:26], datos[26:], self._aad(cab, ambito, revision, tipo))
        except InvalidTag:
            raise IntegridadCriptografica() from None

    # ---------- rutas y escritura
    def _dir(self, ambito):
        t, e, ruc = ambito
        _validar_ref(Referencia(t, e, ruc, 'ambito'))  # nunca una ruta construida con un RUC u organización sin validar
        return self._raiz / f't{t}' / f'e{e}' / ruc

    def _ruta(self, ref, tipo):
        _validar_ref(ref)
        if tipo not in TIPOS:
            raise FormatoInvalido()
        return self._dir((ref.tenant_id, ref.empresa_id, ref.ruc)) / f'{ref.revision}.{tipo}.kxs2'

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

    def _leer_archivo(self, ruta, ambito, revision, tipo):
        try:
            datos = ruta.read_bytes()
        except OSError:
            raise CredencialInexistente() from None
        return self._descifrar(datos, ambito, revision, tipo)

    # ---------- índice autenticado
    def _ruta_indice(self, ambito):
        return self._dir(ambito) / 'INDICE.kxs2'

    def _indice(self, ambito):
        ruta = self._ruta_indice(ambito)
        if not ruta.exists():
            return dict(vigente=None, revisiones={}, historial=[])
        return json.loads(self._leer_archivo(ruta, ambito, '', 'INDICE'))

    def _guardar_indice(self, ambito, indice):
        self._escribir(self._ruta_indice(ambito), self._cifrar(ambito, '', 'INDICE', json.dumps(indice).encode()))

    def _auditar(self, accion, ref, **extra):
        linea = dict(fecha=self._reloj().isoformat(), entorno=self.entorno, accion=accion, tenant_id=ref.tenant_id,
                     empresa_id=ref.empresa_id, ruc=ref.ruc, revision=ref.revision, **extra)
        self._raiz.mkdir(parents=True, exist_ok=True)
        with open(self._raiz / 'AUDITORIA.jsonl', 'a', encoding='utf-8') as f:
            f.write(json.dumps(linea, ensure_ascii=False) + '\n')

    def tiene_registros(self):
        return self._raiz.exists() and any(self._raiz.rglob('*.kxs2'))

    # ---------- operador
    def guardar_revision(self, ref, credencial, *, certificado=None, valido_hasta=None):
        """Escribe una revisión NUEVA, inactiva. Rechaza una revisión ya existente (nunca sobrescribe)."""
        _validar_ref(ref)
        if type(credencial) is not CredencialesMemoria or (certificado is not None and type(certificado) is not CertificadoMemoria):
            raise FormatoInvalido()
        _validar_credencial(credencial)
        if valido_hasta is not None and (valido_hasta.tzinfo is None or valido_hasta <= self._reloj()):
            raise FormatoInvalido()
        ambito = (ref.tenant_id, ref.empresa_id, ref.ruc)
        with self._lock:
            indice = self._indice(ambito)
            if ref.revision in indice['revisiones'] or self._ruta(ref, 'CREDENCIAL_API').exists():
                raise RevisionExistente()
            datos = json.dumps(dict(c=credencial.client_id, s=credencial.client_secret, u=credencial.usuario_sol, k=credencial.clave_sol)).encode()
            self._escribir(self._ruta(ref, 'CREDENCIAL_API'), self._cifrar(ambito, ref.revision, 'CREDENCIAL_API', datos))
            if certificado is not None:
                cert = json.dumps(dict(p=base64.b64encode(certificado.pkcs12).decode(), k=base64.b64encode(certificado.clave).decode())).encode()
                self._escribir(self._ruta(ref, 'CERTIFICADO'), self._cifrar(ambito, ref.revision, 'CERTIFICADO', cert))
            indice['revisiones'][ref.revision] = dict(estado=EstadoRevision.ACTIVA.value, valido_hasta=valido_hasta.isoformat() if valido_hasta else None,
                                                      creada=self._reloj().isoformat())
            self._guardar_indice(ambito, indice)
            self._auditar('GUARDAR_REVISION', ref, certificado=certificado is not None)

    def _utilizable(self, dato):
        if dato['estado'] != EstadoRevision.ACTIVA.value:
            raise CredencialRevocada()
        if dato.get('valido_hasta') and datetime.fromisoformat(dato['valido_hasta']) <= self._reloj():
            raise CredencialVencida()

    def activar(self, ref):
        """Rotación o reversión explícita: la revisión debe existir y no estar revocada ni vencida. Queda en el historial."""
        _validar_ref(ref); ambito = (ref.tenant_id, ref.empresa_id, ref.ruc)
        with self._lock:
            indice = self._indice(ambito)
            if ref.revision not in indice['revisiones']:
                raise CredencialInexistente()
            self._utilizable(indice['revisiones'][ref.revision])
            anterior = indice['vigente']; indice['vigente'] = ref.revision
            indice['historial'].append(dict(fecha=self._reloj().isoformat(), de=anterior, a=ref.revision))
            self._guardar_indice(ambito, indice)
            self._auditar('ACTIVAR_REVISION', ref, anterior=anterior)
        return anterior

    def revocar(self, ref):
        _validar_ref(ref); ambito = (ref.tenant_id, ref.empresa_id, ref.ruc)
        with self._lock:
            indice = self._indice(ambito)
            if ref.revision not in indice['revisiones']:
                raise CredencialInexistente()
            indice['revisiones'][ref.revision]['estado'] = EstadoRevision.REVOCADA.value
            if indice['vigente'] == ref.revision:
                indice['vigente'] = None
            self._guardar_indice(ambito, indice)
            self._auditar('REVOCAR_REVISION', ref)

    def estado(self, tenant_id, empresa_id, ruc):
        """Solo metadatos (para el operador): revisiones, estados, vigencia e historial."""
        indice = self._indice((tenant_id, empresa_id, ruc))
        return dict(entorno=self.entorno, vigente=indice['vigente'], revisiones=indice['revisiones'], historial=indice['historial'])

    # ---------- GestorSecretos
    def vigente(self, tenant_id, empresa_id, ruc):
        indice = self._indice((tenant_id, empresa_id, ruc)); rev = indice.get('vigente')
        if not rev:
            raise CredencialInexistente()
        try:
            self._utilizable(indice['revisiones'][rev]); estado = EstadoRevision.ACTIVA
        except CredencialRevocada:
            estado = EstadoRevision.REVOCADA
        return MetadatosRevision(Referencia(tenant_id, empresa_id, ruc, rev), estado)

    def _exigir_utilizable(self, ref):
        indice = self._indice((ref.tenant_id, ref.empresa_id, ref.ruc))
        if ref.revision not in indice['revisiones']:
            raise CredencialInexistente()
        self._utilizable(indice['revisiones'][ref.revision])

    def leer(self, referencia):
        self._exigir_utilizable(referencia)
        d = json.loads(self._leer_archivo(self._ruta(referencia, 'CREDENCIAL_API'), (referencia.tenant_id, referencia.empresa_id, referencia.ruc), referencia.revision, 'CREDENCIAL_API'))
        return CredencialesMemoria(d['c'], d['s'], d['u'], d['k'])

    def leer_certificado(self, referencia):
        self._exigir_utilizable(referencia)
        d = json.loads(self._leer_archivo(self._ruta(referencia, 'CERTIFICADO'), (referencia.tenant_id, referencia.empresa_id, referencia.ruc), referencia.revision, 'CERTIFICADO'))
        return CertificadoMemoria(base64.b64decode(d['p']), base64.b64decode(d['k']))


def credenciales_para_conexion_oficial(identidad, custodio, proveedor):
    """Lo que recibiría ClienteSunatGre. Solo PRODUCCION: las de ENSAYO son sintéticas y no hay ambiente beta de SUNAT."""
    if getattr(proveedor, 'entorno', None) != 'PRODUCCION':
        raise EntornoIncorrecto('ENSAYO_NO_ES_UN_AMBIENTE_SUNAT')

    def cargar(ruc):
        if ruc != identidad.ruc:
            raise ErrorConector('CREDENCIAL_DE_OTRO_RUC')
        return custodio.cargar(identidad, custodio.revision(identidad))
    return cargar


def proveedor_de_instalacion_v2(*, db=None):
    """El de esta instalación, o None si no está configurado: quien lo necesite falla cerrado.
    PRODUCCION exige identidad de servicio explícita y no carga en una instancia de ensayo."""
    from .demo import activo
    if activo():
        raise ConfiguracionInsegura('CUSTODIA_DESHABILITADA_EN_DEMO')   # DEMO never reads the real DPAPI credentials
    raiz, claves, entorno = (os.environ.get(v, '').strip() for v in (ENV_SECRETOS, ENV_CLAVES, ENV_ENTORNO))
    if not (raiz and claves and entorno):
        return None
    identidad = os.environ.get(ENV_IDENTIDAD, '').strip() or None
    if exigir_entorno(entorno) == 'PRODUCCION' and identidad is None:
        raise ConfiguracionInsegura('PRODUCCION_SIN_IDENTIDAD_DE_SERVICIO')
    clave = ClaveMaestraDpapi(claves, entorno, identidad_servicio=identidad)
    return ProveedorArchivoCifradoV2(raiz, clave, db=db, otros_directorios=[os.environ.get(v) for v in SOLAPES_PROHIBIDOS])
