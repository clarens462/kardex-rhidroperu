"""UAT-005: matriz de campos GRE por motivo y modalidad, peso desde productos, origen decidido por el servidor, trazabilidad en el PDF y
aislamiento estático (sin permisos nuevos, sin red, rutas detrás del guardián). Sin base de datos ni red."""
import ast
import re
import zlib
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from app.services import gre_externa_catalogo
from app.services import gre_simulada_autocompletado as auto
from app.services.gre_simulada_pdf import generar

APP = Path(__file__).resolve().parents[1] / 'app'
MOTIVOS = {m['codigo']: m for m in gre_externa_catalogo.publico()['motivos']}


def _t(**c):
    base = dict(motivo='13', motivo_descripcion='Otros', modalidad='02', vehiculo_m1_l=False, comprador=None, proveedor=None, transportista=None,
                vehiculo=SimpleNamespace(placa='ZZZ998'), conductor=SimpleNamespace(), partida=SimpleNamespace(establecimiento=None),
                llegada=SimpleNamespace(establecimiento=None))
    base.update(c)
    return SimpleNamespace(**base)


def test_establecimientos_obligatorios_solo_en_04():
    for codigo, m in MOTIVOS.items():
        if not (m['registro'] and m['salida']):
            continue
        for mod in ('01', '02'):
            x = auto.matriz(m, mod, False)
            esperado = 'OBLIGATORIO' if codigo == '04' else 'OPCIONAL'
            assert x['partida_establecimiento'] == esperado, codigo
            assert x['llegada_establecimiento'] == ('NO_APLICA' if not m['llegada'] else esperado), codigo


def test_matriz_transporte_por_modalidad_y_m1l():
    m = MOTIVOS['13']
    assert auto.matriz(m, '02', False) | {} == auto.matriz(m, '02', False)
    assert (auto.matriz(m, '02', False)['vehiculo'], auto.matriz(m, '02', False)['conductor'], auto.matriz(m, '02', False)['transportista']) == ('OBLIGATORIO', 'OBLIGATORIO', 'NO_APLICA')
    assert (auto.matriz(m, '01', False)['vehiculo'], auto.matriz(m, '01', False)['transportista']) == ('NO_APLICA', 'OBLIGATORIO')
    assert (auto.matriz(m, '02', True)['vehiculo'], auto.matriz(m, '02', True)['conductor']) == ('NO_APLICA', 'NO_APLICA')
    assert auto.matriz(m, '01', True)['transportista'] == 'OPCIONAL'


def test_matriz_partes_y_llegada_segun_catalogo():
    assert auto.matriz(MOTIVOS['03'], '02', False)['comprador'] == 'OBLIGATORIO'
    assert auto.matriz(MOTIVOS['13'], '02', False)['comprador'] == 'OPCIONAL'
    assert auto.matriz(MOTIVOS['01'], '02', False)['comprador'] == 'NO_APLICA'
    assert auto.matriz(MOTIVOS['18'], '02', False)['llegada'] == 'NO_APLICA'
    assert auto.matriz(MOTIVOS['13'], '02', False)['motivo_descripcion'] == 'OBLIGATORIO'
    assert auto.matriz(MOTIVOS['01'], '02', False)['motivo_descripcion'] == 'OPCIONAL'


def test_matrices_solo_motivos_de_salida_y_nunca_08_09_19():
    claves = auto.matrices(gre_externa_catalogo.publico()['motivos'])
    motivos = {k.split('|')[0] for k in claves}
    assert not motivos & {'02', '07', '08', '09', '19'}
    assert {'01', '03', '04', '05', '06', '13', '14', '17', '18'} <= motivos
    assert len(claves) == len(motivos) * 4


@pytest.mark.parametrize('cambios, texto', [
    (dict(motivo='04', motivo_descripcion=None), 'establecimiento de partida es obligatorio'),
    (dict(motivo='03', motivo_descripcion=None), 'comprador es obligatorio'),
    (dict(vehiculo_m1_l=True), 'vehículo no corresponde'),
    (dict(modalidad='01', vehiculo=None, conductor=None), 'transportista es obligatorio'),
    (dict(modalidad='01', transportista=SimpleNamespace()), 'vehículo no corresponde'),
    (dict(motivo='18', motivo_descripcion=None), 'punto de llegada no corresponde'),
    (dict(motivo='01', motivo_descripcion=None, proveedor=SimpleNamespace()), 'proveedor no corresponde'),
])
def test_exigir_matriz_rechaza(cambios, texto):
    t = _t(**cambios)
    with pytest.raises(HTTPException) as e:
        auto.exigir_matriz(t, MOTIVOS[t.motivo])
    assert e.value.status_code == 422 and texto in e.value.detail


