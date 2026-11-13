"""KARDEX_V10_1_ENTREGAS_SUCCESSOR_V1: contrato sucesor CANDIDATO de la salida con GRE externa en ensayo y de la corrección de CONSULTA, sobre 0223e2e. NO es un gate activo.
El contrato anterior (KARDEX_V10_INTEGRATION_SUCCESSOR_V1) y el gate V6 no se modifican: ambos deben fallar sobre esta rama, y este declara por qué. Los invariantes de V9 y V10 siguen vigentes.
Uso: kardex_v10_1_successor_contract.py sellar | validar [--negative-controls]"""
import hashlib, json, re, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]; TOOLS = ROOT / '.kardex-ai/tools'; SELLO = TOOLS / 'kardex_v10_1_successor_v1.json'; PREVIO = TOOLS / 'kardex_v10_successor_v1.json'; GATE = '.kardex-ai/CURRENT_AUTHORIZATION_GATE.json'
ID = 'KARDEX_V10_1_ENTREGAS_SUCCESSOR_V1'; BASE = '0223e2eb08b0c74cdeac6d50af398234ec94fbf5'; ZONAS = ('backend/app', 'backend/scripts', 'backend/migrations', 'frontend/src', 'deploy', '.gitattributes')
sys.path.insert(0, str(TOOLS))
sha = lambda b: hashlib.sha256(b).hexdigest()
GE, GI, SE, DE, PS, SY, UI, UL, AS, CI = 'backend/app/services/gre_externa.py', 'backend/app/services/instancia_ensayo.py', 'backend/app/services/salida_entrega.py', 'backend/app/core/dependencies.py', 'backend/app/services/proyecto_scope.py', 'backend/app/services/almacen_operativo.py', 'frontend/src/components/GreExternaSalida.tsx', 'frontend/src/pages/GreExternasPage.tsx', 'frontend/src/components/AppShell.tsx', 'backend/app/services/cierre_inventario.py'
UC = 'backend/app/api/usuarios.py'
AE, IT, AN = 'backend/app/api/entregas.py', 'backend/app/services/integridad.py', 'backend/app/services/anulacion_movimiento.py'
# UAT-004: GRE simulada (ensayo local, nunca oficial).
GS, GG, GP, GMI, SR, UIS, UIA = ('backend/app/services/gre_simulada.py', 'backend/app/services/gre_simulada_guardia.py', 'backend/app/services/gre_simulada_pdf.py',
                                 'backend/migrations/versions/b5c6d7e8f9a0_gre_simulada_uat004.py', 'backend/app/services/sin_red.py',
                                 'frontend/src/components/GreSimuladaPanel.tsx', 'frontend/src/api/greSimulada.ts')
AGS = 'backend/app/api/gre_simulada.py'
# UAT-005: autocompletado de la GRE simulada desde los maestros (el servidor decide el origen; matriz por motivo y modalidad).
GA, MG, AMG, GMA, UIE = ('backend/app/services/gre_simulada_autocompletado.py', 'backend/app/services/maestros_gre.py', 'backend/app/api/maestros_gre.py',
                         'backend/migrations/versions/b6c7d8e9f0a1_gre_autocompletado_uat005.py', 'frontend/src/components/GreSimuladaEmision.tsx')
# UAT-007: aprobación interna configurable por organización (modo B solo en la instancia de ensayo autorizada; nunca la aceptación de SUNAT).
PA, APA, MPA, UIC, UIP = ('backend/app/services/politica_aprobacion.py', 'backend/app/api/politica_aprobacion.py', 'backend/migrations/versions/b8c9d0e1f2a3_politica_aprobacion_uat007.py',
                          'frontend/src/pages/ConfiguracionEntregasPage.tsx', 'frontend/src/pages/EntregasPage.tsx')
# UAT-008: condición fiscal del destino (obra de cliente / punto operativo) y vista previa con forma de guía (dry-run del servidor).
MG8, UID8 = 'backend/migrations/versions/b9d0e1f2a3b4_clasificacion_destino_uat008.py', 'frontend/src/components/GreSimuladaDocumento.tsx'
# UAT-010: áreas de la empresa sobre areas_organizacionales (areas.ver / ADMIN + areas.gestionar; el área nunca otorga permisos).
AO, AAO, MAO, ARQ, IC, UIAR = ('backend/app/services/areas_organizacionales.py', 'backend/app/api/areas_organizacionales.py', 'backend/migrations/versions/c0d1e2f3a4b5_areas_organizacionales_uat010.py',
                              'backend/app/services/areas_requerimiento.py', 'backend/scripts/install_clean.py', 'frontend/src/pages/MaestrosAreasPage.tsx')
# UAT-010B: «Solo usuarios de esta área» (apagada por defecto), excepciones explícitas y la creación con la configuración bloqueada.
ALO = 'backend/app/api/almacenes.py'  # pre-integración: proveedor fuera de la configuración interna
ALC, RQS, MRQ, UINR = ('backend/app/services/alcance_requerimientos.py', 'backend/app/services/requerimiento.py',
                       'backend/migrations/versions/d1e2f3a4b5c6_alcance_requerimientos_uat010b.py', 'frontend/src/components/compras/NuevoRequerimiento.tsx')


def git(*a): return subprocess.run(['git', '-C', str(ROOT), '-c', 'core.autocrlf=false', '-c', 'core.quotepath=false', *a], capture_output=True, stdin=subprocess.DEVNULL, timeout=120, check=True).stdout


