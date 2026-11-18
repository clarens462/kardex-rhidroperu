"""Explicit PostgreSQL empty installer. Never reads the ERP URL as destination."""
import argparse
import json
import os
import re
from pathlib import Path
import sys

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))

from sqlalchemy import create_engine, select, text
from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory
from migrations.installation_mode import verified_clean_installation


TENANT_CODE_PATTERN = re.compile(r'^[A-Z][A-Z0-9_]{1,49}$')
# Initial administrator's personal grants: the approved principal-ADMIN mirror already applied to pilot accounts
# (diagnostics/kardex-pilot-release-v2/pilot_grants.py). The capabilities the role matrix leaves out on purpose
# (M06 warehouses, E2-C1 role definitions, GRE, transport, units, onboarding, tenant profile) are scoped to this
# installation's only tenant; company administration stays GLOBAL as on the principal. Stock remains per warehouse.
ADMIN_TENANT_SCOPED = ('almacenes.crear','almacenes.editar','almacenes.estado.editar','almacenes.ver','gre.preparar','gre.ver',
                       'transporte.gestionar','transporte.ver','roles.ver','roles.crear','roles.editar',
                       'catalogos.unidades.gestionar','onboarding.ver','tenant.perfil.editar',
                       'areas.gestionar')  # UAT-010: gestionar áreas, como hoy almacenes.editar (nunca concedido al rol)
# UAT-010: areas.ver se agrega al rol ADMIN (hoy ve las áreas por usuarios.crear). La matriz aprobada del bootstrap no se toca.
ROLE_PERMISSION_PAIRS_UAT010 = (('ADMIN', 'areas.ver'),)
ADMIN_GLOBAL = ('empresas.crear','empresas.editar','empresas.estado.editar')


def provision_installation(conn, *, codigo, nombre, permitir_otras_organizaciones=False):
    """One client organization per isolated installation, from the approved CORE bootstrap.

    Creates (or verifies) the tenant, its core areas and the canonical system roles with exactly their approved
    matrix (GLOBAL role grants, as the bootstrap defines them). Refuses a second organization in the same database, except for
    the platform operator's provisioning (scripts/provisionar_organizacion.py), which passes permitir_otras_organizaciones=True.
    No business catalogue, account or data is created here.
    """
    from sqlalchemy.orm import Session
    from app.models.authorization import Tenant, AreaOrganizacional, Rol, TenantModulo
    from scripts.bootstrap_authorization_rhidroperu_core_v1 import ROLE_PERMISSION_PAIRS as BOOTSTRAP_PAIRS, CANONICAL_ROLES, CORE_AREAS
    ROLE_PERMISSION_PAIRS = BOOTSTRAP_PAIRS + ROLE_PERMISSION_PAIRS_UAT010
    codigo = (codigo or '').strip().upper(); nombre = (nombre or '').strip()
    if not TENANT_CODE_PATTERN.fullmatch(codigo) or not 2 <= len(nombre) <= 150:
        raise RuntimeError('Organization code (A-Z, 0-9, _) and name (2-150 characters) are required')
    if conn.exec_driver_sql('SELECT version_num FROM alembic_version').scalar_one() != ScriptDirectory.from_config(Config(str(BACKEND / 'alembic.ini'))).get_current_head():
        raise RuntimeError('Provisioning requires the validated head')
    if not permitir_otras_organizaciones and conn.execute(text('SELECT EXISTS(SELECT 1 FROM tenants WHERE codigo <> :c)'), {'c': codigo}).scalar_one():
        raise RuntimeError('This installation already belongs to another organization')
    with Session(bind=conn) as db:
        tenant = db.scalar(select(Tenant).where(Tenant.codigo==codigo))
        if tenant is None:
            tenant = Tenant(codigo=codigo,nombre=nombre,activo=True)
            db.add(tenant); db.flush()
        if not tenant.activo:
            raise RuntimeError('Tenant inactive')
        areas = {}
        for area_code, area_name in CORE_AREAS:
            area = db.scalar(select(AreaOrganizacional).where(
                AreaOrganizacional.tenant_id==tenant.id, AreaOrganizacional.codigo==area_code))
            if area is None:
                area = AreaOrganizacional(tenant_id=tenant.id,codigo=area_code,nombre=area_name,activo=True)
                db.add(area); db.flush()
            if not area.activo:
                raise RuntimeError('Existing administrative context is incompatible')
            areas[area_code] = area.id
        roles = {}
        for role_code in CANONICAL_ROLES:
            role = db.scalar(select(Rol).where(Rol.tenant_id==tenant.id,Rol.codigo==role_code))
            if role is None:
                role = Rol(tenant_id=tenant.id,codigo=role_code,nombre=role_code,es_sistema=True,activo=True)
                db.add(role); db.flush()
            if not role.activo or not role.es_sistema:
                raise RuntimeError('Existing administrative context is incompatible')
            roles[role_code] = role.id
        module = conn.exec_driver_sql("SELECT id FROM modulos WHERE codigo='warehouse' AND activo").scalar_one()
        enabled=db.get(TenantModulo,(tenant.id,module))
        if enabled is None:
            db.add(TenantModulo(tenant_id=tenant.id,modulo_id=module,habilitado=True))
        elif not enabled.habilitado:
            raise RuntimeError('Existing module is disabled')
        db.flush()
        grants = {}
        for role_code, role_id in roles.items():
            for code in sorted(code for r,code in ROLE_PERMISSION_PAIRS if r==role_code):
                conn.execute(text("""INSERT INTO asignaciones_permiso(permiso_id,rol_id,scope_mode,activo)
                    SELECT id,:role,'GLOBAL',TRUE FROM permisos WHERE codigo=:code AND activo
                    ON CONFLICT (rol_id,permiso_id) WHERE rol_id IS NOT NULL DO NOTHING"""),
                    {'role':role_id,'code':code})
            actual = conn.execute(text("""SELECT p.codigo,a.scope_mode,a.activo,a.usuario_id
                FROM asignaciones_permiso a JOIN permisos p ON p.id=a.permiso_id
                WHERE a.rol_id=:role"""),{'role':role_id}).all()
            expected = {(code,'GLOBAL',True,None) for r,code in ROLE_PERMISSION_PAIRS if r==role_code}
            if set(map(tuple,actual)) != expected:
                raise RuntimeError(f'{role_code} matrix differs from the approved bootstrap')
            grants[role_code] = len(expected)
        return {'tenant_id':tenant.id,'tenant_codigo':codigo,'area_id':areas['ADMINISTRACION'],'areas':areas,
                'role_id':roles['ADMIN'],'roles':roles,'grants':grants}


