"""Operador: otorga o revoca la habilitación de salidas con GRE externa de UNA empresa emisora. No es una bandera de configuración.

Otorgar exige la evidencia del representante legal o delegado facultado (PDF/imagen), los usuarios responsables que aprobarán cada salida,
una vigencia acotada y el operador que actúa. Se firma con JWT_SECRET_KEY y queda ligada al clúster y a la base: copiada a otro entorno o
alterada deja de valer. El modo REAL no se puede otorgar en esta versión; el modo ENSAYO solo en una instancia sintética con recibo válido.
Revocar solo reduce permisos y no se puede deshacer.

DATABASE_URL=... JWT_SECRET_KEY=... KARDEX_STORAGE_ROOT=... python scripts/habilitacion_gre_externa.py otorgar --organizacion ORG --ruc RUC \\
    --modo ENSAYO --representante-nombre ... --representante-documento ... --representante-cargo ... --facultad poder.pdf \\
    --responsable usuario1 [--responsable usuario2] --vigente-hasta AAAA-MM-DD --operador "Nombre del operador"
python scripts/habilitacion_gre_externa.py revocar --id N --operador "..." --motivo "..."
"""
import argparse, hashlib, json, os, sys, uuid
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from sqlalchemy import create_engine, select, text
from sqlalchemy.orm import Session

from app.core.storage import storage_root
from app.models.empresa_gestionada import EmpresaGestionada
from app.models.gre_externa import GreExternaHabilitacion
from app.models.usuario import Usuario
from app.services import gre_externa_documentos as documentos
from app.services.gre_externa_habilitacion import MODO_REAL_HABILITABLE, firmar, identidad_entorno
from app.services.instancia_ensayo import motivo_rechazo

VIGENCIA_MAXIMA = timedelta(days=366)


def _auditar(db, tenant_id, accion, entidad_id, detalle):
    db.execute(text("INSERT INTO auditoria(tenant_id,usuario_id,accion,entidad,entidad_id,detalle,fecha_hora) VALUES (:t,NULL,:a,'GRE_EXTERNA_HABILITACION',:e,:d,now())"),
               dict(t=tenant_id, a=accion, e=entidad_id, d=detalle))


