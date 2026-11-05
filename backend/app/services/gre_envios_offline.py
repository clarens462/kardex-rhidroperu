"""Durable SQLite outbox for offline tests. Not wired to ERP/PostgreSQL or real SUNAT.

Every state is explicitly simulated. Persist frozen signed bytes before claiming a
send; never automatically resend an uncertain request. Existing GRE/FIFO untouched.
"""
from contextlib import contextmanager
from pathlib import Path
import hashlib,re,sqlite3
from app.services.gre_cliente_offline import ErrorContratoSunat,ErrorHttpSunat
from app.services.gre_cdr_offline import inspeccionar_cdr,ErrorCdr

class ErrorEnvioOffline(ValueError): pass

class RepositorioEnviosOffline:
    def __init__(self,path:Path,*,modo_pruebas=False):
        if modo_pruebas is not True: raise ErrorEnvioOffline('Repositorio exclusivamente offline')
        self._path=str(path)
        with self._db() as c:
            c.executescript('''
              CREATE TABLE IF NOT EXISTS envios (
                id INTEGER PRIMARY KEY, tenant INTEGER NOT NULL,ruc TEXT NOT NULL,nombre TEXT NOT NULL,
                xml BLOB NOT NULL,sha256 TEXT NOT NULL,estado TEXT NOT NULL,ticket TEXT,cdr BLOB,
                UNIQUE(tenant,ruc,nombre),
                CHECK(estado IN ('PREPARADO_SIMULADO','ENVIANDO_SIMULADO','PENDIENTE_SIMULADO',
                  'INCIERTO_SIMULADO','CDR_NO_VERIFICADA_SIMULADA','ERROR_REMOTO_SIMULADO')));
              CREATE TABLE IF NOT EXISTS intentos (
                id INTEGER PRIMARY KEY,envio_id INTEGER NOT NULL REFERENCES envios(id),
                tipo TEXT NOT NULL,resultado TEXT NOT NULL,ticket TEXT,http_status INTEGER);
            ''')
    @contextmanager
    def _db(self):
        c=sqlite3.connect(self._path,timeout=20)
        c.row_factory=sqlite3.Row; c.execute('PRAGMA foreign_keys=ON')
        try:
            c.execute('BEGIN IMMEDIATE')
            yield c
            c.commit()
        except BaseException:
            c.rollback(); raise
        finally: c.close()
    def preparar(self,tenant,ruc,nombre,xml):
        if type(tenant) is not int or tenant<=0 or not re.fullmatch(r'[0-9]{11}-09-T[A-Z0-9]{3}-[1-9][0-9]{0,7}\.xml',nombre) or not nombre.startswith(ruc+'-09-'):
            raise ErrorEnvioOffline('Identidad de envío inválida')
        if not isinstance(xml,bytes) or not 0<len(xml)<=5_000_000: raise ErrorEnvioOffline('XML inválido')
        digest=hashlib.sha256(xml).hexdigest()
        with self._db() as c:
            row=c.execute('SELECT id,sha256 FROM envios WHERE tenant=? AND ruc=? AND nombre=?',(tenant,ruc,nombre)).fetchone()
            if row:
                if row['sha256']!=digest: raise ErrorEnvioOffline('Número ya registrado con otros bytes')
                return row['id']
            return c.execute('INSERT INTO envios(tenant,ruc,nombre,xml,sha256,estado) VALUES(?,?,?,?,?,?)',
                (tenant,ruc,nombre,xml,digest,'PREPARADO_SIMULADO')).lastrowid
    def obtener(self,tenant,envio_id):
        with self._db() as c:
            row=c.execute('SELECT * FROM envios WHERE tenant=? AND id=?',(tenant,envio_id)).fetchone()
            if row is None: raise ErrorEnvioOffline('Envío no encontrado en tenant')
            if hashlib.sha256(row['xml']).hexdigest()!=row['sha256']:
                raise ErrorEnvioOffline('Bytes persistidos alterados; envío bloqueado')
            return dict(row)
    def reclamar(self,tenant,envio_id):
        with self._db() as c:
            n=c.execute("UPDATE envios SET estado='ENVIANDO_SIMULADO' WHERE id=? AND tenant=? AND estado='PREPARADO_SIMULADO'",(envio_id,tenant)).rowcount
            if n: c.execute('INSERT INTO intentos(envio_id,tipo,resultado) VALUES(?,?,?)',(envio_id,'ENVIO','INICIADO_SIMULADO'))
            return bool(n)
    def resultado(self,tenant,envio_id,estado,*,tipo,ticket=None,cdr=None,http_status=None):
        with self._db() as c:
            row=c.execute('SELECT estado,ticket FROM envios WHERE tenant=? AND id=?',(tenant,envio_id)).fetchone()
            if row is None: raise ErrorEnvioOffline('Envío no encontrado')
            expected=('ENVIANDO_SIMULADO',) if tipo=='ENVIO' else ('PENDIENTE_SIMULADO','INCIERTO_SIMULADO')
            if row['estado'] not in expected: raise ErrorEnvioOffline('Transición no permitida')
            if tipo=='CONSULTA' and (not row['ticket'] or ticket!=row['ticket']):
                raise ErrorEnvioOffline('Consulta sin ticket persistido concordante')
            c.execute('UPDATE envios SET estado=?,ticket=COALESCE(?,ticket),cdr=COALESCE(?,cdr) WHERE tenant=? AND id=?',
                (estado,ticket,cdr,tenant,envio_id))
            c.execute('INSERT INTO intentos(envio_id,tipo,resultado,ticket,http_status) VALUES(?,?,?,?,?)',
                (envio_id,tipo,estado,ticket,http_status))
    def intentos(self,tenant,envio_id):
        self.obtener(tenant,envio_id)
        with self._db() as c:
            return [dict(r) for r in c.execute('SELECT * FROM intentos WHERE envio_id=? ORDER BY id',(envio_id,))]