def provision_rhidroperu(conn):
    """Compatibility entry point for the existing RHIDROPERU installation."""
    resultado = provision_installation(conn, codigo='RHIDROPERU', nombre='RHIDROPERU')
    conn.execute(text("""INSERT INTO tenant_modulos(tenant_id,modulo_id,habilitado) SELECT :t,id,TRUE FROM modulos WHERE codigo='operacion_historica'
        ON CONFLICT (tenant_id,modulo_id) DO NOTHING"""), {'t': resultado['tenant_id']})
    return resultado


def grant_initial_admin(conn, *, user_id, tenant_id):
    """Approved personal grants of the initial administrator; idempotent. Returns the capabilities added now."""
    added = []
    plan = [(c,'RESTRICTED',('tenant',str(tenant_id))) for c in ADMIN_TENANT_SCOPED] + [(c,'GLOBAL',None) for c in ADMIN_GLOBAL]
    for code, mode, scope in plan:
        permission = conn.execute(text('SELECT id FROM permisos WHERE codigo=:c AND activo'),{'c':code}).scalar_one()
        grant = conn.execute(text('SELECT id,scope_mode FROM asignaciones_permiso WHERE usuario_id=:u AND permiso_id=:p AND activo'),
                             {'u':user_id,'p':permission}).one_or_none()
        if grant is None:
            grant = conn.execute(text("""INSERT INTO asignaciones_permiso(usuario_id,permiso_id,scope_mode,activo)
                VALUES(:u,:p,:m,TRUE) RETURNING id,scope_mode"""),{'u':user_id,'p':permission,'m':mode}).one()
            added.append(code)
        if grant[1] != mode:
            raise RuntimeError('Existing administrator grant has an unexpected scope: '+code)
        if scope and not conn.execute(text("""SELECT count(*) FROM alcances_permiso WHERE asignacion_permiso_id=:a
                AND tipo_recurso=:t AND recurso_clave=:k"""),{'a':grant[0],'t':scope[0],'k':scope[1]}).scalar_one():
            conn.execute(text("""INSERT INTO alcances_permiso(asignacion_permiso_id,permiso_id,tipo_recurso,recurso_clave)
                VALUES(:a,:p,:t,:k)"""),{'a':grant[0],'p':permission,'t':scope[0],'k':scope[1]})
    return added


