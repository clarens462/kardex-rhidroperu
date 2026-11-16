"""Respaldo cifrado de los secretos GRE (H7), independiente del respaldo de PostgreSQL y de storage.

Un archivo .kxbk contiene los registros cifrados de un entorno, su índice, la auditoría de metadatos y la clave maestra; todo va
cifrado otra vez con AES-256-GCM y una clave derivada (scrypt) de una frase que el operador escribe y que nunca se guarda. Así se
recupera aunque se pierda la DPAPI de la cuenta de servicio (perfil borrado, contraseña restablecida, Windows reinstalado).
La frase va en otro medio que el archivo. Nada de esto se publica (Cloudflare Pages solo sirve la web pública).
La restauración exige destinos vacíos, protege la clave con la DPAPI de la cuenta actual y comprueba que cada registro descifra.
"""
from datetime import datetime, timezone
from pathlib import Path
import base64, hashlib, json, os, re, secrets, sys, tempfile
from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.scrypt import Scrypt
from .custodia_clave_dpapi import CODIGO_ENTORNO, ClaveMaestraDpapi, restringir_acl
from .secretos_errores import ConfiguracionInsegura, EntornoIncorrecto, FormatoInvalido, IntegridadCriptografica
from .secretos_proveedor_v2 import ProveedorArchivoCifradoV2, _solapan, instancia_de_ensayo

MAGIA = b'KXBK1'
FRASE_MINIMA = 20
SCRYPT = dict(length=32, n=2 ** 15, r=8, p=1)


def _derivar(frase, sal):
    if not isinstance(frase, str) or len(frase) < FRASE_MINIMA:
        raise FormatoInvalido('FRASE_DE_RESPALDO_DEBIL')
    return Scrypt(salt=sal, **SCRYPT).derive(frase.encode('utf-8'))


def crear_respaldo(proveedor, clave, destino, frase, *, prohibidos=()):
    destino = Path(destino).resolve()
    if destino.exists():
        raise ConfiguracionInsegura('RESPALDO_YA_EXISTE')
    for otro in (proveedor._base, clave.directorio, *prohibidos):
        if otro and _solapan(destino.parent, otro):
            raise ConfiguracionInsegura('RESPALDO_SOLAPA_SECRETOS_STORAGE_O_POSTGRES')
    raiz = proveedor._raiz
    archivos = {p.relative_to(raiz).as_posix(): base64.b64encode(p.read_bytes()).decode() for p in sorted(raiz.rglob('*')) if p.is_file()}
    k = clave.obtener()
    contenido = json.dumps(dict(formato='KXBK1', entorno=proveedor.entorno, huella=clave.huella(k).hex(), creado=datetime.now(timezone.utc).isoformat(),
                                clave=base64.b64encode(k).decode(), archivos=archivos)).encode()
    sal, nonce = secrets.token_bytes(16), secrets.token_bytes(12)
    cab = MAGIA + CODIGO_ENTORNO[proveedor.entorno]
    datos = cab + sal + nonce + AESGCM(_derivar(frase, sal)).encrypt(nonce, contenido, cab)
    destino.parent.mkdir(parents=True, exist_ok=True)
    fd, temporal = tempfile.mkstemp(dir=destino.parent)
    try:
        with os.fdopen(fd, 'wb') as f:
            f.write(datos)
        os.replace(temporal, destino)
    finally:
        if os.path.exists(temporal):
            os.unlink(temporal)
    if sys.platform == 'win32':
        restringir_acl(destino)
    return dict(entorno=proveedor.entorno, archivos=len(archivos), huella=clave.huella(k).hex(), sha256=hashlib.sha256(datos).hexdigest())


def restaurar_respaldo(archivo, frase, raiz_secretos, directorio_claves, *, dpapi=None, identidad_servicio=None, reloj=None, db=None):
    datos = Path(archivo).read_bytes()
    if datos[:5] != MAGIA or len(datos) < 5 + 1 + 16 + 12 + 16:
        raise IntegridadCriptografica()
    cab, sal, nonce = datos[:6], datos[6:22], datos[22:34]
    entorno = next((e for e, c in CODIGO_ENTORNO.items() if c == cab[5:6]), None)
    if entorno is None:
        raise IntegridadCriptografica()
    try:
        contenido = json.loads(AESGCM(_derivar(frase, sal)).decrypt(nonce, datos[34:], cab))
    except InvalidTag:
        raise IntegridadCriptografica('RESPALDO_FRASE_O_INTEGRIDAD') from None
    if contenido.get('formato') != 'KXBK1' or contenido.get('entorno') != entorno:
        raise IntegridadCriptografica()
    if entorno == 'PRODUCCION' and instancia_de_ensayo(db):
        raise EntornoIncorrecto('PRODUCCION_EN_INSTANCIA_DE_ENSAYO')  # before writing any key or file
    destino = Path(raiz_secretos).resolve() / entorno
    if destino.exists() and any(destino.iterdir()):
        raise ConfiguracionInsegura('DESTINO_DE_RESTAURACION_NO_VACIO')
    clave = ClaveMaestraDpapi(directorio_claves, entorno, dpapi=dpapi, identidad_servicio=identidad_servicio)
    huella = clave.instalar(base64.b64decode(contenido['clave']))
    if huella.hex() != contenido['huella']:
        raise IntegridadCriptografica()
    for rel, b64 in contenido['archivos'].items():
        if rel.startswith(('/', '\\')) or '..' in Path(rel).parts:
            raise IntegridadCriptografica()
        q = destino / rel; q.parent.mkdir(parents=True, exist_ok=True); q.write_bytes(base64.b64decode(b64))
    # Each restored record must decrypt with the restored key under its own scope (index first, then every revision of any state).
    prov = ProveedorArchivoCifradoV2(raiz_secretos, clave, reloj=reloj, db=db)
    verificados = 0
    for p in sorted(destino.rglob('*.kxs2')):
        t, e, ruc = p.parent.parts[-3:]; ambito = (int(t[1:]), int(e[1:]), ruc)
        m = re.fullmatch(r'(.+)\.(CREDENCIAL_API|CERTIFICADO)\.kxs2', p.name)
        prov._leer_archivo(p, ambito, *((m.group(1), m.group(2)) if m else ('', 'INDICE')))
        verificados += 1
    return dict(entorno=entorno, archivos=len(contenido['archivos']), registros_verificados=verificados, huella=huella.hex())