def otorgar(db, a):
    if a.modo == 'REAL' and not MODO_REAL_HABILITABLE:
        raise SystemExit('MODO_REAL_NO_HABILITABLE_EN_ESTA_VERSION: requiere autorización del propietario, validación tributaria y aprobación del piloto.')
    if a.modo == 'ENSAYO' and motivo_rechazo(db) is not None:
        raise SystemExit(f'ENSAYO_SOLO_EN_INSTANCIA_SINTETICA: {motivo_rechazo(db)}')
    entorno = identidad_entorno(db)
    if entorno['organizaciones'] != [a.organizacion]:
        raise SystemExit('ORGANIZACION_NO_COINCIDE: la base debe contener solo esa organización.')
    tenant_id = db.scalar(text('SELECT id FROM tenants WHERE codigo = :c'), dict(c=a.organizacion))
    empresa = db.scalar(select(EmpresaGestionada).where(EmpresaGestionada.tenant_id == tenant_id, EmpresaGestionada.ruc == a.ruc, EmpresaGestionada.activo.is_(True)))
    if empresa is None:
        raise SystemExit('EMPRESA_NO_ENCONTRADA: el RUC no corresponde a una empresa activa de la organización.')
    usuarios = db.scalars(select(Usuario).where(Usuario.tenant_id == tenant_id, Usuario.username.in_(a.responsable), Usuario.activo.is_(True))).all()
    if len(usuarios) != len(set(a.responsable)) or not usuarios:
        raise SystemExit('RESPONSABLES_INVALIDOS: todos deben ser usuarios activos de la organización.')
    desde, hasta = date.fromisoformat(a.vigente_desde) if a.vigente_desde else date.today(), date.fromisoformat(a.vigente_hasta)
    if hasta < desde or hasta - desde > VIGENCIA_MAXIMA:
        raise SystemExit('VIGENCIA_INVALIDA: máximo 366 días.')
    if not all((a.representante_nombre.strip(), a.representante_documento.strip(), a.representante_cargo.strip(), a.operador.strip())):
        raise SystemExit('DATOS_INCOMPLETOS')
    contenido = Path(a.facultad).read_bytes()
    if not contenido or len(contenido) > documentos.max_bytes():
        raise SystemExit('EVIDENCIA_VACIA_O_EXCEDE_LIMITE')
    formato, mime, ext = documentos.detectar(contenido)
    if formato not in ('PDF', 'IMAGEN'):
        raise SystemExit('EVIDENCIA_DEBE_SER_PDF_O_IMAGEN')
    carpeta = storage_root() / 'gre_externas' / str(tenant_id) / 'habilitaciones'; carpeta.mkdir(parents=True, exist_ok=True)
    destino = carpeta / f'facultad-{uuid.uuid4().hex}{ext}'; destino.write_bytes(contenido)
    datos = dict(tenant_id=tenant_id, empresa_id=empresa.id, ruc=empresa.ruc, modo=a.modo, representante_nombre=a.representante_nombre.strip(),
                 representante_documento=a.representante_documento.strip(), representante_cargo=a.representante_cargo.strip(),
                 facultad_sha256=hashlib.sha256(contenido).hexdigest(), responsables=sorted(u.id for u in usuarios), vigente_desde=desde, vigente_hasta=hasta,
                 operador=a.operador.strip(), identidad_entorno=entorno)
    fila = GreExternaHabilitacion(**datos, facultad_ruta=str(destino.relative_to(storage_root())).replace('\\', '/'), facultad_mime=mime,
                                  firma=firmar(datos, os.environ['JWT_SECRET_KEY']))
    db.add(fila); db.flush()
    _auditar(db, tenant_id, 'OTORGAR_HABILITACION_GRE_EXTERNA', fila.id,
             f'modo={a.modo}; ruc={empresa.ruc}; representante={datos["representante_nombre"]} ({datos["representante_cargo"]}); responsables={datos["responsables"]}; vigencia={desde}..{hasta}; operador={datos["operador"]}; facultad={datos["facultad_sha256"]}')
    return fila.id


def revocar(db, a):
    fila = db.get(GreExternaHabilitacion, a.id, with_for_update=True)
    if fila is None or fila.revocada_en is not None:
        raise SystemExit('HABILITACION_INEXISTENTE_O_YA_REVOCADA')
    if len(a.motivo.strip()) < 10 or not a.operador.strip():
        raise SystemExit('MOTIVO_U_OPERADOR_INSUFICIENTE')
    fila.revocada_en, fila.revocada_por, fila.revocacion_motivo = datetime.now(timezone.utc), a.operador.strip(), a.motivo.strip()
    db.flush()
    _auditar(db, fila.tenant_id, 'REVOCAR_HABILITACION_GRE_EXTERNA', fila.id, f'operador={fila.revocada_por}; motivo={fila.revocacion_motivo}')
    return fila.id


def main():
    p = argparse.ArgumentParser(); s = p.add_subparsers(dest='accion', required=True)
    o = s.add_parser('otorgar')
    for nombre in ('--organizacion', '--ruc', '--representante-nombre', '--representante-documento', '--representante-cargo', '--facultad', '--vigente-hasta', '--operador'):
        o.add_argument(nombre, required=True)
    o.add_argument('--modo', required=True, choices=('ENSAYO', 'REAL')); o.add_argument('--vigente-desde'); o.add_argument('--responsable', action='append', required=True)
    r = s.add_parser('revocar'); r.add_argument('--id', type=int, required=True); r.add_argument('--operador', required=True); r.add_argument('--motivo', required=True)
    a = p.parse_args()
    engine = create_engine(os.environ['DATABASE_URL'])
    try:
        with Session(engine) as db:
            resultado = otorgar(db, a) if a.accion == 'otorgar' else revocar(db, a)
            db.commit()
    finally:
        engine.dispose()
    print(json.dumps(dict(accion=a.accion.upper(), habilitacion_id=resultado)))


if __name__ == '__main__':
    main()
