"""Six-role approval boundary and generic-annul bypass on a real recovered lot."""
import json,secrets,uuid
from decimal import Decimal
from epp_fixture_v10 import contexto,preparar,data,OUT
m,a9=contexto('epp-approval-permissions');c=None;checks=[];done=False
def check(name,value):
    checks.append(dict(name=name,passed=bool(value)));print('PASS' if value else 'FAIL',name,flush=True);assert value,name
try:
    assert not m.raiz('a').exists() and not m.abierto(55481);assert m.instalar('a')
    c=a9.Cliente('a');c.arrancar();f=preparar(c,a9);h=a9.entrar(c.api,c.cfg['administrador']['usuario'],c.leer('admin.txt'));source=data(h.get(f"/api/epp/trabajadores/{f['workers'][0]['id']}/devoluciones"))['fuentes'][0]
    data(h.put(f"/api/epp/productos/{f['product']['producto_epp_id']}/reutilizacion",dict(permitido=True,condiciones_categoria='Categoría reutilizable del ensayo de autorización',condiciones_fabricante='Fabricante autoriza reutilización sintética REF-PERM-001')))
    d=data(h.post('/api/epp/devoluciones',dict(entrega_detalle_id=source['entrega_detalle_id'],consumo_fifo_id=source['consumo_fifo_id'],cantidad=1,fecha=f['hoy'],motivo='Ensayo de permisos independientes',condicion='USADO',clave=str(uuid.uuid4()))))
    data(h.post(f"/api/epp/devoluciones/{d['id']}/inspeccion",dict(fecha=f['hoy'],resultado='APTO',observaciones='Inspección sintética para autorización',destino='Custodia reutilizable')))
    body=dict(fecha=f['hoy'],clave=str(uuid.uuid4()),observacion='Autorización original del ensayo de permisos');current=data(h.post(f"/api/epp/devoluciones/{d['id']}/reincorporar",body));mid=current['reincorporaciones'][0]['movimiento_id']
    stock=lambda:Decimal(c.q(f"SELECT coalesce(sum(cantidad),0) FROM stock_almacen WHERE producto_id={f['product']['producto_id']}"))
    org=int(c.q('SELECT min(id) FROM areas_organizacionales'));password=secrets.token_urlsafe(24);roles=[]
    for role in ('ADMIN','HSE','ALMACEN','CONTABILIDAD','CONSULTA','PROVEEDOR'):
        name='aprobacion.'+role.lower();payload=dict(username=name,nombre='Operador de prueba '+role,password=password,rol=role,area_organizacional_id=org)
        if role=='PROVEEDOR':payload['proveedor_id']=f['provider']
        u=data(h.post('/api/usuarios',payload));data(h.put(f"/api/proyectos/{f['project']}/usuarios/{u['id']}",dict(activo=True)));hr=a9.entrar(c.api,name,password)
        response=hr.post(f"/api/epp/devoluciones/{d['id']}/reincorporar",body);check('approval_six_role_'+role,response.status_code==(200 if role in ('ADMIN','HSE') else 403) and stock()==1)
        roles.append(dict(rol=role,approval=response.status_code))
        if role not in ('ADMIN','HSE'):
            denied=hr.post(f'/api/anulaciones/movimiento/{mid}?motivo=No_bypass_por_anulacion_generica');check('generic_reversal_cannot_bypass_hse_'+role,denied.status_code==403 and stock()==1)
    import aceptacion_v9_2 as old
    tenant=c.q('SELECT id FROM tenants');removed=old.operador_modulo(c,tenant,'hse','--retirar');assert removed.returncode==0,'AUTHORIZED_MODULE_FIXTURE_FAILED'
    check('withdrawn_hse_blocks_old_approval_key',h.post(f"/api/epp/devoluciones/{d['id']}/reincorporar",body).status_code==403 and stock()==1)
    check('withdrawn_hse_blocks_generic_stock_reversal',h.post(f'/api/anulaciones/movimiento/{mid}?motivo=No_bypass_de_modulo_retirado').status_code==403 and stock()==1)
    restored=old.operador_modulo(c,tenant,'hse','--habilitar');assert restored.returncode==0,'MODULE_RESTORE_FAILED'
    data(h.post(f'/api/anulaciones/movimiento/{mid}?motivo=Reversion_autorizada_despues_de_restaurar_modulo'));check('restored_hse_preserves_authorized_reversal',stock()==0)
    (OUT/'APPROVAL_ROLE_MATRIX.json').write_text(json.dumps(roles,indent=1),encoding='utf-8');done=True
finally:
    if c:c.parar()
    (OUT/'APPROVAL_PERMISSIONS.json').write_text(json.dumps(dict(completed=done,checks=checks,PASS=sum(x['passed'] for x in checks),FAIL=sum(not x['passed'] for x in checks),cleanup=m.detener_y_borrar('a')),indent=1),encoding='utf-8')
