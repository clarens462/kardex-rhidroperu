"""Operador: custodia de secretos GRE v2 (H3). Ejecutar en la terminal del operador, bajo la cuenta de servicio de Kardex.

Los secretos se escriben ocultos (getpass) y se confirman; nunca van en argumentos, archivos en claro, variables persistentes, logs
ni en la salida, que solo muestra códigos y metadatos. Nunca se pegan en un chat (Claude, ChatGPT u otro).

  secretos_emisor_v2.py iniciar-clave --entorno ENSAYO|PRODUCCION
  secretos_emisor_v2.py guardar  --entorno E --tenant T --empresa EM --ruc RUC --revision REV [--valido-hasta ISO8601] [--certificado-p12 RUTA]
  secretos_emisor_v2.py activar  --entorno E --tenant T --empresa EM --ruc RUC --revision REV   (rotar o revertir, explícito)
  secretos_emisor_v2.py revocar  --entorno E --tenant T --empresa EM --ruc RUC --revision REV   (definitivo)
  secretos_emisor_v2.py estado   --entorno E --tenant T --empresa EM --ruc RUC                  (solo metadatos)
  secretos_emisor_v2.py respaldar --entorno E --destino ARCHIVO.kxbk
  secretos_emisor_v2.py restaurar --archivo ARCHIVO.kxbk --secretos-dir DIR --claves-dir DIR   (destinos vacíos)

Entorno: KARDEX_GRE_SECRETOS_DIR y KARDEX_GRE_CLAVES_DIR (separados); KARDEX_GRE_IDENTIDAD_SERVICIO obligatorio en PRODUCCION.
"""
import argparse, getpass, json, os, sys
from datetime import datetime
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.services.gre5e.custodia_clave_dpapi import ENTORNOS, ClaveMaestraDpapi
from app.services.gre5e.contracts import ErrorConector
from app.services.gre5e.credenciales import Referencia
from app.services.gre5e.secretos_errores import ConfiguracionInsegura, FormatoInvalido
from app.services.gre5e.secretos_proveedor import CertificadoMemoria
from app.services.gre5e.secretos_proveedor_v2 import ENV_CLAVES, ENV_IDENTIDAD, ENV_SECRETOS, SOLAPES_PROHIBIDOS, ProveedorArchivoCifradoV2
from app.services.gre5e.secretos_respaldo import crear_respaldo, restaurar_respaldo
from app.services.gre_cliente_offline import CredencialesMemoria

CON_SECRETOS = frozenset({'guardar', 'respaldar', 'restaurar'})


def parser():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest='comando', required=True)
    sub.add_parser('iniciar-clave').add_argument('--entorno', choices=ENTORNOS, required=True)
    for nombre in ('guardar', 'activar', 'revocar', 'estado'):
        s = sub.add_parser(nombre); s.add_argument('--entorno', choices=ENTORNOS, required=True)
        s.add_argument('--tenant', type=int, required=True); s.add_argument('--empresa', type=int, required=True); s.add_argument('--ruc', required=True)
        if nombre != 'estado':
            s.add_argument('--revision', required=True)
        if nombre == 'guardar':
            s.add_argument('--valido-hasta'); s.add_argument('--certificado-p12')
    s = sub.add_parser('respaldar'); s.add_argument('--entorno', choices=ENTORNOS, required=True); s.add_argument('--destino', required=True)
    s = sub.add_parser('restaurar'); s.add_argument('--archivo', required=True); s.add_argument('--secretos-dir', required=True); s.add_argument('--claves-dir', required=True)
    return p


def _dirs():
    raiz, claves = os.environ.get(ENV_SECRETOS, '').strip(), os.environ.get(ENV_CLAVES, '').strip()
    if not raiz or not claves:
        raise ConfiguracionInsegura('DIRECTORIOS_NO_CONFIGURADOS')
    return raiz, claves


def _identidad(entorno):
    identidad = os.environ.get(ENV_IDENTIDAD, '').strip() or None
    if entorno == 'PRODUCCION' and identidad is None:
        raise ConfiguracionInsegura('PRODUCCION_SIN_IDENTIDAD_DE_SERVICIO')
    return identidad


