"""Pure adapter over the existing phase5B generator; original unit/quantity/snapshot unchanged."""
from copy import deepcopy
from app.services.gre_xml import generar_xml
from .catalogues import preparar_bienes
from .validation import validar_xml

def generar_validado(snapshot,bienes,catalogos,*,tenant_id,empresa_id,bundle,aprobaciones=()):
 working=deepcopy(snapshot)
 working['bienes']=preparar_bienes(bienes,catalogos,tenant_id=tenant_id,aprobaciones=aprobaciones)
 artifact=generar_xml(working,catalogos.para_xml(),tenant_id=tenant_id,empresa_id=empresa_id)
 result=validar_xml(artifact.contenido,catalogos,bundle=bundle)
 if result.hallazgos:raise ValueError('Validación local incompleta/fallida: '+','.join(h.codigo for h in result.hallazgos))
 return artifact,result