def comprobar(s, leer, cambiados, previo):
    def exige(c, codigo):
        if not c: raise AssertionError(codigo)
    tx = lambda p: leer(p).decode('utf-8').replace('\r\n', '\n')
    exige(s['id'] == ID and s['estado'] == 'CANDIDATO' and s['activo'] is False and s['gate_activo'] is False and s['base'] == BASE, 'NO_ES_CANDIDATO')
    for p, d in s['archivos'].items():
        exige(sha(leer(p)) == d['sha256'], 'ARCHIVO_ALTERADO: ' + p)
    sobra = sorted(set(cambiados) - set(s['archivos'])); exige(not sobra, f'CAMBIO_NO_DECLARADO: {sobra[:3]}')
    # Catalogue read authority equals account creation; scope always comes from the actor.
    uc = tx(UC)
    exige("usuario_actual: Usuario = Depends(requerir_permiso('usuarios.crear'))" in uc, 'CATALOGO_AREAS_SIN_PERMISO')
    exige('AreaOrganizacional.tenant_id == tenant_id' in uc, 'CATALOGO_AREAS_CRUZADO')
    exige('AreaOrganizacional.activo.is_(True)' in uc, 'CATALOGO_AREAS_INACTIVAS')
    fiscal = tx('backend/app/services/empresa_compradora.py')
    exige('EmpresaGestionada.tenant_id==actor.tenant_id' in fiscal and 'EmpresaGestionada.activo.is_(True)' in fiscal, 'COMPRADORA_AJENA_O_INACTIVA')
    exige("if snapshot is None:raise HTTPException(409" in fiscal, 'PDF_HISTORICO_INFIERE_IDENTIDAD')
    exige('empresa_compradora_id: int = Field(' in tx('backend/app/schemas/orden_compra.py'), 'COMPRADORA_OPCIONAL')
    migracion = tx('backend/migrations/versions/c6d7e8f9a0b1_compradora_snapshot_v10.py')
    exige('IS DISTINCT FROM ROW(OLD.empresa_compradora_id' in migracion and "BEFORE UPDATE ON ordenes_compra" in migracion, 'SNAPSHOT_MUTABLE')
    exige("['empresa_compradora_id','tenant_id'],['id','tenant_id']" in migracion, 'COMPRADORA_FK_CRUZADA')
    exige('perfil_pdf(orden)' in tx('backend/app/services/orden_compra_pdf.py'), 'PDF_CON_IDENTIDAD_ACTUAL')
    catalogo = tx('backend/app/api/compras.py')
    exige('Producto.tenant_id == usuario.tenant_id' in catalogo and '.offset((pagina - 1) * limite)' in catalogo, 'CATALOGO_COMPRAS_SIN_TENANT_O_PAGINA')
    req = tx('backend/app/services/requerimiento.py')
    exige('Producto.tenant_id == actor.tenant_id' in req and '.offset((pagina - 1) * limite)' in req, 'CATALOGO_REQ_SIN_TENANT_O_PAGINA')
    pagos = tx('backend/app/services/pago_orden_compra.py')
    exige("permiso_codigo='compras.crear'" in pagos and '_almacen.codigo in codigos_habilitados(db, usuario_rol)' in pagos, 'RECEPCION_OFRECIDA_SIN_PERMISO')
    exige('resumen.recepcion_permitida &&' in tx('frontend/src/components/compras/PagosOrden.tsx'), 'UI_RECEPCION_SIN_PERMISO')
    ordenes = tx('frontend/src/components/compras/OrdenesCompra.tsx')
    exige('while (offset < total)' in ordenes and 'obtenerRequerimientos({ limite: 100, offset })' in ordenes, 'ORDENES_TRUNCADAS_100')
    exige('items.slice(i, i + 10)' in ordenes, 'ORDENES_CONCURRENCIA_SIN_LIMITE')
    parcial = tx('backend/app/services/recepcion_pago.py')
    exige('RecepcionPago.pago_id == pago.id, RecepcionPago.tenant_id == actor.tenant_id' in parcial, 'RECEPCION_PARCIAL_CRUZADA')
    exige('if cantidad > disponibles[origen.id]:' in parcial, 'RECEPCION_PARCIAL_EXCEDE_PAGO')
    exige('anterior.pago_id != pago.id or anterior.solicitud_hash != huella' in parcial, 'RECEPCION_REINTENTO_CON_OTROS_DATOS')
    exige('reservadas[origen.id] += d.cantidad' in parcial, 'RECEPCION_COLA_NO_RESERVA_SALDO')
    exige('recibo.pendiente_id != pendiente.id' in parcial, 'RECEPCION_COLA_AJENA')
    exige(parcial.count('validar_resultado(db,') == 3 and '(d.cantidad, d.costo_unitario) != esperados[d.producto_id]' in parcial, 'RECEPCION_COLA_NO_VERIFICA_CANTIDAD_COSTO')
    esquema = tx('backend/migrations/versions/d7e8f9a0b1c2_recepciones_parciales_pago.py')
    exige('reservada+NEW.cantidad>pagada' in esquema, 'RECEPCION_DB_SIN_TOPE')
    exige('t<>NEW.tenant_id' in esquema and "TG_OP<>'INSERT'" in esquema, 'RECEPCION_DB_CRUZADA_O_MUTABLE')
    retorno = tx('backend/app/services/devolucion_epp.py')
    exige("modulo_contratado(db, actor.tenant_id, 'hse')" in retorno and "not in ('ADMIN', 'HSE')" in retorno, 'RETORNO_EPP_SIN_FRONTERA_HSE')
    exige("actor = autorizar(db, usuario_id, 'inspecciones.crear')" in retorno, 'INSPECCION_EPP_SIN_PERMISO_INDEPENDIENTE')
    exige('cantidad + devuelta > linea.cantidad or cantidad + del_lote > consumo.cantidad_consumida' in retorno, 'RETORNO_EPP_SUPERA_ORIGEN')
    exige('DevolucionEPP.tenant_id == actor.tenant_id' in retorno and 'producto.tenant_id != actor.tenant_id' in retorno, 'RETORNO_EPP_CRUZADO')
    exige("datos.resultado == 'APTO' and (not regla['permitido'] or d.condicion in ('DANADO', 'INUTILIZABLE'))" in retorno, 'EPP_NO_REUTILIZABLE_APTO')
    exige('anterior.huella != huella(datos)' in retorno, 'RETORNO_EPP_REINTENTO_DISTINTO')
    exige("estado='PENDIENTE_INSPECCION'" in retorno, 'RETORNO_EPP_SIN_CUSTODIA')
    exige('bloquear_anulacion_entrega(db, movimiento.id)' in tx('backend/app/services/entrega.py'), 'ENTREGA_EPP_ANULABLE_CON_RETORNOS')
    epp_migracion = tx('backend/migrations/versions/e8f9a0b1c2d3_devoluciones_epp_inspeccion.py')
    exige('previous+NEW.cantidad>q' in epp_migracion and "TG_OP<>'INSERT'" in epp_migracion, 'RETORNO_EPP_DB_SIN_CONTROL')
    exige("actor=autorizar(db,usuario_id,'reposiciones.crear')" in retorno, 'REINTEGRO_EPP_SIN_APROBACION_INDEPENDIENTE')
    exige("costo=fila[4].costo_unitario_real" in retorno and "regla='FIFO_ORIGINAL_EPP_V10'" in retorno, 'REINTEGRO_EPP_COSTO_INVENTADO')
    exige("if d.estado!='APTO' or not inspeccion or inspeccion.resultado!='APTO'" in retorno, 'REINTEGRO_EPP_SIN_APTO')
    exige("actual!=inspeccion.politica or actual['catalogo']!=contexto_catalogo(epp,producto,tipo)" in retorno, 'REINTEGRO_EPP_APROBACION_DESACTUALIZADA')
    exige('buscar_inventario_activo_por_almacen(db,almacen.id)' in retorno, 'REINTEGRO_EPP_DURANTE_CONTEO')
    exige('anterior.devolucion_id!=d.id or anterior.huella!=huella(datos)' in retorno, 'REINTEGRO_EPP_REINTENTO_ALTERADO')
    exige("if any(r['estado']=='CONFIRMADO' for r in historial_reincorporaciones(db,d)):" in retorno, 'REINTEGRO_EPP_DUPLICADO')
    exige('anular_reincorporacion(db,movimiento,usuario_id,motivo)' in tx(AN) and 'lote_consumido(db,lote.id)' in retorno and 'tabla=ConsumoFIFO.__table__' in retorno, 'REINTEGRO_EPP_ANULACION_SIN_FIFO')
    exige('La devolución ya tiene un ingreso vigente' in epp_migracion and 'md.costo_unitario=costo' in epp_migracion, 'REINTEGRO_EPP_DB_SIN_TOPE_O_COSTO')
    # El resto de lo sellado por el contrato anterior sigue byte a byte.
    for p, d in previo['reemplaza'].items():
        if p not in s['archivos']: exige(sha(leer(p)) == d['sha256'], 'ARCHIVO_V10_ALTERADO: ' + p)
    exige(sha(leer(PREVIO.relative_to(ROOT).as_posix())) == s['sello_previo'], 'CONTRATO_PREVIO_ALTERADO')
    g = json.loads(leer(GATE)); exige(g.get('version') == 'AUTHORIZATION_GATE_V6' and 'V10' not in json.dumps(g), 'GATE_ACTIVO_CAMBIADO')
    ge, gi, se = tx(GE), tx(GI), tx(SE)
    exige('DESPACHO_REAL_AUTORIZADO = False' in ge and 'equivale_a_cdr=False' in ge, 'DESPACHO_O_CDR_ABIERTO')
    exige("return modo_salida() == 'GRE_EXTERNA_ENSAYO' and ensayo_salida_habilitado(db)" in ge and 'if not DESPACHO_REAL_AUTORIZADO and not ensayo_habilitado(db):' in ge and 'ensayo = ensayo_habilitado(db)' in ge and 'externa = comprobar_para_salida(db, usuario, datos.gre_externa_id, datos)' in se, 'ENSAYO_SIN_GUARDIAN')
    exige("recibo.get('datos') != 'SINTETICOS' or recibo.get('desechable') is not True" in gi and "cluster != recibo.get('system_identifier')" in gi and "base != recibo.get('database')" in gi and "organizaciones != [recibo.get('organizacion')]" in gi and 'hmac.compare_digest(firmar(recibo, clave)' in gi and "KARDEX_ENSAYO_RECIBO" in gi, 'GUARDIAN_DEBILITADO')
    exige("return os.environ.get('KARDEX_GRE_ENSAYO_SALIDA') == '1' and instancia_sintetica(db)" in gi, 'HABILITACION_SIN_RECIBO')
    # Vías antiguas: nada lee la variable por su cuenta y toda salida de ensayo pasa por el guardián, también la cola.
    exige("KARDEX_GRE_ENSAYO_SALIDA" not in se and 'return ensayo_salida_habilitado(db)' in se and 'if _ensayo_autorizado(db):' in se and se.count('_ensayo_autorizado(db)') == 3, 'VIA_ANTIGUA_SIN_GUARDIAN')
    exige('exigir_ensayo_en_cola(db, pendiente.id, pendiente.usuario_id)' in tx(CI) and tx(CI).index('exigir_ensayo_en_cola(db, pendiente.id') < tx(CI).index('completar_pendiente(db, pendiente.id, respuesta)'), 'COLA_SIN_GUARDIAN')
    exige("not operacion.modo_documental.endswith('_ENSAYO')" in se, 'COLA_NO_DISTINGUE_ENSAYO')
    exige('EXCEPCIONES_VALIDADAS = frozenset()' in se, 'EXCEPCION_REAL_ABIERTA')
    exige("guia.estado == 'ACEPTADA':\n        exigir_cdr_confiable(db, guia)" in se, 'ACEPTADA_SIN_CDR')
    exige('auditar_rechazo(db, usuario.id' in se and 'auditar_rechazo(db, usuario.id' in ge and "'RECHAZAR_SALIDA_ENSAYO'" in gi, 'RECHAZO_SIN_AUDITAR')
    exige('request' not in gi.lower(), 'GUARDIAN_LEE_EL_NAVEGADOR')
    exige("fila.registrado_por_id == actor.id" in ge, 'AUTOVERIFICACION_ABIERTA')
    exige("fila.movimiento_id is not None or db.scalar(select(EntregaOperacion.id)" in ge, 'GRE_REUTILIZABLE')
    ui = tx(UI); exige('no equivale a una CDR' in ui and 'despacho real' in ui and 'Salida de ensayo' in ui, 'UI_PRESENTA_COMO_CDR')
    exige('No equivale a una CDR' in tx(UL) and 'g.salida_ensayo_disponible' in tx(UL), 'LISTA_SIN_ROTULO_O_SIN_GUARDIAN')
    exige('gre_externa_id: greExterna.id' in tx('frontend/src/pages/EntregasPage.tsx') and 'guia_interna' not in tx('frontend/src/pages/EntregasPage.tsx'), 'UI_SIN_RUTA_UNICA')
    # Vía heredada: ninguna configuración abre una salida con documento propio.
    ae = tx(AE); exige('KARDEX_ENTREGA_LEGADO' not in ae and 'KARDEX_ENTREGA_LEGADO' not in se and 'legado_permitido' not in ae + se, 'VIA_HEREDADA_POR_VARIABLE')
    exige('if datos.numero_documento is not None:' in ae and ae.index('if datos.numero_documento is not None:') < ae.index('salida_entrega.registrar_salida(db, datos, usuario)'), 'VIA_HEREDADA_ABIERTA')
    # Integridad: el saldo respeta anulaciones sin aceptar diferencias reales; los consumos históricos no se borran.
    it, an = tx(IT), tx(AN); exige('Movimiento.estado == "ANULADO"' in it and 'not in detalles_anulados' in it and 'in detalles_anulados' in it and 'diferencia_lote' in it and 'TOLERANCIA' in it, 'VALIDADOR_NO_RESPETA_ANULACION')
    exige('tipo="SALDO_LOTE_FIFO"' in it and '- consumido' in it, 'VALIDADOR_NO_COMPARA_SALDO')
    exige('db.delete' not in an and 'anular_entrega(db=db, movimiento_id=movimiento.id' in an and 'StockAlmacen.almacen_id == movimiento.almacen_id' in an and '.with_for_update()' in an and '"AJUSTE_POSITIVO",' in an, 'ANULACION_GENERICA_INSEGURA')
    exige("rol IN ('ADMIN','ALMACEN','HSE')" in tx(SY), 'CONSULTA_RECIBE_STOCK'); exige("path === '/almacen/stock' && lecturaStock === false ? false" in tx(AS), 'MENU_SIGUE_EL_ROL')
    exige("detail=motivo_bloqueo_endpoint(db, usuario, endpoint)" in tx(DE) and "'El modulo requiere aislamiento empresarial antes de habilitarse para esta empresa.'" in tx(PS), 'MENSAJE_DE_AISLAMIENTO_PERDIDO')
    # UAT-004: la GRE simulada es un ensayo local. Solo con el recibo firmado y su alcance; sin red; nunca un estado, número o CDR oficial.
    gs, gg, gp, gmi, sr = tx(GS), tx(GG), tx(GP), tx(GMI), tx(SR)
    exige('base = motivo_rechazo(db)' in gg and "hmac.compare_digest(firmar_alcance(recibo, clave), recibo['firma_simulador'])" in gg and "ALCANCE not in recibo['alcance']" in gg
          and 'not desde <= hoy_peru() <= hasta' in gg and "instancia != recibo.get('instancia')" in gg, 'SIMULADOR_SIN_RECIBO_FIRMADO')
    exige("os.environ.get('KARDEX_GRE_ENSAYO_SALIDA') != '1'" in gg and 'request' not in gg.lower(), 'SIMULADOR_POR_VARIABLE_O_NAVEGADOR')
    exige('if not _controles_reales_cerrados():' in gg and 'DESPACHO_REAL_AUTORIZADO is False' in gg and 'MODO_REAL_HABILITABLE is False' in gg, 'SIMULADOR_CON_CONTROL_REAL_ABIERTO')
    for funcion in ('contexto', 'listar', 'obtener', 'pdf', 'emitir', 'responder', 'aprobar', 'autocompletar', 'registrar_transporte', 'vista_previa'):
        cuerpo = gs.split(f'\ndef {funcion}(', 1)[1].split('\ndef ', 1)[0]
        exige('with sin_red():' in cuerpo and 'exigir_simulador(' in cuerpo, 'OPERACION_SIMULADA_SIN_GUARDIAN_O_CON_RED: ' + funcion)
    salida = gs.split('\ndef comprobar_para_salida(', 1)[1]
    exige('with sin_red():' in salida and 'motivo_rechazo_simulador(db)' in salida and 'auditar_rechazo(' in salida, 'SALIDA_SIMULADA_SIN_GUARDIAN')
    for red in ('requests', 'urllib', 'httpx', 'socket', 'gre5e', 'gre_sunat', 'ClienteSunat', 'usuario_sol', 'clave_sol'):
        exige(red not in gs + gg + gp, 'SIMULADOR_CONTACTA_SUNAT')
    exige("if fila.estado != 'SIMULADA_ACEPTADA':" in salida and 'if fila.aprobada_por_id is None:' in salida and 'fila.aprobada_por_id == usuario.id' in salida
          and 'fila.emitida_por_id == actor.id' in gs and "resolver_rol_efectivo(db, actor) != 'ADMIN'" in gs, 'SALIDA_SIMULADA_SIN_CONTROL')
    exige('if fila.proyecto_id != datos.proyecto_id or fila.fecha_traslado != datos.fecha or fila.materiales != lineas:' in salida
          and 'EntregaOperacion.gre_simulada_id == fila.id' in salida, 'SALIDA_SIMULADA_NO_CORRESPONDE_O_REUTILIZABLE')
    exige("modo = 'GRE_SIMULADA_ENSAYO'" in se and "if operacion.modo_documental == 'GRE_SIMULADA_ENSAYO':" in se
          and 'if datos.gre_simulada_id:\n        # UAT-004: la GRE simulada es la única justificación de su salida; nunca se combina con otra.\n        if any((datos.guia_id, datos.excepcion_gre, datos.gre_externa_id)):' in se,
          'SALIDA_SIMULADA_FUERA_DE_LA_VIA_UNICA')
    exige("PREFIJO = 'ENSAYO-SIM-'" in gs and "'ACEPTADA'" not in gs and 'if not regla[\'salida\']:' in gs and '_traslado(datos.traslado, empresa.ruc)' in gs, 'NUMERO_ESTADO_O_CATALOGO_OFICIAL')
    exige(all(f"'{l}'" in gp for l in ('DOCUMENTO SIMULADO — SIN VALIDEZ TRIBUTARIA', 'NO EMITIDO POR SUNAT', 'NO AUTORIZA TRASLADO REAL')) and 'onLaterPages=_pagina' in gp and 'invariant=1' in gp, 'PDF_SIN_LEYENDAS')
    exige(all(r in gmi for r in ("origen = 'SIMULADOR_LOCAL'", 'GRE_SIMULADA_RESPUESTA_FINAL', 'GRE_SIMULADA_HISTORIAL_INMUTABLE', 'GRE_SIMULADA_APROBACION_INMUTABLE',
                                 "(modo_documental = 'GRE_SIMULADA_ENSAYO') = (gre_simulada_id IS NOT NULL)", 'uq_entrega_operaciones_gre_simulada', 'aprobada_por_id <> emitida_por_id')), 'BD_PERMITE_CONVERTIR_LA_SIMULACION')
    exige('if _activo.get():' in sr and 'raise ConexionProhibida' in sr and 'if not instalado():' in sr, 'BLOQUEO_DE_RED_INACTIVO')
    exige('Ensayo · simulación' in tx(UIS) and 'no tiene validez tributaria' in tx(UIA) and 'no se envía a SUNAT' in tx(UIA), 'UI_SIMULACION_SIN_ROTULO')
    # UAT-005: el autocompletado propone; el servidor relee los maestros, exige la matriz oficial y no confía en el navegador.
    ga, amg, gma = tx(GA), tx(AMG), tx(GMA)
    exige('origen_datos = gre_simulada_autocompletado.verificar(db, actor, datos, empresa, proyecto, regla)' in gs
          and gs.index('origen_datos = gre_simulada_autocompletado.verificar(') < gs.index('_validar_stock(db, actor, datos)\n        traslado'), 'ORIGEN_SIN_VERIFICAR_EN_SERVIDOR')
    exige('estados = exigir_matriz(t, regla)' in ga and "if estados[campo] == 'OBLIGATORIO' and not presente:" in ga and "if estados[campo] == 'NO_APLICA' and presente:" in ga, 'MATRIZ_NO_SE_EXIGE')
    exige("partida_establecimiento='OBLIGATORIO' if regla['establecimientos'] else 'OPCIONAL'" in ga and "'0000'" not in ga, 'ESTABLECIMIENTO_GENERALIZADO_O_INVENTADO')
    exige("vehiculo = 'OBLIGATORIO' if modalidad == '02' and not m1l else 'NO_APLICA'" in ga, 'M1L_GENERALIZADO')
    exige('if not m.peso_confirmado:' in ga and 'if Decimal(esperado) != t.peso_bruto:' in ga and 'p.peso_bruto_unitario is None' in ga, 'PESO_SIN_RECALCULO_O_SIN_CONFIRMACION')
    exige("d = dict(fuente=maestro if igual else 'MANUAL', ref=ref)" in ga and "d['valor_maestro'] = valor_maestro" in ga, 'ORIGEN_LO_DECIDE_EL_NAVEGADOR')
    exige("resolver_rol_efectivo(db, actor) in ('ADMIN', 'ALMACEN')" in ga, 'MAESTRO_DE_TRANSPORTE_ABIERTO')
    for red in ('requests', 'urllib', 'httpx', 'socket', 'gre5e', 'gre_sunat', 'sunat.gob.pe'):
        exige(red not in ga + tx(MG), 'AUTOCOMPLETADO_CONTACTA_RED')
    exige("requerir_permiso('catalogos.productos.crear')" in amg and "requerir_permiso('proyectos.editar')" in amg and 'obtener_usuario_actual' not in amg, 'MAESTRO_GRE_SIN_PERMISO')
    alta = gma.split('def upgrade():', 1)[1].split('def downgrade():', 1)[0]
    exige('nullable=True' in alta and not any(x in alta for x in ('UPDATE', 'INSERT', 'server_default', 'permisos')), 'MIGRACION_CON_VALORES_FICTICIOS')
    exige('Revisar resumen' in tx(UIE) and 'Confirmar y emitir GRE simulada' in tx(UIE) and "'MANUAL': 'Ingresado manualmente'" in ga, 'UI_SIN_RESUMEN_U_ORIGEN')
    # UAT-007: la política solo decide la aprobación interna; el resto de controles de la salida no depende de ella.
    pa, apa, mpa = tx(PA), tx(APA), tx(MPA)
    exige("if fila.politica == SIN_ADICIONAL and not simulador_habilitado(db):\n        return OBLIGATORIA, fila.version" in pa and 'if fila is None:\n        return OBLIGATORIA, 0' in pa, 'POLITICA_B_FUERA_DE_ENSAYO')
    exige("return (gre.politica_aprobacion or OBLIGATORIA) == OBLIGATORIA or actual == OBLIGATORIA" in pa, 'POLITICA_NO_APLICA_LA_MAS_ESTRICTA')
    exige('os.environ' not in pa and 'getenv' not in pa and 'import os' not in pa and 'os.environ' not in apa, 'POLITICA_POR_VARIABLE_DEL_SERVIDOR')
    exige('if actor.tenant_id is None or not _puede_editar(db, actor):' in pa and "from app.api.tenant_profile import _puede_editar as autoridad_organizacion" in pa
          and "if actor.tenant_id is None or _rol(db, actor) != 'ADMIN':" in pa, 'POLITICA_SIN_AUTORIDAD_ADMINISTRATIVA')
    exige('if datos.confirmo is not True:' in pa and 'if datos.version_esperada != version:' in pa
          and 'PoliticaAprobacionEntrega.clave_idempotencia == datos.clave_idempotencia' in pa, 'POLITICA_SIN_CONFIRMACION_VERSION_O_IDEMPOTENCIA')
    exige("if datos.politica == SIN_ADICIONAL:" in pa and 'causa = motivo_rechazo_simulador(db)' in pa and 'raise HTTPException(409, SOLO_ENSAYO)' in pa
          and pa.index('causa = motivo_rechazo_simulador(db)') < pa.index('.with_for_update(key_share=True)'), 'POLITICA_B_REGISTRABLE_FUERA_DE_ENSAYO')
    exige("_rol(db, responsable) != 'ADMIN'" in pa and 'Usuario.tenant_id == actor.tenant_id' in pa and 'PoliticaAprobacionEntrega.tenant_id == actor.tenant_id' in pa, 'POLITICA_CRUZADA_O_SIN_RESPONSABLE')
    exige("accion='CAMBIAR_POLITICA_APROBACION_ENTREGA'" in pa and 'anterior={anterior}; nueva={nueva.politica}' in pa, 'POLITICA_SIN_AUDITAR')
    exige("model_config = ConfigDict(extra='forbid')" in apa and 'tenant_id' not in apa.split('class CambioPolitica', 1)[1], 'POLITICA_ORGANIZACION_DESDE_LA_PETICION')
    exige("'app.api.politica_aprobacion'}:" in tx(PS) and 'politica_aprobacion' not in tx(DE), 'POLITICA_FUERA_DEL_AISLAMIENTO')
    exige(all(x in mpa for x in ("RAISE EXCEPTION 'POLITICA_APROBACION_HISTORIAL_INMUTABLE'", "RAISE EXCEPTION 'POLITICA_APROBACION_VERSION_FUERA_DE_ORDEN'", "RAISE EXCEPTION 'POLITICA_APROBACION_ANTERIOR_NO_ES_LA_VIGENTE'",
                                 "RAISE EXCEPTION 'POLITICA_APROBACION_USUARIO_CRUZADO'", "RAISE EXCEPTION 'POLITICA_APROBACION_INSTANTANEA_INMUTABLE'", "politica = 'APROBACION_OBLIGATORIA' OR ambito = 'ENSAYO_SINTETICO'")), 'BD_POLITICA_MUTABLE')
    alta7 = mpa.split('def upgrade():', 1)[1].split('def downgrade():', 1)[0]
    exige('INSERT INTO' not in alta7 and 'UPDATE gre_simuladas' not in alta7 and 'UPDATE entrega_operaciones' not in alta7 and 'permisos' not in alta7, 'MIGRACION_INVENTA_POLITICA')
    exige('requiere = politica_aprobacion.requiere_aprobacion(fila, politica)\n        if requiere:\n            if fila.aprobada_por_id is None:' in salida
          and salida.index('motivo_rechazo_simulador(db)') < salida.index('politica_aprobacion.efectiva(') < salida.index('if fila.movimiento_id is not None or'), 'SALIDA_POLITICA_SIN_CONTROL')
    exige('if not politica_aprobacion.requiere_aprobacion(fila, politica):' in gs and 'politica_aprobacion=politica, politica_version=version_politica)' in gs, 'POLITICA_SIN_INSTANTANEA_O_APROBACION_LIBRE')
    exige('politica_aprobacion=politica, politica_version=version_politica)' in se, 'SALIDA_SIN_POLITICA_REGISTRADA')
    exige("'GRE aceptada en simulación. Pendiente de aprobación del responsable.'" in gs and "'Documento validado. Puede confirmar la salida de ensayo si dispone del permiso correspondiente.'" in gs
          and 'setError(`${actual.numero}: ${actual.flujo.texto}`);' in tx(UIP) and 'aún necesita aceptación simulada y aprobación' not in tx(UIP), 'UI_MENSAJE_NO_SIGUE_EL_ESTADO')
    exige('No es la aceptación de SUNAT' in tx(UIS) and 'No es la aceptación de SUNAT' in tx(UIC) and 'Confirmar cambio de política' in tx(UIC), 'UI_POLITICA_CONFUNDIDA_CON_SUNAT')
    # UAT-008: el destino no propio nunca sustenta el 04 ni lleva código; 13 no sustituye al 04; la vista previa no guarda nada; los PDF anteriores no cambian.
    mg8, mgs = tx(MG8), tx(MG)
    exige("clase = exigir_destino(t, regla, empresa, _destino(db, actor, t, m, proyecto))\n    estados = exigir_matriz(t, regla)" in ga, 'DESTINO_SIN_EVALUAR_ANTES_DE_LA_MATRIZ')
    exige('gre_simulada_autocompletado.exigir_destino(' in gs and gs.index('gre_simulada_autocompletado.exigir_destino(') < gs.index('columnas = _traslado(datos.traslado'), 'DESTINO_DESPUES_DE_LA_VALIDACION_OFICIAL')
    exige("if clase in NO_PROPIAS:" in ga and "if regla['establecimientos']:" in ga and 'if t.llegada.establecimiento:' in ga.split('def exigir_destino(', 1)[1].split('\ndef ', 1)[0], 'DESTINO_NO_PROPIO_CON_04_O_CODIGO')
    exige("if clase == PROPIO and t.motivo == '13' and t.destinatario.tipo_documento == '6' and t.destinatario.documento == empresa.ruc:" in ga
          and "len(_texto(t.motivo_descripcion)) < 10" in ga, 'MOTIVO_13_COMO_ATAJO')
    exige("establecimiento=duenio.codigo_establecimiento_sunat if clase in (None, 'ESTABLECIMIENTO_PROPIO') else None" in ga, 'CODIGO_DE_OBRA_NO_PROPIA_PROPUESTO')
    exige("if codigo is not None and clasificacion != PROPIO:" in mgs and "if codigo is not None and p.clasificacion_ubicacion not in (None, PROPIO):" in mgs, 'MAESTRO_CODIGO_EN_LUGAR_NO_PROPIO')
    alta8 = mg8.split('def upgrade():', 1)[1].split('def downgrade():', 1)[0]
    exige('nullable=True' in alta8 and not any(x in alta8 for x in ('UPDATE', 'INSERT', 'server_default', 'permisos'))
          and "codigo_establecimiento_sunat IS NULL OR clasificacion_ubicacion IS NULL OR clasificacion_ubicacion = 'ESTABLECIMIENTO_PROPIO'" in alta8, 'MIGRACION_UAT008_INVENTA_O_SIN_REGLA')
    previa = gs.split('\ndef vista_previa(', 1)[1].split('\ndef ', 1)[0]
    exige('sp = db.begin_nested()' in previa and 'finally:\n            sp.rollback()' in previa and 'finally:\n        db.rollback()' in tx(AGS), 'VISTA_PREVIA_GUARDA_DATOS')
    exige("== 'GRE_SIM_DOC_V2':\n        return _generar_v2(vista)" in gp and gp.count('doc.build(h, onFirstPage=_pagina, onLaterPages=_pagina)') == 2 and gp.count('invariant=1') == 2, 'PDF_ANTERIOR_ALTERADO_O_V2_SIN_LEYENDAS')
    exige(all(x in tx(UID8) for x in ('No se envía a SUNAT', 'no autoriza un traslado real', 'SIMULACIÓN · SIN VALIDEZ', 'ENSAYO · SIMULADA')) and 'GreSimuladaDocumento g={previa}' in tx(UIE)
          and 'Revisa antes de emitir' in tx(UIE), 'VISTA_PREVIA_SIN_ROTULO_DE_ENSAYO')
    # UAT-010: autoridad sin escalada, el área no otorga permisos, nada por coincidencia de texto, desactivación segura y aislamiento.
    ao, aao, mao = tx(AO), tx(AAO), tx(MAO); alta10 = mao.split('def upgrade():', 1)[1].split('def downgrade():', 1)[0]
    exige("gestionar = rol == 'ADMIN' and _permitido(db, actor, 'areas.gestionar')" in ao, 'AREAS_GESTION_SIN_ADMIN_O_PERMISO')
    exige("if rol == 'PROVEEDOR' or not modulo_empresarial_habilitado(db, actor.tenant_id):" in ao and "ver=gestionar or _permitido(db, actor, 'areas.ver')" in ao, 'AREAS_LECTURA_ABIERTA')
    exige('tenant_id' not in aao and aao.count("model_config = ConfigDict(extra='forbid')") == 9, 'AREAS_ORGANIZACION_DESDE_LA_PETICION')  # UAT-010B: +2 modelos
    exige(not any(x in ao for x in ('INSERT INTO asignaciones', 'AsignacionPermiso', 'alcances_permiso(', 'UPDATE asignaciones')) and 'permisos_por_area=0' in ao, 'AREA_OTORGA_PERMISOS')
    exige(re.search(r'Trabajador\.area\b(?!_)', ao) is None and 'texto_anterior=_texto(t.area, 100)' in ao
          and re.search(r'UPDATE\s+(public\.)?(trabajadores|areas_requerimiento|usuarios|areas_organizacionales)\b', alta10) is None, 'AREA_ASIGNADA_POR_TEXTO')
    estado = ao.split('\ndef cambiar_estado(', 1)[1].split('\ndef ', 1)[0]
    exige("a = _area(db, actor, area_id, 'update')" in estado and "resultado = comprobar(db, actor, a)" in estado and "if not resultado['puede']:" in estado
          and estado.index("if not resultado['puede']:") < estado.index('a.activo = False') and "item('trabajadores', trabajadores > 0," in ao
          and "item('usuarios', usuarios > 0," in ao and "item('pendientes', pendientes > 0," in ao, 'DESACTIVACION_SIN_COMPROBAR')
    exige('        config.habilitada = False' in estado and "'El área de la empresa vinculada está inactiva" in tx(ARQ), 'AREA_INACTIVA_SIGUE_PIDIENDO')
    exige('    if objetivo_id == actor.id:' in ao and "    if (u.rol or '').upper() == 'PROVEEDOR':" in ao, 'CAMBIO_DE_AREA_PROPIO_O_PROVEEDOR')
    exige(ao.count('_autorizar(db, usuario_id, gestionar=True); _exigir_configurador(db, actor)') == 2, 'CONFIGURACION_SIN_PERMISO_DE_ALMACENES')
    exige("{'p': ids['areas.ver']}).scalars().all()" in alta10 and "p.codigo = 'almacenes.editar'" in alta10 and "VALUES(:p,:u,'RESTRICTED',true)" in alta10
          and 'AREA_JERARQUIA_CICLICA' in mao and 'TRABAJADOR_AREA_NO_ASIGNABLE' in mao and 'CONCESION_INICIAL_AREAS' in alta10, 'MIGRACION_UAT010_ESCALA_O_SIN_GUARDAS')
    exige("ROLE_PERMISSION_PAIRS_UAT010 = (('ADMIN', 'areas.ver'),)" in tx(IC) and "'areas.gestionar')  # UAT-010" in tx(IC), 'INSTALACION_AREAS_FUERA_DE_LO_APROBADO')
    exige("'app.api.areas_organizacionales', 'app.api.politica_aprobacion'}:" in tx(PS), 'AREAS_FUERA_DEL_AISLAMIENTO')
    ui = tx(UIAR)
    # UAT-010B (decisión del propietario): «Solo usuarios de esta área» deja de estar deshabilitada; la aplica el servidor (invariantes abajo).
    exige("checked={c.solo_usuarios_area} disabled={!puede || (!c.solo_usuarios_area && !a.activo)}" in ui and 'fijarAlcanceRequerimientos(a.id, d.solo, motivo)' in ui
          and '>Trabajadores</th>' in ui and '>Usuarios</th>' in ui, 'UI_AREAS_FUERA_DE_LO_APROBADO')
    # UAT-010B: carrera crear/desactivar cerrada, política aplicada en el servidor, excepciones solo explícitas y sin escalada.
    alc, rqs, mrq = tx(ALC), tx(RQS), tx(MRQ); alta10b = mrq.split('def upgrade():', 1)[1].split('def downgrade():', 1)[0]
    crear = rqs.split('\ndef crear_requerimiento(', 1)[1].split('\ndef ', 1)[0]; bloqueo = alc.split('\ndef bloquear_y_exigir(', 1)[1].split('\ndef ', 1)[0]
    exige('alcance_requerimientos.bloquear_y_exigir(' in crear and crear.index('alcance_requerimientos.bloquear_y_exigir(') < crear.index('_generar_codigo('), 'CREACION_SIN_BLOQUEO')
    exige(bloqueo.count('.with_for_update(read=True)') == 2 and bloqueo.index('select(Usuario.area_organizacional_id)') < bloqueo.index('select(AreaRequerimiento.habilitada')
          and 'if fila is None or not fila.habilitada:' in bloqueo and 'raise HTTPException(403, NEGADO)' in bloqueo, 'CREACION_SIN_BLOQUEO')
    # UAT-010B (riesgo A): la asociación almacén–área se relee bajo el bloqueo de la configuración, después de tomarlo.
    exige('AreaRequerimientoAlmacen.almacen_id == almacen_id)) is not True:' in bloqueo
          and bloqueo.index('.with_for_update(read=True)).one_or_none()') < bloqueo.index('select(AreaRequerimientoAlmacen.activo)')
          and 'area.id,\n        almacen.id,\n    )' in crear, 'ASOCIACION_LEIDA_SIN_BLOQUEO')
    # UAT-010B (riesgo B): el catálogo de selección de un área aplica el mismo alcance que la creación; el catálogo general no cambia.
    seleccion = rqs.split('\ndef listar_productos_catalogo_requerimiento(', 1)[1].split('\ndef ', 1)[0]
    exige('alcance_requerimientos.exigir_seleccion(' in seleccion and "if not permite(db, actor, config.solo_usuarios_area, config.area_organizacional_id, actor.area_organizacional_id):" in alc,
          'SELECCION_SIN_ALCANCE')
    exige('    if not solo_usuarios_area:\n        return True\n    if area_id is None:\n        return False' in alc
          and 'return area_del_usuario == area_id or tiene_excepcion(db, usuario, area_id)' in alc, 'ALCANCE_NO_APLICADO')
    exige("if not (caps['gestionar'] and caps['configurar_requerimientos']):" in alc and '    if objetivo_id == actor.id:' in alc
          and alc.count('_autorizar(db, usuario_id); motivo = _motivo(motivo)') == 3, 'EXCEPCION_SIN_AUTORIDAD')
    exige("scope_mode='RESTRICTED'" in alc and 'rol_id' not in alc and "u.proveedor_id is not None" in alc, 'EXCEPCION_AMPLIA')
    exige(not any(x in alta10b for x in ('asignaciones_permiso', 'alcances_permiso(', 'UPDATE ')) and "server_default=sa.text('false')" in alta10b
          and 'NOT solo_usuarios_area OR area_organizacional_id IS NOT NULL' in alta10b and 'if encendidas or activas:' in mrq, 'MIGRACION_UAT010B_CONCEDE_O_SIN_GUARDAS')
    exige("'d1e2f3a4b5c6': 142}" in tx(IC) and 'a.puede_pedir !== false' in tx(UINR), 'UAT010B_INSTALACION_O_UI')
    # Pre-integración: la configuración interna de la organización (almacenes operativos y módulos) no es del portal del proveedor.
    alo = tx(ALO); interno = alo.split('\ndef usuario_interno(', 1)[1].split('\n\n\n', 1)[0] if '\ndef usuario_interno(' in alo else ''
    exige("    if rol == 'PROVEEDOR':\n        raise HTTPException(status_code=403" in interno and 'except ValueError:\n        raise HTTPException(status_code=403' in interno
          and 'def almacenes_operativos(db: Session = Depends(get_db), actor: Usuario = Depends(usuario_interno)):' in alo
          and 'def modulos_organizacion(db: Session = Depends(get_db), actor: Usuario = Depends(usuario_interno)):' in alo, 'PROVEEDOR_LEE_CONFIGURACION_INTERNA')


