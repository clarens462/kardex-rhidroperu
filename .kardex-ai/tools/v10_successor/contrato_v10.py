"""Contrato del sucesor V10, no activo. Uso: contrato_v10.py sellar | validar [--negative-controls]
Hereda los invariantes de V9 sobre el árbol de V10, añade los suyos y comprueba que V9 sigue sellado. No registra ningún gate."""
import hashlib, json, subprocess, sys
from pathlib import Path
AQUI = Path(__file__).resolve().parent; C9 = AQUI.parent / 'comercial-multicliente-v1'; sys.path.insert(0, str(C9))
import contrato_v9 as c9
V9 = Path('D:/KardexV9Candidate/backend'); V10 = Path('D:/KardexV10Candidate/backend'); SELLO = AQUI / 'contrato_v10.json'
FRONTEND = Path('D:/KardexV10Candidate/frontend/src')
sha = lambda b: hashlib.sha256(b).hexdigest(); L = lambda n: (V10 / n).read_text(encoding='utf-8-sig')


def propios(leer):
    ge = leer('app/services/gre_externa.py'); ar = leer('app/services/areas_requerimiento.py'); mi = leer('migrations/versions/b4c5d6e7f8a9_gre_externa.py'); oc = leer('app/services/orden_compra.py'); aoc = leer('app/api/ordenes_compra.py'); sal = leer('app/services/salida_entrega.py'); eo = leer('app/models/entrega_operacion.py')
    def exige(c, codigo): assert c, codigo
    exige('modo_documental: Mapped[str] = mapped_column(String(32)' in eo and "'modo_documental', existing_type=sa.String(16), type_=sa.String(32)" in mi, 'MODO_DOCUMENTAL_NO_CABE')
    exige('DESPACHO_REAL_AUTORIZADO = False' in ge and 'if modo_salida() is None:' in ge and "return 'GRE_EXTERNA_ENSAYO'" in ge, 'DESPACHO_REAL_ABIERTO')
    for sol in ('usuario_sol', 'clave_sol', 'CredencialesMemoria', 'secretos_proveedor'):
        exige(sol not in ge and sol not in leer('app/api/gre_externa.py'), 'CREDENCIALES_SOL_EN_KARDEX')
    exige('equivale_a_cdr=False' in ge and 'emisor_contrastado and traslado_contrastado' in ge and 'emisor_contrastado AND traslado_contrastado' in mi and 'if not consulta_propia:' in ge, 'VERIFICACION_SIN_CONTRASTE')
    exige("if fila.estado != 'VERIFICADA_MANUAL':" in ge, 'SALIDA_SIN_VERIFICAR')
    exige('if fila.registrado_por_id == actor.id:' in ge and 'verificado_por_id <> registrado_por_id' in mi, 'AUTOVERIFICACION')
    exige("'La constancia de consulta no puede ser el mismo archivo de la guía.'" in ge and 'consulta_sha256 <> evidencia_sha256' in mi, 'ARCHIVO_AUTORIZA')
    i = ge.index('async def adjuntar_evidencia'); j = ge.index('async def verificar')
    exige("'VERIFICADA'" not in ge[i:j], 'ADJUNTAR_VERIFICA')
    exige("{'VALIDA': 'VERIFICADA_MANUAL', 'INCIERTA': 'INCIERTA', 'NO_ENCONTRADA': 'RECHAZADA'}" in ge, 'INCIERTA_AUTORIZA')
    for red in ('requests', 'urllib', 'httpx', 'ClienteSunat', 'TransporteHttps', 'socket'):
        exige(red not in ge, 'CONTACTO_CON_SUNAT')
    exige('numero_documento' not in ge and "'GS" not in ge and '"GS' not in ge, 'GUIA_INTERNA')
    exige('EntregaOperacion.gre_externa_id == fila.id' in ge and 'uq_entrega_operaciones_gre_externa' in mi and "UniqueConstraint('gre_externa_id'" in eo and 'uq_gre_externas_movimiento' in mi, 'DOBLE_SALIDA')
    exige('if fila.proyecto_id != datos.proyecto_id or fila.fecha_traslado != datos.fecha or fila.materiales != lineas:' in ge, 'SALIDA_NO_CORRESPONDE')
    exige('proyecto.empresa_id != empresa.id' in ge and 'EmpresaGestionada.ruc == datos.ruc_emisor' in ge, 'IDENTIDAD_MEZCLADA')
    exige('_exigir_sin_gre_integrada(db, usuario)' in ge, 'EXTERNA_CON_GRE_INTEGRADA')
    exige('sum(map(bool, (datos.guia_id, datos.excepcion_gre, datos.gre_externa_id))) != 1' in sal, 'DOCUMENTOS_MULTIPLES')
    exige("resolver_rol_efectivo(db, actor) == 'ADMIN' and permitido(db, actor, 'almacenes.editar')" in ar, 'AREAS_SIN_ADMIN')
    exige('db.delete' not in ar and 'DELETE' not in ar, 'AREAS_BORRAN_HISTORICO')
    exige('Producto.tenant_id == actor.tenant_id' in ar and 'Almacen.tenant_id == actor.tenant_id' in ar and 'AreaRequerimiento.tenant_id == actor.tenant_id' in ar, 'AREAS_SIN_ORGANIZACION')
    exige("permiso_codigo='ordenes_compra.aprobar')\n    from datetime import datetime, timezone\n    from app.schemas.orden_compra import OrdenCompraAccionRespuesta" in oc.replace('\r\n', '\n') and 'requerir_permiso("ordenes_compra.aprobar")' in aoc, 'ACEPTACION_SIN_AUTORIDAD')