def _proveedor(entorno, dpapi):
    raiz, claves = _dirs()
    clave = ClaveMaestraDpapi(claves, entorno, dpapi=dpapi, identidad_servicio=_identidad(entorno))
    return ProveedorArchivoCifradoV2(raiz, clave, otros_directorios=[os.environ.get(v) for v in SOLAPES_PROHIBIDOS]), clave


def _secreto(pedir, etiqueta, confirmar=True):
    valor = pedir(f'{etiqueta}: ')
    if confirmar and pedir(f'Repite {etiqueta}: ') != valor:
        raise FormatoInvalido('CONFIRMACION_DISTINTA')
    return valor


def ejecutar(a, *, pedir, visible, dpapi):
    if a.comando == 'restaurar':
        frase = _secreto(pedir, 'Frase del respaldo', confirmar=False)
        r = restaurar_respaldo(a.archivo, frase, a.secretos_dir, a.claves_dir, dpapi=dpapi, identidad_servicio=os.environ.get(ENV_IDENTIDAD, '').strip() or None)
        return 'RESPALDO_RESTAURADO ' + json.dumps(r, sort_keys=True)
    prov, clave = _proveedor(a.entorno, dpapi)
    if a.comando == 'iniciar-clave':
        huella = clave.crear(almacen_con_registros=prov.tiene_registros())
        return f'CLAVE_MAESTRA_CREADA {a.entorno} huella={huella.hex()}'
    if a.comando == 'respaldar':
        frase = _secreto(pedir, 'Frase del respaldo (20+ caracteres, guárdala en otro medio)')
        r = crear_respaldo(prov, clave, a.destino, frase, prohibidos=[os.environ.get(v) for v in SOLAPES_PROHIBIDOS])
        return 'RESPALDO_CREADO ' + json.dumps(r, sort_keys=True)
    if a.comando == 'estado':
        return json.dumps(prov.estado(a.tenant, a.empresa, a.ruc), sort_keys=True, ensure_ascii=False)
    ref = Referencia(a.tenant, a.empresa, a.ruc, a.revision)
    if a.comando == 'activar':
        anterior = prov.activar(ref)
        return f'REVISION_ACTIVADA {a.revision} anterior={anterior}'
    if a.comando == 'revocar':
        prov.revocar(ref)
        return f'REVISION_REVOCADA {a.revision}'
    client_id = visible('client_id (no secreto): ').strip()
    credencial = CredencialesMemoria(client_id, _secreto(pedir, 'client_secret'), _secreto(pedir, 'Usuario SOL', confirmar=False), _secreto(pedir, 'Clave SOL'))
    certificado = None
    if a.certificado_p12:
        from cryptography.hazmat.primitives.serialization import pkcs12
        contenido, clave_p12 = Path(a.certificado_p12).read_bytes(), _secreto(pedir, 'Clave del certificado').encode()
        try:
            pkcs12.load_key_and_certificates(contenido, clave_p12)
        except Exception:
            raise FormatoInvalido('CERTIFICADO_ILEGIBLE') from None
        certificado = CertificadoMemoria(contenido, clave_p12)
    try:
        valido_hasta = datetime.fromisoformat(a.valido_hasta) if a.valido_hasta else None
    except ValueError:
        raise FormatoInvalido() from None
    prov.guardar_revision(ref, credencial, certificado=certificado, valido_hasta=valido_hasta)
    return f'REVISION_GUARDADA {a.revision} (inactiva; actívala con: activar)'


def main(argv=None, *, pedir=getpass.getpass, visible=input, es_terminal=None, dpapi=None, salida=print):
    a = parser().parse_args(argv)
    terminal = es_terminal() if es_terminal else sys.stdin.isatty()
    if a.comando in CON_SECRETOS and not terminal:
        salida('REQUIERE_TERMINAL_INTERACTIVA'); return 2
    try:
        salida(ejecutar(a, pedir=pedir, visible=visible, dpapi=dpapi)); return 0
    except ErrorConector as e:
        salida(str(e.args[0]) if e.args else 'ERROR'); return 1
    except Exception:
        salida('ERROR_INTERNO_SIN_DETALLE'); return 1  # never echo an exception that could carry input


if __name__ == '__main__':
    raise SystemExit(main())
