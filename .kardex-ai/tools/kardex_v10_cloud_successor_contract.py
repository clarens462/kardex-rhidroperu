"""KARDEX_V10_CLOUD_SUCCESSOR_V1: PROPUESTA de contrato sucesor para la release Cloud DEMO. NO es un gate activo ni certifica nada.

Continúa a KARDEX_V10_1_ENTREGAS_SUCCESSOR_V1 sin modificarlo (su JSON queda fijado byte a byte). Declara uno por uno los archivos que
cambiaron después de su último sellado (63ecc8c), con su huella anterior, la actual, los commits que los cambiaron, la funcionalidad de
origen y la evidencia de pruebas de esa funcionalidad. Un archivo cuyo cambio no proviene de un commit clasificado aquí no se declara:
la propuesta se niega a generarse. Mientras certificacion.estado sea PENDIENTE, ningún archivo queda aprobado por este contrato.
Uso: kardex_v10_cloud_successor_contract.py proponer | validar [--negative-controls]"""
import hashlib, json, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]; TOOLS = ROOT / '.kardex-ai/tools'
SELLO = TOOLS / 'kardex_v10_cloud_successor_v1.json'; PREVIO = TOOLS / 'kardex_v10_1_successor_v1.json'
ID = 'KARDEX_V10_CLOUD_SUCCESSOR_V1'; SELLO_PREVIO_COMMIT = '63ecc8c'
ZONAS = ('backend/app', 'backend/scripts', 'backend/migrations', 'frontend/src', 'deploy', '.gitattributes')
EVIDENCIA = Path('D:/KardexGreE2E/evidencia')
# Commit posterior al sello V10.1 -> funcionalidad y evidencia (carpetas de D:/KardexGreE2E/evidencia; recibos sin secretos).
GRUPOS = {
    'GRE_V10_E2E': dict(descripcion='GRE remitente de extremo a extremo, firma de persona natural, modo DEMO del servidor, vista previa; un recibo de ensayo cierra las entradas oficiales',
                        commits=('a653c6e', 'd61a80a', '7957868', '18a4c34', '1c66cd3', '9ac6d3a'), evidencia=('02-e2e', '03-final', '05-demo', 'ab-base', 'ab-rama')),
    'GRE_ALTA_EMPRESA': dict(descripcion='Alta SUNAT GRE por empresa (credenciales, certificado, series, verificación) y ruta para operadores GRE',
                             commits=('9c7fa59', '79e4ce6'), evidencia=('onb-04', 'onb-05', 'onb-06', 'ab-onb-repo', 'ab-onb-onboarding', 'ab-onb2-onboarding')),
    'UNIDADES_SUNAT': dict(descripcion='Equivalencias SUNAT directas BLS→BG, M3→MTQ (código de OWNER 2e5296c) y M→MTR, con re-sellado del catálogo',
                           commits=('2e5296c', 'f12dd23'), evidencia=('unidades-01', 'unidades-02-regresion', 'unidad-m-01', 'unidad-m-02-regresion')),
    'CLOUD_DEMO': dict(descripcion='Despliegue DEMO en Linux con Docker Compose, custodia DEMO sin DPAPI, un worker GRE por empresa, rótulo DEMO',
                       commits=('0ae8976',), evidencia=('cloud-01-custodia-demo', 'cloud-02-regresion-gre', 'cloud-03-custodia-demo', 'cloud-demo-ensayo-03')),
    'ORGANIZACIONES_AUTONOMAS': dict(descripcion='Organizaciones clientes autónomas: operador de plataforma, administradores completos, roles, delegación sin escalada, contraseñas y sesiones',
                                     commits=('99b6bbb',), evidencia=('org-04', 'org-e2e-07', 'org-reg-gre', 'org-reg-custodia')),
    'RELEASE_CLOUD_RC1': dict(descripcion='Release candidata: permisos de workers al restaurar, contraseña temporal que vence y es de un uso, /api/estado sin detalles, límite por IP, respaldo cifrado',
                              commits=('2f5629f',), evidencia=('rc-01-organizaciones', 'rc-02-regresion-gre', 'rc-02-gre_e2e_unidades_v10', 'rc-02-gre_configuracion_empresas', 'rc-06-restauracion')),
    'ADMIN_USUARIOS_ROLES': dict(descripcion='Modales de Usuarios y lectura de responsabilidades de roles con roles.ver (DEC-021, E2-C2A); edición sigue sin permiso',
                                 commits=('a2d3801',), evidencia=('rf-01-organizaciones', 'rf-05-organizaciones-repeticion')),
}
COMMIT_GRUPO = {c: g for g, d in GRUPOS.items() for c in d['commits']}
sha = lambda b: hashlib.sha256(b).hexdigest()


