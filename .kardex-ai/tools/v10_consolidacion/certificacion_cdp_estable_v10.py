"""Ejecuta un ejecutor V10 (vía certificacion_redirigir_v10) con una única estabilización del ayudante CDP:
tras pulsar una pestaña de EPP espera a que el panel saliente se desmonte antes de seguir. Sin ella el ejecutor puede seleccionar en
el panel saliente (carrera medida en SONDA_SELECCION.json). No cambia aserciones, selectores ni el producto.
Uso: python certificacion_cdp_estable_v10.py <script.py> [args...]   con CERT_V10_OUT."""
import asyncio, importlib.machinery, importlib.util, json, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import certificacion_redirigir_v10 as redir  # instala redirección de evidencia y de subprocesos

PESTANAS = ('Dotación y entregas', 'Devoluciones e inspección', 'Tipos EPP', 'Productos EPP')


class CargadorCdp(importlib.machinery.SourceFileLoader):
    def exec_module(self, module):
        super().exec_module(module)
        click0 = module.Page.click
        async def click(self, finder):
            r = await click0(self, finder)
            if any(t in finder for t in PESTANAS): await asyncio.sleep(1.5)
            return r
        module.Page.click = click
        # Instrumentación de solo lectura: estado de selectores de trabajador y pestañas tras cada selección y al expirar una espera.
        estado = """(()=>({url:location.search,pestanas:[...document.querySelectorAll('nav.epp-tabs button')].map(b=>b.innerText+':'+b.getAttribute('aria-pressed')+':'+b.disabled),
            dialogo:document.querySelector('dialog[open]')?.innerText?.slice(0,200)||null,
            trabajadores:[...document.querySelectorAll('label')].filter(e=>e.innerText.startsWith('Trabajador')).map(e=>{const s=e.querySelector('select');return s?{valor:s.value,deshabilitado:s.disabled,opciones:[...s.options].map(o=>o.value)}:null})}))()"""
        registro = Path(redir.CERT) / 'epp' / 'INSTRUMENTACION_UI.jsonl'
        def anotar(evento, datos):
            with registro.open('a', encoding='utf-8') as f: f.write(json.dumps(dict(evento=evento, datos=datos), ensure_ascii=False, default=str) + '\n')
        select0, wait0 = module.Page.select, module.Page.wait
        async def select(self, finder, value):
            r = await select0(self, finder, value)
            if 'Trabajador' in finder:
                anotar('select_inmediato', dict(valor=value, estado=await self.eval(estado))); await asyncio.sleep(2); anotar('select_2s', dict(valor=value, estado=await self.eval(estado)))
            return r
        async def wait(self, expr, timeout=15, what=None):
            try: return await wait0(self, expr, timeout, what)
            except TimeoutError:
                anotar('timeout', dict(expr=expr[:200], estado=await self.eval(estado))); raise
        module.Page.select, module.Page.wait = select, wait


_spec = importlib.util.spec_from_file_location
def spec(name, location=None, *a, **k):
    if location and str(location).replace('\\', '/').endswith('browser-v1/cdp.py') and not a and 'loader' not in k:
        return _spec(name, location, loader=CargadorCdp(name, str(location)))
    return _spec(name, location, *a, **k)
importlib.util.spec_from_file_location = spec

if __name__ == '__main__':
    script = Path(sys.argv[1]).resolve(); assert redir.propio(script), 'SOLO_EJECUTORES_V10'
    sys.argv = [str(script), *sys.argv[2:]]
    exec(compile(redir.fuente(script), str(script), 'exec'), {'__name__': '__main__', '__file__': str(script)})
