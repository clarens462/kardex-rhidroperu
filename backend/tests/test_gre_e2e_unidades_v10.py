"""GRE DEMO de extremo a extremo con cinco materiales en una misma guía (cemento BLS, arena M3, clavos KG, guantes PAR, cable M).

Mismo clúster PostgreSQL desechable y fixtures sintéticos que test_gre_e2e_v10.py (run_e2e_gre.py). API real: guía con la entrega a un
proyecto -> validar (FIFO simulado en savepoint revertido) -> correlativo -> preparar-envio (XML firmado de ensayo, XSD, 5C) -> worker
simulado (ticket, CDR sintética) -> descargas. Una guía simulada nunca mueve stock: lotes y stock deben quedar exactamente igual.
"""
from datetime import date, timedelta
from decimal import Decimal
import os, uuid

import pytest
from lxml import etree as E
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.services.gre5e.simulador import SimuladorSunat
from kardex_test_network import permitir_tcp_local
from test_gre_e2e_v10 import RUC, RUCS, app, database, material, vista, worker_simulado   # noqa: F401 (fixtures)
from test_gre_local_e2e import asgi

pytestmark = pytest.mark.skipif(not (os.environ.get('KARDEX_OFFICIAL_CLONE_URL') and os.environ.get('KARDEX_E2E_BUNDLE_SOURCE')),
                                reason='Use .kardex-ai/tools/gre_e2e/run_e2e_gre.py')
# codigo, descripcion, unidad Kardex, unidad SUNAT esperada, lote antiguo, lote nuevo, cantidad de la guía
MATERIALES = [('CEM-E2E', 'Cemento ficticio 42.5 kg', 'BLS', 'BG', '2', '10', '3'),
              ('ARE-E2E', 'Arena gruesa ficticia', 'M3', 'MTQ', '1.000', '5.000', '1.500'),
              ('CLA-E2E', 'Clavos ficticios 3 pulgadas', 'KG', 'KGM', '4.000', '6.000', '2.250'),
              ('GUA-E2E', 'Guantes ficticios de cuero', 'PAR', 'PR', '5', '5', '4'),
              ('CAB-E2E', 'Cable ficticio N.° 12', 'M', 'MTR', '20.00', '100.00', '25.50')]
CAC, CBC = '{urn:oasis:names:specification:ubl:schema:xsd:CommonAggregateComponents-2}', '{urn:oasis:names:specification:ubl:schema:xsd:CommonBasicComponents-2}'


@pytest.fixture(scope='module')
def obra(database):
    from app.models.lote import Lote
    from app.models.producto import Producto
    from app.models.proyecto import Proyecto
    from app.models.stock import StockAlmacen
    with Session(database.su) as db:
        proyecto = Proyecto(tenant_id=1, nombre='Obra ficticia de ensayo', direccion='Jr. Obra Ficticia 789', ubigeo='150101', estado='ACTIVO')
        db.add(proyecto); db.flush(); productos = []
        for codigo, descripcion, unidad, _, antiguo, nuevo, _ in MATERIALES:
            p = Producto(tenant_id=1, codigo=codigo, descripcion=descripcion, unidad=unidad); db.add(p); db.flush(); productos.append(p.id)
            for dias, cantidad in ((30, antiguo), (1, nuevo)):
                db.add(Lote(almacen_id=1, producto_id=p.id, fecha_entrada=date.today() - timedelta(days=dias), tipo_entrada='COMPRA',
                            cantidad_inicial=Decimal(cantidad), cantidad_disponible=Decimal(cantidad), costo_unitario=Decimal('7.50')))
            db.add(StockAlmacen(almacen_id=1, producto_id=p.id, cantidad=Decimal(antiguo) + Decimal(nuevo), reservado=0))
        db.commit()
        return dict(proyecto_id=proyecto.id, productos=productos)


