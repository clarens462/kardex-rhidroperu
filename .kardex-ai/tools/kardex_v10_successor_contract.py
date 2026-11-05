"""KARDEX_V10_INTEGRATION_SUCCESSOR_V1: contrato sucesor CANDIDATO de la rama integration/kardex-v10. NO es un gate activo.
Declara qué archivos de V10 reemplazan a los de la línea base y qué contratos históricos los mencionan; no los sobrescribe ni los da por aprobados: el gate V6 sigue siendo el activo y debe fallar sobre esta rama.
Hereda sin cambios los invariantes y controles de contrato_v9.py y contrato_v10.py (copiados en v10_successor/ con su hash).
Uso: kardex_v10_successor_contract.py sellar | validar [--negative-controls]"""
import hashlib, importlib.util, json, re, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]; TOOLS = ROOT / '.kardex-ai/tools'; DIR = TOOLS / 'v10_successor'; SELLO = TOOLS / 'kardex_v10_successor_v1.json'; GATE = '.kardex-ai/CURRENT_AUTHORIZATION_GATE.json'
ID = 'KARDEX_V10_INTEGRATION_SUCCESSOR_V1'; BASE = 'd92e9ed'; INTEGRACION = '4498f52'; SELLO_V10 = '2e9ca9c26b1ab7d726ae2aea8229b40b59e829ada849abe327c542a631c9b66f'
CADENA = (('e1f2a3b4c5d6', 'd0e5f1a2026', 'e1f2a3b4c5d6_gre_delivery_successor_v7.py'), ('f2a3b4c5d6e7', 'e1f2a3b4c5d6', 'f2a3b4c5d6e7_modulos_por_organizacion.py'), ('a3b4c5d6e7f8', 'f2a3b4c5d6e7', 'a3b4c5d6e7f8_cliente_configurable.py'), ('b4c5d6e7f8a9', 'a3b4c5d6e7f8', 'b4c5d6e7f8a9_gre_externa.py'))
ZONAS = ('backend/app', 'backend/scripts', 'backend/migrations', 'frontend/src')
PROPIOS = ('.kardex-ai/tools/kardex_v10_successor_contract.py', '.kardex-ai/tools/kardex_v10_successor_v1.json')
sha = lambda b: hashlib.sha256(b).hexdigest()


def git(*a): return subprocess.run(['git', '-C', str(ROOT), '-c', 'core.autocrlf=false', '-c', 'core.quotepath=false', *a], capture_output=True, text=False, stdin=subprocess.DEVNULL, timeout=120, check=True).stdout


def cargar():
    def uno(nombre):
        s = importlib.util.spec_from_file_location(nombre, DIR / f'{nombre}.py'); m = importlib.util.module_from_spec(s); sys.modules[nombre] = m; s.loader.exec_module(m); return m
    c9 = uno('contrato_v9'); c10 = uno('contrato_v10'); c10.V10 = ROOT / 'backend'
    return c9, c10


def historicos():
    return {p.relative_to(ROOT).as_posix(): sha(p.read_bytes()) for p in sorted(TOOLS.iterdir()) if p.is_file() and p.suffix in ('.json', '.py') and p.relative_to(ROOT).as_posix() not in PROPIOS} | {GATE: sha((ROOT / GATE).read_bytes())}


