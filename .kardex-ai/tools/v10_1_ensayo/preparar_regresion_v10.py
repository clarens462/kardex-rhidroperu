"""Adaptación aislada de las regresiones históricas al nuevo contrato, sin tocar sus ejecutores ni sus aserciones.
Recrea el clúster desechable 55491 con la semilla sintética (mismas rutas que esperan) y genera el recibo con el mecanismo normal. Ejecutar las suites con KARDEX_ENSAYO_RECIBO apuntando a RECIBO.
Uso: preparar_regresion_v10.py crear | recibo | detener | eliminar"""
import base64, datetime, json, secrets, shutil, subprocess, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from v10 import BACK, BIN, PY, WT, abierto, base_env

DEV = Path('D:/KardexV2Dev'); Z = DEV / 'tmp/v10-reg'; S = Z / 'secrets'; PGD = Z / 'pgdata'; GRE = DEV / 'gre-int'; P = 55491; SEED = Path('D:/KardexRespaldos/pre-integracion-v10/seed_sintetico_v10.dump'); RECIBO = Z / 'RECIBO_ENSAYO.json'; RUC = '20000000001'; DB = 'kardex_v7_cand'
leer = lambda n: (S / f'{n}.txt').read_text().strip()


def p12(ruc, clave):
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import rsa
    from cryptography.hazmat.primitives.serialization import pkcs12
    from cryptography.x509.oid import NameOID
    k = rsa.generate_private_key(public_exponent=65537, key_size=2048); nom = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, f'SINTETICO {ruc}'), x509.NameAttribute(NameOID.SERIAL_NUMBER, ruc)]); ahora = datetime.datetime.now(datetime.timezone.utc)
    c = x509.CertificateBuilder().subject_name(nom).issuer_name(nom).public_key(k.public_key()).serial_number(x509.random_serial_number()).not_valid_before(ahora - datetime.timedelta(days=1)).not_valid_after(ahora + datetime.timedelta(days=30)).add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True).add_extension(x509.KeyUsage(digital_signature=True, content_commitment=True, key_encipherment=False, data_encipherment=False, key_agreement=False, key_cert_sign=False, crl_sign=False, encipher_only=False, decipher_only=False), True).sign(k, hashes.SHA256())
    return pkcs12.serialize_key_and_certificates(b'x', k, c, None, serialization.BestAvailableEncryption(clave))


def crear():
    assert not abierto(P) and not Z.exists() and SEED.is_file(), 'YA_EXISTE_O_FALTA_SEMILLA'
    S.mkdir(parents=True); (Z / 'storage').mkdir(); (DEV / 'logs').mkdir(exist_ok=True)
    for k, n in (('postgres_superuser', 24), ('kardex_app_db', 24), ('jwt_secret', 48), ('admin', 16), ('almacen', 16)): (S / f'{k}.txt').write_text(secrets.token_urlsafe(n))
    env = base_env(PGPASSWORD=leer('postgres_superuser'))
    subprocess.run([str(BIN / 'initdb.exe'), '-D', str(PGD), '-U', 'postgres', '-A', 'scram-sha-256', '--pwfile', str(S / 'postgres_superuser.txt'), '-E', 'UTF8', '--locale=C'], env=env, check=True, capture_output=True, stdin=subprocess.DEVNULL, timeout=200)
    with open(PGD / 'postgresql.conf', 'a', encoding='utf-8') as f: f.write(f"\nport={P}\nlisten_addresses='127.0.0.1'\nshared_buffers=96MB\nmax_connections=60\n")
    subprocess.run(['powershell', '-NoProfile', '-c', f"Start-Process -WindowStyle Hidden -FilePath '{BIN / 'pg_ctl.exe'}' -ArgumentList \"-D {PGD} -l {Z / 'postgres.log'} -w -t 120 start\""], check=True, stdin=subprocess.DEVNULL, capture_output=True, timeout=60)
    for _ in range(240):
        if abierto(P): break
        time.sleep(.5)
    time.sleep(2)
    def q(s):
        for _ in range(30):
            r = subprocess.run([str(BIN / 'psql.exe'), '-h', '127.0.0.1', '-p', str(P), '-U', 'postgres', '-w', '-d', 'postgres', '-v', 'ON_ERROR_STOP=1', '-At'], input=s, env=env, capture_output=True, text=True, encoding='utf-8')
            if r.returncode == 0 or 'starting up' not in r.stderr: break
            time.sleep(1)
        assert r.returncode == 0, r.stderr[:200]; return r.stdout.strip()
    q(f"CREATE ROLE kardex_app LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS PASSWORD '{leer('kardex_app_db')}'"); subprocess.run([str(BIN / 'psql.exe'), '-h', '127.0.0.1', '-p', str(P), '-U', 'postgres', '-w', '-d', 'postgres', '-v', 'ON_ERROR_STOP=1', '-f', str(WT / 'deploy/sql/ROLES_PRESTEP.sql')], env=env, check=True, capture_output=True, stdin=subprocess.DEVNULL)
    shutil.copy2(SEED, Z / 'seed_sintetico.dump')
    (Z / 'RECEIPT.json').write_text(json.dumps(dict(port=P, proposito='Regresiones históricas sobre la rama de trabajo; desechable', directorio=str(PGD), system_identifier=q('SELECT system_identifier::text FROM pg_control_system()'), fixture=str(Path(__file__)))), encoding='utf-8')
    if not GRE.exists():
        GRE.mkdir(); shutil.copytree(DEV / 'gre/bundle', GRE / 'bundle'); clave = secrets.token_urlsafe(14); (GRE / 'firma.p12').write_bytes(p12(RUC, clave.encode())); (GRE / 'firma.pwd').write_text(clave)
        (GRE / 'config.json').write_text(json.dumps(dict(modo='SINTETICO', bundle='bundle', aprobaciones_unidades=[], firmas={RUC: dict(perfil='DEMO_NO_PRODUCTIVO', p12='firma.p12', clave='firma.pwd', tenant_id=1)})), encoding='utf-8')
    print('CREADO')


def recibo():
    r = subprocess.run([PY, 'scripts/recibo_ensayo.py', '--salida', str(RECIBO), '--organizacion', 'RHIDROPERU', '--confirmo-datos-sinteticos'], cwd=str(BACK), env=base_env(DATABASE_URL=f"postgresql+psycopg://kardex_app:{leer('kardex_app_db')}@127.0.0.1:{P}/{DB}", JWT_SECRET_KEY=(S / 'jwt_secret.txt').read_text()), capture_output=True, text=True, encoding='utf-8', errors='replace', stdin=subprocess.DEVNULL, timeout=120)
    print(r.stdout.strip()[-80:], r.stderr[-200:].replace(leer('kardex_app_db'), '***')); raise SystemExit(r.returncode)


def detener():
    if (PGD / 'postmaster.pid').exists(): subprocess.run([str(BIN / 'pg_ctl.exe'), '-D', str(PGD), '-m', 'fast', '-w', '-t', '180', 'stop'], capture_output=True, timeout=200, stdin=subprocess.DEVNULL)
    print('DETENIDO', not abierto(P) and not (PGD / 'postmaster.pid').exists())


def eliminar():
    detener(); assert not abierto(P) and not (PGD / 'postmaster.pid').exists(), 'SIGUE_ACTIVO'
    shutil.rmtree(Z, ignore_errors=True); shutil.rmtree(GRE, ignore_errors=True); print('ELIMINADO', not Z.exists())


dict(crear=crear, recibo=recibo, detener=detener, eliminar=eliminar)[sys.argv[1]]()
