"""Instalación reproducible de un cliente: una organización, una base PostgreSQL propia y un directorio propio de secretos.
Mismo código fuente para todos; lo que cambia es este archivo de configuración. Nunca recibe secretos por argumentos o entorno.

python scripts/instalar_cliente.py --config cliente.json --expected-db D --expected-host 127.0.0.1 --expected-port P --expected-server S
KARDEX_INSTALL_DATABASE_URL apunta a la base vacía. La contraseña inicial se pide en terminal, o se lee de --clave-archivo en ensayos.
Se detiene antes de tocar una base no vacía: no actualiza instalaciones existentes.
"""
import argparse, getpass, json, os, secrets, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from sqlalchemy import create_engine, text

MODULOS_VALIDOS = {'gre', 'adjuntos', 'inventario_fisico', 'hse', 'portal_proveedores'}
ROLES_VALIDOS = {'PRINCIPAL', 'EPP', 'BOTIQUIN', 'KIT', 'HSE_GENERAL'}


def validar(c):
    from app.services.gre_catalogos import ruc_valido
    o = c.get('organizacion') or {}
    for k in ('codigo', 'nombre', 'razon_social', 'ruc', 'domicilio_fiscal', 'direccion_documentos'):
        if not isinstance(o.get(k), str) or not o[k].strip():
            raise SystemExit(f'CONFIG_FALTA_organizacion.{k}')
    if not ruc_valido(o['ruc']):
        raise SystemExit('CONFIG_RUC_INVALIDO')
    if not (c.get('administrador') or {}).get('usuario'):
        raise SystemExit('CONFIG_FALTA_administrador.usuario')
    almacenes = c.get('almacenes') or []
    roles = [a.get('rol_operativo') for a in almacenes if a.get('rol_operativo')]
    if 'PRINCIPAL' not in roles or len(roles) != len(set(roles)) or set(roles) - ROLES_VALIDOS:
        raise SystemExit('CONFIG_ALMACENES_SIN_PRINCIPAL_O_CON_ROL_REPETIDO')
    for area in c.get('areas_requerimiento') or []:
        if area.get('catalogo') not in ('TODOS_ACTIVOS', 'RESTRINGIDO'):
            raise SystemExit('CONFIG_AREA_SIN_CATALOGO_EXPLICITO: elige TODOS_ACTIVOS o RESTRINGIDO')
    extra = set(c.get('modulos') or []) - MODULOS_VALIDOS
    if extra:
        raise SystemExit('CONFIG_MODULO_DESCONOCIDO: ' + ', '.join(sorted(extra)))
    if 'hse' in (c.get('modulos') or []) and 'EPP' not in roles:
        raise SystemExit('CONFIG_HSE_REQUIERE_INVENTARIO_EPP')