class CoordinadorEnviosOffline:
    def __init__(self,repo,cliente): self.repo=repo; self.cliente=cliente
    def enviar(self,tenant,envio_id):
        row=self.repo.obtener(tenant,envio_id)
        if not self.repo.reclamar(tenant,envio_id): return self.repo.obtener(tenant,envio_id)
        try:
            ticket=self.cliente.enviar(tenant,row['ruc'],row['nombre'],row['xml'])
            self.repo.resultado(tenant,envio_id,'PENDIENTE_SIMULADO',tipo='ENVIO',ticket=ticket.ticket)
        except (TimeoutError,OSError,ErrorContratoSunat,ErrorHttpSunat) as e:
            # A malformed/lost reply cannot establish whether SUNAT received it.
            self.repo.resultado(tenant,envio_id,'INCIERTO_SIMULADO',tipo='ENVIO',http_status=getattr(e,'status',None))
        return self.repo.obtener(tenant,envio_id)
    def reconciliar(self,tenant,envio_id):
        row=self.repo.obtener(tenant,envio_id)
        if row['estado'] not in ('PENDIENTE_SIMULADO','INCIERTO_SIMULADO') or not row['ticket']:
            raise ErrorEnvioOffline('No se reenvía: reconciliación requiere ticket persistido')
        try:
            response=self.cliente.consultar(tenant,row['ruc'],row['ticket'])
            if response.cdr_zip is not None:
                inspeccionar_cdr(response.cdr_zip) # Parse only, never establish SUNAT trust.
                estado='CDR_NO_VERIFICADA_SIMULADA'
            else:
                estado={'98':'PENDIENTE_SIMULADO','99':'ERROR_REMOTO_SIMULADO','0':'INCIERTO_SIMULADO'}[response.codigo]
            self.repo.resultado(tenant,envio_id,estado,tipo='CONSULTA',ticket=row['ticket'],cdr=response.cdr_zip)
        except (TimeoutError,OSError,ErrorContratoSunat,ErrorHttpSunat,ErrorCdr) as e:
            self.repo.resultado(tenant,envio_id,'INCIERTO_SIMULADO',tipo='CONSULTA',ticket=row['ticket'],http_status=getattr(e,'status',None))
        return self.repo.obtener(tenant,envio_id)
