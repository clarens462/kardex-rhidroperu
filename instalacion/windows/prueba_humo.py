"""Prueba de humo de una instalación de Kardex por HTTP (solo lecturas; no crea ni modifica registros, salvo el inicio de sesión
que la auditoría registra). La contraseña se lee de un archivo y nunca se imprime.

  python prueba_humo.py --url http://127.0.0.1:60787 --usuario admin --clave-archivo C:\\ruta\\clave.txt [--salida RESULTADO.json]
  python prueba_humo.py --url ... --credenciales DIR --usuarios admin.a,almacen.a,consulta.a     (un archivo <usuario>.txt por usuario)
"""
from pathlib import Path
import argparse, json, sys, urllib.error, urllib.request

MODULOS = {
    'sesion': ['/api/auth/me'],
    'usuarios_y_roles': ['/api/usuarios', '/api/v2/roles', '/api/usuarios/areas-organizacionales', '/api/configuracion/capacidades'],
    'organizacion': ['/api/empresas-gestionadas', '/api/tenant/perfil', '/api/almacenes', '/api/almacenes/areas-requerimiento', '/api/almacenes/modulos'],
    'inventario': ['/api/stock', '/api/stock/almacenes', '/api/movimientos', '/api/inventarios-fisicos', '/api/reportes/inventario/catalogos'],
    'compras': ['/api/requerimientos', '/api/compras/historial', '/api/compras/catalogos/proveedores', '/api/compras/catalogos/productos',
                '/api/compras/documentacion'],
    'proyectos': ['/api/proyectos'],
    'gre': ['/api/gre/configuracion/empresas', '/api/gre-simulada/capacidad'],
    'administracion': ['/api/auditoria'],
    'integridad': ['/api/integridad'],          # stock, lotes, FIFO y costos coherentes (valorización)
}


def llamar(base, metodo, ruta, token=None, cuerpo=None):
    q = urllib.request.Request(base + ruta, method=metodo, data=json.dumps(cuerpo).encode() if cuerpo is not None else None,
                               headers={'Content-Type': 'application/json', **({'Authorization': 'Bearer ' + token} if token else {})})
    try:
        with urllib.request.urlopen(q, timeout=60) as r:
            b = r.read(); return r.status, (json.loads(b) if b[:1] in b'{[' else None)
    except urllib.error.HTTPError as e:
        b = e.read()
        try:
            return e.code, json.loads(b)
        except ValueError:
            return e.code, None


def tamano(cuerpo):
    if isinstance(cuerpo, list):
        return len(cuerpo)
    if isinstance(cuerpo, dict):
        for k in ('items', 'resultados', 'roles', 'data'):
            if isinstance(cuerpo.get(k), list):
                return len(cuerpo[k])
        return 'objeto'
    return '-'


def entrar(base, usuario, clave):
    s, b = llamar(base, 'POST', '/api/auth/login', cuerpo=dict(username=usuario, password=clave))
    if s != 200:
        return None, s, None
    token = b['access_token']; s2, yo = llamar(base, 'GET', '/api/auth/me', token)
    return token, s2, yo


def main():
    p = argparse.ArgumentParser(); p.add_argument('--url', required=True); p.add_argument('--usuario'); p.add_argument('--clave-archivo')
    p.add_argument('--credenciales'); p.add_argument('--usuarios'); p.add_argument('--salida'); a = p.parse_args()
    base = a.url.rstrip('/'); R = dict(url=base, sesiones={}, modulos={}); fallas = []
    usuarios = [(a.usuario, Path(a.clave_archivo))] if a.usuario else [(u, Path(a.credenciales) / f'{u}.txt') for u in a.usuarios.split(',')]
    for i, (u, archivo) in enumerate(usuarios):
        token, s, yo = entrar(base, u, archivo.read_text(encoding='utf-8').strip())
        R['sesiones'][u] = dict(login=s if token is None else 200, rol=(yo or {}).get('rol'), organizacion=(yo or {}).get('tenant_id'))
        print(f"{'PASS' if token else 'FAIL'} sesion {u}: rol={R['sesiones'][u]['rol']}")
        if not token:
            fallas.append(f'login {u}'); continue
        if i:
            continue                                     # los módulos se recorren con el primer usuario (administrador)
        for modulo, rutas in MODULOS.items():
            for ruta in rutas:
                s, b = llamar(base, 'GET', ruta, token)
                ok = s == 200 and (modulo != 'integridad' or (b or {}).get('estado') == 'OK' and (b or {}).get('total_problemas') == 0)
                R['modulos'][ruta] = dict(modulo=modulo, http=s, registros=tamano(b), **({'integridad': b} if modulo == 'integridad' else {}))
                print(f"{'PASS' if ok else 'FAIL'} {modulo:22} {ruta:45} http={s} registros={tamano(b)}")
                if not ok:
                    fallas.append(ruta)
    R['resultado'] = 'PASS' if not fallas else 'FAIL'; R['fallas'] = fallas
    if a.salida:
        Path(a.salida).write_text(json.dumps(R, indent=1, ensure_ascii=False), encoding='utf-8')
    print('RESULTADO', R['resultado'], fallas)
    sys.exit(0 if not fallas else 1)


if __name__ == '__main__':
    main()
