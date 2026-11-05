"""Adaptador de las suites A/B al nuevo contrato, sin copiar sus ejecutores: cada instalación recibe su propio recibo firmado. Las aserciones no cambian. Resultados en KARDEX_RESULTADOS.
Uso: ab_v10.py operar a|b ; gre a|b ; hse a|b ; cruce ; backup a|b ; areas ; externa ; otros"""
import os, subprocess, sys
from pathlib import Path
M = 'D:/proyectos/kardex-rhidroperu/.kardex-ai/diagnostics/comercial-multicliente-v1'; K = 'D:/proyectos/kardex-rhidroperu/.kardex-ai/diagnostics/comercial-post-v9/integracion'
sys.path.insert(0, M); os.chdir(M); os.environ.setdefault('KARDEX_CANDIDATO', 'D:/KardexIntegracionV10')
import aceptacion_v9 as a9
# Configuraciones de empresa alternativas (instalaciones limpias): mismos nombres de archivo, otra carpeta. Antes de importar las demás suites.
if os.environ.get('KARDEX_CFG_DIR'): a9.AQUI = Path(os.environ['KARDEX_CFG_DIR'])


def con_recibo(cliente):
    return cliente.raiz / 'recibo.json'


base_entorno = a9.Cliente.entorno
def entorno(self, **extra): return base_entorno(self, **{'KARDEX_ENSAYO_RECIBO': str(con_recibo(self)), **extra})
a9.Cliente.entorno = entorno
base_arrancar = a9.Cliente.arrancar
def arrancar(self):
    if not con_recibo(self).exists():
        env = dict(base_entorno(self)); r = subprocess.run([sys.executable, 'scripts/recibo_ensayo.py', '--salida', str(con_recibo(self)), '--organizacion', self.cfg['organizacion']['codigo'], '--confirmo-datos-sinteticos'], cwd=str(a9.CAND), env=env, capture_output=True, text=True, encoding='utf-8', errors='replace', stdin=subprocess.DEVNULL, timeout=120)
        assert r.returncode == 0, 'RECIBO_' + self.n
    return base_arrancar(self)
a9.Cliente.arrancar = arrancar
accion = sys.argv[1]
if accion == 'operar':
    a9.operar(sys.argv[2])
elif accion == 'reposicion':
    import runpy; runpy.run_path(M + '/prueba_reposicion_v9.py', run_name='__main__')
elif accion in ('gre', 'hse', 'cruce', 'backup'):
    import aceptacion_v9_2 as a2
    getattr(a2, accion)(*sys.argv[2:3])
else:
    sys.path.insert(0, K); sys.argv = ['aceptacion_v10.py', accion]; import runpy; runpy.run_path(K + '/aceptacion_v10.py', run_name='__main__')
