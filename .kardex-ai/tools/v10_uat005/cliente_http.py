"""DEV_UAT005: cliente HTTP mínimo para la API de esta instancia desechable (contraseñas por DPAPI, nunca impresas)."""
import json, urllib.error, urllib.request
from uat import API, leer


class Resp:
    def __init__(self, s, b, h=None): self.status_code, self.body, self.headers = s, b, h or {}
    @property
    def text(self): return self.body.decode('utf-8', 'replace')
    def json(self): return json.loads(self.body)


class H:
    def __init__(self, token=None): self.token = token
    def crudo(self, m, ruta, datos=None, tipo='application/json'):
        q = urllib.request.Request(f'http://127.0.0.1:{API}{ruta}', data=datos, method=m, headers={'Content-Type': tipo, **({'Authorization': 'Bearer ' + self.token} if self.token else {})})
        try:
            with urllib.request.urlopen(q, timeout=120) as x: return Resp(x.status, x.read(), dict(x.headers))
        except urllib.error.HTTPError as e: return Resp(e.code, e.read(), dict(e.headers))
    def get(self, r): return self.crudo('GET', r)
    def post(self, r, c=None): return self.crudo('POST', r, json.dumps(c if c is not None else {}).encode())
    def put(self, r, c=None): return self.crudo('PUT', r, json.dumps(c).encode())


def entrar(u):
    r = H().post('/api/auth/login', dict(username=u, password=leer(u))); assert r.status_code == 200, (u, r.status_code); return H(r.json()['access_token'])


def lista(x): return x if isinstance(x, list) else x.get('items', [])