def git(*a): return subprocess.run(['git', '-C', str(ROOT), '-c', 'core.autocrlf=false', '-c', 'core.quotepath=false', *a],
                                   capture_output=True, stdin=subprocess.DEVNULL, timeout=120, check=True).stdout.decode('utf-8')


def cambiados(previo):
    return sorted(set(git('diff', '--name-only', previo['base'], '--', *ZONAS).split()) | set(git('ls-files', '--others', '--exclude-standard', '--', *ZONAS).split()))


def evidencias(nombres):
    out = {}
    for n in nombres:
        for f in ('RECIBO.json', 'CLONE_RECEIPT.json', 'PRUEBAS.log', 'PRUEBAS.xml'):
            p = EVIDENCIA / n / f
            if p.is_file(): out[f'{n}/{f}'] = sha(p.read_bytes())
    return out


def proponer():
    previo_bytes = PREVIO.read_bytes(); previo = json.loads(previo_bytes)
    leer = lambda p: (ROOT / p).read_bytes() if (ROOT / p).is_file() else None
    archivos, sin_justificar = {}, []
    for p in cambiados(previo) + sorted(previo['archivos']):
        antes = previo['archivos'].get(p, {}).get('sha256', 'ABSENT'); ahora = leer(p)
        if p in archivos or (ahora is not None and sha(ahora) == antes): continue
        commits = git('log', '--format=%h', f'{SELLO_PREVIO_COMMIT}..HEAD', '--', p).split()[::-1]
        grupos = sorted({COMMIT_GRUPO.get(c, 'SIN_CLASIFICAR') for c in commits}) or ['SIN_CLASIFICAR']
        if 'SIN_CLASIFICAR' in grupos: sin_justificar.append(p); continue
        archivos[p] = dict(sha256=sha(ahora) if ahora is not None else 'ABSENT', sha256_v10_1=antes, commits=commits, grupos=grupos)
    if sin_justificar:
        raise SystemExit(f'ARCHIVOS_SIN_JUSTIFICAR (no se declaran): {sin_justificar}')
    s = dict(id=ID, estado='PROPUESTA', activo=False, gate_activo=False, gate_activo_vigente='AUTHORIZATION_GATE_V6',
             aviso='Propuesta: no aprueba ningún archivo, no reemplaza a V10.1 ni al gate V6 (ambos siguen fallando sobre esta rama) y no puede activarse sin certificación expresa.',
             predecesor=dict(id=previo['id'], archivo=PREVIO.name, sha256=sha(previo_bytes), sellado_en=SELLO_PREVIO_COMMIT, archivos=len(previo['archivos'])),
             commit_propuesta_base=git('rev-parse', 'HEAD').strip(),
             grupos={g: dict(descripcion=d['descripcion'], commits=list(d['commits']), archivos=sorted(p for p, a in archivos.items() if g in a['grupos']),
                             evidencia=evidencias(d['evidencia'])) for g, d in GRUPOS.items()},
             archivos=dict(sorted(archivos.items())),
             invariantes=[n for n, _ in INVARIANTES],
             certificacion=dict(estado='PENDIENTE', requiere='Autorización expresa del propietario por grupo; sin ella activo y gate_activo siguen en false',
                                pendientes_linux=['DOCKER_BUILD', 'instalar.sh/estado.sh en Ubuntu 24.04', 'restauración con Docker y age', 'E2E de navegador completo en el VPS']))
    SELLO.write_text(json.dumps(s, ensure_ascii=False, indent=1) + '\n', encoding='utf-8', newline='\n')
    print(json.dumps(dict(PROPUESTA=ID, archivos=len(archivos), por_grupo={g: len(v['archivos']) for g, v in s['grupos'].items()})))


def tx(leer, p): return leer(p).decode('utf-8').replace('\r\n', '\n')


