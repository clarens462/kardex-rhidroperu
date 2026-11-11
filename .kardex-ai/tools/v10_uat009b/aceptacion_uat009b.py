"""UAT-009B: aceptación por API del campo aditivo `analitica` de /api/reportes/inventario sobre la instancia DESECHABLE DEV_UAT009B restaurada
a la sembrada (demo + histórico UAT-009 + complemento UAT-009B). Cuadra cada lista contra los KPI del mismo reporte y contra SQL de solo lectura,
comprueba filtros, periodo vacío y de un solo mes, que los campos anteriores no cambian, los permisos y que leer no escribe nada.
Resultado sin secretos: resultados/API_ACEPTACION_UAT009B.json."""
import json, sys
from decimal import Decimal
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from uat import *
from cliente_http import entrar, H

R = {}; SALIDA = RAIZ / 'resultados' / 'API_ACEPTACION_UAT009B.json'; RUTA = '/api/reportes/inventario'
D = lambda v: Decimal(str(v))
CAMPOS_PREVIOS = {'periodo', 'kpis', 'tendencia', 'distribucion', 'top_proyectos', 'top_productos', 'top_proveedores', 'hallazgos', 'anterior'}


def caso(nombre, ok, **detalle):
    R[nombre] = dict(ok=bool(ok), **detalle); print('PASS' if ok else 'FAIL', nombre, '' if ok else json.dumps(detalle, ensure_ascii=False, default=str)[:400], flush=True)


def sql_dec(q): return Decimal(psql(q) or '0')


def cuadres(etq, j, extra=''):
    """Invariantes de `analitica` frente a los KPI del mismo reporte y a SQL con los mismos filtros."""
    k, an, p = j['kpis'], j['analitica'], j['periodo']
    w = f"m.estado='CONFIRMADO' AND m.fecha BETWEEN '{p['fecha_desde']}' AND '{p['fecha_hasta']}' {extra}"
    base = f"FROM movimientos m JOIN movimiento_detalles d ON d.movimiento_id=m.id WHERE {w}"
    caso(f'{etq}_productos_suman_consumo_neto', sum(D(x['valor_consumo']) for x in an['productos']) == D(k['consumo_neto']))
    caso(f'{etq}_productos_devoluciones_suman_kpi', sum(D(x['valor_devoluciones']) for x in an['productos']) == D(k['devoluciones_valor']))
    caso(f'{etq}_productos_entregas_suman_kpi', sum(D(x['valor_entregas']) for x in an['productos']) == D(k['entregas_valor']))
    sql_proy = sql_dec(f"SELECT coalesce(sum(CASE WHEN m.tipo IN ('ENTREGA','HISTORICO_EPP') THEN d.costo_total WHEN m.tipo='DEVOLUCION' THEN -d.costo_total ELSE 0 END),0) {base} AND m.proyecto_id IS NOT NULL")
    caso(f'{etq}_proyectos_cuadran_sql', sum(D(x['valor_consumo']) for x in an['proyectos']) == sql_proy, sql=str(sql_proy))
    ids_sql = set(map(int, filter(None, psql(f"SELECT DISTINCT m.proyecto_id {base} AND m.proyecto_id IS NOT NULL AND m.tipo IN ('ENTREGA','HISTORICO_EPP','DEVOLUCION')").split())))
    caso(f'{etq}_proyectos_solo_con_actividad', {x['proyecto_id'] for x in an['proyectos']} == ids_sql, api=sorted(x['proyecto_id'] for x in an['proyectos']), sql=sorted(ids_sql))
    sql_prov = sql_dec(f"SELECT coalesce(sum(d.costo_total),0) {base} AND m.tipo='COMPRA' AND m.proveedor_id IS NOT NULL")
    caso(f'{etq}_proveedores_cuadran_sql', sum(D(x['valor_compras']) for x in an['proveedores']) == sql_prov, sql=str(sql_prov))
    por = {x['tipo']: x for x in an['movimientos_tipo']}
    g = lambda *t: sum((D(por[x]['valor']) for x in t if x in por), Decimal(0))
    caso(f'{etq}_tipos_cuadran_kpis', (g('COMPRA'), g('ENTREGA', 'HISTORICO_EPP'), g('DEVOLUCION'), g('AJUSTE_POSITIVO'), g('AJUSTE_NEGATIVO'), g('APERTURA'))
         == tuple(D(k[c]) for c in ('compras_valor', 'entregas_valor', 'devoluciones_valor', 'ajustes_positivos_valor', 'ajustes_negativos_valor', 'apertura_valor')))
    caso(f'{etq}_tipos_conteo_total', sum(x['movimientos'] for x in an['movimientos_tipo']) == k['total_movimientos'])
    caso(f'{etq}_top_coincide_con_lista', [D(x['valor_consumo']) for x in j['top_productos']] == sorted((D(x['valor_consumo']) for x in an['productos'] if D(x['valor_consumo']) > 0), reverse=True)[:8])
    caso(f'{etq}_sin_truncar', an['truncado'] is False and an['limite'] == 500)


