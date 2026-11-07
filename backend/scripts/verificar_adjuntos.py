"""Verificación de solo lectura de adjuntos tras un respaldo o una restauración: cada registro que guarda un archivo debe apuntar a un archivo
existente dentro de KARDEX_STORAGE_ROOT, con el mismo SHA-256, y los documentos de GRE externa deben estar bajo la carpeta de su organización.
No modifica la base ni el disco. Código de salida 0 solo si no hay ausencias, alteraciones ni rutas inválidas.

DATABASE_URL=... KARDEX_STORAGE_ROOT=... python scripts/verificar_adjuntos.py [--salida informe.json]
"""
import argparse, hashlib, json, os, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from sqlalchemy import create_engine, text

from app.core.storage import storage_root

# (tabla, columna de ruta, columna de hash, prefijo obligatorio por organización o None)
FUENTES = (('gre_externa_documentos', 'ruta', 'sha256', 'gre_externas/{tenant_id}/'),
           ('gre_externa_habilitaciones', 'facultad_ruta', 'facultad_sha256', 'gre_externas/{tenant_id}/'),
           ('gre_externas', 'evidencia_ruta', 'evidencia_sha256', 'gre_externas/{tenant_id}/'),
           ('gre_externas', 'consulta_ruta', 'consulta_sha256', 'gre_externas/{tenant_id}/'),
           ('cotizacion_archivos', 'ruta_relativa', 'hash_sha256', None),
           ('movimiento_financiero_archivos', 'ruta_relativa', 'hash_sha256', None),
           ('documentos_compra', 'ruta_relativa', 'hash_sha256', None),
           ('adjuntos_operativos', 'ruta_relativa', 'sha256', None),
           ('maar_evidencias', 'ruta_relativa', 'sha256', None))


def sha256(ruta: Path) -> str:
    h = hashlib.sha256()
    with ruta.open('rb') as f:
        for bloque in iter(lambda: f.read(1 << 20), b''):
            h.update(bloque)
    return h.hexdigest()


def verificar(conexion, raiz: Path) -> dict:
    raiz = raiz.resolve(); informe = dict(raiz=str(raiz), tablas={}, problemas=[], referenciados=0)
    referenciados = set()
    for tabla, col_ruta, col_hash, prefijo in FUENTES:
        if conexion.execute(text('SELECT to_regclass(:t)'), dict(t=f'public.{tabla}')).scalar() is None:
            informe['tablas'][f'{tabla}.{col_ruta}'] = 'TABLA_AUSENTE'; continue
        tiene_tenant = conexion.execute(text("SELECT count(*) FROM information_schema.columns WHERE table_schema='public' AND table_name=:t AND column_name='tenant_id'"), dict(t=tabla)).scalar()
        filas = conexion.execute(text(f'SELECT id, {"tenant_id" if tiene_tenant else "NULL"}, {col_ruta}, {col_hash} FROM {tabla} WHERE {col_ruta} IS NOT NULL ORDER BY id')).all()
        ok = 0
        for fila_id, tenant_id, rel, esperado in filas:
            problema = None; ruta = (raiz / rel).resolve()
            if not ruta.is_relative_to(raiz) or Path(rel).is_absolute() or '..' in Path(rel).parts:
                problema = 'RUTA_FUERA_DE_STORAGE'
            elif prefijo and tenant_id is not None and not rel.startswith(prefijo.format(tenant_id=tenant_id)):
                problema = 'RUTA_DE_OTRA_ORGANIZACION'
            elif not ruta.is_file():
                problema = 'ARCHIVO_AUSENTE'
            elif sha256(ruta) != esperado:
                problema = 'HASH_DISTINTO'
            if problema:
                informe['problemas'].append(dict(tabla=tabla, columna=col_ruta, id=fila_id, ruta=rel, problema=problema))
            else:
                ok += 1; referenciados.add(ruta)
        informe['tablas'][f'{tabla}.{col_ruta}'] = dict(registros=len(filas), correctos=ok)
    informe['referenciados'] = len(referenciados)
    informe['archivos_sin_registro'] = sorted(str(p.relative_to(raiz)).replace('\\', '/') for p in raiz.rglob('*') if p.is_file() and p.resolve() not in referenciados)
    informe['resultado'] = 'PASS' if not informe['problemas'] else 'FAIL'
    return informe


def main():
    p = argparse.ArgumentParser(); p.add_argument('--salida'); a = p.parse_args()
    engine = create_engine(os.environ['DATABASE_URL'])
    try:
        with engine.connect() as c:
            c.execute(text('SET TRANSACTION READ ONLY'))
            informe = verificar(c, storage_root())
    finally:
        engine.dispose()
    salida = json.dumps(informe, ensure_ascii=False, indent=1)
    if a.salida:
        Path(a.salida).write_text(salida, encoding='utf-8')
    print(json.dumps({k: informe[k] for k in ('resultado', 'referenciados')} | dict(problemas=len(informe['problemas']), sin_registro=len(informe['archivos_sin_registro']))))
    raise SystemExit(0 if informe['resultado'] == 'PASS' else 1)


if __name__ == '__main__':
    main()
