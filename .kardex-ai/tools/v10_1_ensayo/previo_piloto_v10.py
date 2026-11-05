"""Comprobación previa del respaldo del piloto. Solo metadatos e integridad: no restaura, no se conecta a nada y no lee la carpeta secrets. Imprime solo nombres técnicos, tamaños, hashes y conteos."""
import hashlib, json, re, subprocess, sys, zipfile
from pathlib import Path
sys.stdout.reconfigure(encoding='utf-8', errors='replace')
P = Path('D:/KardexPiloto'); B = P / 'backups/20261031-164006'; BIN = Path(r'C:\Program Files\PostgreSQL\18\bin')
sha = lambda f: hashlib.sha256(Path(f).read_bytes()).hexdigest()
r = json.loads((P / 'RECEIPT.json').read_text(encoding='utf-8')); print('RECIBO_PILOTO', {k: r[k] for k in r if k in ('purpose', 'proposito', 'created', 'creado', 'port', 'database', 'source', 'fixture')}, 'claves', sorted(r))
print('RESPALDOS', sorted(x.name for x in (P / 'backups').iterdir()))
for n in ('kardex_piloto.dump', 'storage.zip', 'SHA256SUMS.txt', 'restore-list.txt'):
    f = B / n; print('ARCHIVO', n, f.stat().st_size, 'bytes', __import__('datetime').datetime.fromtimestamp(f.stat().st_mtime).isoformat(timespec='seconds'))
sumas = {}
for l in (B / 'SHA256SUMS.txt').read_text(encoding='utf-8-sig').splitlines():
    m = re.match(r'^\s*([0-9a-fA-F]{64})\s+\*?(.+?)\s*$', l)
    if m: sumas[m[2].replace('\\', '/')] = m[1].lower()
print('SUMAS', len(sumas), 'entradas:', [k if not k.startswith('secrets') else 'secrets/*' for k in sumas])
for n in ('kardex_piloto.dump', 'storage.zip', 'restore-list.txt'):
    print('INTEGRIDAD', n, 'PASS' if sumas.get(n) == sha(B / n) else ('SIN_SUMA' if n not in sumas else 'FAIL'))
t = subprocess.run([str(BIN / 'pg_restore.exe'), '-l', str(B / 'kardex_piloto.dump')], capture_output=True, text=True, encoding='utf-8', errors='replace', stdin=subprocess.DEVNULL, timeout=60)
print('TOC_RC', t.returncode)
cab = [l for l in t.stdout.splitlines() if l.startswith(';')]
print('FORMATO', [l[2:].strip() for l in cab if any(x in l for x in ('Format', 'Dumped from', 'Dumped by', 'Compression', 'dbname', 'Archive created'))])
ent = [l for l in t.stdout.splitlines() if l and not l.startswith(';')]
print('ENTRADAS', len(ent), 'TABLE_DATA', sum(' TABLE DATA ' in l for l in ent), 'duenos', sorted({l.split()[-1] for l in ent if ' TABLE ' in l and ' TABLE DATA ' not in l}))
with zipfile.ZipFile(B / 'storage.zip') as z:
    print('ZIP_ARCHIVOS', len(z.namelist()), 'prueba', z.testzip() is None, 'rutas_inseguras', sum(n.startswith(('/', '\\')) or '..' in n for n in z.namelist()))
s = (P / 'backup-piloto.ps1').read_text(encoding='utf-8', errors='replace'); print('SCRIPT_RESPALDO', 'usa_pg_dump' if 'pg_dump' in s else 'sin_pg_dump', 'genera_sumas' if 'SHA256' in s.upper() else 'sin_sumas')
for puerto in (r.get('port'),):
    import socket
    with socket.socket() as c:
        c.settimeout(.5); print('PILOTO_VIVO_PUERTO_ABIERTO', c.connect_ex(('127.0.0.1', int(puerto))) == 0 if puerto else 'desconocido')