def comprobar(s, leer, cambiados):
    """Invariantes propios del sucesor. `leer` y `cambiados` se reemplazan en los controles negativos: nunca se toca el disco."""
    def exige(c, codigo):
        if not c: raise AssertionError(codigo)
    exige(s['id'] == ID and s['estado'] == 'CANDIDATO' and s['activo'] is False and s['gate_activo'] is False, 'NO_ES_CANDIDATO')
    exige(s['sello_v10_referencia'] == SELLO_V10, 'REFERENCIA_V10_ALTERADA')
    for p, d in s['reemplaza'].items():
        exige(sha(leer(p)) == d['sha256'], 'ARCHIVO_ALTERADO: ' + p)
    declarados = set(s['reemplaza']) | set(s['fuera_del_reemplazo'])
    sobra = sorted(set(cambiados) - declarados); exige(not sobra, f'CAMBIO_NO_DECLARADO: {sobra[:3]}')
    for p, h in s['contratos_historicos'].items():
        exige(sha(leer(p)) == h, 'CONTRATO_HISTORICO_ALTERADO: ' + p)
    g = json.loads(leer(GATE)); exige(g.get('version') == 'AUTHORIZATION_GATE_V6' and 'V10' not in json.dumps(g), 'GATE_ACTIVO_CAMBIADO')
    previo = 'd0e5f1a2026'
    for rev, baja, f in CADENA:
        t = leer(f'backend/migrations/versions/{f}').decode('utf-8'); exige(f"revision = '{rev}'" in t and f"down_revision = '{baja}'" in t and baja == previo, 'CADENA_MIGRACIONES_ROTA'); previo = rev
    ap = leer('frontend/src/components/AppShell.tsx').decode('utf-8'); exige('modulosContratados.inventario_fisico) && puedeInventario' in ap and "!modulosContratados.hse ? false" in ap, 'MENU_SIN_MODULOS')
    for f in ('frontend/src/pages/MaestrosAreasRequerimientoPage.tsx', 'frontend/src/pages/GreExternasPage.tsx'):
        exige('limite: 500' not in leer(f).decode('utf-8'), 'LIMITE_CATALOGO_EXCEDIDO')
    gs = leer('frontend/src/pages/GreExternasPage.tsx').decode('utf-8'); exige('No equivale a una CDR' in gs and 'ni guarda tu Clave SOL' in gs, 'GRE_EXTERNA_PRESENTADA_COMO_CDR')
    ge = leer('backend/app/services/gre_externa.py').decode('utf-8'); exige('DESPACHO_REAL_AUTORIZADO = False' in ge and 'equivale_a_cdr=False' in ge, 'DESPACHO_O_CDR_ABIERTO')
    he = leer('backend/app/services/hora_peru.py').decode('utf-8'); exige('America/Lima' in he, 'ZONA_HORARIA_CAMBIADA')
    from_ca = leer('backend/app/services/gre5e/cdr_confianza.py').decode('utf-8'); exige(re.search(r'ANCLAS_OFICIALES(\s*:[^=\n]+)?\s*=\s*\(\)', from_ca), 'ANCLA_OFICIAL_SIN_AUTORIZAR')


def actual():
    return lambda p: (ROOT / p).read_bytes(), [x for x in git('diff', '--name-only', BASE, 'HEAD', '--', *ZONAS, 'deploy').decode('utf-8').splitlines()] + [x for x in git('ls-files', '--others', '--exclude-standard', '--', *ZONAS, 'deploy').decode('utf-8').splitlines()] + [x for x in git('diff', '--name-only', '--', *ZONAS, 'deploy').decode('utf-8').splitlines()]


def controles(s):
    leer, camb = actual(); res = {}
    def caso(nombre, st=None, lee=None, ca=None):
        try:
            comprobar(st or s, lee or leer, camb if ca is None else ca); res[nombre] = False
        except AssertionError:
            res[nombre] = True
    def mod(ruta, f): return lambda p: f(leer(p)) if p == ruta else leer(p)
    uno = next(iter(s['reemplaza'])); hist = next(iter(k for k in s['contratos_historicos'] if k != GATE))
    caso('archivo_v10_alterado', lee=mod(uno, lambda b: b + b' '))
    caso('cambio_no_declarado', ca=camb + ['backend/app/services/sin_declarar.py'])
    caso('contrato_historico_alterado', lee=mod(hist, lambda b: b + b' '))
    caso('se_declara_activo', st={**s, 'activo': True}); caso('se_declara_gate', st={**s, 'gate_activo': True}); caso('deja_de_ser_candidato', st={**s, 'estado': 'ACTIVO'})
    caso('otro_sello_v10', st={**s, 'sello_v10_referencia': '0' * 64})
    def gate(b): g = json.loads(b); g['version'] = 'KARDEX_V10_GATE'; return json.dumps(g).encode()
    caso('gate_activo_reemplazado', st={**s, 'contratos_historicos': {k: v for k, v in s['contratos_historicos'].items() if k != GATE}}, lee=mod(GATE, gate))
    caso('migracion_desenlazada', st={**s, 'reemplaza': {k: v for k, v in s['reemplaza'].items() if 'a3b4c5d6e7f8' not in k}}, lee=mod('backend/migrations/versions/a3b4c5d6e7f8_cliente_configurable.py', lambda b: b.replace(b"down_revision = 'f2a3b4c5d6e7'", b"down_revision = 'e1f2a3b4c5d6'")))
    def sin(*rutas): return {**s, 'reemplaza': {k: v for k, v in s['reemplaza'].items() if k not in rutas}}
    A, G = 'frontend/src/components/AppShell.tsx', 'frontend/src/pages/GreExternasPage.tsx'; E = 'backend/app/services/gre_externa.py'
    caso('menu_ofrece_lo_no_contratado', st=sin(A), lee=mod(A, lambda b: b.replace(b'modulosContratados.inventario_fisico) && puedeInventario', b'true) && puedeInventario')))
    caso('limite_catalogo_500', st=sin(G), lee=mod(G, lambda b: b.replace(b'limite: 100', b'limite: 500')))
    caso('se_presenta_como_cdr', st=sin(G), lee=mod(G, lambda b: b.replace(b'No equivale a una CDR', b'Equivale a una CDR')))
    caso('despacho_real_abierto', st=sin(E), lee=mod(E, lambda b: b.replace(b'DESPACHO_REAL_AUTORIZADO = False', b'DESPACHO_REAL_AUTORIZADO = True')))
    Z = 'backend/app/services/hora_peru.py'; caso('zona_horaria_cambiada', st=sin(Z), lee=mod(Z, lambda b: b.replace(b'America/Lima', b'UTC')))
    C = 'backend/app/services/gre5e/cdr_confianza.py'; caso('ancla_oficial_sin_autorizar', st=sin(C), lee=mod(C, lambda b: re.sub(rb'ANCLAS_OFICIALES(\s*:[^=\n]+)?\s*=\s*\(\)', b"ANCLAS_OFICIALES = ('x',)", b)))
    return res


