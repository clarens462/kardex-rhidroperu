"""Reuse V10 suites; adapt only the explicitly approved fiscal contract, preserving old evidence."""
import inspect,json,sys,os,subprocess
from pathlib import Path
BASE=Path('D:/KardexIntegracionV10');H=BASE/'.kardex-ai/tools/v10_consolidacion';path=H/'ab_v10.py';source=path.read_text(encoding='utf-8');exec(compile(source.split('accion = sys.argv[1]')[0],str(path),'exec'))
original_post=a9.H.post;buyers={}
def post_with_explicit_fixture_buyer(self,route,body=None):
    if route.endswith('/orden-compra') and isinstance(body,dict) and 'empresa_compradora_id' not in body:
        # The fixture explicitly buys as its configured legal company; the product has no default.
        n={8041:'a',8042:'b'}[self.api]
        if n not in buyers:
            client=a9.Cliente(n);ruc=client.cfg['organizacion']['ruc'];assert ruc.isdigit() and len(ruc)==11
            ids=client.q(f"SELECT id FROM empresas_gestionadas WHERE ruc='{ruc}' AND activo=true AND tipo='PRINCIPAL'").splitlines();assert len(ids)==1,'FIXTURE_BUYER_AMBIGUOUS';buyers[n]=int(ids[0])
        body={**body,'empresa_compradora_id':buyers[n]}
    return original_post(self,route,body)
a9.H.post=post_with_explicit_fixture_buyer
def fiscal_pdf_text(client,response):
    p=client.raiz/'snapshot-pdf-actual.pdf';p.write_bytes(response.body);return subprocess.check_output([a9.PDFTEXT,str(p),'-'],stdin=subprocess.DEVNULL).decode('utf-8','replace')
a9.fiscal_pdf_text=fiscal_pdf_text
old="r.status_code == 503 and r.body[:4] != b'%PDF' and 'Completa' in r.text and 'RHIDROPERU' not in r.text and o['ruc'] not in r.text"
new="r.status_code == 200 and r.body[:4] == b'%PDF' and fiscal_pdf_text(c, r) == txt"
operation=inspect.getsource(a9.operar);assert operation.count(old)==1,'OBSOLETE_ASSERTION_ANCHOR_CHANGED';operation=operation.replace(old,new).replace("f'17e_sin_{campo}_error_controlado_sin_pdf'","f'17e_sin_{campo}_snapshot_pdf_inmutable'");exec(compile(operation,str(Path(a9.__file__)), 'exec'),a9.__dict__)
exec(compile('accion = sys.argv[1]'+source.split('accion = sys.argv[1]',1)[1],str(path),'exec'))