assert psql('SELECT count(*) FROM movimientos') == '61', 'RESTAURAR_LA_SEMBRADA_ANTES'
huella = lambda: psql("SELECT count(*) || '/' || coalesce(max(id),0) FROM movimientos") + '|' + psql("SELECT count(*) FROM auditoria") + '|' + psql("SELECT coalesce(sum(cantidad_disponible),0) FROM lotes")
ha, hc, hp = entrar('admin.uat'), entrar('consulta.uat'), entrar('proveedor.uat')
antes = huella()

r = ha.get(f'{RUTA}?fecha_desde=2026-05-01&fecha_hasta=2026-11-10'); j = r.json()
caso('responde_200', r.status_code == 200, s=r.status_code)
caso('campos_previos_intactos', CAMPOS_PREVIOS <= set(j) and set(j) - CAMPOS_PREVIOS == {'analitica'}, extra=sorted(set(j) - CAMPOS_PREVIOS))
caso('analitica_estructura', set(j['analitica']) == {'limite', 'truncado', 'proyectos', 'productos', 'proveedores', 'movimientos_tipo'})
cuadres('rango', j)
caso('rango_incluye_ajustes_separados', {'AJUSTE_POSITIVO', 'AJUSTE_NEGATIVO'} <= {x['tipo'] for x in j['analitica']['movimientos_tipo']})
norte = int(psql("SELECT id FROM proyectos WHERE nombre='Obra Ficticia Mantenimiento Norte'"))
menor = min((x for x in j['analitica']['proyectos'] if D(x['valor_entregas']) > 0), key=lambda x: D(x['valor_consumo']))
caso('rango_menor_consumo_es_obra_norte', menor['proyecto_id'] == norte, menor=menor['nombre'])
caso('rango_devoluciones_por_proyecto', sum(D(x['valor_devoluciones']) for x in j['analitica']['proyectos']) == D(j['kpis']['devoluciones_valor']))

cuadres('noviembre', ha.get(f'{RUTA}?fecha_desde=2026-11-01&fecha_hasta=2026-11-10').json())
cuadres('filtro_proyecto', f := ha.get(f'{RUTA}?fecha_desde=2026-05-01&fecha_hasta=2026-11-10&proyecto_id={norte}').json(), f'AND m.proyecto_id={norte}')
caso('filtro_proyecto_solo_esa_obra', [x['proyecto_id'] for x in f['analitica']['proyectos']] == [norte])
prov = int(psql("SELECT id FROM proveedores WHERE razon_social LIKE 'Aceros Ficticios%'"))
pv = ha.get(f'{RUTA}?fecha_desde=2026-05-01&fecha_hasta=2026-11-10&proveedor_id={prov}').json()
caso('filtro_proveedor_un_proveedor', [x['proveedor_id'] for x in pv['analitica']['proveedores']] == [prov])
alm = int(psql("SELECT id FROM almacenes WHERE codigo='ALM-GEN'"))
cuadres('filtro_almacen', ha.get(f'{RUTA}?fecha_desde=2026-05-01&fecha_hasta=2026-11-10&almacen_id={alm}').json(), f'AND m.almacen_id={alm}')
v = ha.get(f'{RUTA}?fecha_desde=2025-01-01&fecha_hasta=2025-01-31').json()['analitica']
caso('vacio_listas_vacias', not (v['proyectos'] or v['productos'] or v['proveedores'] or v['movimientos_tipo']) and v['truncado'] is False)
caso('fechas_invertidas_400', ha.get(f'{RUTA}?fecha_desde=2026-11-10&fecha_hasta=2026-01-01').status_code == 400)
rc = hc.get(f'{RUTA}?fecha_desde=2026-05-01&fecha_hasta=2026-11-10')
caso('consulta_lee_analitica', rc.status_code == 200 and rc.json()['analitica'] == j['analitica'])
caso('sin_sesion_401', H().get(RUTA).status_code == 401)
s = hp.get(RUTA).status_code; caso('proveedor_sin_acceso', s in (401, 403), s=s)
caso('leer_no_escribe', huella() == antes, antes=antes, despues=huella())
(RAIZ / 'resultados').mkdir(exist_ok=True); SALIDA.write_text(json.dumps(R, ensure_ascii=False, indent=1), encoding='utf-8')
fl = [k for k, v in R.items() if not v['ok']]; print('TOTAL', len(R), 'PASS', len(R) - len(fl), 'FAIL', len(fl), fl)
