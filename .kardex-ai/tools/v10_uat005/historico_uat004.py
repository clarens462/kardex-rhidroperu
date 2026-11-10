"""DEV_UAT005: ANTES de migrar, con la API aún en el código de UAT-004 (a9a32bd), emite y acepta una GRE simulada con el cliente de UAT-004.
Guarda su vista y su PDF en resultados/historico_previo/ para comprobar después que la migración y el código de UAT-005 no la alteran."""
import datetime, hashlib, json, sys, uuid
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from uat import *
from cliente_http import entrar, lista

OUT = RAIZ / 'resultados' / 'historico_previo'; OUT.mkdir(parents=True, exist_ok=True)
HOY = (datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(hours=5)).date().isoformat()
CFG = json.loads((HERR / 'cliente_uat.json').read_text(encoding='utf-8')); RUC, RAZON = CFG['organizacion']['ruc'], CFG['organizacion']['razon_social']
a = entrar('almacen.uat')
obra = next(p for p in lista(a.get('/api/proyectos').json()) if p['nombre'] == 'Obra Ficticia Río Claro')
prod = next(p for p in lista(a.get('/api/compras/catalogos/productos?buscar=MAT-CEM').json()) if p['codigo'] == 'MAT-CEM')
emp = a.get('/api/gre-simulada/contexto').json()['empresas'][0]
traslado = dict(motivo='13', motivo_descripcion='Traslado a obra propia (documento histórico UAT-004)', modalidad='02', destinatario=dict(tipo_documento='6', documento=RUC, nombre=RAZON),
                partida=dict(ubigeo='150101', direccion='Av. Ficticia de Prueba 110'), llegada=dict(ubigeo='150132', direccion='Jr. Ficticio 200'), peso_bruto='212.500', unidad_peso='KGM',
                vehiculo=dict(placa='ZZZ999'), conductor=dict(tipo_documento='1', documento='99000901', nombre='Conductor Ficticio UAT', licencia='Q99000901'))
r = a.post('/api/gre-simulada', dict(clave_idempotencia=str(uuid.uuid4()), empresa_id=emp['id'], proyecto_id=obra['id'], fecha_traslado=HOY, detalles=[dict(producto_id=prod['id'], cantidad=5)], traslado=traslado))
assert r.status_code == 201, r.text[:300]; g = r.json()
r = a.post(f"/api/gre-simulada/{g['id']}/respuestas", dict(escenario='ACEPTACION', clave_idempotencia=str(uuid.uuid4()))); assert r.status_code == 201, r.text[:300]
v = a.get(f"/api/gre-simulada/{g['id']}").json(); pdf = a.get(f"/api/gre-simulada/{g['id']}/pdf").body
(OUT / 'vista.json').write_text(json.dumps(v, ensure_ascii=False, indent=1), encoding='utf-8'); (OUT / f"{v['numero']}.pdf").write_bytes(pdf)
fila = psql(f"SELECT md5(to_jsonb(g)::text) FROM gre_simuladas g WHERE id={g['id']}")
(OUT / 'huella.json').write_text(json.dumps(dict(id=g['id'], numero=v['numero'], estado=v['estado'], pdf_sha256=hashlib.sha256(pdf).hexdigest(), fila_md5=fila,
                                                  cabeza=psql('SELECT version_num FROM alembic_version')), indent=1), encoding='utf-8')
print('HISTORICO', v['numero'], v['estado'], 'PDF', len(pdf), hashlib.sha256(pdf).hexdigest()[:16])
