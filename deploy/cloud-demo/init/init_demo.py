"""Instalación de la base DEMO (datos 100 % ficticios) y del material GRE DEMO. Idempotente; nunca toca una base ajena.

  init_demo.py base             roles, base vacía, instalador normal de Kardex (instalar_cliente.py), recibo de ensayo, login del worker GRE
  init_demo.py gre --bundle D   bundle XSD público verificado, certificado SINTÉTICO por RUC y un login de worker con su ámbito por empresa activa
  init_demo.py organizacion --config F --clave-archivo C
                                organización cliente adicional (operador de la plataforma: scripts/provisionar_organizacion.py) y
                                recibo de ensayo firmado de nuevo con TODAS las organizaciones. Después: `init gre` (material y worker).
  init_demo.py estado --organizacion COD --activa si|no --motivo TEXTO
                                suspende o reactiva una organización cliente (sus usuarios no operan mientras esté suspendida).
  init_demo.py clave-admin --organizacion COD --usuario U --clave-archivo C --motivo TEXTO
                                contraseña temporal nueva para un ADMIN de esa organización (operador de la plataforma).
  init_demo.py permisos [--base NOMBRE] [--solo-roles]
                                tras restaurar (scripts/restaurar.sh): crea o actualiza los roles de PostgreSQL con las contraseñas de
                                ./secrets y del volumen de datos (logins de worker GRE por empresa), vuelve a conceder CONNECT sobre la
                                base, que pg_restore no recupera, y comprueba con un ingreso real que cada worker entra y ve su ámbito.

En Docker corre en el job `init`, que comparte la red del contenedor `db` (127.0.0.1), porque el instalador solo acepta loopback.
Ningún secreto va en argumentos ni en la salida.
"""
from datetime import datetime, timedelta, timezone
from pathlib import Path
import argparse, json, os, re, secrets, shutil, subprocess, sys, tempfile
sys.path.insert(0, str(Path(__file__).resolve().parent))
from comun import BACKEND, BASE, DATOS, DEPLOY, HOST, PUERTO, AQUI, conectar, entorno_backend, ocultar, secreto, url

CONFIG = Path(os.environ.get('KARDEX_DEMO_CONFIG', AQUI.parent / 'config' / 'organizacion_demo.json'))
RECIBO = DATOS / 'recibo_ensayo.json'
MATERIAL = DATOS / 'gre-material'
WORKERS = DATOS / 'gre-workers'
DIRECTORIOS = ('storage', 'gre-demo', 'gre-custodia/registros', 'gre-custodia/claves', 'gre-material', 'gre-workers')


def rol_con_clave(c, rol, clave):
    """Contraseña SCRAM calculada en el cliente: el texto en claro no viaja en el SQL ni queda en logs del servidor."""
    from psycopg import sql
    verificador = c.pgconn.encrypt_password(clave.encode(), rol.encode(), b'scram-sha-256').decode()
    c.execute(sql.SQL('ALTER ROLE {} PASSWORD {}').format(sql.Identifier(rol), sql.Literal(verificador)))


def ejecutar(nombre, args, **extra):
    r = subprocess.run([sys.executable, *args], cwd=str(BACKEND), env=entorno_backend(**extra), capture_output=True, text=True,
                       encoding='utf-8', errors='replace', stdin=subprocess.DEVNULL, timeout=900)
    salida = ocultar(r.stdout + r.stderr).strip()
    if r.returncode:
        raise SystemExit(f'{nombre}_FALLO: {salida[-1500:]}')
    print(f'{nombre}: {salida.splitlines()[-1] if salida else "OK"}', flush=True)