def test_exigir_matriz_admite_lo_que_corresponde():
    auto.exigir_matriz(_t(), MOTIVOS['13'])
    auto.exigir_matriz(_t(motivo='04', motivo_descripcion=None, partida=SimpleNamespace(establecimiento='0001'), llegada=SimpleNamespace(establecimiento='0002')), MOTIVOS['04'])
    auto.exigir_matriz(_t(vehiculo_m1_l=True, vehiculo=None, conductor=None), MOTIVOS['13'])
    auto.exigir_matriz(_t(motivo='18', motivo_descripcion=None, llegada=None), MOTIVOS['18'])
    auto.exigir_matriz(_t(motivo='01', motivo_descripcion=None, partida=SimpleNamespace(establecimiento='0001')), MOTIVOS['01'])  # opcional fuera de 04


class _Db:
    def __init__(self, productos): self.productos = productos
    def scalars(self, _): return SimpleNamespace(all=lambda: self.productos)


def _p(id_, codigo, unidad, peso=None, u=None):
    return SimpleNamespace(id=id_, codigo=codigo, descripcion=codigo, unidad=unidad, peso_bruto_unitario=None if peso is None else Decimal(peso), unidad_peso_bruto=u)


def test_peso_convierte_toneladas_y_redondea_tres_decimales():
    db = _Db([_p(1, 'CEM', 'BLS', '42.75', 'KGM'), _p(2, 'ARE', 'M3', '1.6', 'TNE'), _p(3, 'FIE', 'UND', '0.0089', 'TNE')])
    r = auto.peso(db, 1, [dict(producto_id=1, cantidad=5), dict(producto_id=2, cantidad=Decimal('2')), dict(producto_id=3, cantidad=10)])
    assert r['calculable'] and r['totales'] == {'KGM': '3502.750', 'TNE': '3.503'}
    assert [x['subtotal_kgm'] for x in r['lineas']] == ['213.750', '3200.000', '89.000']


def test_peso_desconocido_no_se_deduce_de_la_unidad_ni_del_nombre():
    db = _Db([_p(1, 'CLA', 'KG'), _p(2, 'CEM 42.5 kg', 'BLS', '42.75', 'KGM')])
    r = auto.peso(db, 1, [dict(producto_id=1, cantidad=3), dict(producto_id=2, cantidad=1)])
    assert not r['calculable'] and r['totales'] == {} and [x['codigo'] for x in r['faltantes']] == ['CLA']


def test_peso_que_redondea_a_cero_no_es_calculable():
    r = auto.peso(_Db([_p(1, 'TOR', 'UND', '0.0001', 'KGM')]), 1, [dict(producto_id=1, cantidad=1)])
    assert not r['calculable'] and 'KGM' not in r['totales']


def test_fuente_guarda_el_valor_del_maestro_si_se_edito():
    assert auto._fuente(True, 'ALMACEN', dict(codigo='ALM-GEN'), 'x') == dict(fuente='ALMACEN', ref=dict(codigo='ALM-GEN'))
    assert auto._fuente(False, 'ALMACEN', dict(codigo='ALM-GEN'), dict(direccion='Av. 1')) == dict(fuente='MANUAL', ref=dict(codigo='ALM-GEN'), valor_maestro=dict(direccion='Av. 1'))


def _vista(origen_datos=None):
    t = dict(motivo='13', motivo_nombre='Otros', motivo_descripcion='x', modalidad='02', modalidad_nombre='Transporte privado', destinatario=dict(tipo_documento='6', documento='20999999906', nombre='E'),
             partida=dict(ubigeo='150101', direccion='A', establecimiento=None), llegada=dict(ubigeo='150132', direccion='B', establecimiento=None), peso_bruto='85.500', unidad_peso='KGM',
             vehiculo_placa='ZZZ998', conductor=dict(nombre='C', tipo_documento='1', documento='99000911', licencia='Q99000911'), vehiculo_m1_l=False)
    if origen_datos is not None:
        t['origen_datos'] = origen_datos
    return dict(numero='ENSAYO-SIM-000009', estado_texto='Preparada', remitente=dict(ruc='20999999906', razon_social='E'), proyecto_nombre='P', almacen_codigo='ALM-GEN',
                fecha_emision='2026-11-09', fecha_traslado='2026-11-09', traslado=t, materiales_detalle=[dict(codigo='X', descripcion='Y', unidad='UND', cantidad='2')],
                observacion=None, respuestas=[])


