"""Soporte de la plataforma: estado de la configuración SUNAT GRE de TODAS las empresas, solo metadatos (nunca secretos ni claves).

Lee la base (empresas, series, última verificación) y el índice cifrado de la custodia KXBK2 (revisiones, vigencia, historial):
no descifra credenciales ni certificados, no puede suplantar a un emisor y no cambia nada.
Uso (entorno de la instalación: DATABASE_URL, KARDEX_GRE_SECRETOS_DIR, KARDEX_GRE_CLAVES_DIR, KARDEX_GRE_ENTORNO):
  estado_gre_empresas.py [--tenant T]
"""
import argparse, json, os, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def main(argv=None):
    a = argparse.ArgumentParser(); a.add_argument('--tenant', type=int); args = a.parse_args(argv)
    from sqlalchemy import create_engine, text
    e = create_engine(os.environ['DATABASE_URL'])
    with e.connect() as c:
        filas = c.execute(text('''SELECT eg.tenant_id, t.codigo, eg.id, eg.ruc, eg.razon_social IS NOT NULL AND eg.razon_social<>'' AS rs,
            eg.domicilio_fiscal IS NOT NULL AND eg.domicilio_fiscal<>'' AS df,
            (SELECT count(*) FROM series_gre s WHERE s.empresa_id=eg.id AND s.tenant_id=eg.tenant_id AND s.activo) AS series,
            (SELECT a.detalle FROM auditoria a WHERE a.tenant_id=eg.tenant_id AND a.entidad='EMPRESA_GESTIONADA' AND a.entidad_id=eg.id
               AND a.accion='GRE_VERIFICAR_CONEXION' ORDER BY a.id DESC LIMIT 1) AS verificacion   -- detalle has no secrets (result only)
            FROM empresas_gestionadas eg JOIN tenants t ON t.id=eg.tenant_id WHERE eg.activo AND (:t IS NULL OR eg.tenant_id=:t) ORDER BY eg.tenant_id, eg.id'''),
            dict(t=args.tenant)).mappings().all()
    prov = None
    try:
        from app.services.gre5e.configuracion_empresa import proveedor
        prov = proveedor()
    except Exception as x:
        print(json.dumps(dict(custodia='NO_DISPONIBLE', motivo=type(x).__name__)))
    for f in filas:
        custodia = None
        if prov is not None and f['ruc']:
            try:
                s = prov.estado(f['tenant_id'], f['id'], f['ruc'])   # encrypted index: metadata only
                custodia = dict(vigente=s['vigente'], revisiones=len(s['revisiones']), revocadas=sum(1 for v in s['revisiones'].values() if v.get('estado') == 'REVOCADA'))
            except Exception as x:
                custodia = dict(error=type(x).__name__)
        print(json.dumps(dict(tenant=f['tenant_id'], organizacion=f['codigo'], empresa=f['id'], ruc=f['ruc'], razon_social=f['rs'], domicilio_fiscal=f['df'],
                              series_activas=f['series'], ultima_verificacion=f['verificacion'], custodia=custodia), ensure_ascii=False))


if __name__ == '__main__':
    main()