def base():
    if HOST not in ('127.0.0.1', '::1'):
        raise SystemExit('El job init debe compartir la red de db (127.0.0.1): ver compose.yaml')
    with conectar() as c:
        existe = c.execute('SELECT 1 FROM pg_database WHERE datname=%s', (BASE,)).fetchone()
    if existe:
        with conectar(BASE) as c:
            if c.execute("SELECT to_regclass('public.alembic_version') IS NOT NULL").fetchone()[0]:
                print('BASE_YA_INSTALADA', BASE, c.execute('SELECT version_num FROM alembic_version').fetchone()[0]); return
        raise SystemExit(f'BASE_{BASE}_EXISTE_SIN_INSTALAR: revisar a mano (no se borra nada automáticamente)')
    for d in DIRECTORIOS:
        (DATOS / d).mkdir(parents=True, exist_ok=True)
    with conectar() as c:
        roles_de_la_aplicacion(c)
        c.execute(f'CREATE DATABASE {BASE} OWNER kardex_app')
        c.execute(f'REVOKE ALL ON DATABASE {BASE} FROM PUBLIC')
        servidor = c.execute('SELECT system_identifier::text FROM pg_control_system()').fetchone()[0]
    clave = Path(tempfile.mkdtemp()) / 'admin.tmp'
    clave.write_text(secreto('admin_demo'), encoding='utf-8')
    try:
        ejecutar('INSTALACION', ['scripts/instalar_cliente.py', '--config', str(CONFIG), '--expected-db', BASE, '--expected-host', HOST,
                                 '--expected-port', str(PUERTO), '--expected-server', servidor, '--clave-archivo', str(clave),
                                 '--secretos-dir', str(DATOS / 'secretos')], KARDEX_INSTALL_DATABASE_URL=url('postgres'))
    finally:
        clave.unlink(missing_ok=True); clave.parent.rmdir()
    organizacion = json.loads(CONFIG.read_text(encoding='utf-8'))['organizacion']['codigo']
    ejecutar('RECIBO_ENSAYO', ['scripts/recibo_ensayo.py', '--salida', str(RECIBO), '--organizacion', organizacion, '--confirmo-datos-sinteticos'])
    with conectar() as c:
        worker_oficial(c)
    print('BASE_INSTALADA', BASE)


def roles_de_la_aplicacion(c):
    """kardex_app con la contraseña de ./secrets y los grupos GRE del paso previo (idempotente)."""
    if not c.execute("SELECT 1 FROM pg_roles WHERE rolname='kardex_app'").fetchone():
        c.execute('CREATE ROLE kardex_app LOGIN NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE')
    rol_con_clave(c, 'kardex_app', secreto('kardex_app_db'))
    if not c.execute("SELECT 1 FROM pg_roles WHERE rolname='kardex_gre_owner'").fetchone():
        sql_roles = (DEPLOY / 'sql' / 'ROLES_PRESTEP.sql').read_text(encoding='utf-8')
        cuerpo = '\n'.join(l for l in sql_roles.splitlines() if not l.strip().startswith('--'))
        for s in (x.strip() for x in cuerpo.split(';')):
            if s:
                c.execute(s)


def worker_oficial(c):
    if not c.execute("SELECT 1 FROM pg_roles WHERE rolname='gre_official_worker'").fetchone():
        c.execute('CREATE ROLE gre_official_worker LOGIN NOSUPERUSER NOBYPASSRLS NOINHERIT')
        c.execute('GRANT kardex_gre_worker TO gre_official_worker WITH INHERIT TRUE, SET FALSE')
    rol_con_clave(c, 'gre_official_worker', secreto('gre_worker_db'))


def worker_de_empresa(c, rol, clave=None):
    """Login de worker de UNA empresa: sin herencia salvo el grupo kardex_gre_worker; la contraseña sale de su archivo .clave."""
    if not re.fullmatch(r'gre_demo_w_[0-9]+_[0-9]+', rol):
        raise SystemExit(f'NOMBRE_DE_WORKER_INVALIDO {rol}')
    if not c.execute('SELECT 1 FROM pg_roles WHERE rolname=%s', (rol,)).fetchone():
        c.execute(f'CREATE ROLE {rol} LOGIN NOSUPERUSER NOBYPASSRLS NOINHERIT NOCREATEDB NOCREATEROLE')
        c.execute(f'GRANT kardex_gre_worker TO {rol} WITH INHERIT TRUE, SET FALSE')
    if clave is not None:
        rol_con_clave(c, rol, clave)