def main():
    accion = sys.argv[1]; c9, c10 = cargar()
    if accion == 'sellar':
        rutas = json.loads((DIR / 'rutas_v8.json').read_text(encoding='utf-8')); c10.todo(c10.L, rutas)
        m = json.loads((DIR / 'MANIFIESTO_INTEGRACION_V10.json').read_text(encoding='utf-8'))['archivos']; menciones = json.loads((DIR / 'sellos_por_archivo.json').read_text(encoding='utf-8'))
        def base(p):
            try: return sha(git('show', f'{BASE}:{p}'))
            except subprocess.CalledProcessError: return None
        reemplaza = {p: dict(sha256=h, sha256_linea_base=base(p), contratos_que_lo_mencionan=menciones.get(p, []), tipo='migracion' if '/migrations/' in p else p.split('/')[0]) for p, h in sorted(m.items())}
        for p, h in reemplaza.items(): assert sha((ROOT / p).read_bytes()) == h['sha256'], 'DISTINTO_DEL_MANIFIESTO: ' + p
        SELLO.write_text(json.dumps(dict(id=ID, estado='CANDIDATO', activo=False, gate_activo=False, gate_activo_vigente='AUTHORIZATION_GATE_V6', aviso='No aprueba estos archivos bajo el gate V6, que debe seguir fallando sobre esta rama. Activar requiere autorización independiente.', linea_base=BASE, integracion=INTEGRACION, sello_v10_referencia=SELLO_V10, contratos_heredados={p.name: sha(p.read_bytes()) for p in sorted(DIR.iterdir()) if p.is_file()}, rutas_invariantes=rutas, fuera_del_reemplazo=[], reemplaza=reemplaza, contratos_historicos=historicos()), indent=1, ensure_ascii=False), encoding='utf-8')
        print('SELLADO', len(reemplaza), len(historicos())); return 0
    s = json.loads(SELLO.read_text(encoding='utf-8')); leer, camb = actual(); comprobar(s, leer, camb)
    for n, h in s['contratos_heredados'].items(): assert sha((DIR / n).read_bytes()) == h, 'CONTRATO_HEREDADO_ALTERADO: ' + n
    c10.todo(c10.L, s['rutas_invariantes'])
    sal = dict(contrato=ID, estado=s['estado'], V10='PASS', archivos=len(s['reemplaza']), activo=False, gate_activo=False, historicos=len(s['contratos_historicos']))
    if '--negative-controls' in sys.argv:
        r = c10.controles(s['rutas_invariantes']); p = controles(s); sal['heredados'] = f'{sum(r.values())}/{len(r)}'; sal['propios'] = f'{sum(p.values())}/{len(p)}'; sal['no_detectadas'] = [k for k, v in {**r, **p}.items() if not v]
        assert not sal['no_detectadas'], sal['no_detectadas']
    h9 = json.loads((DIR / 'contrato_v9.json').read_text(encoding='utf-8'))['archivos']; V9 = Path('D:/KardexV9Candidate/backend'); sal['V9'] = 'PASS' if all(sha((V9 / n).read_bytes()) == x for n, x in h9.items()) else 'FAIL'
    print(json.dumps(sal, ensure_ascii=False)); return 0 if sal['V9'] == 'PASS' else 1


if __name__ == '__main__':
    raise SystemExit(main())