def bootstrap_admin(conn, *, codigo, nombre_organizacion, username, nombre, password, permitir_otras_organizaciones=False):
    """Organization + roles, initial ADMIN account, its approved grants and one audit record. Idempotent.

    The password only reaches the existing hashing path; it is never logged or returned.
    """
    from sqlalchemy.orm import Session
    from scripts.crear_admin import crear_admin_en_tenant
    from app.services.auth import autenticar_usuario
    from app.models.auditoria import Auditoria
    context = provision_installation(conn, codigo=codigo, nombre=nombre_organizacion, permitir_otras_organizaciones=permitir_otras_organizaciones)
    created = False
    with Session(bind=conn) as db:
        existing=db.execute(text('SELECT tenant_id,rol_id FROM usuarios WHERE username=:u'),{'u':username}).one_or_none()
        if existing is None:
            crear_admin_en_tenant(db,username=username,nombre=nombre,email=None,password=password,
                                  tenant_codigo=context['tenant_codigo'],area_codigo='ADMINISTRACION')
            db.flush(); created = True
        elif tuple(existing)!=(context['tenant_id'],context['role_id']):
            raise RuntimeError('Existing account is not the local tenant ADMIN')
        user=autenticar_usuario(db,username,password)
        if user.rol!='ADMIN' or user.tenant_id!=context['tenant_id']:
            raise RuntimeError('Unexpected authenticated identity')
        added = grant_initial_admin(conn, user_id=user.id, tenant_id=context['tenant_id'])
        if created or added:
            db.add(Auditoria(tenant_id=context['tenant_id'],usuario_id=user.id,accion='INSTALACION_INICIAL',entidad='TENANT',
                             entidad_id=context['tenant_id'],detalle=json.dumps({'roles':sorted(context['roles']),
                             'admin_creado':created,'capacidades_admin':sorted(added)},ensure_ascii=False)))
        db.flush()
        return dict(context, admin_id=user.id, admin_created=created, admin_grants_added=added)


def initialize_admin(conn, *, codigo, nombre_organizacion):
    """User-owned terminal only; never accept passwords in argv/environment/logs."""
    if not sys.stdin.isatty():
        raise RuntimeError('Run --initialize-admin in an interactive local terminal')
    import getpass
    import warnings
    username=input('Username [admin]: ').strip().lower() or 'admin'
    nombre=input(f'Nombre [Administrador {nombre_organizacion}]: ').strip() or f'Administrador {nombre_organizacion}'
    with warnings.catch_warnings():
        warnings.simplefilter('error',getpass.GetPassWarning)
        password=getpass.getpass('Contraseña temporal: ')
        confirm=getpass.getpass('Confirmar contraseña: ')
    try:
        if password != confirm or not 8 <= len(password) <= 128:
            raise RuntimeError('Password confirmation or existing length policy failed')
        bootstrap_admin(conn,codigo=codigo,nombre_organizacion=nombre_organizacion,username=username,nombre=nombre,password=password)
        print('ADMIN authentication = PASS; change temporary password before publication')
    except Exception:
        # Pydantic errors may include input values. Never print exception details here.
        raise RuntimeError('ADMIN initialization failed; transaction rolled back') from None
    finally:
        password=confirm=None


CATALOGUE_BY_HEAD = {'d9a4fb62c837': 131, 'e0b5ac73d948': 131, 'f1c6bd84ea59': 131,
                     '4c80a02b1f01': 132, '5d91a04c2f12': 132, '6e72b910a304': 132, '7f83ca21b405': 132,
                     '8a94db32c516': 132, '9ba5ec43d627': 132, 'a0c6fd54e738': 135,
                     'ad84c3e1b26f': 135, 'c3f1a7d9e2b4': 139,
                     'd4a8e2f6b019': 139, 'a1d5e7f90b32': 139,
                     # GRE merge head and the GRE official persistence successor add no permission.
                     'c8f4e2a6d1b3': 139, 'd0e5f1a2026': 139, 'e1f2a3b4c5d6': 139, 'f2a3b4c5d6e7': 139, 'a3b4c5d6e7f8': 139, 'b4c5d6e7f8a9': 139, 'c6d7e8f9a0b1': 139, 'd7e8f9a0b1c2': 139, 'e8f9a0b1c2d3': 139, 'f9a0b1c2d3e4': 139, 'a0b1c2d3e4f5': 139,
                     'b5c6d7e8f9a0': 139,  # UAT-004 (GRE simulada): two tables and one column, no permission rows
                     'b6c7d8e9f0a1': 139,  # UAT-005 (autocompletado GRE): three nullable master columns, no permission rows
                     'b8c9d0e1f2a3': 139,  # UAT-007 (aprobación interna configurable): policy table without rows, no permission rows
                     'b9d0e1f2a3b4': 139,  # UAT-008 (condición fiscal del destino): two nullable project columns, no permission rows
                     'c0d1e2f3a4b5': 141,  # UAT-010 (áreas de la empresa): nullable columns + areas.ver / areas.gestionar
                     'd1e2f3a4b5c6': 142,  # UAT-010B (alcance de requerimientos): one false-by-default column + requerimientos.crear_otras_areas, never granted
                     'e2f3a4b5c6d7': 142,  # Organizaciones autónomas: columnas de sesión y contraseña en usuarios, sin permisos nuevos
                     'f3a4b5c6d7e8': 142}  # Release Cloud DEMO: vencimiento y uso único de la contraseña temporal, sin permisos nuevos