def mapa_workers():
    ruta = WORKERS / 'workers.json'
    return json.loads(ruta.read_text(encoding='utf-8')) if ruta.exists() else {}


def permisos(base, solo_roles):
    """Recupera lo que un volcado de la base no lleva: roles, contraseñas y CONNECT de cada login de worker GRE por empresa."""
    if not re.fullmatch(r'[a-z_][a-z0-9_]{0,62}', base):
        raise SystemExit('NOMBRE_DE_BASE_INVALIDO')
    mapa = mapa_workers()
    clave = {w['rol']: (WORKERS / w['clave']).read_text(encoding='utf-8').strip() for w in mapa.values()}
    with conectar() as c:
        roles_de_la_aplicacion(c); worker_oficial(c)
        for w in mapa.values():
            worker_de_empresa(c, w['rol'], clave[w['rol']])
        if solo_roles:
            print('ROLES_RECUPERADOS', sorted(clave)); return
        if not c.execute('SELECT 1 FROM pg_database WHERE datname=%s', (base,)).fetchone():
            raise SystemExit(f'BASE_{base}_NO_EXISTE')
        c.execute(f'REVOKE ALL ON DATABASE {base} FROM PUBLIC')
        for rol in clave:
            c.execute(f'GRANT CONNECT ON DATABASE {base} TO {rol}')   # pg_restore sin --create no recupera los permisos de la base
    import psycopg
    fallas = []
    with conectar(base) as d:
        for ambito, w in sorted(mapa.items()):
            if d.execute('SELECT tenant_id, empresa_id FROM gre5e_worker_scope WHERE rolname=%s', (w['rol'],)).fetchone() != tuple(int(x) for x in ambito.split(':')):
                fallas.append(f"{w['rol']}:AMBITO")
            try:   # ingreso real con su contraseña, como la API al procesar una guía DEMO de esa empresa
                with psycopg.connect(host=HOST, port=PUERTO, user=w['rol'], password=clave[w['rol']], dbname=base, connect_timeout=10) as x:
                    if x.execute('SELECT current_user').fetchone()[0] != w['rol']:
                        fallas.append(f"{w['rol']}:IDENTIDAD")
            except psycopg.OperationalError as e:
                fallas.append(f"{w['rol']}:{'SIN_CONNECT' if 'permission denied' in str(e) else 'NO_INGRESA'}")
    if fallas:
        raise SystemExit(f'PERMISOS_DE_WORKERS_FALLAN {fallas}')
    print('PERMISOS_DE_WORKERS_OK', dict(base=base, workers=sorted(clave)))


def certificado_sintetico(ruc):
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import rsa
    from cryptography.hazmat.primitives.serialization import pkcs12
    from cryptography.x509.oid import NameOID
    k = rsa.generate_private_key(public_exponent=65537, key_size=2048); ahora = datetime.now(timezone.utc)
    n = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, 'EMISOR SINTETICO DEMO KARDEX'), x509.NameAttribute(NameOID.SERIAL_NUMBER, ruc)])
    cert = (x509.CertificateBuilder().subject_name(n).issuer_name(n).public_key(k.public_key()).serial_number(x509.random_serial_number())
            .not_valid_before(ahora - timedelta(days=1)).not_valid_after(ahora + timedelta(days=3650))
            .add_extension(x509.KeyUsage(digital_signature=True, content_commitment=True, key_encipherment=False, data_encipherment=False, key_agreement=False,
                                         key_cert_sign=False, crl_sign=False, encipher_only=None, decipher_only=None), critical=True).sign(k, hashes.SHA256()))
    clave = secrets.token_urlsafe(24).encode()
    return pkcs12.serialize_key_and_certificates(b'demo', k, cert, None, serialization.BestAvailableEncryption(clave)), clave


def escribir(ruta, datos):
    fd, tmp = tempfile.mkstemp(dir=ruta.parent)
    with os.fdopen(fd, 'wb') as f:
        f.write(datos)
    os.chmod(tmp, 0o600); os.replace(tmp, ruta)


