"""Ejecuta un ejecutor V10 existente sin modificarlo, redirigiendo sus directorios de evidencia a la certificación.
Conserva intacta la evidencia original (D:/KardexEppReturnsV10, D:/KardexCierreFuncionalV10, D:/KardexV10Local/evidencia/limpio).
Uso: python certificacion_redirigir_v10.py <script.py> [args...]   con CERT_V10_OUT=<directorio nuevo>."""
import importlib.machinery, importlib.util, os, subprocess, sys
from pathlib import Path

H = Path(__file__).resolve().parent; YO = Path(__file__).resolve(); CERT = Path(os.environ['CERT_V10_OUT']).resolve()
MAPA = {"Path('D:/KardexEppReturnsV10')": CERT / 'epp', "Path('D:/KardexCierreFuncionalV10')": CERT / 'cierre', "Path('D:/KardexV10Local/evidencia/limpio')": CERT / 'limpio'}
for d in MAPA.values(): d.mkdir(parents=True, exist_ok=True)


def fuente(p):
    t = Path(p).read_text(encoding='utf-8')
    for a, b in MAPA.items(): t = t.replace(a, f"Path({b.as_posix()!r})")
    return t


class Cargador(importlib.machinery.SourceFileLoader):
    def get_code(self, fullname): return compile(fuente(self.path), self.path, 'exec')


def propio(p):
    try: return Path(p).resolve().parent == H and Path(p).resolve() != YO
    except (OSError, TypeError): return False


class Buscador:
    def find_spec(self, name, path=None, target=None):
        f = H / (name + '.py')
        return importlib.util.spec_from_file_location(name, f, loader=Cargador(name, str(f))) if '.' not in name and propio(f) and f.exists() else None


sys.meta_path.insert(0, Buscador())
_spec = importlib.util.spec_from_file_location
def spec_redirigido(name, location=None, *a, **k):
    return _spec(name, location, loader=Cargador(name, str(location))) if location and str(location).endswith('.py') and propio(location) and not a and 'loader' not in k else _spec(name, location, *a, **k)
importlib.util.spec_from_file_location = spec_redirigido


def args_redirigidos(args, kw):
    if isinstance(args, (list, tuple)) and len(args) >= 2 and str(args[0]) == sys.executable and str(args[1]).endswith('.py') and propio(args[1]):
        args = [args[0], str(YO), *args[1:]]
        if kw.get('env') is not None: kw['env'] = dict(kw['env'], CERT_V10_OUT=str(CERT))
    return args, kw


_run, _popen = subprocess.run, subprocess.Popen
def run(args, *a, **kw): args, kw = args_redirigidos(args, kw); return _run(args, *a, **kw)
class Popen(_popen):
    def __init__(self, args, *a, **kw): args, kw = args_redirigidos(args, kw); super().__init__(args, *a, **kw)
subprocess.run, subprocess.Popen = run, Popen

if __name__ == '__main__':
    script = Path(sys.argv[1]).resolve(); assert propio(script), 'SOLO_EJECUTORES_V10'
    sys.argv = [str(script), *sys.argv[2:]]; sys.path.insert(0, str(H))
    exec(compile(fuente(script), str(script), 'exec'), {'__name__': '__main__', '__file__': str(script)})