def _texto_pdf(contenido):
    import base64
    partes = []
    for m in re.finditer(rb'\nstream\r?\n(.*?)endstream', contenido, re.S):
        datos = m.group(1).strip()
        if datos.endswith(b'~>'):  # ReportLab: /ASCII85Decode /FlateDecode, sin el prefijo <~ (como en UAT-004)
            datos = base64.a85decode(datos[:-2])
        try:
            partes.append(zlib.decompress(datos))
        except zlib.error:
            partes.append(datos)
    return b'\n'.join(partes)


def test_pdf_traza_el_origen_del_peso_y_los_antiguos_no_cambian():
    antiguo = generar(_vista())
    assert antiguo == generar(_vista())  # determinista; una guía de UAT-004 (sin instantánea de origen) se imprime igual que antes
    assert b'calculado desde' not in _texto_pdf(antiguo)
    assert b'calculado desde' in _texto_pdf(generar(_vista(dict(version=auto.VERSION, campos=dict(peso=dict(fuente='PRODUCTOS'))))))
    assert b'declarado y confirmado' in _texto_pdf(generar(_vista(dict(version=auto.VERSION, campos=dict(peso=dict(fuente='MANUAL', confirmado_por_id=3))))))
    assert b'declarado y confirmado' not in _texto_pdf(generar(_vista(dict(version=auto.VERSION, campos=dict(peso=dict(fuente='MANUAL'))))))


def test_aislamiento_estatico():
    fuente = (APP / 'services' / 'gre_simulada_autocompletado.py').read_text(encoding='utf-8')
    arbol = ast.parse(fuente)
    importados = {n.module for n in ast.walk(arbol) if isinstance(n, ast.ImportFrom)} | {a.name for n in ast.walk(arbol) if isinstance(n, ast.Import) for a in n.names}
    assert not any(m and m.split('.')[0] in ('requests', 'httpx', 'urllib', 'socket', 'zeep', 'aiohttp') for m in importados)
    assert 'sunat.gob.pe' not in fuente and 'gre5e' not in fuente
    api = (APP / 'api' / 'gre_simulada.py').read_text(encoding='utf-8')
    servicio = (APP / 'services' / 'gre_simulada.py').read_text(encoding='utf-8')
    for funcion in ('autocompletar', 'registrar_transporte'):
        cuerpo = servicio.split(f'def {funcion}(')[1].split('\ndef ')[0]
        assert 'with sin_red():' in cuerpo and 'exigir_simulador(' in cuerpo, funcion
    assert "requerir_permiso('movimientos.entregas.crear')" in api.split("@router.post('/autocompletar')")[1].split('@router')[0]
    maestros = (APP / 'api' / 'maestros_gre.py').read_text(encoding='utf-8')
    assert set(re.findall(r"requerir_permiso\('([a-z_.]+)'\)", maestros)) == {'catalogos.productos.ver', 'catalogos.productos.crear', 'proyectos.editar'}
    assert "'app.api.maestros_gre'" in (APP / 'services' / 'proyecto_scope.py').read_text(encoding='utf-8')


def test_migracion_aditiva_sin_valores_ni_permisos():
    m = (APP.parent / 'migrations' / 'versions' / 'b6c7d8e9f0a1_gre_autocompletado_uat005.py').read_text(encoding='utf-8')
    cuerpo = m.split('def upgrade():')[1].split('def downgrade():')[0]
    assert "down_revision = 'b5c6d7e8f9a0'" in m and 'nullable=True' in cuerpo
    assert not re.search(r'\b(UPDATE|INSERT|DELETE)\b|server_default|permisos', cuerpo)
    instalador = (APP.parent / 'scripts' / 'install_clean.py').read_text(encoding='utf-8')
    assert "'b6c7d8e9f0a1': 139" in instalador