MUTACIONES = {
    'modo_corto_modelo': ('app/models/entrega_operacion.py', 'modo_documental: Mapped[str] = mapped_column(String(32)', 'modo_documental: Mapped[str] = mapped_column(String(16)'),
    'modo_corto_migracion': ('migrations/versions/b4c5d6e7f8a9_gre_externa.py', 'existing_type=sa.String(16), type_=sa.String(32)', 'existing_type=sa.String(16), type_=sa.String(16)'),
    'despacho_abierto': ('app/services/gre_externa.py', 'if modo_salida() is None:', 'if False:'),
    'despacho_real': ('app/services/gre_externa.py', 'DESPACHO_REAL_AUTORIZADO = False', 'DESPACHO_REAL_AUTORIZADO = True'),
    'guarda_clave_sol': ('app/api/gre_externa.py', '    fecha_traslado: date\n', '    fecha_traslado: date\n    clave_sol: str\n'),
    'finge_cdr': ('app/services/gre_externa.py', 'equivale_a_cdr=False', 'equivale_a_cdr=True'),
    'sin_contrastar': ('app/services/gre_externa.py', "if resultado == 'VALIDA' and not (emisor_contrastado and traslado_contrastado):", 'if False:'),
    'consulta_ajena': ('app/services/gre_externa.py', 'if not consulta_propia:', 'if False:'),
    'salida_sin_verificar': ('app/services/gre_externa.py', "if fila.estado != 'VERIFICADA_MANUAL':", 'if False:'),
    'autoverificacion': ('app/services/gre_externa.py', 'if fila.registrado_por_id == actor.id:', 'if False:'),
    'autoverificacion_bd': ('migrations/versions/b4c5d6e7f8a9_gre_externa.py', 'verificado_por_id <> registrado_por_id AND ', ''),
    'archivo_autoriza': ('app/services/gre_externa.py', "'La constancia de consulta no puede ser el mismo archivo de la guía.'", "'x'"),
    'adjuntar_verifica': ('app/services/gre_externa.py', "    if fila.estado not in ('PENDIENTE', 'INCIERTA'):\n        raise HTTPException(409, 'Esta GRE ya no admite", "    fila.estado = 'VERIFICADA'\n    if fila.estado not in ('PENDIENTE', 'INCIERTA'):\n        raise HTTPException(409, 'Esta GRE ya no admite"),
    'incierta_autoriza': ('app/services/gre_externa.py', "'INCIERTA': 'INCIERTA'", "'INCIERTA': 'VERIFICADA_MANUAL'"),
    'contacta_sunat': ('app/services/gre_externa.py', 'import hashlib, os, re, uuid', 'import hashlib, os, re, uuid, urllib'),
    'guia_interna': ('app/services/gre_externa.py', 'def modo_salida', "NUMERO = 'GS-1'\ndef modo_salida"),
    'doble_salida_en_cola': ('app/services/gre_externa.py', 'EntregaOperacion.gre_externa_id == fila.id', 'False'),
    'doble_salida_bd': ('app/models/entrega_operacion.py', "UniqueConstraint('gre_externa_id'", "Index('gre_externa_id'"),
    'salida_no_corresponde': ('app/services/gre_externa.py', ' or fila.materiales != lineas', ''),
    'identidad_mezclada': ('app/services/gre_externa.py', 'proyecto.empresa_id != empresa.id', 'False'),
    'externa_con_integrada': ('app/services/gre_externa.py', '_exigir_sin_gre_integrada(db, usuario)', 'None'),
    'dos_documentos': ('app/services/salida_entrega.py', 'datos.gre_externa_id))) != 1', 'datos.gre_externa_id))) < 1'),
    'areas_sin_admin': ('app/services/areas_requerimiento.py', "resolver_rol_efectivo(db, actor) == 'ADMIN' and ", ''),
    'areas_borran': ('app/services/areas_requerimiento.py', 'f.activo = pid in ids', 'db.delete(f)'),
    'areas_sin_organizacion': ('app/services/areas_requerimiento.py', 'Producto.tenant_id == actor.tenant_id', 'True'),
    'aceptacion_sin_autoridad': ('app/api/ordenes_compra.py', 'requerir_permiso("ordenes_compra.aprobar")\n    ),\n):\n    try:\n        out = registrar_aceptacion_interna', 'requerir_permiso("ordenes_compra.ver")\n    ),\n):\n    try:\n        out = registrar_aceptacion_interna'),
}


