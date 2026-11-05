"""Approved project batches only; shared CRUD, audit and tenant policy own writes.

No Excel execution, company guessing, project reassignment or transaction commit.
The caller owns approval evidence, batch storage and the encompassing transaction.
"""
import hashlib
import json
from typing import Any

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select, text

from app.models.auditoria import Auditoria
from app.models.proyecto import Proyecto
from app.schemas.proyecto import ProyectoCrear
from app.services.auditoria import registrar_auditoria
from app.services.empresa_gestionada import empresa_para_proyecto
from app.services.proyecto import crear_proyecto
from app.services.proyecto_scope import contexto_operativo_verificado


class ProyectoImportar(BaseModel):
    model_config = ConfigDict(extra='forbid')
    referencia: str = Field(min_length=1, max_length=100)
    nombre: str = Field(min_length=2, max_length=200)
    empresa_id: int = Field(gt=0)
    aprobado_propietario: bool
    fuentes: list[dict[str, Any]] = Field(min_length=1)
    aliases: list[str] = Field(default_factory=list)
    decision: str = Field(min_length=1)


def importar_proyectos_aprobados(db, *, usuario_id: int, tenant_id: int,
                                  lote_id: str, aprobacion: str,
                                  proyectos: list[ProyectoImportar]):
    """Atomic caller transaction; repeat returns existing IDs, creates no duplicates."""
    actor = contexto_operativo_verificado(db, usuario_id, permiso_codigo='proyectos.crear')
    if actor.tenant_id != tenant_id or not aprobacion.strip() or not lote_id.strip():
        raise HTTPException(403, 'El lote requiere tenant y aprobación del propietario verificados.')
    if not proyectos or any(not item.aprobado_propietario for item in proyectos):
        raise HTTPException(422, 'Solo se admiten proyectos expresamente aprobados.')
    names = [ProyectoCrear(nombre=p.nombre).nombre.casefold() for p in proyectos]
    if len(names) != len(set(names)) or len({p.referencia for p in proyectos}) != len(proyectos):
        raise HTTPException(422, 'El lote contiene nombres o referencias duplicados.')
    if db.get_bind().dialect.name == 'postgresql':
        # Namespace+tenant lock also covers concurrent replay before first insert.
        db.execute(text('SELECT pg_advisory_xact_lock(148912313, :tenant)'), {'tenant': tenant_id})
    rows=[]
    # Validate the complete batch first. No partial import after a late conflict.
    for item in proyectos:
        nombre=ProyectoCrear(nombre=item.nombre).nombre
        empresa_para_proyecto(db,tenant_id,item.empresa_id)
        existing=db.scalars(select(Proyecto).where(Proyecto.tenant_id==tenant_id,
            func.lower(Proyecto.nombre)==nombre.lower())).all()
        if len(existing)>1 or (existing and existing[0].empresa_id!=item.empresa_id):
            raise HTTPException(409, f'Conflicto de empresa o nombre existente: {nombre}.')
        rows.append((item,nombre,existing[0] if existing else None))
    report=[]
    for item,nombre,existing in rows:
        project=existing or crear_proyecto(db,datos=ProyectoCrear(nombre=nombre,empresa_id=item.empresa_id),usuario_id=usuario_id)
        metadata=dict(lote_id=lote_id,aprobacion=aprobacion,referencia=item.referencia,
            fuentes=item.fuentes,aliases=item.aliases,decision=item.decision,empresa_id=item.empresa_id)
        detail=json.dumps(metadata,ensure_ascii=False,sort_keys=True,separators=(',',':'))
        # A deterministic receipt makes replay auditing idempotent as well.
        receipt='M03_IMPORT:'+hashlib.sha256(detail.encode('utf-8')).hexdigest()
        audited=db.scalar(select(Auditoria.id).where(Auditoria.tenant_id==tenant_id,
            Auditoria.entidad=='PROYECTO',Auditoria.entidad_id==project.id,
            Auditoria.accion=='IMPORTAR_PROYECTO_MAESTRO',Auditoria.detalle==receipt+'\n'+detail).limit(1))
        if audited is None:
            registrar_auditoria(db=db,usuario_id=usuario_id,accion='IMPORTAR_PROYECTO_MAESTRO',
                entidad='PROYECTO',entidad_id=project.id,detalle=receipt+'\n'+detail)
        report.append(dict(referencia=item.referencia,id=project.id,nombre=project.nombre,
            empresa_id=project.empresa_id,accion='VINCULAR_EXISTENTE' if existing else 'CREAR',
            aliases=item.aliases,fuentes=item.fuentes))
    db.flush()
    return dict(creados=sum(p['accion']=='CREAR' for p in report),
        existentes=sum(p['accion']=='VINCULAR_EXISTENTE' for p in report),
        aliases_consolidados=sum(len(p.aliases) for p in proyectos),proyectos=report,errores=0)