def inventario(database, productos):
    with Session(database.su) as db:
        q = dict(p=productos)
        return dict(stock=db.execute(text('SELECT producto_id, cantidad, reservado FROM stock_almacen WHERE producto_id = ANY(:p) ORDER BY 1'), q).all(),
                    lotes=db.execute(text('SELECT id, producto_id, cantidad_inicial, cantidad_disponible FROM lotes WHERE producto_id = ANY(:p) ORDER BY id'), q).all(),
                    consumos=db.scalar(text('SELECT count(*) FROM consumos_fifo c JOIN lotes l ON l.id = c.lote_id WHERE l.producto_id = ANY(:p)'), q),
                    movimientos=db.scalar(text('SELECT count(*) FROM movimientos')))


def detalles(obra):
    return [dict(producto_id=pid, cantidad=m[6]) for pid, m in zip(obra['productos'], MATERIALES)]


def test_plan_fifo_esperado_en_transaccion_revertida(database, obra):
    """La misma salida FIFO que la entrega haría tras una aceptación oficial: lote más antiguo primero, cantidades sin convertir."""
    from app.services import gre
    from app.services.entrega import registrar_entrega
    antes = inventario(database, obra['productos'])
    with Session(database.app) as db:
        registrar_entrega(db=db, datos=gre._entrega_crear(dict(fecha=date.today().isoformat(), proyecto_id=obra['proyecto_id'],
                                                               detalles=detalles(obra)), 'T001-0'), usuario_id=1)
        db.flush()
        for pid, (_, _, _, _, antiguo, nuevo, pedida) in zip(obra['productos'], MATERIALES):
            disponibles = [r[0] for r in db.execute(text('SELECT cantidad_disponible FROM lotes WHERE producto_id=:p ORDER BY fecha_entrada, id'), dict(p=pid))]
            del_antiguo = min(Decimal(antiguo), Decimal(pedida))
            assert disponibles == [Decimal(antiguo) - del_antiguo, Decimal(nuevo) - (Decimal(pedida) - del_antiguo)]
            assert db.scalar(text('SELECT cantidad FROM stock_almacen WHERE producto_id=:p'), dict(p=pid)) == Decimal(antiguo) + Decimal(nuevo) - Decimal(pedida)
        db.rollback()
    assert inventario(database, obra['productos']) == antes


def test_guia_demo_con_bls_m3_kg_par_m(app, database, obra):
    antes = inventario(database, obra['productos'])
    payload = dict(clave_idempotencia='E2E-UNI-' + uuid.uuid4().hex[:16], empresa_id=1,
                   entrega=dict(fecha=date.today().isoformat(), proyecto_id=obra['proyecto_id'], detalles=detalles(obra)),
                   destino_tipo='PROYECTO', motivo='13', descripcion_motivo='Abastecimiento de obra (ensayo)', modalidad='01',
                   transportista=dict(ruc=RUCS[3], razon_social='Transportista sintético'),
                   fecha_inicio_traslado=date.today().isoformat(), peso_bruto='250.000')
    r = asgi(app, 'POST', '/api/gre/guias', payload); assert r.status_code == 201, r.content
    guia = r.json()['id']
    r = asgi(app, 'POST', f'/api/gre/guias/{guia}/validar'); assert r.status_code == 200, r.content           # FIFO simulado (revertido)
    r = asgi(app, 'POST', f'/api/gre/guias/{guia}/reservar-correlativo', dict(serie_id=1)); assert r.status_code == 200, r.content
    r = asgi(app, 'POST', f'/api/gre/guias/{guia}/preparar-envio', dict(operacion_id=str(uuid.uuid4())))
    assert r.status_code == 200, r.content                                                                      # antes: 422 'MAT (BLS)'
    envio = r.json(); assert envio['simulado'] and envio['resultado']['etapa'] == 'EN_COLA'

    xml = asgi(app, 'GET', f'/api/gre/guias/{guia}/envio/xml'); assert xml.status_code == 200 and b'SignatureValue' in xml.content
    lineas = E.fromstring(xml.content).findall(f'{CAC}DespatchLine')
    obtenido = [(l.find(f'{CAC}Item/{CAC}SellersItemIdentification/{CBC}ID').text, l.find(f'{CBC}DeliveredQuantity').get('unitCode'),
                 Decimal(l.find(f'{CBC}DeliveredQuantity').text)) for l in lineas]
    assert sorted(obtenido) == sorted((m[0], m[3], Decimal(m[6])) for m in MATERIALES)                        # mismas cantidades, sin conversión

    with Session(database.su) as db: correlativo = db.scalar(text('SELECT correlativo FROM guias_remision WHERE id=:g'), dict(g=guia))
    with SimuladorSunat(RUC) as sim, permitir_tcp_local('127.0.0.1', sim.puerto):
        w = worker_simulado(database, sim)
        w.ciclo(espera_segundos=0); v = vista(app, guia); assert v['ticket'] and v['resultado']['etapa'] == 'ENVIADA'
        w.ciclo(espera_segundos=0); v = vista(app, guia)
        assert sim.envios == {f'{RUC}-09-T001-{correlativo}.xml': 1}
    assert v['resultado'] == dict(etapa='ACEPTADA', fuente='SIMULACION', valido_sunat=False, codigo_cdr='0', codigos=[], tiene_cdr=True)
    assert v['simulado'] and not v['aceptacion_sunat'] and not v['cdr_confiable']
    cdr = asgi(app, 'GET', f'/api/gre/guias/{guia}/envio/cdr')
    assert cdr.status_code == 200 and cdr.content[:2] == b'PK' and 'SIMULADO-' in cdr.headers['content-disposition']
    assert asgi(app, 'POST', f'/api/gre/guias/{guia}/emitir').status_code == 409

    with Session(database.su) as db:
        assert db.scalar(text('SELECT movimiento_id FROM guias_remision WHERE id=:g'), dict(g=guia)) is None
    assert inventario(database, obra['productos']) == antes                                                    # stock y lotes intactos