# Invariantes de comportamiento de la release Cloud: las huellas solas nunca bastan.
INVARIANTES = [
    ('ROLES_LECTURA_CON_ROLES_VER', lambda l: "READ = 'roles.ver'" in tx(l, 'backend/app/services/roles_capacidades.py')),
    ('ROLES_EDICION_SIN_PERMISO_DE_CATALOGO', lambda l: "WRITE = 'roles.capacidades.gestionar'" in tx(l, 'backend/app/services/roles_capacidades.py')
        and not any('roles.capacidades.gestionar' in tx(l, p) for p in git('ls-files', 'backend/migrations', 'backend/scripts').split() if p.endswith('.py'))),
    ('D1A_APAGADO_POR_DEFECTO', lambda l: tx(l, 'backend/app/services/roles_capacidades.py').count("os.environ.get('KARDEX_DELEGATION_D1A') == '1'") == 1),
    ('DELEGACION_SIN_AMPLIAR', lambda l: all(c in tx(l, 'backend/app/services/cuentas.py') for c in ("'gre.ver':", "'catalogos.unidades.gestionar':"))
        and tx(l, 'backend/app/services/cuentas.py').split('DELEGABLES = {')[1].split('}')[0].count("':") == 6),
    ('GRE_SIEMPRE_DEMO', lambda l: 'KARDEX_GRE_MODO: DEMO' in tx(l, 'deploy/cloud-demo/compose.yaml') and 'KARDEX_GRE_ENTORNO: ENSAYO' in tx(l, 'deploy/cloud-demo/compose.yaml')),
    ('API_SIN_SALIDA_A_INTERNET', lambda l: 'interna:\n    internal: true' in tx(l, 'deploy/cloud-demo/compose.yaml')),
    ('ESTADO_SIN_USUARIO_BD', lambda l: 'usuario_bd' not in tx(l, 'backend/app/main.py')),
    ('LIMITE_POR_IP_EN_DEMO', lambda l: 'KARDEX_LOGIN_LIMITE_IP: "1"' in tx(l, 'deploy/cloud-demo/compose.yaml')),
    ('CLAVE_TEMPORAL_UN_USO', lambda l: 'def consumir_clave_temporal' in tx(l, 'backend/app/services/cuentas.py') and 'cuentas.consumir_clave_temporal(usuario)' in tx(l, 'backend/app/api/auth.py')),
    ('RESTAURACION_REHACE_PERMISOS_WORKERS', lambda l: 'init permisos' in tx(l, 'deploy/cloud-demo/scripts/restaurar.sh') and "GRANT CONNECT ON DATABASE {base}" in tx(l, 'deploy/cloud-demo/init/init_demo.py')),
    ('UNIDAD_M_A_MTR', lambda l: '"M": "MTR"' in tx(l, 'backend/app/services/gre5c/data/equivalencias.json')),
]


def comprobar(s, leer, previo_bytes, cambios):
    def exige(c, codigo):
        if not c: raise AssertionError(codigo)
    exige(s['id'] == ID and s['estado'] == 'PROPUESTA' and s['activo'] is False and s['gate_activo'] is False
          and s['certificacion']['estado'] == 'PENDIENTE', 'NO_ES_PROPUESTA')
    exige(sha(previo_bytes) == s['predecesor']['sha256'], 'PREDECESOR_ALTERADO')
    previo = json.loads(previo_bytes)
    for p, d in previo['archivos'].items():   # lo que V10.1 selló y esta propuesta no redeclara sigue idéntico
        if p not in s['archivos']:
            b = leer(p); exige(b is not None and sha(b) == d['sha256'], 'ARCHIVO_V10_1_ALTERADO_SIN_DECLARAR: ' + p)
    for p, d in s['archivos'].items():
        b = leer(p); exige((sha(b) if b is not None else 'ABSENT') == d['sha256'], 'ARCHIVO_ALTERADO: ' + p)
        exige(d['grupos'] and all(g in GRUPOS for g in d['grupos']) and all(COMMIT_GRUPO.get(c) in d['grupos'] for c in d['commits']), 'ORIGEN_SIN_JUSTIFICAR: ' + p)
    sobra = sorted(set(cambios) - set(s['archivos']) - set(previo['archivos'])); exige(not sobra, f'CAMBIO_NO_DECLARADO: {sobra[:3]}')
    for nombre, regla in INVARIANTES:
        exige(regla(leer), 'INVARIANTE: ' + nombre)


