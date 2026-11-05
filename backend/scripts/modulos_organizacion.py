"""Operador de plataforma: habilita o retira un módulo a una organización. Uso:
KARDEX_INSTALL_DATABASE_URL=... python scripts/modulos_organizacion.py --tenant-id N --modulo gre --habilitar --operador X --motivo "..."
Exige la identidad esperada de la base para no equivocar de instalación."""
import argparse, os, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from sqlalchemy import create_engine, text
from app.services.modulos_organizacion import cambiar_modulo


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--tenant-id', type=int, required=True); p.add_argument('--modulo', required=True); p.add_argument('--expected-db', required=True)
    g = p.add_mutually_exclusive_group(required=True); g.add_argument('--habilitar', action='store_true'); g.add_argument('--retirar', action='store_true')
    p.add_argument('--operador', required=True); p.add_argument('--motivo', required=True)
    a = p.parse_args(); engine = create_engine(os.environ['KARDEX_INSTALL_DATABASE_URL'])
    try:
        with engine.begin() as conn:
            if conn.execute(text('SELECT current_database()')).scalar_one() != a.expected_db:
                raise SystemExit('BASE_NO_ESPERADA')
            cambiar_modulo(conn, tenant_id=a.tenant_id, codigo=a.modulo, habilitado=a.habilitar, operador=a.operador, motivo=a.motivo)
    finally:
        engine.dispose()
    print('MODULO_CAMBIADO')


if __name__ == '__main__':
    main()
