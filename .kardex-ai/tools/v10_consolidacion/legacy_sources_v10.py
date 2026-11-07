"""Minimal frozen C6 overlay for a reproducible upgrade fixture; no whole backend copy."""
import hashlib, io, json, subprocess, tarfile
from pathlib import Path
BASE=Path('D:/KardexIntegracionV10');OUT=Path('D:/KardexCierreFuncionalV10');REV='e2df19b'
FILES=('backend/app/api/compras.py','backend/app/schemas/compra.py','backend/app/schemas/movimiento_financiero.py','backend/app/services/anulacion_movimiento.py','backend/app/services/compra_requerimiento.py','backend/app/services/pago_orden_compra.py','backend/scripts/install_clean.py')

def prepare(*, revision=REV, files=FILES, output=OUT, purpose='C6 synthetic migration fixture only'):
    target=output/('legacy-source-'+revision);target.mkdir(exist_ok=True)
    archive=subprocess.check_output(['git','-C',str(BASE),'archive',revision,'--','backend/migrations/versions','deploy/migrations',*files]);hashes={}
    with tarfile.open(fileobj=io.BytesIO(archive)) as tar:
        for item in tar:
            if not item.isfile():continue
            dest=target/item.name
            assert dest.resolve().is_relative_to(target.resolve())
            data=tar.extractfile(item).read();dest.parent.mkdir(parents=True,exist_ok=True);dest.write_bytes(data);hashes[item.name]=hashlib.sha256(data).hexdigest()
    mapping={('install_clean' if p.endswith('/install_clean.py') else p[len('backend/'):][:-3].replace('/','.')):p for p in files}
    code='''# Only active in the explicit disposable legacy fixture's PYTHONPATH.
import importlib.abc,importlib.util,json,sys
from pathlib import Path
ROOT=Path(__file__).parent
MAPPING=REPLACE_MAPPING
class FrozenSources(importlib.abc.MetaPathFinder,importlib.abc.Loader):
 def find_spec(self,fullname,path=None,target=None):
  return importlib.util.spec_from_loader(fullname,self) if fullname in MAPPING else None
 def create_module(self,spec):return None
 def exec_module(self,module):
  rel=MAPPING[module.__name__];module.__file__=str(Path('D:/KardexIntegracionV10')/rel)
  exec(compile((ROOT/rel).read_bytes(),module.__file__,'exec'),module.__dict__)
sys.meta_path.insert(0,FrozenSources())
from alembic.config import Config
original=Config.__init__
def frozen_config(self,*args,**kwargs):
 original(self,*args,**kwargs)
 self.set_main_option('version_locations',chr(10).join([str(ROOT/'backend/migrations/versions'),str(ROOT/'deploy/migrations')]))
Config.__init__=frozen_config
'''.replace('REPLACE_MAPPING',repr(mapping))
    compile(code,'sitecustomize.py','exec')
    (target/'sitecustomize.py').write_text(code,encoding='utf-8');(target/'MANIFEST.json').write_text(json.dumps(dict(revision=revision,purpose=purpose,files=hashes),indent=1),encoding='utf-8')
    return target