def gre(bundle):
    sys.path.insert(0, str(BACKEND))
    from app.services.gre_validacion_sunat import verificar_bundle
    MATERIAL.mkdir(parents=True, exist_ok=True)
    destino = MATERIAL / 'bundle'
    if not destino.exists():
        if not bundle:
            raise SystemExit('FALTA --bundle: el paquete XSD público de SUNAT verificado (ver README)')
        shutil.copytree(Path(bundle).resolve(), destino)
    info = verificar_bundle(destino)
    if not info or not info.get('xsd_remitente'):
        raise SystemExit('BUNDLE_XSD_NO_VERIFICADO')
    ruta = MATERIAL / 'config.json'
    config = json.loads(ruta.read_text(encoding='utf-8')) if ruta.exists() else dict(modo='SINTETICO', bundle='bundle', aprobaciones_unidades=[], firmas={})
    if config.get('modo') != 'SINTETICO':
        raise SystemExit('MATERIAL_NO_SINTETICO')
    with conectar(BASE) as c:
        empresas = c.execute('SELECT tenant_id, id, ruc FROM empresas_gestionadas WHERE activo AND ruc IS NOT NULL ORDER BY id').fetchall()
        for tenant, empresa, ruc in empresas:
            if ruc not in config['firmas']:
                p12, clave = certificado_sintetico(ruc)
                escribir(MATERIAL / f'firma_{ruc}.p12', p12); escribir(MATERIAL / f'firma_{ruc}.pwd', clave)
                config['firmas'][ruc] = dict(tenant_id=tenant, perfil='DEMO_NO_PRODUCTIVO', p12=f'firma_{ruc}.p12', clave=f'firma_{ruc}.pwd')
            elif config['firmas'][ruc]['tenant_id'] != tenant:
                raise SystemExit(f'RUC {ruc} YA ASIGNADO A OTRA ORGANIZACION EN EL MATERIAL DEMO')
    # gre5e_worker_scope admite UNA empresa por login de worker (RLS por current_user): un login propio por empresa, nunca uno compartido.
    WORKERS.mkdir(parents=True, exist_ok=True)
    mapa = json.loads((WORKERS / 'workers.json').read_text(encoding='utf-8')) if (WORKERS / 'workers.json').exists() else {}
    with conectar() as c, conectar(BASE) as d:
        for tenant, empresa, _ in empresas:
            rol = f'gre_demo_w_{tenant}_{empresa}'
            worker_de_empresa(c, rol)
            c.execute(f'GRANT CONNECT ON DATABASE {BASE} TO {rol}')   # la base revoca CONNECT a PUBLIC: solo los logins previstos entran
            if f'{tenant}:{empresa}' not in mapa:
                clave = secrets.token_hex(32); rol_con_clave(c, rol, clave)
                escribir(WORKERS / f'{rol}.clave', clave.encode())
                mapa[f'{tenant}:{empresa}'] = dict(rol=rol, clave=f'{rol}.clave')
            d.execute('INSERT INTO gre5e_worker_scope(rolname,tenant_id,empresa_id) VALUES(%s,%s,%s) ON CONFLICT (rolname) DO NOTHING', (rol, tenant, empresa))
            if d.execute('SELECT tenant_id, empresa_id FROM gre5e_worker_scope WHERE rolname=%s', (rol,)).fetchone() != (tenant, empresa):
                raise SystemExit(f'AMBITO_DEL_WORKER_{rol}_DISTINTO')
    escribir(WORKERS / 'workers.json', json.dumps(mapa, indent=1).encode())
    escribir(ruta, json.dumps(config, indent=1).encode())
    print('MATERIAL_GRE_DEMO', dict(bundle='VERIFICADO', empresas=[f'{t}/{e}/{r}' for t, e, r in empresas], workers=sorted(v['rol'] for v in mapa.values())))