def actual():
    return lambda p: (ROOT / p).read_bytes(), [x for z in (git('diff', '--name-only', BASE, 'HEAD', '--', *ZONAS), git('ls-files', '--others', '--exclude-standard', '--', *ZONAS), git('diff', '--name-only', '--', *ZONAS), git('diff', '--cached', '--name-only', '--', *ZONAS)) for x in z.decode('utf-8').splitlines()]


def controles(s, previo):
    leer, camb = actual(); res = {}
    def caso(nombre, st=None, lee=None, ca=None):
        try:
            comprobar(st or s, lee or leer, camb if ca is None else ca, previo); res[nombre] = False
        except AssertionError:
            res[nombre] = True
    def libre(*rutas): return {**s, 'archivos': {k: v for k, v in s['archivos'].items() if k not in rutas}}
    def mod(ruta, viejo, nuevo):
        def f(p):
            b = leer(p)
            if p != ruta: return b
            if viejo not in b: raise RuntimeError('MUTACION_SIN_ANCLA: ' + viejo.decode())
            return b.replace(viejo, nuevo, 1)
        return f
    # En cada mutación el archivo sale de la lista de hashes: se comprueba que el invariante específico la detecta por sí solo.
    casos = dict(despacho_real_abierto=(GE, b'DESPACHO_REAL_AUTORIZADO = False', b'DESPACHO_REAL_AUTORIZADO = True'), se_presenta_como_cdr=(GE, b'equivale_a_cdr=False', b'equivale_a_cdr=True'), ensayo_solo_con_variables=(GE, b" and instancia_sintetica(db)", b''), comprobacion_sin_guardian=(GE, b'if not DESPACHO_REAL_AUTORIZADO and not ensayo_habilitado(db):', b'if False:'), lista_sin_guardian_servidor=(GE, b'ensayo = ensayo_habilitado(db)', b'ensayo = True'),
                 guardian_sin_datos_sinteticos=(GI, b"recibo.get('datos') != 'SINTETICOS'", b"recibo.get('datos') == 'x'"), guardian_sin_desechable=(GI, b"recibo.get('desechable') is not True", b'False'), guardian_sin_organizacion=(GI, b"organizaciones != [recibo.get('organizacion')]", b'False'), guardian_sin_cluster=(GI, b"cluster != recibo.get('system_identifier')", b'False'), guardian_sin_base=(GI, b"base != recibo.get('database')", b'False'), guardian_sin_firma=(GI, b'hmac.compare_digest(firmar(recibo, clave)', b'True or (firmar(recibo, clave)'), habilitacion_solo_variable=(GI, b" and instancia_sintetica(db)", b''),
                 via_antigua_lee_variable=(SE, b'return ensayo_salida_habilitado(db)', b"return os.environ.get('KARDEX_GRE_ENSAYO_SALIDA') == '1'"), guia_sin_guardian=(SE, b'return ensayo_salida_habilitado(db)', b'return True'), cola_sin_guardian=(CI, b'exigir_ensayo_en_cola(db, pendiente.id, pendiente.usuario_id)', b'pass'), cola_trata_todo_como_real=(SE, b"not operacion.modo_documental.endswith('_ENSAYO')", b'True'), excepcion_real_abierta=(SE, b'EXCEPCIONES_VALIDADAS = frozenset()', b"EXCEPCIONES_VALIDADAS = frozenset({'SIN_TRASLADO_EXTERNO'})"), rechazo_sin_auditar=(GI, b"'RECHAZAR_SALIDA_ENSAYO'", b"'OTRA'"), guardian_lee_navegador=(GI, b'import json', b'import json, request'),
                 autoverificacion=(GE, b'fila.registrado_por_id == actor.id', b'False'), gre_reutilizable=(GE, b'fila.movimiento_id is not None or db.scalar(select(EntregaOperacion.id)', b'False and db.scalar(select(EntregaOperacion.id)'), ui_oculta_cdr=(UI, b'no equivale a una CDR', b'equivale a una CDR'), ui_sin_ensayo=(UI, b'Salida de ensayo', b'Salida'), lista_sin_guardian=(UL, b'g.salida_ensayo_disponible', b'true'),
                 heredada_reabierta=(AE, b'if datos.numero_documento is not None:', b'if False:'), heredada_por_variable=(AE, b'if datos.numero_documento is not None:', b"if datos.numero_documento is not None and __import__('os').environ.get('KARDEX_ENTREGA_LEGADO') != '1':"),
                 validador_ignora_todo_consumo=(IT, b'Movimiento.estado == "ANULADO"', b'Movimiento.estado != ""'), validador_cuenta_anulados=(IT, b'not in detalles_anulados', b'not in set()'), validador_sin_saldo=(IT, b'tipo="SALDO_LOTE_FIFO"', b'tipo="OTRO"'),
                 generica_sin_reversion_oficial=(AN, b'anular_entrega(db=db, movimiento_id=movimiento.id', b'print(db, movimiento.id'), generica_sin_almacen=(AN, b'StockAlmacen.almacen_id == movimiento.almacen_id', b'True'), generica_sin_bloqueo=(AN, b'.with_for_update()', b''), generica_borra_consumos=(AN, b'movimiento.estado = "ANULADO"', b'db.delete(movimiento); movimiento.estado = "ANULADO"'),
                 consulta_recibe_stock=(SY, b"rol IN ('ADMIN','ALMACEN','HSE')", b"rol IN ('ADMIN','ALMACEN','HSE','CONSULTA')"), menu_sigue_el_rol=(AS, b"path === '/almacen/stock' && lecturaStock === false ? false", b"false ? false"), mensaje_historico_perdido=(PS, b"'El modulo requiere aislamiento empresarial antes de habilitarse para esta empresa.'", b"'Otro'"))
    casos.update(catalogo_areas_sin_permiso=(UC,b"requerir_permiso('usuarios.crear'))",b"requerir_permiso('usuarios.ver'))"),
                 catalogo_areas_cruzado=(UC,b'AreaOrganizacional.tenant_id == tenant_id',b'True'),
                 catalogo_areas_inactivo=(UC,b'AreaOrganizacional.activo.is_(True)',b'True'))
    fiscal = 'backend/app/services/empresa_compradora.py'
    migracion = 'backend/migrations/versions/c6d7e8f9a0b1_compradora_snapshot_v10.py'
    casos.update(compradora_cruzada=(fiscal,b'EmpresaGestionada.tenant_id==actor.tenant_id',b'True'),
                 compradora_inactiva=(fiscal,b'EmpresaGestionada.activo.is_(True)',b'True'),
                 pdf_historico_inferido=(fiscal,b'if snapshot is None:raise HTTPException(409',b'if False:raise HTTPException(409'),
                 snapshot_mutable=(migracion,b'BEFORE UPDATE ON ordenes_compra',b'AFTER INSERT ON ordenes_compra'),
                 compradora_fk_cruzada=(migracion,b"['empresa_compradora_id','tenant_id'],['id','tenant_id']",b"['empresa_compradora_id'],['id']"))
    casos.update(catalogo_productos_cruzado=('backend/app/api/compras.py',b'Producto.tenant_id == usuario.tenant_id',b'True'),
                 catalogo_productos_sin_pagina=('backend/app/api/compras.py',b'.offset((pagina - 1) * limite)',b'.offset(0)'),
                 catalogo_requerimiento_cruzado=('backend/app/services/requerimiento.py',b'Producto.tenant_id == actor.tenant_id',b'True'),
                 catalogo_requerimiento_sin_pagina=('backend/app/services/requerimiento.py',b'.offset((pagina - 1) * limite)',b'.offset(0)'))
    casos.update(recepcion_sin_permiso=('backend/app/services/pago_orden_compra.py',b"permiso_codigo='compras.crear'",b"permiso_codigo='ordenes_compra.pagos.ver'"),
                 recepcion_almacen_ajeno=('backend/app/services/pago_orden_compra.py',b'_almacen.codigo in codigos_habilitados(db, usuario_rol)',b'True'),
                 recepcion_ui_sin_permiso=('frontend/src/components/compras/PagosOrden.tsx',b'resumen.recepcion_permitida &&',b'true &&'))
    casos.update(ordenes_truncadas_100=('frontend/src/components/compras/OrdenesCompra.tsx',b'while (offset < total)',b'while (false)'),
                 ordenes_consultas_sin_limite=('frontend/src/components/compras/OrdenesCompra.tsx',b'items.slice(i, i + 10)',b'items'))
    parcial='backend/app/services/recepcion_pago.py'; esquema='backend/migrations/versions/d7e8f9a0b1c2_recepciones_parciales_pago.py'
    casos.update(recepcion_parcial_cruzada=(parcial,b'RecepcionPago.pago_id == pago.id, RecepcionPago.tenant_id == actor.tenant_id',b'RecepcionPago.pago_id == pago.id'),
                 recepcion_parcial_sin_tope=(parcial,b'if cantidad > disponibles[origen.id]:',b'if False:'),
                 recepcion_clave_con_otros_datos=(parcial,b'anterior.pago_id != pago.id or anterior.solicitud_hash != huella',b'False'),
                 recepcion_cola_sin_reserva=(parcial,b'reservadas[origen.id] += d.cantidad',b'reservadas[origen.id] += 0'),
                 recepcion_cola_ajena=(parcial,b'recibo.pendiente_id != pendiente.id',b'False'),
                 recepcion_cola_cantidad_coste_alterados=(parcial,b'(d.cantidad, d.costo_unitario) != esperados[d.producto_id]',b'False'),
                 recepcion_cola_sin_validar_resultado=(parcial,b'validar_resultado(db, movimiento_id, {',b'dict(db, movimiento_id, {'),
                 recepcion_db_sin_tope=(esquema,b'reservada+NEW.cantidad>pagada',b'false'),
                 recepcion_db_cruzada=(esquema,b't<>NEW.tenant_id',b'false'),
                 recepcion_db_mutable=(esquema,b"TG_OP<>'INSERT'",b'false'))
    retorno='backend/app/services/devolucion_epp.py'
    casos.update(retorno_epp_sin_modulo=(retorno,b"modulo_contratado(db, actor.tenant_id, 'hse')",b'True'),
                 inspeccion_epp_sin_permiso=(retorno,b"actor = autorizar(db, usuario_id, 'inspecciones.crear')",b"actor = autorizar(db, usuario_id, 'entregas.crear')"),
                 retorno_epp_sin_tope=(retorno,b'cantidad + devuelta > linea.cantidad or cantidad + del_lote > consumo.cantidad_consumida',b'False'),
                 retorno_epp_cruzado=(retorno,b'producto.tenant_id != actor.tenant_id',b'False'),
                 epp_danado_apto=(retorno,b"datos.resultado == 'APTO' and (not regla['permitido'] or d.condicion in ('DANADO', 'INUTILIZABLE'))",b'False'),
                 retorno_epp_sin_custodia=(retorno,b"estado='PENDIENTE_INSPECCION'",b"estado='APTO'"),
                 entrega_epp_anulada_con_retorno=('backend/app/services/entrega.py',b'bloquear_anulacion_entrega(db, movimiento.id)',b'print(movimiento.id)'),
                 retorno_epp_db_sin_tope=('backend/migrations/versions/e8f9a0b1c2d3_devoluciones_epp_inspeccion.py',b'previous+NEW.cantidad>q',b'false'),
                 reintegro_epp_sin_aprobacion=(retorno,b"actor=autorizar(db,usuario_id,'reposiciones.crear')",b"actor=autorizar(db,usuario_id,'entregas.crear')"),
                 reintegro_epp_coste_cliente=(retorno,b'costo=fila[4].costo_unitario_real',b"costo=Decimal('999')"),
                 reintegro_epp_sin_apto=(retorno,b"if d.estado!='APTO' or not inspeccion or inspeccion.resultado!='APTO'",b'if False'),
                 reintegro_epp_catalogo_cambiado=(retorno,b"actual!=inspeccion.politica or actual['catalogo']!=contexto_catalogo(epp,producto,tipo)",b'False'),
                 reintegro_epp_sin_guardia_inventario=(retorno,b'buscar_inventario_activo_por_almacen(db,almacen.id)',b'False'),
                 reintegro_epp_reintento_modificado=(retorno,b'anterior.devolucion_id!=d.id or anterior.huella!=huella(datos)',b'False'),
                 reintegro_epp_consumo_oculto=(retorno,b'tabla=ConsumoFIFO.__table__',b'tabla=Movimiento.__table__'),
                 reintegro_epp_anulacion_generica=(AN,b'anular_reincorporacion(db,movimiento,usuario_id,motivo)',b'False'))
    casos.update(simulador_sin_firma=(GG, b"hmac.compare_digest(firmar_alcance(recibo, clave), recibo['firma_simulador'])", b'True'),
                 simulador_sin_recibo_base=(GG, b'base = motivo_rechazo(db)', b'base = None'),
                 simulador_sin_vigencia=(GG, b'not desde <= hoy_peru() <= hasta', b'False'),
                 simulador_sin_instancia=(GG, b"instancia != recibo.get('instancia')", b'False'),
                 simulador_por_variable=(GG, b"os.environ.get('KARDEX_GRE_ENSAYO_SALIDA') != '1'", b'False'),
                 simulador_con_real_abierto=(GG, b'if not _controles_reales_cerrados():', b'if False:'),
                 simulador_contacta_red=(GS, b'import json\n', b'import json, urllib\n'),
                 emitir_sin_guardian=(GS, b"exigir_simulador(db, usuario.id, 'emitir')", b'pass'),
                 salida_simulada_sin_guardian=(GS, b'        motivo = motivo_rechazo_simulador(db)\n', b'        motivo = None\n'),
                 salida_sin_aceptacion=(GS, b"if fila.estado != 'SIMULADA_ACEPTADA':", b'if False:'),
                 salida_sin_aprobacion=(GS, b'if fila.aprobada_por_id is None:', b'if False:'),
                 autoaprobacion=(GS, b'fila.emitida_por_id == actor.id', b'False'),
                 aprobacion_sin_admin=(GS, b"resolver_rol_efectivo(db, actor) != 'ADMIN'", b'False'),
                 simulada_reutilizable=(GS, b'EntregaOperacion.gre_simulada_id == fila.id', b'False'),
                 numeracion_oficial=(GS, b"PREFIJO = 'ENSAYO-SIM-'", b"PREFIJO = 'T001-'"),
                 pdf_sin_leyenda=(GP, b"'NO EMITIDO POR SUNAT'", b"'EMITIDO'"),
                 bd_simulada_convertible=(GMI, b'GRE_SIMULADA_RESPUESTA_FINAL', b'X'),
                 salida_simulada_como_real=(SE, b"modo = 'GRE_SIMULADA_ENSAYO'", b"modo = 'GRE'"),
                 simulada_con_otro_documento=(SE, b'        if any((datos.guia_id, datos.excepcion_gre, datos.gre_externa_id)):', b'        if False:'),
                 red_sin_bloqueo=(SR, b'if _activo.get():', b'if False:'),
                 ui_sin_rotulo_ensayo=(UIS, 'Ensayo · simulación'.encode(), b'GRE'),
                 autocompletar_sin_guardian=(GS, b"exigir_simulador(db, usuario.id, 'autocompletar')", b'pass'),
                 origen_sin_verificar=(GS, b'origen_datos = gre_simulada_autocompletado.verificar(db, actor, datos, empresa, proyecto, regla)', b'origen_datos = None'),
                 matriz_no_exigida=(GA, b'estados = exigir_matriz(t, regla)', b'estados = matriz(regla, t.modalidad, t.vehiculo_m1_l)'),
                 establecimiento_generalizado=(GA, b"partida_establecimiento='OBLIGATORIO' if regla['establecimientos'] else 'OPCIONAL'", b"partida_establecimiento='OBLIGATORIO'"),
                 m1l_generalizado=(GA, b"vehiculo = 'OBLIGATORIO' if modalidad == '02' and not m1l else 'NO_APLICA'", b"vehiculo = 'OBLIGATORIO' if modalidad == '02' else 'NO_APLICA'"),
                 peso_sin_confirmacion=(GA, b'if not m.peso_confirmado:', b'if False:'),
                 origen_del_navegador=(GA, b"d = dict(fuente=maestro if igual else 'MANUAL', ref=ref)", b'd = dict(fuente=maestro, ref=ref)'),
                 transporte_abierto=(GA, b"resolver_rol_efectivo(db, actor) in ('ADMIN', 'ALMACEN')", b'True'),
                 autocompletado_con_red=(GA, b'from decimal import', b'import urllib\nfrom decimal import'),
                 maestro_gre_sin_permiso=(AMG, b"requerir_permiso('proyectos.editar')", b'obtener_usuario_actual'),
                 migracion_con_valores=(GMA, b"    op.add_column('proyectos'", b"    op.execute('UPDATE productos SET peso_bruto_unitario=1')\n    op.add_column('proyectos'"),
                 ui_sin_resumen=(UIE, b'Confirmar y emitir GRE simulada', b'Emitir'),
                 politica_b_sin_guardian=(PA, b'if fila.politica == SIN_ADICIONAL and not simulador_habilitado(db):', b'if False:'),
                 politica_no_estricta=(PA, b'(gre.politica_aprobacion or OBLIGATORIA) == OBLIGATORIA or actual == OBLIGATORIA', b'actual == OBLIGATORIA'),
                 politica_por_variable=(PA, b'from fastapi import HTTPException', b'import os\nfrom fastapi import HTTPException'),
                 politica_sin_autoridad=(PA, b'if actor.tenant_id is None or not _puede_editar(db, actor):', b'if actor.tenant_id is None:'),
                 politica_lectura_abierta=(PA, b"if actor.tenant_id is None or _rol(db, actor) != 'ADMIN':", b'if actor.tenant_id is None:'),
                 politica_sin_confirmacion=(PA, b'if datos.confirmo is not True:', b'if False:'),
                 politica_sin_version=(PA, b'if datos.version_esperada != version:', b'if False:'),
                 politica_b_fuera_de_ensayo=(PA, b'raise HTTPException(409, SOLO_ENSAYO)', b'pass'),
                 politica_responsable_cualquiera=(PA, b"_rol(db, responsable) != 'ADMIN'", b'False'),
                 politica_sin_auditoria=(PA, b"accion='CAMBIAR_POLITICA_APROBACION_ENTREGA'", b"accion='OTRA'"),
                 politica_organizacion_en_peticion=(APA, b'    confirmo: bool\n', b'    confirmo: bool\n    tenant_id: int | None = None\n'),
                 politica_fuera_de_aislamiento=(PS, b", 'app.api.politica_aprobacion'}:", b'}:'),
                 bd_politica_mutable=(MPA, b"RAISE EXCEPTION 'POLITICA_APROBACION_HISTORIAL_INMUTABLE'", b"RAISE NOTICE 'X'"),
                 migracion_inventa_politica=(MPA, b'    op.execute(GUARDA_POLITICA)\n', b'    op.execute(GUARDA_POLITICA)\n    op.execute("INSERT INTO politicas_aprobacion_entrega SELECT 1")\n'),
                 salida_ignora_politica=(GS, b'        if requiere:\n            if fila.aprobada_por_id is None:', b'        if False:\n            if fila.aprobada_por_id is None:'),
                 aprobacion_libre=(GS, b'if not politica_aprobacion.requiere_aprobacion(fila, politica):', b'if False:'),
                 gre_sin_instantanea=(GS, b'politica_aprobacion=politica, politica_version=version_politica)', b')'),
                 salida_sin_politica=(SE, b'politica_aprobacion=politica, politica_version=version_politica)', b')'),
                 ui_mensaje_generico=(UIP, b'setError(`${actual.numero}: ${actual.flujo.texto}`);', 'setError(`${actual.numero} aún necesita aceptación simulada y aprobación de ensayo.`);'.encode()),
                 ui_politica_como_sunat=(UIC, 'Confirmar cambio de política'.encode(), b'Confirmar SUNAT'),
                 destino_despues_de_matriz=(GA, b'    clase = exigir_destino(t, regla, empresa, _destino(db, actor, t, m, proyecto))\n    estados = exigir_matriz(t, regla)\n', b'    estados = exigir_matriz(t, regla)\n    clase = None\n'),
                 obra_cliente_con_04=(GA, b"        if regla['establecimientos']:\n            raise", b"        if False:\n            raise"),
                 obra_cliente_con_codigo=(GA, b"        if t.llegada.establecimiento:\n            raise HTTPException(422, f'{lugar}", b"        if False:\n            raise HTTPException(422, f'{lugar}"),
                 trece_como_atajo=(GA, b"if clase == PROPIO and t.motivo == '13'", b"if False and t.motivo == '13'"),
                 trece_sin_sustento=(GA, b'len(_texto(t.motivo_descripcion)) < 10', b'len(_texto(t.motivo_descripcion)) < 0'),
                 codigo_de_obra_propuesto=(GA, b"establecimiento=duenio.codigo_establecimiento_sunat if clase in (None, 'ESTABLECIMIENTO_PROPIO') else None", b'establecimiento=duenio.codigo_establecimiento_sunat'),
                 maestro_codigo_no_propio=(MG, b'if codigo is not None and clasificacion != PROPIO:', b'if False:'),
                 migracion_uat008_con_valores=(MG8, b"    op.add_column('proyectos', sa.Column('punto_recepcion'", b"    op.execute(\"UPDATE proyectos SET clasificacion_ubicacion='OBRA_CLIENTE'\")\n    op.add_column('proyectos', sa.Column('punto_recepcion'"),
                 vista_previa_guarda=(GS, b'        finally:\n            sp.rollback()\n        if nueva:', b'        finally:\n            sp.commit()\n        if nueva:'),
                 pdf_anterior_alterado=(GP, "== 'GRE_SIM_DOC_V2':\n        return _generar_v2(vista)".encode(), b"!= 'X':\n        return _generar_v2(vista)"),
                 destino_tras_validacion_oficial=(GS, b'        if regla_destino is not None:\n            gre_simulada_autocompletado.exigir_destino(', b'        if False:\n            ('),
                 vista_previa_sin_rotulo=(UID8, b'No se env', b'Se env'))
    casos.update(areas_gestion_sin_admin=(AO, b"gestionar = rol == 'ADMIN' and _permitido(db, actor, 'areas.gestionar')", b"gestionar = _permitido(db, actor, 'areas.gestionar')"),
                 areas_gestion_con_ver=(AO, b"_permitido(db, actor, 'areas.gestionar')", b"_permitido(db, actor, 'areas.ver')"),
                 areas_lectura_proveedor=(AO, b"if rol == 'PROVEEDOR' or not modulo_empresarial_habilitado(db, actor.tenant_id):", b'if False:'),
                 areas_organizacion_en_peticion=(AAO, b'    activo: bool\n', b'    activo: bool\n    tenant_id: int | None = None\n'),
                 area_otorga_permisos=(AO, b'from fastapi import HTTPException', b'from app.models.authorization import AsignacionPermiso\nfrom fastapi import HTTPException'),
                 area_por_texto=(AO, b"q = q.where(Trabajador.area_organizacional_id.is_(None))", b"q = q.where(Trabajador.area_organizacional_id.is_(None) | Trabajador.area.ilike('%x%'))"),
                 migracion_asigna_por_texto=(MAO, b'    ids = {}\n', b"    op.execute('UPDATE trabajadores SET area_organizacional_id=1')\n    ids = {}\n"),
                 desactivar_sin_comprobar=(AO, b"    if not resultado['puede']:\n        motivos", b"    if False:\n        motivos"),
                 desactivar_ignora_trabajadores=(AO, b"item('trabajadores', trabajadores > 0,", b"item('trabajadores', False,"),
                 desactivar_ignora_pendientes=(AO, b"item('pendientes', pendientes > 0,", b"item('pendientes', False,"),
                 desactivar_sin_bloqueo=(AO, "    a = _area(db, actor, area_id, 'update')\n    if SISTEMA.get(a.codigo) == TECNICA:\n        raise HTTPException(409, 'El área técnica de proveedores no se puede activar".encode(),
                                         "    a = _area(db, actor, area_id)\n    if SISTEMA.get(a.codigo) == TECNICA:\n        raise HTTPException(409, 'El área técnica de proveedores no se puede activar".encode()),
                 area_inactiva_sigue_pidiendo=(AO, b'        config.habilitada = False\n', b'        pass\n'),
                 configuracion_rehabilitada=(ARQ, b'    if habilitada and fila.area_organizacional_id is not None', b'    if False and fila.area_organizacional_id is not None'),
                 autocambio_de_area=(AO, b'    if objetivo_id == actor.id:', b'    if False:'),
                 proveedor_cambia_de_area=(AO, b"    if (u.rol or '').upper() == 'PROVEEDOR':", b'    if False:'),
                 configuracion_sin_almacenes=(AO, b'_autorizar(db, usuario_id, gestionar=True); _exigir_configurador(db, actor)', b'_autorizar(db, usuario_id, gestionar=True)'),
                 migracion_gestion_al_rol=(MAO, b"{'p': ids['areas.ver']}).scalars().all()", b"{'p': ids['areas.gestionar']}).scalars().all()"),
                 migracion_gestor_sin_almacenes=(MAO, b"p.codigo = 'almacenes.editar'", b"p.codigo LIKE '%'"),
                 migracion_sin_guarda_ciclos=(MAO, b"RAISE EXCEPTION 'AREA_JERARQUIA_CICLICA'", b"RAISE NOTICE 'X'"),
                 instalacion_gestion_al_rol=(IC, b"ROLE_PERMISSION_PAIRS_UAT010 = (('ADMIN', 'areas.ver'),)", b"ROLE_PERMISSION_PAIRS_UAT010 = (('ADMIN', 'areas.ver'), ('ADMIN', 'areas.gestionar'))"),
                 areas_fuera_de_aislamiento=(PS, b", 'app.api.areas_organizacionales', 'app.api.politica_aprobacion'}:", b", 'app.api.politica_aprobacion'}:"),
                 ui_solo_area_sin_servidor=(UIAR, b'fijarAlcanceRequerimientos(a.id, d.solo, motivo)', b'Promise.resolve(motivo)'),
                 ui_personas_sumadas=(UIAR, b'>Usuarios</th>', b'>Personas</th>'),
                 # UAT-010B
                 crear_sin_bloqueo=(RQS, b'    alcance_requerimientos.bloquear_y_exigir(\r\n', b'    (lambda *a: None)(\r\n'),
                 bloqueo_sin_for_share=(ALC, b".where(AreaRequerimiento.id == config_id, AreaRequerimiento.tenant_id == actor.tenant_id).with_for_update(read=True)",
                                        b".where(AreaRequerimiento.id == config_id, AreaRequerimiento.tenant_id == actor.tenant_id)"),
                 bloqueo_no_relee_habilitada=(ALC, b'    if fila is None or not fila.habilitada:', b'    if fila is None:'),
                 politica_ignorada=(ALC, b'    if not solo_usuarios_area:\n        return True', b'    if True:\n        return True'),
                 area_otorga_en_toda_area=(ALC, b'return area_del_usuario == area_id or tiene_excepcion', b'return area_del_usuario is not None or tiene_excepcion'),
                 config_sin_area_permitida=(ALC, b'    if area_id is None:\n        return False', b'    if area_id is None:\n        return True'),
                 excepcion_sin_almacenes=(ALC, b"if not (caps['gestionar'] and caps['configurar_requerimientos']):", b"if not caps['gestionar']:"),
                 autoexcepcion=(ALC, b'    if objetivo_id == actor.id:', b'    if False:'),
                 excepcion_global=(ALC, b"scope_mode='RESTRICTED'", b"scope_mode='GLOBAL'"),
                 excepcion_al_rol=(ALC, b'usuario_id=u.id, scope_mode', b'rol_id=u.rol_id, scope_mode'),
                 excepcion_sin_motivo=(ALC, b'actor = _autorizar(db, usuario_id); motivo = _motivo(motivo)\n    u = _objetivo(db, actor, objetivo_id, otorgar=True)',
                                       b'actor = _autorizar(db, usuario_id)\n    u = _objetivo(db, actor, objetivo_id, otorgar=True)'),
                 migracion_uat010b_concede=(MRQ, b"    for tipo in ('area', 'tenant'):", b"    conn.execute(sa.text('INSERT INTO asignaciones_permiso SELECT 1'))\n    for tipo in ('area', 'tenant'):"),
                 migracion_uat010b_encendida=(MRQ, b"server_default=sa.text('false')", b"server_default=sa.text('true')"),
                 reversion_sin_guarda=(MRQ, b'    if encendidas or activas:', b'    if False:'),
                 nuevo_requerimiento_ofrece_todo=(UINR, b'.filter(a => a.puede_pedir !== false)', b''),
                 asociacion_sin_releer=(ALC, b'AreaRequerimientoAlmacen.almacen_id == almacen_id)) is not True:', b'AreaRequerimientoAlmacen.almacen_id == almacen_id)) is None:'),
                 seleccion_sin_alcance=(RQS, b'    alcance_requerimientos.exigir_seleccion(\r\n', b'    (lambda *a: None)(\r\n'),
                 # Pre-integración
                 proveedor_lee_operativos=(ALO, b'def almacenes_operativos(db: Session = Depends(get_db), actor: Usuario = Depends(usuario_interno)):',
                                           b'def almacenes_operativos(db: Session = Depends(get_db), actor: Usuario = Depends(obtener_usuario_actual)):'),
                 proveedor_no_excluido=(ALO, b"    if rol == 'PROVEEDOR':", b"    if rol == 'NINGUNO':"))
    for n, (r, v, w) in casos.items(): caso(n, st=libre(r), lee=mod(r, v, w))
    uno = next(iter(s['archivos'])); caso('archivo_alterado', lee=lambda p: leer(p) + b' ' if p == uno else leer(p)); caso('cambio_no_declarado', ca=camb + ['backend/app/services/sin_declarar.py'])
    otro = next(p for p in previo['reemplaza'] if p not in s['archivos']); caso('archivo_v10_alterado', lee=lambda p: leer(p) + b' ' if p == otro else leer(p))
    caso('se_declara_activo', st={**s, 'activo': True}); caso('se_declara_gate', st={**s, 'gate_activo': True}); caso('deja_de_ser_candidato', st={**s, 'estado': 'ACTIVO'})
    def gate(p):
        if p != GATE: return leer(p)
        g = json.loads(leer(p)); g['version'] = 'KARDEX_V10_GATE'; return json.dumps(g).encode()
    caso('gate_activo_reemplazado', lee=gate)
    return res


