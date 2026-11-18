"""Operador de la plataforma Ganvexa: organizaciones clientes adicionales en una instalación existente. No es una ruta web.

  provisionar_organizacion.py crear  --config cliente.json [--clave-archivo F] --expected-db D --expected-host H --expected-port P --expected-server S
  provisionar_organizacion.py estado --organizacion CODIGO --activa si|no --motivo TEXTO (misma verificación de identidad)
  provisionar_organizacion.py listar (misma verificación de identidad)

KARDEX_INSTALL_DATABASE_URL apunta a la base de la instalación (superusuario, como el instalador). Cada organización es un tenant aislado:
roles canónicos con la matriz aprobada, empresa inicial (RUC y razón social), almacenes/obras/módulos de su archivo y un administrador
completo (bootstrap_admin) cuya contraseña temporal debe cambiar en su primer ingreso. Ningún usuario de la aplicación puede crear
organizaciones. Rechaza códigos o RUC ya usados por otra organización y nunca toma una cuenta existente.
Los secretos no van en argumentos ni en la salida: la contraseña se pide por terminal o se lee de --clave-archivo (se borra al leerla).
"""
import argparse, getpass, json, os, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from sqlalchemy import create_engine, text


def _identidad(conn, a):
    from migrations.installation_mode import database_identity
    if tuple(database_identity(conn)[:4]) != (a.expected_db, a.expected_host, a.expected_port, a.expected_server):
        raise SystemExit('IDENTIDAD_DE_BASE_DISTINTA: no se toca una base distinta de la indicada')


def _clave(a):
    if a.clave_archivo:
        ruta = Path(a.clave_archivo); clave = ruta.read_text(encoding='utf-8').strip(); ruta.unlink()
    else:
        if not sys.stdin.isatty():
            raise SystemExit('USE_UNA_TERMINAL_O_--clave-archivo')
        clave = getpass.getpass('Contraseña temporal del administrador: ')
    if not 8 <= len(clave) <= 128:
        raise SystemExit('CLAVE_FUERA_DE_POLITICA')
    return clave


def crear(conn, a):
    from instalar_cliente import configurar, validar
    from install_clean import bootstrap_admin
    from app.services.almacen_operativo import sincronizar_lectura_stock
    c = json.loads(Path(a.config).read_text(encoding='utf-8')); validar(c)
    o, admin = c['organizacion'], c['administrador']
    codigo = o['codigo'].strip().upper()
    if conn.execute(text('SELECT EXISTS(SELECT 1 FROM tenants WHERE codigo=:c)'), {'c': codigo}).scalar_one():
        raise SystemExit(f'ORGANIZACION_YA_EXISTE {codigo}: no se modifica una organización existente')
    if conn.execute(text('SELECT EXISTS(SELECT 1 FROM empresas_gestionadas WHERE ruc=:r)'), {'r': o['ruc']}).scalar_one():
        raise SystemExit('RUC_YA_REGISTRADO en otra organización de esta instalación')
    if conn.execute(text('SELECT EXISTS(SELECT 1 FROM usuarios WHERE username=:u)'), {'u': admin['usuario'].strip().lower()}).scalar_one():
        raise SystemExit('USUARIO_ADMIN_YA_EXISTE: elige otro nombre de usuario (son únicos en la instalación)')
    r = bootstrap_admin(conn, codigo=codigo, nombre_organizacion=o['nombre'], username=admin['usuario'], nombre=admin.get('nombre') or admin['usuario'],
                        password=_clave(a), permitir_otras_organizaciones=True)
    empresa = configurar(conn, c, admin_id=r['admin_id'], tenant_id=r['tenant_id'])
    sincronizar_lectura_stock(conn, r['tenant_id'])
    conn.execute(text('UPDATE usuarios SET debe_cambiar_clave=TRUE WHERE id=:u'), {'u': r['admin_id']})
    # Fuera de una solicitud no hay contexto de sesión: el registro del operador va directo, como el de bootstrap_admin.
    conn.execute(text('''INSERT INTO auditoria(tenant_id,usuario_id,accion,entidad,entidad_id,detalle)
        VALUES(:t,NULL,'ALTA_ORGANIZACION_PLATAFORMA','TENANT',:t,:d)'''),
                 {'t': r['tenant_id'], 'd': json.dumps(dict(operador=a.operador, empresa_id=empresa, ruc=o['ruc'], modulos=sorted(c.get('modulos') or [])), ensure_ascii=False)})
    return dict(ORGANIZACION='CREADA', codigo=codigo, tenant_id=r['tenant_id'], empresa_id=empresa, administrador=admin['usuario'],
                cambio_de_clave_en_primer_ingreso=True)


def estado(conn, a):
    activa = {'si': True, 'no': False}[a.activa]
    fila = conn.execute(text('SELECT id, activo FROM tenants WHERE codigo=:c FOR UPDATE'), {'c': a.organizacion.strip().upper()}).one_or_none()
    if fila is None:
        raise SystemExit('ORGANIZACION_NO_ENCONTRADA')
    if fila.activo != activa:
        conn.execute(text('UPDATE tenants SET activo=:a WHERE id=:t'), {'a': activa, 't': fila.id})
        conn.execute(text('''INSERT INTO auditoria(tenant_id,usuario_id,accion,entidad,entidad_id,detalle)
            VALUES(:t,NULL,:acc,'TENANT',:t,:d)'''), {'t': fila.id, 'acc': 'ACTIVAR_ORGANIZACION' if activa else 'SUSPENDER_ORGANIZACION',
                                                      'd': json.dumps(dict(operador=a.operador, motivo=a.motivo), ensure_ascii=False)})
    return dict(ORGANIZACION=a.organizacion.upper(), activa=activa, efecto='Sus usuarios no pueden operar mientras esté suspendida' if not activa else 'Operativa')


def listar(conn, a):
    return [dict(r._mapping) for r in conn.execute(text('''SELECT t.codigo, t.nombre, t.activo,
        (SELECT count(*) FROM usuarios u WHERE u.tenant_id=t.id) AS usuarios,
        (SELECT string_agg(e.ruc, ',' ORDER BY e.id) FROM empresas_gestionadas e WHERE e.tenant_id=t.id) AS rucs
        FROM tenants t ORDER BY t.id'''))]


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('accion', choices=('crear', 'estado', 'listar'))
    p.add_argument('--config'); p.add_argument('--clave-archivo'); p.add_argument('--organizacion'); p.add_argument('--activa', choices=('si', 'no'))
    p.add_argument('--motivo', default=''); p.add_argument('--operador', default='operador-plataforma-ganvexa')
    p.add_argument('--expected-db', required=True); p.add_argument('--expected-host', required=True, choices=('127.0.0.1', '::1'))
    p.add_argument('--expected-port', required=True, type=int); p.add_argument('--expected-server', required=True)
    a = p.parse_args(argv)
    if a.accion == 'crear' and not a.config:
        p.error('crear exige --config')
    if a.accion == 'estado' and not (a.organizacion and a.activa and a.motivo.strip()):
        p.error('estado exige --organizacion, --activa y --motivo')
    os.chdir(Path(__file__).resolve().parents[1])
    engine = create_engine(os.environ['KARDEX_INSTALL_DATABASE_URL'])
    try:
        with engine.begin() as conn:
            _identidad(conn, a)
            resultado = {'crear': crear, 'estado': estado, 'listar': listar}[a.accion](conn, a)
    finally:
        engine.dispose()
    print(json.dumps(resultado, ensure_ascii=False, default=str))


if __name__ == '__main__':
    main()