# Role per Alembic stage (the rehearsed pilot procedure): GRE ownership revisions need the GRE roles pre-step and a
# superuser; everything else is owned by kardex_app. The connection must be a superuser session.
STAGES = (('kardex_app', 'f6b2a0c1d2e3'), ('superuser', 'b9c4d2e5f6a7'), ('kardex_app', 'c8f4e2a6d1b3'),
          ('superuser', 'd0e5f1a2026'), ('superuser', 'e1f2a3b4c5d6'), ('kardex_app', 'a3b4c5d6e7f8'), ('superuser', 'heads'))


def staged_upgrade(conn, config):
    for role, revision in STAGES:
        conn.exec_driver_sql('SET ROLE kardex_app' if role == 'kardex_app' else 'RESET ROLE')
        command.upgrade(config, revision)
    conn.exec_driver_sql('RESET ROLE')


def install(conn, *, expected_database, expected_host, expected_port, expected_server):
    config = Config(str(BACKEND/'alembic.ini'))
    config.set_main_option('script_location', str(BACKEND/'migrations'))
    with verified_clean_installation(conn, expected_database=expected_database,
            expected_host=expected_host, expected_port=expected_port,
            expected_server=expected_server) as proof:
        config.attributes.update(connection=conn, verified_empty_installation=proof)
        staged_upgrade(conn, config)
        head = ScriptDirectory.from_config(config).get_current_head()
        if conn.exec_driver_sql('SELECT version_num FROM alembic_version').scalar_one() != head:
            raise RuntimeError('Installation did not reach the official head')
        for table in ('tenants','roles','usuarios','asignaciones_permiso','almacenes',
                      'areas_requerimiento','stock_almacen','movimientos','requerimientos',
                      'cotizaciones','ordenes_compra','unidades_medida_tenant','onboarding_inventario'):
            if conn.exec_driver_sql('SELECT count(*) FROM '+table).scalar_one():
                raise RuntimeError('Unexpected business seed: '+table)
        # Catalogue size per supported head, as produced by the migrations themselves (verified step by step in
        # global-validation-recovery-v1/DB_EXPERIMENTS.json). 4c80a02b1f01 adds tenant.perfil.editar; E2-C1 adds
        # roles.ver/crear/editar. An unlisted head is not guessed: review it before installing.
        expected_permissions = CATALOGUE_BY_HEAD.get(head)
        if expected_permissions is None or conn.exec_driver_sql('SELECT count(DISTINCT codigo) FROM permisos').scalar_one() != expected_permissions:
            raise RuntimeError('Review permission catalogue version')
        if conn.exec_driver_sql("SELECT count(*) FROM permisos WHERE codigo IN ('almacenes.ver','almacenes.crear','almacenes.editar','almacenes.estado.editar')").scalar_one() != 4:
            raise RuntimeError('M06 warehouse capability catalogue is incomplete')
        return head


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--expected-db', required=True)
    parser.add_argument('--expected-host', required=True, choices=('127.0.0.1','::1'))
    parser.add_argument('--expected-port', required=True, type=int)
    parser.add_argument('--expected-server', required=True)
    parser.add_argument('--initialize-admin', action='store_true',
                        help='Provision the organization, its system roles and the initial ADMIN after head; hidden interactive password')
    parser.add_argument('--organization-code', help='Client organization code for this isolated installation (A-Z, 0-9, _)')
    parser.add_argument('--organization-name', help='Client organization display name')
    args = parser.parse_args()
    if args.initialize_admin and not (args.organization_code and args.organization_name):
        parser.error('--initialize-admin requires --organization-code and --organization-name')
    os.chdir(BACKEND)
    engine = create_engine(os.environ['KARDEX_INSTALL_DATABASE_URL'])
    try:
        with engine.begin() as conn:
            if args.initialize_admin:
                from migrations.installation_mode import database_identity
                if database_identity(conn)[:4] != (args.expected_db,args.expected_host,
                        args.expected_port,args.expected_server):
                    raise RuntimeError('Provisioning destination identity mismatch')
                initialize_admin(conn, codigo=args.organization_code, nombre_organizacion=args.organization_name)
            else:
                head = install(conn, expected_database=args.expected_db,
                    expected_host=args.expected_host, expected_port=args.expected_port,
                    expected_server=args.expected_server)
        print('ADMIN_INIT = PASS' if args.initialize_admin else 'CLEAN_INSTALL = PASS; head = '+head)
    finally:
        engine.dispose()


if __name__ == '__main__':
    main()
