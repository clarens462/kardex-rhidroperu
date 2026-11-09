"""Operador (UAT-004): agrega al recibo de ensayo de una instancia DESECHABLE con datos SINTÉTICOS el alcance firmado del simulador de GRE.
Exige que el recibo existente siga valiendo contra la base conectada (mismo clúster, base y única organización, firma de esta instalación).
El alcance queda ligado a la instancia (KARDEX_INSTANCIA), con vigencia acotada (máximo 30 días). Nunca habilita emisión real ni despacho.
DATABASE_URL=... JWT_SECRET_KEY=... KARDEX_ENSAYO_RECIBO=RECIBO.json KARDEX_GRE_ENSAYO_SALIDA=1 \
  python scripts/recibo_simulador_gre.py --instancia NOMBRE --dias 14 --confirmo-datos-sinteticos"""
import argparse, json, os, sys
from datetime import timedelta
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from app.services.gre_simulada_guardia import ALCANCE, firmar_alcance
from app.services.hora_peru import hoy_peru
from app.services.instancia_ensayo import motivo_rechazo


def main():
    p = argparse.ArgumentParser(); p.add_argument('--instancia', required=True); p.add_argument('--dias', type=int, default=14); p.add_argument('--confirmo-datos-sinteticos', action='store_true')
    a = p.parse_args()
    if not a.confirmo_datos_sinteticos:
        raise SystemExit('FALTA_CONFIRMAR_DATOS_SINTETICOS')
    if not 1 <= a.dias <= 30:
        raise SystemExit('VIGENCIA_FUERA_DE_RANGO: entre 1 y 30 días')
    ruta = Path(os.environ['KARDEX_ENSAYO_RECIBO'])
    engine = create_engine(os.environ['DATABASE_URL'])
    try:
        with Session(engine) as db:
            motivo = motivo_rechazo(db)
    finally:
        engine.dispose()
    if motivo is not None:
        raise SystemExit(f'RECIBO_DE_ENSAYO_NO_VALIDO: {motivo}')
    recibo = json.loads(ruta.read_text(encoding='utf-8'))
    hoy = hoy_peru()
    recibo.update(alcance=[ALCANCE], vigente_desde=hoy.isoformat(), vigente_hasta=(hoy + timedelta(days=a.dias)).isoformat(), instancia=a.instancia)
    recibo['firma_simulador'] = firmar_alcance(recibo, os.environ['JWT_SECRET_KEY'])
    ruta.write_text(json.dumps(recibo, indent=1, ensure_ascii=False), encoding='utf-8')
    print('ALCANCE_SIMULADOR_FIRMADO', a.instancia, recibo['vigente_hasta'])


if __name__ == '__main__':
    main()