def main():
    accion = sys.argv[1]; previo = json.loads(PREVIO.read_text(encoding='utf-8'))
    if accion == 'sellar':
        leer, camb = actual(); archivos = {}
        for p in sorted(set(camb)):
            try: b0 = sha(git('show', f'{BASE}:{p}'))
            except subprocess.CalledProcessError: b0 = None
            archivos[p] = dict(sha256=sha(leer(p)), sha256_base=b0)
        SELLO.write_text(json.dumps(dict(id=ID, estado='CANDIDATO', activo=False, gate_activo=False, gate_activo_vigente='AUTHORIZATION_GATE_V6', aviso='No aprueba estos archivos bajo el gate V6 ni bajo KARDEX_V10_INTEGRATION_SUCCESSOR_V1, que deben seguir fallando sobre esta rama. Activar requiere autorización independiente.', base=BASE, sello_previo=sha(PREVIO.read_bytes()), archivos=archivos), indent=1, ensure_ascii=False), encoding='utf-8')
        print('SELLADO', len(archivos)); return 0
    s = json.loads(SELLO.read_text(encoding='utf-8')); leer, camb = actual(); comprobar(s, leer, camb, previo)
    import kardex_v10_successor_contract as previo_mod
    _, c10 = previo_mod.cargar(); c10.todo(c10.L, previo['rutas_invariantes'])
    sal = dict(contrato=ID, estado=s['estado'], archivos=len(s['archivos']), V10_invariantes='PASS', activo=False, gate_activo=False)
    if '--negative-controls' in sys.argv:
        r = controles(s, previo); sal['propios'] = f'{sum(r.values())}/{len(r)}'; sal['no_detectadas'] = [k for k, v in r.items() if not v]
        assert not sal['no_detectadas'], sal['no_detectadas']
    print(json.dumps(sal, ensure_ascii=False)); return 0


if __name__ == '__main__':
    raise SystemExit(main())
