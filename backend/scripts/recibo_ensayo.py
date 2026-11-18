"""Operador: crea el recibo que habilita salidas de ensayo en una instancia DESECHABLE con datos SINTÉTICOS. Nunca en una instalación con datos reales.
La identidad se lee de la base; la firma usa JWT_SECRET_KEY de esta instalación, así que un recibo no sirve en otra.
DATABASE_URL=... JWT_SECRET_KEY=... python scripts/recibo_ensayo.py --salida RECIBO.json --organizacion CODIGO --confirmo-datos-sinteticos"""
import argparse, json, os, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from app.services.instancia_ensayo import firmar, identidad_conexion


def main():
    p = argparse.ArgumentParser(); p.add_argument('--salida', required=True); p.add_argument('--organizacion', required=True, action='append', help='Repetir por cada organización de una DEMO multiorganización'); p.add_argument('--confirmo-datos-sinteticos', action='store_true')
    a = p.parse_args()
    if not a.confirmo_datos_sinteticos:
        raise SystemExit('FALTA_CONFIRMAR_DATOS_SINTETICOS')
    engine = create_engine(os.environ['DATABASE_URL'])
    try:
        with Session(engine) as db:
            cluster, base, organizaciones = identidad_conexion(db)
    finally:
        engine.dispose()
    pedidas = sorted(set(a.organizacion))
    if sorted(organizaciones) != pedidas:
        raise SystemExit('ORGANIZACION_NO_COINCIDE: hay que listar exactamente todas las organizaciones de la base')
    recibo = dict(datos='SINTETICOS', desechable=True, system_identifier=cluster, database=base, organizacion=pedidas[0])
    if len(pedidas) > 1:   # DEMO multiorganización: se firman todas; una organización nueva lo invalida hasta volver a firmar
        recibo.update(organizacion=None, organizaciones=pedidas)
    recibo['firma'] = firmar(recibo, os.environ['JWT_SECRET_KEY'])
    Path(a.salida).write_text(json.dumps(recibo, indent=1, ensure_ascii=False), encoding='utf-8')
    print('RECIBO_CREADO', base)


if __name__ == '__main__':
    main()
