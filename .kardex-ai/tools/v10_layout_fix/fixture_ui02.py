"""DEV_LAYOUT: añade a kx_layout el MISMO fixture sintético que preparar_ui02.py (24 productos UI02-* y catálogo ALMACEN/ALM-GEN restringido) para repetir
las sondas certificadas de UI-01/UI-02. Temporal: después se ejecuta restaurar_layout.py."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from uat import *

verificar_identidad(); assert psql("SELECT count(*) FROM productos WHERE codigo LIKE 'UI02-%'") == '0', 'YA_APLICADO'
unidad = psql("SELECT unidad FROM productos WHERE unidad IS NOT NULL ORDER BY id LIMIT 1")
filas = [('UI02-UNICO-01', 'Producto único de prueba UI02', 'MARCAUNICA')]
filas += [(f'UI02-CINCO-{i:02d}', f'Producto cinco de prueba UI02 número {i}', 'MARCACINCO') for i in range(1, 6)]
filas += [(f'UI02-DIECIOCHO-{i:02d}', f'Producto dieciocho de prueba UI02 con una descripción larga para comprobar el ajuste de línea número {i}', 'MARCADIECIOCHO') for i in range(1, 19)]
psql("INSERT INTO productos(codigo,descripcion,marca,unidad,tenant_id) VALUES " + ','.join(f"('{c}','{d}','{m}','{unidad}',1)" for c, d, m in filas))
psql("UPDATE areas_requerimiento_almacenes x SET catalogo_abierto=false FROM areas_requerimiento r, almacenes a WHERE x.area_requerimiento_id=r.id AND x.almacen_id=a.id AND r.codigo='ALMACEN' AND a.codigo='ALM-GEN'")
print('SINTETICOS', psql("SELECT count(*) FROM productos WHERE codigo LIKE 'UI02-%'"))