def organizacion(config, clave_archivo):
    if HOST not in ('127.0.0.1', '::1'):
        raise SystemExit('El job init debe compartir la red de db (127.0.0.1): ver compose.yaml')
    with conectar() as c:
        servidor = c.execute('SELECT system_identifier::text FROM pg_control_system()').fetchone()[0]
    ejecutar('ALTA_ORGANIZACION', ['scripts/provisionar_organizacion.py', 'crear', '--config', str(Path(config).resolve()), '--clave-archivo', str(Path(clave_archivo).resolve()),
                                   '--expected-db', BASE, '--expected-host', HOST, '--expected-port', str(PUERTO), '--expected-server', servidor,
                                   '--operador', 'operador-plataforma-ganvexa (cloud-demo)'], KARDEX_INSTALL_DATABASE_URL=url('postgres'))
    with conectar(BASE) as c:
        codigos = [r[0] for r in c.execute('SELECT codigo FROM tenants ORDER BY id').fetchall()]
    args = ['scripts/recibo_ensayo.py', '--salida', str(RECIBO), '--confirmo-datos-sinteticos']
    for codigo in codigos:
        args += ['--organizacion', codigo]
    ejecutar('RECIBO_ENSAYO', args)   # la DEMO solo contiene datos sintéticos: el operador vuelve a firmar con todas las organizaciones
    print('ORGANIZACIONES', codigos, flush=True)


def clave_admin(codigo, usuario, clave_archivo, motivo):
    with conectar() as c:
        servidor = c.execute('SELECT system_identifier::text FROM pg_control_system()').fetchone()[0]
    ejecutar('CLAVE_ADMIN', ['scripts/provisionar_organizacion.py', 'restablecer', '--organizacion', codigo, '--usuario', usuario,
                             '--clave-archivo', str(Path(clave_archivo).resolve()), '--motivo', motivo,
                             '--expected-db', BASE, '--expected-host', HOST, '--expected-port', str(PUERTO), '--expected-server', servidor,
                             '--operador', 'operador-plataforma-ganvexa (cloud-demo)'], KARDEX_INSTALL_DATABASE_URL=url('postgres'))


def estado(codigo, activa, motivo):
    with conectar() as c:
        servidor = c.execute('SELECT system_identifier::text FROM pg_control_system()').fetchone()[0]
    ejecutar('ESTADO_ORGANIZACION', ['scripts/provisionar_organizacion.py', 'estado', '--organizacion', codigo, '--activa', activa, '--motivo', motivo,
                                     '--expected-db', BASE, '--expected-host', HOST, '--expected-port', str(PUERTO), '--expected-server', servidor,
                                     '--operador', 'operador-plataforma-ganvexa (cloud-demo)'], KARDEX_INSTALL_DATABASE_URL=url('postgres'))


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('etapa', choices=('base', 'gre', 'organizacion', 'estado', 'clave-admin', 'permisos')); p.add_argument('--bundle'); p.add_argument('--config')
    p.add_argument('--clave-archivo'); p.add_argument('--organizacion'); p.add_argument('--activa', choices=('si', 'no')); p.add_argument('--motivo')
    p.add_argument('--usuario'); p.add_argument('--base', default=BASE); p.add_argument('--solo-roles', action='store_true')
    a = p.parse_args()
    if a.etapa == 'organizacion' and not (a.config and a.clave_archivo):
        p.error('organizacion exige --config y --clave-archivo')
    if a.etapa == 'estado' and not (a.organizacion and a.activa and (a.motivo or '').strip()):
        p.error('estado exige --organizacion, --activa y --motivo')
    if a.etapa == 'clave-admin' and not (a.organizacion and a.usuario and a.clave_archivo and (a.motivo or '').strip()):
        p.error('clave-admin exige --organizacion, --usuario, --clave-archivo y --motivo')
    if a.etapa == 'base': base()
    elif a.etapa == 'gre': gre(a.bundle)
    elif a.etapa == 'organizacion': organizacion(a.config, a.clave_archivo)
    elif a.etapa == 'clave-admin': clave_admin(a.organizacion, a.usuario, a.clave_archivo, a.motivo)
    elif a.etapa == 'permisos': permisos(a.base, a.solo_roles)
    else: estado(a.organizacion, a.activa, a.motivo)
