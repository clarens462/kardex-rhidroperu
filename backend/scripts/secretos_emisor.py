"""Operador: guarda una revisión de secretos de un emisor en el directorio propio de su instalación. Nada pasa por argumentos.
El archivo de entrada se borra al leerlo: {"client_id","client_secret","usuario_sol","clave_sol"} y, opcional, p12 y su clave en base64."""
import argparse, base64, json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.services.gre5e.credenciales import Referencia
from app.services.gre5e.secretos_proveedor import CertificadoMemoria, ClaveMaestraArchivo, ProveedorArchivoCifrado
from app.services.gre_cliente_offline import CredencialesMemoria


def main():
    p = argparse.ArgumentParser(); p.add_argument('--secretos-dir', required=True); p.add_argument('--tenant', type=int, required=True); p.add_argument('--empresa', type=int, required=True); p.add_argument('--ruc', required=True); p.add_argument('--revision', required=True); p.add_argument('--entrada', required=True)
    a = p.parse_args(); ruta = Path(a.entrada); d = json.loads(ruta.read_text(encoding='utf-8')); ruta.unlink()
    prov = ProveedorArchivoCifrado(a.secretos_dir, ClaveMaestraArchivo(Path(a.secretos_dir) / 'clave_maestra.bin'))
    cert = CertificadoMemoria(base64.b64decode(d['p12']), base64.b64decode(d['clave_p12'])) if d.get('p12') else None
    prov.guardar_revision(Referencia(a.tenant, a.empresa, a.ruc, a.revision), CredencialesMemoria(d['client_id'], d['client_secret'], d['usuario_sol'], d['clave_sol']), certificado=cert)
    print('REVISION_GUARDADA', a.revision)


if __name__ == '__main__':
    main()
