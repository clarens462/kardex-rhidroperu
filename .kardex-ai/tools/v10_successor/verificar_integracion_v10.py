"""Comprueba, solo leyendo, una línea de integración de V10. Uso: verificar_integracion_v10.py manifiesto | DESTINO
manifiesto: escribe MANIFIESTO_INTEGRACION_V10.json con el sha256 exacto de los archivos de etapas/dif_repo_v10.json, tomados de V10.
DESTINO: esos archivos deben coincidir byte a byte con el manifiesto, y en backend/app, scripts, migrations y frontend/src no puede sobrar ninguno. Salida 0 solo si todo coincide."""
import hashlib, json, re, sys
from pathlib import Path
K = Path(__file__).resolve().parent; V10 = Path('D:/KardexV10Candidate'); MAN = K / 'MANIFIESTO_INTEGRACION_V10.json'; ZONAS = ('backend/app', 'backend/scripts', 'backend/migrations', 'frontend/src')
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
if sys.argv[1] == 'manifiesto':
    d = json.loads((K / 'etapas/dif_repo_v10.json').read_text(encoding='utf-8')); f = sorted(p for z in d.values() for p in z['mod'] + z['nuevos'])
    MAN.write_text(json.dumps(dict(sello_contrato=sha(K.parent / 'contrato_v10.json'), archivos={p: sha(V10 / p) for p in f}), indent=1), encoding='utf-8'); print('MANIFIESTO', len(f)); sys.exit(0)
D = Path(sys.argv[1]); m = json.loads(MAN.read_text(encoding='utf-8'))['archivos']
malos = [p for p, h in m.items() if not (D / p).is_file() or sha(D / p) != h]
RESPALDO = re.compile(r'\.bak(_|$)')  # copias antiguas del árbol de trabajo: no son código
base = {q.relative_to(V10).as_posix() for z in ZONAS for q in (V10 / z).rglob('*') if q.is_file() and '__pycache__' not in q.parts and not RESPALDO.search(q.name)}
hoy = {q.relative_to(D).as_posix() for z in ZONAS for q in (D / z).rglob('*') if q.is_file() and '__pycache__' not in q.parts}
print('manifiesto', len(m), 'distintos', len(malos), 'faltan', len(base - hoy), 'sobran', len(hoy - base))
for p in (malos + sorted(base - hoy) + sorted(hoy - base))[:30]: print(' ', p)
sys.exit(0 if not (malos or base - hoy or hoy - base) else 1)