def test_galon_sin_confirmar_se_detiene_sin_tocar_stock(app, database, obra):
    """GLN no tiene equivalencia (galón US o imperial sin confirmar): la preparación se detiene en 422 y el inventario no cambia."""
    from app.models.lote import Lote
    from app.models.producto import Producto
    from app.models.stock import StockAlmacen
    with Session(database.su) as db:
        p = Producto(tenant_id=1, codigo='PIN-E2E', descripcion='Pintura ficticia blanca', unidad='GLN'); db.add(p); db.flush()
        db.add(Lote(almacen_id=1, producto_id=p.id, fecha_entrada=date.today(), tipo_entrada='COMPRA', cantidad_inicial=Decimal('8'),
                    cantidad_disponible=Decimal('8'), costo_unitario=Decimal('45')))
        db.add(StockAlmacen(almacen_id=1, producto_id=p.id, cantidad=Decimal('8'), reservado=0)); db.commit(); pid = p.id
    antes = inventario(database, [pid, *obra['productos']])
    payload = dict(clave_idempotencia='E2E-GLN-' + uuid.uuid4().hex[:16], empresa_id=1,
                   entrega=dict(fecha=date.today().isoformat(), proyecto_id=obra['proyecto_id'], detalles=[dict(producto_id=pid, cantidad='2')]),
                   destino_tipo='PROYECTO', motivo='13', descripcion_motivo='Abastecimiento de obra (ensayo)', modalidad='01',
                   transportista=dict(ruc=RUCS[3], razon_social='Transportista sintético'), fecha_inicio_traslado=date.today().isoformat(), peso_bruto='10.000')
    r = asgi(app, 'POST', '/api/gre/guias', payload); assert r.status_code == 201, r.content
    guia = r.json()['id']
    assert asgi(app, 'POST', f'/api/gre/guias/{guia}/validar').status_code == 200
    assert asgi(app, 'POST', f'/api/gre/guias/{guia}/reservar-correlativo', dict(serie_id=1)).status_code == 200
    r = asgi(app, 'POST', f'/api/gre/guias/{guia}/preparar-envio', dict(operacion_id=str(uuid.uuid4())))
    assert r.status_code == 422 and 'PIN-E2E (GLN)' in r.content.decode('utf-8'), r.content
    assert asgi(app, 'GET', f'/api/gre/guias/{guia}/envio/xml').status_code == 404
    assert inventario(database, [pid, *obra['productos']]) == antes