def configurar(conn, c, *, admin_id, tenant_id):
    from app.services.almacen_operativo import valor_sin_funcion
    from app.services.modulos_organizacion import cambiar_modulo
    o = c['organizacion']; x = lambda q, **k: conn.execute(text(q), k)
    empresa = x("""INSERT INTO empresas_gestionadas(tenant_id,nombre,codigo,tipo,ruc,razon_social,domicilio_fiscal,direccion_documentos,activo)
        VALUES(:t,:n,:c,'PRINCIPAL',:r,:rs,:d,:dd,TRUE) RETURNING id""", t=tenant_id, n=o['nombre'], c=o['codigo'], r=o['ruc'], rs=o['razon_social'], d=o['domicilio_fiscal'], dd=o['direccion_documentos']).scalar_one()
    for a in c['almacenes']:
        x("""INSERT INTO almacenes(tenant_id,codigo,nombre,direccion,ubigeo,rol_operativo,activo) VALUES(:t,:c,:n,:d,:u,:ro,TRUE)""", t=tenant_id, c=a['codigo'], n=a['nombre'], d=a.get('direccion'), u=a.get('ubigeo'), ro=a.get('rol_operativo') or valor_sin_funcion(a['codigo']))
    for p in c.get('proyectos') or []:
        x("""INSERT INTO proyectos(tenant_id,empresa_id,nombre,estado,tipo,direccion,ubigeo) VALUES(:t,:e,:n,'ACTIVO','PROYECTO',:d,:u)""", t=tenant_id, e=empresa, n=p['nombre'], d=p.get('direccion'), u=p.get('ubigeo'))
    for area in c.get('areas_requerimiento') or []:
        aid = x("INSERT INTO areas_requerimiento(tenant_id,codigo,nombre,habilitada) VALUES(:t,:c,:n,TRUE) RETURNING id", t=tenant_id, c=area['codigo'], n=area['nombre']).scalar_one()
        for codigo in area['almacenes']:
            x("INSERT INTO areas_requerimiento_almacenes(area_requerimiento_id,almacen_id,activo,catalogo_abierto) SELECT :a,id,TRUE,:abierto FROM almacenes WHERE tenant_id=:t AND codigo=:c", a=aid, t=tenant_id, c=codigo, abierto=area['catalogo'] == 'TODOS_ACTIVOS')
    x("""INSERT INTO tenant_modulos(tenant_id,modulo_id,habilitado) SELECT :t,id,TRUE FROM modulos WHERE codigo='modulos_separados'
        ON CONFLICT (tenant_id,modulo_id) DO NOTHING""", t=tenant_id)
    for m in c.get('modulos') or []:
        cambiar_modulo(conn, tenant_id=tenant_id, codigo=m, habilitado=True, operador=c.get('operador', 'instalador'), motivo='Módulo contratado al instalar')
    return empresa


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--config', required=True); p.add_argument('--expected-db', required=True); p.add_argument('--expected-host', required=True, choices=('127.0.0.1', '::1')); p.add_argument('--expected-port', required=True, type=int); p.add_argument('--expected-server', required=True)
    p.add_argument('--clave-archivo', help='Solo ensayos: archivo con la contraseña temporal; se borra al leerlo.'); p.add_argument('--secretos-dir', required=True)
    a = p.parse_args(); c = json.loads(Path(a.config).read_text(encoding='utf-8')); validar(c)
    os.chdir(Path(__file__).resolve().parents[1])
    from install_clean import bootstrap_admin, install
    from migrations.installation_mode import database_identity
    o = c['organizacion']; admin = c['administrador']
    if a.clave_archivo:
        ruta = Path(a.clave_archivo); clave = ruta.read_text(encoding='utf-8').strip(); ruta.unlink()
    else:
        if not sys.stdin.isatty():
            raise SystemExit('USE_UNA_TERMINAL_O_--clave-archivo')
        clave = getpass.getpass('Contraseña temporal del administrador: ')
    if not 8 <= len(clave) <= 128:
        raise SystemExit('CLAVE_FUERA_DE_POLITICA')
    # Directorio propio por cliente: su clave maestra nunca se copia ni se imprime.
    sec = Path(a.secretos_dir)
    if sec.exists() and any(sec.iterdir()):
        raise SystemExit('SECRETOS_DIR_NO_VACIO')
    engine = create_engine(os.environ['KARDEX_INSTALL_DATABASE_URL'])
    try:
        with engine.begin() as conn:
            head = install(conn, expected_database=a.expected_db, expected_host=a.expected_host, expected_port=a.expected_port, expected_server=a.expected_server)
        with engine.begin() as conn:
            if database_identity(conn)[:4] != (a.expected_db, a.expected_host, a.expected_port, a.expected_server):
                raise SystemExit('IDENTIDAD_DE_BASE_DISTINTA')
            r = bootstrap_admin(conn, codigo=o['codigo'], nombre_organizacion=o['nombre'], username=admin['usuario'], nombre=admin.get('nombre') or admin['usuario'], password=clave)
            empresa = configurar(conn, c, admin_id=r['admin_id'], tenant_id=r['tenant_id'])
            from app.services.almacen_operativo import sincronizar_lectura_stock
            sincronizar_lectura_stock(conn, r['tenant_id'])
    finally:
        engine.dispose()
    sec.mkdir(parents=True, exist_ok=True); (sec / 'clave_maestra.bin').write_bytes(secrets.token_bytes(32))
    print(json.dumps(dict(INSTALACION='PASS', head=head, organizacion=o['codigo'], tenant_id=r['tenant_id'], empresa_id=empresa, modulos=sorted(c.get('modulos') or [])), ensure_ascii=False))


if __name__ == '__main__':
    main()
