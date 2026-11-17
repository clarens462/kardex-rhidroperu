"""Unit: equivalencias directas de unidades Kardex -> Catálogo 03 SUNAT para la GRE (misma cantidad, sin conversión)."""
from datetime import datetime, timedelta
from decimal import Decimal

import pytest
from lxml import etree as E

from app.services.gre5c.catalogues import AprobacionPresentacion, Catalogos5C, ErrorCatalogo, preparar_bienes
from app.services.gre_catalogos import ruc_valido
from app.services.gre_xml import ErrorGreXml, generar_xml
from app.services.hora_peru import ZONA_OPERATIVA

RUCS = [str(n) for n in range(20000000000, 20000000100) if ruc_valido(str(n))]
DIRECTAS = {'UND': 'NIU', 'KG': 'KGM', 'PAR': 'PR', 'BLS': 'BG', 'M3': 'MTQ', 'M': 'MTR'}
MATERIALES = [('CEM', 'Cemento ficticio', 'BLS', '3'), ('ARE', 'Arena ficticia', 'M3', '1.5'),
              ('CLA', 'Clavos ficticios', 'KG', '2.250'), ('GUA', 'Guantes ficticios', 'PAR', '4'), ('FIE', 'Fierro ficticio', 'UND', '10'),
              ('CAB', 'Cable ficticio N.° 12', 'M', '25.50')]


@pytest.fixture(scope='module')
def cat():
    return Catalogos5C()   # verifica el manifiesto sellado y el SHA-256 de cada snapshot


@pytest.mark.parametrize('kardex,sunat', DIRECTAS.items())
def test_equivalencia_directa(cat, kardex, sunat):
    assert cat.unidad(kardex, tenant_id=1, producto_id=1) == sunat
    assert cat.unidad(f' {kardex.lower()} ', tenant_id=1, producto_id=1) == sunat
    assert sunat in cat.unidades and sunat in cat.para_xml().unidades   # código oficial del Cat03 congelado


def test_descripcion_oficial_de_los_codigos_nuevos(cat):
    assert cat.unidades['BG'] == 'bag' and cat.unidades['MTQ'] == 'cubic metre' and cat.unidades['MTR'] == 'metre'


@pytest.mark.parametrize('kardex', ['XYZ', 'BOL', 'BOLSA', 'CAJA', 'VAR', 'M2', 'B', 'MT3', 'GLN', 'GAL', 'L', ''])
def test_unidad_desconocida_o_presentacion_sin_revision_se_rechaza(cat, kardex):
    with pytest.raises(ErrorCatalogo, match='Unidad desconocida/presentación sin una revisión'):
        cat.unidad(kardex, tenant_id=1, producto_id=1)


def test_galon_sin_confirmar_no_se_resuelve(cat):
    """GLN puede ser galón US (GLL) o imperial (GLI): sin confirmación no hay alias ni se elige uno."""
    assert 'GLN' not in cat.config['aliases_directos'] and {'GLL', 'GLI'} <= set(cat.unidades)
    with pytest.raises(ErrorCatalogo):
        cat.unidad('GLN', tenant_id=1, producto_id=5)


def test_servicio_y_contexto_invalido_se_rechazan(cat):
    with pytest.raises(ErrorCatalogo, match='Servicios fuera del perfil'):
        cat.unidad('ZZ', tenant_id=1, producto_id=1)
    with pytest.raises(ErrorCatalogo, match='Contexto/unidad inválidos'):
        cat.unidad('BLS', tenant_id=0, producto_id=1)


def test_presentaciones_siguen_exigiendo_revision_por_producto(cat):
    revisada = AprobacionPresentacion(1, 7, 'BOL', 'BG', 'REV-ENSAYO')
    assert cat.unidad('BOL', tenant_id=1, producto_id=7, aprobaciones=[revisada]) == 'BG'
    with pytest.raises(ErrorCatalogo):
        cat.unidad('BOL', tenant_id=1, producto_id=8, aprobaciones=[revisada])   # otro producto: sin revisión
    with pytest.raises(ErrorCatalogo, match='no sustentada'):
        cat.unidad('BOL', tenant_id=1, producto_id=7, aprobaciones=[AprobacionPresentacion(1, 7, 'BOL', 'MTQ', 'REV')])


def test_preparar_bienes_no_convierte_cantidades(cat):
    bienes = [dict(tenant_id=1, producto_id=n, codigo=c, descripcion=d, cantidad=q, unidad_kardex=u) for n, (c, d, u, q) in enumerate(MATERIALES, 1)]
    preparados = preparar_bienes(bienes, cat, tenant_id=1)
    assert [(b['codigo'], b['cantidad'], b['unidad_sunat']) for b in preparados] == [(c, q, DIRECTAS[u]) for c, _, u, q in MATERIALES]


def _snapshot(bienes):
    emision = datetime.now(ZONA_OPERATIVA)
    return dict(tenant_id=1, empresa_id=1, estado='CORRELATIVO_RESERVADO', serie='T001', correlativo=7,
                remitente=dict(ruc=RUCS[0], nombre='Remitente ficticio'), destino_tipo='TERCERO',
                destinatario=dict(tipo_documento='6', numero_documento=RUCS[1], nombre='Destinatario ficticio'),
                motivo='13', descripcion_motivo='Ensayo de unidades', emision=emision, fecha_inicio_traslado=emision.date() + timedelta(days=1),
                partida=dict(ubigeo='150101', direccion='Av. Ensayo 123'), llegada=dict(ubigeo='150101', direccion='Jr. Ensayo 456'),
                peso_bruto='250.000', unidad_peso='KGM', modalidad='01',
                transporte=dict(modalidad='01', transportista=dict(ruc=RUCS[2], razon_social='Transportista ficticio')), bienes=bienes)


def test_xml_gre_lleva_codigos_sunat_y_cantidades_sin_convertir(cat):
    bienes = preparar_bienes([dict(tenant_id=1, producto_id=n, codigo=c, descripcion=d, cantidad=q, unidad_kardex=u)
                              for n, (c, d, u, q) in enumerate(MATERIALES, 1)], cat, tenant_id=1)
    xml = generar_xml(_snapshot(bienes), cat.para_xml(), tenant_id=1, empresa_id=1).contenido
    ns = {'cbc': 'urn:oasis:names:specification:ubl:schema:xsd:CommonBasicComponents-2'}
    lineas = E.fromstring(xml).findall('.//{urn:oasis:names:specification:ubl:schema:xsd:CommonAggregateComponents-2}DespatchLine')
    obtenido = [(l.find('cbc:DeliveredQuantity', ns).get('unitCode'), Decimal(l.find('cbc:DeliveredQuantity', ns).text)) for l in lineas]
    assert obtenido == [(DIRECTAS[u], Decimal(q)) for _, _, u, q in MATERIALES]
    assert b'unitCode="BLS"' not in xml and b'unitCode="M3"' not in xml


def test_xml_rechaza_codigo_local_sin_equivalencia(cat):
    bien = dict(tenant_id=1, codigo='CEM', descripcion='Cemento ficticio', cantidad='3', unidad_sunat='BLS')   # nunca el código local
    with pytest.raises(ErrorGreXml, match='Unidad SUNAT no verificada'):
        generar_xml(_snapshot([bien]), cat.para_xml(), tenant_id=1, empresa_id=1)
