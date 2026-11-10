"""UAT-008b: muestras de la guía simulada para comparar el diseño antes/después, sobre la instancia DESECHABLE DEV_UAT008 restaurada a la sembrada.
Clasifica Río Claro (propio, 0002) y Cerro Azul (obra de cliente) por la API, pide tres vistas previas (no guardan nada) y genera su PDF con el
generador del worktree. Uso: muestras_guia_uat008b.py <carpeta_salida>. Al terminar, restaurar la sembrada (restaurar_sembrada.py)."""
import json, sys, uuid
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from uat import *
from cliente_http import entrar

sys.path.insert(0, str(BACK))
from app.services import gre_simulada_pdf  # noqa: E402

SALIDA = Path(sys.argv[1]); SALIDA.mkdir(parents=True, exist_ok=True)
q = psql
HOY = q("SELECT (now() AT TIME ZONE 'America/Lima')::date")
ha, hal = entrar('admin.uat'), entrar('almacen.uat')
P = [int(q(f"SELECT id FROM productos WHERE codigo='{c}'")) for c in ('MAT-CEM',)]
RIO, CERRO = (int(q(f"SELECT id FROM proyectos WHERE nombre='{n}'")) for n in ('Obra Ficticia Río Claro', 'Obra Ficticia Cerro Azul'))
EMP = int(q("SELECT id FROM empresas_gestionadas WHERE tipo='PRINCIPAL'")); RUC, RAZON = q(f'SELECT ruc FROM empresas_gestionadas WHERE id={EMP}'), q(f'SELECT razon_social FROM empresas_gestionadas WHERE id={EMP}')
AL = int(q("SELECT id FROM almacenes WHERE codigo='ALM-GEN'")); V = int(q("SELECT id FROM vehiculos WHERE placa='ZZZ998'")); C = int(q("SELECT id FROM conductores WHERE numero_documento='99000911'"))
CARLOS = dict(tipo_documento='1', documento='99000911', nombre='Carlos Ficticio Ramos', licencia='Q99000911')
CLIENTE = dict(tipo_documento='6', documento='20999999990', nombre='Cliente Ficticio de Obra SAC')
assert ha.put(f'/api/maestros-gre/proyectos/{RIO}/recepcion', dict(clasificacion_ubicacion='ESTABLECIMIENTO_PROPIO', codigo_establecimiento_sunat='0002', punto_recepcion='Almacén de obra Río Claro')).status_code == 200
assert ha.put(f'/api/maestros-gre/proyectos/{CERRO}/recepcion', dict(clasificacion_ubicacion='OBRA_CLIENTE', codigo_establecimiento_sunat=None, punto_recepcion='Espacio asignado en obra del cliente')).status_code == 200


def cuerpo(proyecto, motivo, descripcion, destinatario, llegada, modalidad='02', partida_est=None, transportista=None):
    t = dict(motivo=motivo, motivo_descripcion=descripcion, modalidad=modalidad, destinatario=destinatario,
             partida=dict(ubigeo='150101', direccion='Av. Ficticia de Prueba 110', **({'establecimiento': partida_est} if partida_est else {})), llegada=llegada,
             peso_bruto='42.750', unidad_peso='KGM')
    if modalidad == '02':
        t.update(vehiculo=dict(placa='ZZZ998'), conductor=CARLOS)
    else:
        t['transportista'] = transportista
    t = {k: v for k, v in t.items() if v is not None}
    d = dict(clave_idempotencia=str(uuid.uuid4()), empresa_id=EMP, proyecto_id=proyecto, fecha_traslado=HOY, detalles=[dict(producto_id=p, cantidad=1) for p in P], traslado=t,
             observacion='Entrega de materiales para vaciado de losa. Datos ficticios de ensayo.')
    d['maestros'] = dict(partida_almacen_id=AL, llegada_proyecto_id=proyecto, peso='PRODUCTOS', **(dict(vehiculo_id=V, conductor_id=C) if modalidad == '02' else {}))
    return d


propia = dict(tipo_documento='6', documento=RUC, nombre=RAZON)
MUESTRAS = {
    'obra_cliente_13_privado': cuerpo(CERRO, '13', 'Traslado de materiales propios a obra de cliente para su ejecución', CLIENTE, dict(ubigeo='150101', direccion='Jr. Ficticio 300')),
    'propio_04_privado': cuerpo(RIO, '04', None, propia, dict(ubigeo='150132', direccion='Jr. Ficticio 200', establecimiento='0002'), partida_est='0001'),
    'obra_cliente_13_publico': cuerpo(CERRO, '13', 'Traslado de materiales propios a obra de cliente para su ejecución', CLIENTE, dict(ubigeo='150101', direccion='Jr. Ficticio 300'),
                                      modalidad='01', transportista=dict(ruc='20999999990', razon_social='Transportes Ficticios de Ensayo SAC')),
}
res = {}
for nombre, d in MUESTRAS.items():
    r = hal.post('/api/gre-simulada/vista-previa', d)
    assert r.status_code == 200, (nombre, r.status_code, r.text[:300])
    v = r.json(); (SALIDA / f'{nombre}.json').write_text(json.dumps(v, ensure_ascii=False, indent=1), encoding='utf-8')
    pdf = gre_simulada_pdf.generar(dict(v, numero=v.get('numero_previsto') or 'ENSAYO-SIM-PREVISTO'))
    (SALIDA / f'{nombre}.pdf').write_bytes(pdf); res[nombre] = dict(bytes=len(pdf), numero_previsto=v.get('numero_previsto'))
    print('OK', nombre, len(pdf))
print(json.dumps(res, ensure_ascii=False))