def rutas_v8():
    a = c9.arbol(c9.V8); b = c9.arbol(V10)
    return sorted({n for n in a.keys() & b.keys() if a[n].read_bytes() != b[n].read_bytes()} | (set(b) - set(a)))


def todo(leer, rutas):
    c9.invariantes(leer, rutas); propios(leer)


def controles(rutas):
    res = {}; hereda = {'V9_' + k: v for k, v in c9.MUTACIONES.items()}
    for nombre, (ruta, viejo, nuevo) in {**hereda, **MUTACIONES}.items():
        t = L(ruta).replace('\r\n', '\n'); assert viejo in t, 'MUTACION_SIN_ANCLA: ' + nombre
        m = t.replace(viejo, nuevo, 1)
        try:
            todo(lambda n: m if n == ruta else L(n), rutas); res[nombre] = False
        except AssertionError:
            res[nombre] = True
    return res


def huella_frontend():
    return sha('\n'.join(f'{p.relative_to(FRONTEND).as_posix()} {sha(p.read_bytes())}' for p in sorted(FRONTEND.rglob('*')) if p.is_file()).encode())


def main():
    accion = sys.argv[1]; rutas = rutas_v8(); todo(L, rutas)
    a, b = c9.arbol(V9), c9.arbol(V10); dif = sorted({n for n in a.keys() & b.keys() if a[n].read_bytes() != b[n].read_bytes()} | (set(b) - set(a))); huellas = {n: sha(b[n].read_bytes()) for n in dif}
    if accion == 'sellar':
        SELLO.write_text(json.dumps(dict(activo=False, base='V9', cabeza='b4c5d6e7f8a9', archivos=huellas, frontend_src=huella_frontend()), indent=1, ensure_ascii=False), encoding='utf-8'); print('SELLADO', len(huellas)); return
    s = json.loads(SELLO.read_text(encoding='utf-8')); assert s['archivos'] == huellas and s['activo'] is False and s.get('frontend_src') == huella_frontend(), 'CANDIDATO_ALTERADO'
    sal = dict(V10='PASS', archivos=len(huellas), activo=False)
    if '--negative-controls' in sys.argv:
        r = controles(rutas); sal['controles'] = f'{sum(r.values())}/{len(r)}'; sal['no_detectadas'] = [k for k, v in r.items() if not v]; assert not sal['no_detectadas'], sal['no_detectadas']
    v9 = subprocess.run([sys.executable, str(C9 / 'contrato_v9.py'), 'validar'], capture_output=True, text=True, encoding='utf-8', stdin=subprocess.DEVNULL, timeout=500); sal['V9'] = 'PASS' if v9.returncode == 0 else 'FAIL ' + (v9.stdout + v9.stderr)[-160:]
    print(json.dumps(sal, ensure_ascii=False)); (AQUI / 'RESULTADOS_CONTRATO_V10.json').write_text(json.dumps(sal, ensure_ascii=False, indent=1), encoding='utf-8'); sys.exit(0 if v9.returncode == 0 else 1)


if __name__ == '__main__':
    main()