def validar(controles):
    s = json.loads(SELLO.read_text(encoding='utf-8')); previo_bytes = PREVIO.read_bytes(); previo = json.loads(previo_bytes)
    leer = lambda p: (ROOT / p).read_bytes() if (ROOT / p).is_file() else None
    cambios = cambiados(previo)
    comprobar(s, leer, previo_bytes, cambios)
    ev = {'verificada': 0, 'no_disponible': 0}
    for g in s['grupos'].values():
        for rel, h in g['evidencia'].items():
            p = EVIDENCIA / rel
            if not p.is_file(): ev['no_disponible'] += 1; continue
            if sha(p.read_bytes()) != h: raise AssertionError('EVIDENCIA_ALTERADA: ' + rel)
            ev['verificada'] += 1
    out = dict(id=ID, estado='PROPUESTA_VALIDA', archivos=len(s['archivos']), invariantes=len(INVARIANTES), evidencia=ev, certificacion=s['certificacion']['estado'])
    if controles:
        def con(p, f):
            return lambda q: f(leer(q)) if q == p else leer(q)
        primero = next(iter(s['archivos']))
        casos = {
            'ARCHIVO_ALTERADO': (s, con(primero, lambda b: (b or b'') + b' '), previo_bytes, cambios),
            'PREDECESOR_ALTERADO': (s, leer, previo_bytes + b' ', cambios),
            'NO_ES_PROPUESTA': (dict(s, activo=True), leer, previo_bytes, cambios),
            'NO_ES_PROPUESTA ': (dict(s, certificacion=dict(s['certificacion'], estado='APROBADA')), leer, previo_bytes, cambios),
            'CAMBIO_NO_DECLARADO': (s, leer, previo_bytes, cambios + ['backend/app/services/no_declarado.py']),
            'ORIGEN_SIN_JUSTIFICAR': (dict(s, archivos={**s['archivos'], primero: dict(s['archivos'][primero], commits=['deadbee'])}), leer, previo_bytes, cambios),
            'INVARIANTE: ROLES_LECTURA_CON_ROLES_VER': (s, con('backend/app/services/roles_capacidades.py', lambda b: b.replace(b"READ = 'roles.ver'", b"READ = 'roles.capacidades.ver'")), previo_bytes, cambios),
            'INVARIANTE: ROLES_EDICION_SIN_PERMISO_DE_CATALOGO': (s, con('backend/app/services/roles_capacidades.py', lambda b: b.replace(b"WRITE = 'roles.capacidades.gestionar'", b"WRITE = 'roles.ver'")), previo_bytes, cambios),
            'INVARIANTE: DELEGACION_SIN_AMPLIAR': (s, con('backend/app/services/cuentas.py', lambda b: b.replace(b"DELEGABLES = {", b"DELEGABLES = {\n    'usuarios.crear': 'x',")), previo_bytes, cambios),
            'INVARIANTE: GRE_SIEMPRE_DEMO': (s, con('deploy/cloud-demo/compose.yaml', lambda b: b.replace(b'KARDEX_GRE_MODO: DEMO', b'KARDEX_GRE_MODO: PRODUCCION')), previo_bytes, cambios),
            'INVARIANTE: API_SIN_SALIDA_A_INTERNET': (s, con('deploy/cloud-demo/compose.yaml', lambda b: b.replace(b'internal: true', b'internal: false')), previo_bytes, cambios),
            'INVARIANTE: ESTADO_SIN_USUARIO_BD': (s, con('backend/app/main.py', lambda b: b + b'\n# "usuario_bd"\n'), previo_bytes, cambios),
        }
        resultado = {}
        for esperado, args in casos.items():
            # Las mutaciones de bytes también alteran la huella: se aíslan quitando ese archivo de la comparación de huellas.
            s2, leer2, pb, cs = args
            if leer2 is not leer and esperado.startswith('INVARIANTE'):
                s2 = dict(s2, archivos={p: d for p, d in s2['archivos'].items() if leer2(p) == leer(p)})
                previo_bytes2 = pb
                prev = json.loads(pb); prev = dict(prev, archivos={p: d for p, d in prev['archivos'].items() if leer2(p) == leer(p)})
                pb = json.dumps(prev).encode(); s2 = dict(s2, predecesor=dict(s2['predecesor'], sha256=sha(pb)))
                cs = [c for c in cs if leer2(c) == leer(c)]
            try:
                comprobar(s2, leer2, pb, cs); resultado[esperado.strip()] = 'NO_DETECTADO'
            except AssertionError as e:
                resultado[esperado.strip()] = 'DETECTADO' if str(e).startswith(esperado.strip()) else f'OTRO: {str(e)[:60]}'
        out['controles_negativos'] = resultado
        if any(v != 'DETECTADO' for v in resultado.values()): print(json.dumps(out, ensure_ascii=False)); raise SystemExit('CONTROLES_NEGATIVOS_FALLAN')
    print(json.dumps(out, ensure_ascii=False))


if __name__ == '__main__':
    accion = sys.argv[1] if len(sys.argv) > 1 else 'validar'
    proponer() if accion == 'proponer' else validar('--negative-controls' in sys.argv)
