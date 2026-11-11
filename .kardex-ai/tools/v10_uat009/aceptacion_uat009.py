"""UAT-009: aceptación por API del reporte de inventario sobre la instancia DESECHABLE DEV_UAT009 restaurada a la sembrada (demo + histórico
ficticio may-nov 2026). Comprueba el único cambio de servidor (campo aditivo `anterior`, totales del periodo anterior de igual duración) contra
SQL de solo lectura, que los campos anteriores siguen iguales, que la variación del consumo cuadra, que los filtros se respetan, los permisos
y que leer el reporte no escribe nada. Resultado sin secretos: resultados/API_ACEPTACION_UAT009.json."""
import json, sys
from decimal import Decimal
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from uat import *
from cliente_http import entrar

R = {}; SALIDA = RAIZ / 'resultados' / 'API_ACEPTACION_UAT009.json'; RUTA = '/api/reportes/inventario'
CAMPOS_PREVIOS = {'periodo', 'kpis', 'tendencia', 'distribucion', 'top_proyectos', 'top_productos', 'top_proveedores', 'hallazgos'}
KPIS_PREVIOS = {'total_movimientos', 'valor_movido', 'compras_valor', 'entregas_valor', 'devoluciones_valor', 'apertura_valor', 'consumo_neto',
                'ajustes_positivos_valor', 'ajustes_negativos_valor', 'variacion_consumo_pct'}


def caso(nombre, ok, **detalle):
    R[nombre] = dict(ok=bool(ok), **detalle); print('PASS' if ok else 'FAIL', nombre, '' if ok else json.dumps(detalle, ensure_ascii=False, default=str)[:400], flush=True)


def suma(tipos, desde, hasta, extra=''):
    t = ','.join(f"'{x}'" for x in tipos)
    return Decimal(psql(f"SELECT coalesce(sum(d.costo_total),0) FROM movimientos m JOIN movimiento_detalles d ON d.movimiento_id=m.id "
                        f"WHERE m.estado='CONFIRMADO' AND m.tipo IN ({t}) AND m.fecha BETWEEN '{desde}' AND '{hasta}' {extra}"))


assert psql('SELECT count(*) FROM movimientos') == '52', 'RESTAURAR_LA_SEMBRADA_ANTES'
huella = lambda: psql("SELECT count(*) || '/' || coalesce(max(id),0) FROM movimientos") + '|' + psql("SELECT count(*) FROM auditoria")
ha, hc, hp = entrar('admin.uat'), entrar('consulta.uat'), entrar('proveedor.uat')
antes = huella()  # después de iniciar sesión: el inicio de sesión sí se audita
r = ha.get(f'{RUTA}?fecha_desde=2026-08-01&fecha_hasta=2026-11-10'); j = r.json()
caso('responde_200', r.status_code == 200, s=r.status_code)
caso('campos_previos_intactos', CAMPOS_PREVIOS <= set(j) and set(j['kpis']) == KPIS_PREVIOS, extra=sorted(set(j) - CAMPOS_PREVIOS))
caso('campo_aditivo_anterior', set(j.get('anterior') or {}) == {'total_movimientos', 'compras_valor', 'entregas_valor', 'devoluciones_valor', 'consumo_neto'}, a=j.get('anterior'))
p = j['periodo']; a = j['anterior']
caso('periodo_anterior_igual_duracion', (p['anterior_desde'], p['anterior_hasta']) == ('2026-04-21', '2026-07-31'), p=p)
compras_ant = suma(('COMPRA',), p['anterior_desde'], p['anterior_hasta'])
caso('anterior_compras_cuadra_sql', Decimal(str(a['compras_valor'])) == compras_ant, api=a['compras_valor'], sql=str(compras_ant))
dev_ant = suma(('DEVOLUCION',), p['anterior_desde'], p['anterior_hasta'])
caso('anterior_devoluciones_cuadra_sql', Decimal(str(a['devoluciones_valor'])) == dev_ant, api=a['devoluciones_valor'], sql=str(dev_ant))
caso('anterior_consumo_es_entregas_menos_devoluciones', Decimal(str(a['consumo_neto'])) == Decimal(str(a['entregas_valor'])) - Decimal(str(a['devoluciones_valor'])))
mov_ant = int(psql(f"SELECT count(*) FROM movimientos m WHERE m.estado='CONFIRMADO' AND m.fecha BETWEEN '{p['anterior_desde']}' AND '{p['anterior_hasta']}' "
                   "AND EXISTS (SELECT 1 FROM movimiento_detalles d WHERE d.movimiento_id=m.id)"))
caso('anterior_movimientos_cuadra_sql', a['total_movimientos'] == mov_ant, api=a['total_movimientos'], sql=mov_ant)
var = (Decimal(str(j['kpis']['consumo_neto'])) - Decimal(str(a['consumo_neto']))) / Decimal(str(a['consumo_neto'])) * 100
caso('variacion_consumo_coherente_con_anterior', abs(float(var) - j['kpis']['variacion_consumo_pct']) < 0.01, calc=float(var), api=j['kpis']['variacion_consumo_pct'])
caso('kpis_actuales_cuadran_sql', Decimal(str(j['kpis']['compras_valor'])) == suma(('COMPRA',), '2026-08-01', '2026-11-10'))
v = ha.get(f'{RUTA}?fecha_desde=2025-01-01&fecha_hasta=2025-01-31').json()
caso('sin_base_anterior_en_cero', v['anterior']['compras_valor'] in (0, '0', '0.00') and v['kpis']['variacion_consumo_pct'] is None and v['kpis']['total_movimientos'] == 0)
obra = int(psql("SELECT id FROM proyectos WHERE nombre='Obra Ficticia Valle Verde'"))
f = ha.get(f'{RUTA}?fecha_desde=2026-08-01&fecha_hasta=2026-11-10&proyecto_id={obra}').json()
ent_obra = suma(('ENTREGA',), p['anterior_desde'], p['anterior_hasta'], f'AND m.proyecto_id={obra}')
caso('anterior_respeta_filtro_proyecto', Decimal(str(f['anterior']['entregas_valor'])) == ent_obra and len(f['top_proyectos']) == 1, api=f['anterior']['entregas_valor'], sql=str(ent_obra))
caso('fechas_invertidas_400', ha.get(f'{RUTA}?fecha_desde=2026-11-10&fecha_hasta=2026-01-01').status_code == 400)
caso('consulta_puede_leer', hc.get(f'{RUTA}?fecha_desde=2026-08-01&fecha_hasta=2026-11-10').status_code == 200)
from cliente_http import H
caso('sin_sesion_401', H().get(RUTA).status_code == 401)
caso('proveedor_sin_acceso', hp.get(RUTA).status_code in (401, 403), s=hp.get(RUTA).status_code)
caso('leer_no_escribe', huella() == antes, antes=antes, despues=huella())
(RAIZ / 'resultados').mkdir(exist_ok=True); SALIDA.write_text(json.dumps(R, ensure_ascii=False, indent=1), encoding='utf-8')
f = [k for k, v in R.items() if not v['ok']]; print('TOTAL', len(R), 'PASS', len(R) - len(f), 'FAIL', len(f), f)
