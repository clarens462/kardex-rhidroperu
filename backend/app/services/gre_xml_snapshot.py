"""Read-only adapter for phase-4 guides. Never reserves numbers or invokes deliveries."""
from sqlalchemy import select
from app.models.gre import SerieGre
from app.models.producto import Producto
from app.services import gre
from app.services.gre_xml import ErrorGreXml, generar_xml

def generar_desde_guia(db, usuario_id, guia_id, *, emision, catalogos, unidades_sunat, documentos=()):
    with db.no_autoflush:
        actor=gre.autorizar(db,usuario_id,'gre.preparar')
        g=gre._guia(db,actor,guia_id)
        serie=db.scalar(select(SerieGre).where(SerieGre.id==g.serie_id,SerieGre.tenant_id==actor.tenant_id,SerieGre.empresa_id==g.empresa_id))
        if serie is None:
            raise ErrorGreXml('Guía sin serie reservada de su empresa')
        bienes=[]
        for line in g.entrega['detalles']:
            p=db.scalar(select(Producto).where(Producto.id==line['producto_id'],Producto.tenant_id==actor.tenant_id))
            if p is None:
                raise ErrorGreXml('Producto inexistente o ajeno')
            unidad=unidades_sunat.get(p.unidad)
            if unidad is None:
                raise ErrorGreXml(f'Unidad local {p.unidad}: requiere equivalencia SUNAT explícita y revisada')
            bienes.append(dict(tenant_id=p.tenant_id,codigo=p.codigo,descripcion=p.descripcion,cantidad=line['cantidad'],unidad_sunat=unidad))
        destinatario=g.destinatario
        remitente=destinatario.get('remitente',{})
        if destinatario.get('fuente')=='EMPRESA_ACTIVA':
            destinatario=dict(tipo_documento='6',numero_documento=destinatario.get('ruc',''),nombre=destinatario['nombre'])
        snapshot=dict(tenant_id=g.tenant_id,empresa_id=g.empresa_id,estado=g.estado,serie=serie.serie,correlativo=g.correlativo,
            remitente=remitente,destinatario=destinatario,destino_tipo=g.destino_tipo,motivo=g.motivo,descripcion_motivo=g.descripcion_motivo,
            emision=emision,fecha_inicio_traslado=g.fecha_inicio_traslado,partida=g.partida,llegada=g.llegada,peso_bruto=g.peso_bruto,
            unidad_peso=g.unidad_peso,modalidad=g.modalidad,transporte=g.transporte,bienes=bienes,documentos=documentos)
        return generar_xml(snapshot,catalogos,tenant_id=actor.tenant_id,empresa_id=g.empresa_id)
