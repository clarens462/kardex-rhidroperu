"""Salida de ensayo solo en una instancia desechable con datos sintéticos, comprobada por el servidor.

Las variables de entorno no bastan: el servidor exige además un recibo local (KARDEX_ENSAYO_RECIBO) que declare datos sintéticos y coincida con
el clúster, la base y la única organización a las que está conectado. Una copia restaurada en otro clúster, o con otra organización, no coincide.
El navegador no interviene en ningún paso. Falla cerrado.
"""
import json
import os
from pathlib import Path

from sqlalchemy import text


def instancia_sintetica(db) -> bool:
    ruta = os.environ.get('KARDEX_ENSAYO_RECIBO', '').strip()
    if not ruta:
        return False
    try:
        recibo = json.loads(Path(ruta).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return False
    if not isinstance(recibo, dict) or recibo.get('datos') != 'SINTETICOS':
        return False
    try:
        with db.begin_nested():
            identidad = db.execute(text('SELECT (SELECT system_identifier::text FROM pg_control_system()), current_database()')).one()
            organizaciones = db.scalars(text('SELECT codigo FROM tenants')).all()
    except Exception:
        return False
    return identidad[0] == recibo.get('system_identifier') and identidad[1] == recibo.get('database') and list(organizaciones) == [recibo.get('organizacion')]
