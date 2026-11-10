"""DEV_UAT007: ANTES de migrar, con la API aún en el código de UAT-005 (dc6c383), deja GRE simuladas en todas las etapas del flujo de UAT-004:
H1 aprobada y con salida, H2 aceptada pendiente de aprobación, H3 aprobada sin salida, H4 preparada sin respuesta, H5 rechazada. Guarda la huella
de cada fila, de sus salidas y el PDF de H1 en resultados/historico_previo/ para comprobar después que la migración y UAT-007 no los alteran
y que la política nueva no aprueba nada de forma retroactiva. Datos 100 % ficticios; SQL solo para leer."""
import datetime, hashlib, json, sys, uuid
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from uat import *
from cliente_http import entrar

OUT = RAIZ / 'resultados' / 'historico_previo'; OUT.mkdir(parents=True, exist_ok=True); G = '/api/gre-simulada'
HOY = (datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(hours=5)).date().isoformat()
assert psql('SELECT version_num FROM alembic_version') == 'b6c7d8e9f0a1' and psql('SELECT count(*) FROM gre_simuladas') == '0', 'NO_ES_LA_BASE_UAT005_SEMBRADA'
clave = lambda: str(uuid.uuid4())
ha, hal = entrar('admin.uat'), entrar('almacen.uat')
P = int(psql("SELECT id FROM productos WHERE codigo='MAT-CEM'")); RIO = int(psql("SELECT id FROM proyectos WHERE nombre='Obra Ficticia Río Claro'"))
EMP = int(psql("SELECT id FROM empresas_gestionadas WHERE tipo='PRINCIPAL'")); RUC = psql(f'SELECT ruc FROM empresas_gestionadas WHERE id={EMP}')
RAZON = psql(f'SELECT razon_social FROM empresas_gestionadas WHERE id={EMP}')
AL = int(psql("SELECT id FROM almacenes WHERE codigo='ALM-GEN'")); V = int(psql("SELECT id FROM vehiculos WHERE placa='ZZZ998'")); C = int(psql("SELECT id FROM conductores WHERE numero_documento='99000911'"))


def emitir(n):
    t = dict(motivo='13', motivo_descripcion='Traslado a obra propia (histórico UAT-005)', modalidad='02', destinatario=dict(tipo_documento='6', documento=RUC, nombre=RAZON),
             partida=dict(ubigeo='150101', direccion='Av. Ficticia de Prueba 110'), llegada=dict(ubigeo='150132', direccion='Jr. Ficticio 200'),
             peso_bruto=f'{42.75 * n:.3f}', unidad_peso='KGM', vehiculo=dict(placa='ZZZ998'),
             conductor=dict(tipo_documento='1', documento='99000911', nombre='Carlos Ficticio Ramos', licencia='Q99000911'))
    m = dict(partida_almacen_id=AL, llegada_proyecto_id=RIO, vehiculo_id=V, conductor_id=C, peso='PRODUCTOS')
    r = hal.post(G, dict(clave_idempotencia=clave(), empresa_id=EMP, proyecto_id=RIO, fecha_traslado=HOY, detalles=[dict(producto_id=P, cantidad=n)], traslado=t, maestros=m))
    assert r.status_code == 201, r.text[:300]; return r.json()


def responder(g, escenario):
    r = hal.post(f"{G}/{g['id']}/respuestas", dict(escenario=escenario, clave_idempotencia=clave())); assert r.status_code == 201, r.text[:300]


def aprobar(g):
    r = ha.post(f"{G}/{g['id']}/aprobar"); assert r.status_code == 200, r.text[:300]


H = {k: emitir(n) for k, n in (('H1', 2), ('H2', 1), ('H3', 1), ('H4', 1), ('H5', 1))}
for k in ('H1', 'H2', 'H3'):
    responder(H[k], 'ACEPTACION')
responder(H['H5'], 'RECHAZO'); aprobar(H['H1']); aprobar(H['H3'])
r = hal.post('/api/entregas', dict(fecha=HOY, proyecto_id=RIO, detalles=[dict(producto_id=P, cantidad=2)], clave_idempotencia=clave(), gre_simulada_id=H['H1']['id']))
assert r.status_code == 201, r.text[:300]
pdf = hal.get(f"{G}/{H['H1']['id']}/pdf").body
huellas = dict(cabeza=psql('SELECT version_num FROM alembic_version'), pdf_h1_sha256=hashlib.sha256(pdf).hexdigest(),
               ids={k: g['id'] for k, g in H.items()}, movimiento_h1=r.json()['movimiento_id'],
               filas={k: psql(f"SELECT md5(to_jsonb(g)::text) FROM gre_simuladas g WHERE id={g['id']}") for k, g in H.items()},
               operaciones=psql("SELECT string_agg(md5(to_jsonb(o)::text), ',' ORDER BY id) FROM entrega_operaciones o"),
               estados={k: psql(f"SELECT estado||':'||coalesce(aprobada_por_id::text,'-')||':'||coalesce(movimiento_id::text,'-') FROM gre_simuladas WHERE id={g['id']}") for k, g in H.items()})
(OUT / 'huellas.json').write_text(json.dumps(huellas, ensure_ascii=False, indent=1), encoding='utf-8'); (OUT / 'H1.pdf').write_bytes(pdf)
print(json.dumps(huellas['estados'], ensure_ascii=False))
