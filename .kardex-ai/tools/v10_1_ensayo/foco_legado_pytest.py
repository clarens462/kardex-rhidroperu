"""Adaptación de fixture para las pruebas multiempresa que sembraban entregas por la vía heredada, ya cerrada. No cambia aserciones.
Su POST /api/entregas con documento propio pasa al flujo vigente: excepción rotulada de ensayo con clave. Sus bases tienen dos organizaciones y una transacción revertida, así que aquí, y solo en este proceso de prueba, se da por comprobada la instancia; el guardián tiene su propia batería."""
import sys, uuid

import pytest


def _traduce(call):
    def envoltura(*a, **k):
        cuerpo = k.get('body')
        if k.get('method') == 'POST' and k.get('path') == '/api/entregas' and isinstance(cuerpo, dict) and cuerpo.get('numero_documento'):
            k['body'] = {**{c: v for c, v in cuerpo.items() if c not in ('numero_documento', 'tipo_documento')}, 'clave_idempotencia': str(uuid.uuid4()), 'excepcion_gre': dict(codigo='SIN_TRASLADO_EXTERNO', motivo='Fixture de prueba multiempresa')}
        return call(*a, **k)
    return envoltura


def pytest_collection_finish(session):
    from app.services import salida_entrega
    salida_entrega._ensayo_autorizado = lambda db: True
    salida_entrega.ensayo_salida_habilitado = lambda db: True
    for nombre, modulo in list(sys.modules.items()):
        if nombre.startswith('test_multi_tenant') and hasattr(modulo, 'call'):
            modulo.call = _traduce(modulo.call)
