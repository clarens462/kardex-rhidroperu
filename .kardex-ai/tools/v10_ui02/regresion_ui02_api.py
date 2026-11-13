"""DEV_UI02: regresiones por API sobre kx_ui02 (sintética). UI-02 no cambia el backend; esto confirma que requerimientos, políticas de área,
la lista de productos permitidos y la corrección de seguridad del proveedor (dd8cc0d) siguen igual. Resultado: resultados/REGRESION_UI02_API.json."""
import json, sys
from datetime import date
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from uat import *
from cliente_http import H, entrar, lista

R = {}; HOY = date.today().isoformat()
def caso(n, ok, **d):
    R[n] = dict(ok=bool(ok), **d); print('PASS' if ok else 'FAIL', n, '' if ok else json.dumps(d, ensure_ascii=False, default=str)[:400], flush=True)
def j(r):
    try: return r.json()
    except Exception: return None
def q(sql): return psql('BEGIN TRANSACTION READ ONLY;\n' + sql + ';\nCOMMIT;').removeprefix('BEGIN').removesuffix('COMMIT').strip()

codigo_certificado(); verificar_identidad()
adm, prov = entrar('admin.uat'), entrar('proveedor.uat')
LOG = int(q("SELECT id FROM areas_organizacionales WHERE codigo='LOGISTICA'"))

# Lista de productos permitidos: se guarda por la misma ruta que «Elegir productos» (fijarProductosArea), con 3 productos UI02-CINCO
CFG = int(q("SELECT id FROM areas_requerimiento WHERE codigo='ALMACEN'")); ALM = int(q("SELECT id FROM almacenes WHERE codigo='ALM-GEN'"))
elegidos = sorted(int(x) for x in q("SELECT string_agg(id::text, ',') FROM (SELECT id FROM productos WHERE codigo LIKE 'UI02-CINCO-%' ORDER BY codigo LIMIT 3) s").split(','))
r = adm.put(f'/api/almacenes/areas-requerimiento/{CFG}/almacenes/{ALM}/productos', dict(producto_ids=elegidos))
caso('guardar_lista_de_productos_permitidos', r.status_code == 200, estado=r.status_code, cuerpo=r.text[:200])
ref = {t: q(f"SELECT count(*)||':'||coalesce(md5(string_agg(to_jsonb(x)::text, '|' ORDER BY to_jsonb(x)::text)),'') FROM {t} x")
       for t in ('stock_almacen', 'lotes', 'movimientos', 'movimiento_detalles', 'permisos', 'asignaciones_permiso', 'alcances_permiso', 'catalogo_requerimiento_productos')}

prod_area = sorted(int(x) for x in (q("SELECT string_agg(c.producto_id::text, ',') FROM catalogo_requerimiento_productos c JOIN areas_requerimiento r ON r.id=c.area_requerimiento_id WHERE r.codigo='ALMACEN'") or '').split(',') if x)
cat = lista(j(adm.get('/api/compras/catalogos/productos?pagina=1&limite=50&paginado=true')) or {})
caso('catalogo_compras_42_productos', len(cat) == 42 and all({'id', 'codigo', 'descripcion'} <= set(p) for p in cat), filas=len(cat))
caso('busqueda_por_marca_en_servidor', len(lista(j(adm.get('/api/compras/catalogos/productos?buscar=MARCADIECIOCHO&pagina=1&limite=50&paginado=true')) or {})) == 18)

# Requerimientos: creación y revisión con la política histórica; política de área encendida (ADMIN no exento) y restaurada
prods = lista(j(adm.get('/api/requerimientos/catalogos/productos?area_codigo=ALMACEN&almacen_codigo=ALM-GEN')) or {})
caso('seleccion_restringida_solo_productos_permitidos', sorted(p['id'] for p in prods) == prod_area, seleccion=len(prods), permitidos=len(prod_area))
crear = lambda: adm.post('/api/requerimientos', dict(area_codigo='ALMACEN', almacen_codigo='ALM-GEN', fecha=HOY, observacion='Regresión UI-02 (sintética)',
                                                       detalles=[dict(producto_id=int(prods[0]['id']), cantidad='1')]))
r = crear(); rid = (j(r) or {}).get('id')
caso('requerimiento_crear', r.status_code == 201, estado=r.status_code, cuerpo=r.text[:200])
d = j(adm.get(f'/api/requerimientos/{rid}')) or {}
caso('requerimiento_revisar', d.get('id') == rid and len(d.get('detalles', [])) == 1, claves=list(d)[:8])
caso('requerimiento_enviar', adm.post(f'/api/requerimientos/{rid}/enviar', dict(comentario='Regresión')).status_code == 200)
r = adm.put(f'/api/areas/{LOG}/configuracion/alcance', dict(solo_usuarios_area=True, motivo='Regresión UI-02'))
caso('politica_area_encender', r.status_code == 200, estado=r.status_code, cuerpo=r.text[:200])
caso('politica_area_admin_no_exento', crear().status_code == 403)
r = adm.put(f'/api/areas/{LOG}/configuracion/alcance', dict(solo_usuarios_area=False, motivo='Vuelve al comportamiento histórico'))
caso('politica_area_restaurada', r.status_code == 200 and crear().status_code == 201)

# Corrección de seguridad de dd8cc0d: el proveedor sigue fuera de la configuración interna; su portal sigue funcionando
caso('proveedor_operativos_403', prov.get('/api/almacenes/operativos').status_code == 403)
caso('proveedor_modulos_403', prov.get('/api/almacenes/modulos').status_code == 403)
caso('proveedor_stock_403', prov.get('/api/stock').status_code == 403)
caso('proveedor_portal_200', prov.get('/api/proveedor/ordenes-compra').status_code == 200)
caso('interno_operativos_200', adm.get('/api/almacenes/operativos').status_code == 200 and adm.get('/api/almacenes/modulos').status_code == 200)
caso('sin_sesion_401', H().get('/api/almacenes/operativos').status_code == 401 and H().get('/api/requerimientos').status_code == 401)

# Inventario, permisos y lista de productos permitidos sin cambios
despues = {t: q(f"SELECT count(*)||':'||coalesce(md5(string_agg(to_jsonb(x)::text, '|' ORDER BY to_jsonb(x)::text)),'') FROM {t} x") for t in ref}
caso('inventario_permisos_y_catalogo_sin_cambios', despues == ref, distintas=[t for t in ref if ref[t] != despues[t]])
(RAIZ / 'resultados' / 'REGRESION_UI02_API.json').write_text(json.dumps(R, ensure_ascii=False, indent=1, default=str), encoding='utf-8')
n = [v for v in R.values() if isinstance(v, dict) and 'ok' in v]; print('TOTAL', sum(v['ok'] for v in n), '/', len(n))
