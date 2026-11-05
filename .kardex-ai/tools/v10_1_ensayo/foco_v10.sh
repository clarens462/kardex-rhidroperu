#!/usr/bin/env bash
# Regresiones focalizadas por etapas. Resumen por suite en logs/foco.txt: PASS/FAIL contados de su salida. Uso: foco_v10.sh api|p0|base|ab|multi
RZ=/d/proyectos/kardex-rhidroperu; E=$RZ/.kardex-ai/diagnostics; K=$E/comercial-post-v9/integracion; M=$E/comercial-multicliente-v1; I=$E/v10-demo-local/integ; L=/d/KardexV10Local/logs; H=/d/KardexV10Local/herramientas; PY=$RZ/backend/.venv/Scripts/python.exe; W=D:/KardexIntegracionV10/backend; PG="/c/Program Files/PostgreSQL/18/bin"; G=/d/KardexV2Dev/tmp/v10-reg
export KARDEX_CABEZA=b4c5d6e7f8a9 PYTHONIOENCODING=utf-8 PYTHONUTF8=1 PYTHONDONTWRITEBYTECODE=1 KARDEX_CANDIDATO=D:/KardexIntegracionV10 KARDEX_ENSAYO_RECIBO=D:/KardexV2Dev/tmp/v10-reg/RECIBO_ENSAYO.json
res() { echo "$1: $(grep -c '^PASS' "$2") PASS, $(grep -c '^FAIL' "$2") FAIL | $(tail -1 "$2" | cut -c1-110)" >> $L/foco.txt; }
pyt() { echo "$1: $(tail -3 "$2" | grep -E 'passed|failed|error|skipped' | tail -1 | cut -c1-120) | $(tail -1 "$2" | cut -c1-20)" >> $L/foco.txt; }
hist() { P0_STORAGE=D:/KardexV2Dev/tmp/mc-storage bash "$K/hist3.sh" "$@"; }
case "$1" in
 api)
  bash $H/correr_regresion_v10.sh api; res api_78 $L/h-api.txt
  bash $H/correr_regresion_v10.sh fallos; res fallos_27 $L/h-fallos.txt
  bash $H/correr_regresion_v10.sh carrera; res carrera_47 $L/h-carrera.txt
  bash $H/correr_regresion_v10.sh ui; res ui_v2_52 $L/h-ui.txt ;;
 p0)
  "$PY" $I/preparar_seguridad.py > $L/h-seg-prep.txt 2>&1; echo "seg_preparar: exit $? $(tail -1 $L/h-seg-prep.txt | cut -c1-100)" >> $L/foco.txt
  hist $W kardex_p0_int $L/h-arq.txt tests/test_authorization_architecture.py -k "test_provider_direct_global_grants_cannot_enter_internal_permission_operations or test_http_provider_direct_grant_cannot_bypass_project_role_boundary or test_admin_configures_and_revokes_membership_atomically_without_role_change or test_report_catalog_cannot_bypass"; pyt arquitectura $L/h-arq.txt
  export P0_SALIDA=$(cygpath -w $L/matriz_empresas.jsonl); hist $W kardex_p0_int $L/h-emp.txt --rootdir=$W $(cygpath -w $K/test_empresas_p0.py); pyt empresas_p0 $L/h-emp.txt
  export P0_SALIDA=$(cygpath -w $L/matriz_p0.jsonl); hist $W kardex_p0_int $L/h-mat.txt --rootdir=$W -s $(cygpath -w $K/test_matriz_p0.py); pyt matriz_p0 $L/h-mat.txt; "$PY" -I "$K/analizar_matriz_int.py" $(cygpath -w $L/matriz_p0.jsonl) > $L/h-mat-an.txt 2>&1; echo "matriz_analisis: exit $? $(tail -1 $L/h-mat-an.txt | cut -c1-140)" >> $L/foco.txt ;;
 base)
  T="tests/test_multi_tenant_internal_files.py tests/test_multi_tenant_end_to_end.py tests/test_multi_tenant_warehouse.py tests/test_m05_final_integration.py tests/test_m05_qa_closeout.py tests/test_onboarding_inventario_m05.py"; D="--deselect tests/test_multi_tenant_internal_files.py::test_windows_junction_escape_rejected"
  PGPASSWORD=$(tr -d '\r\n' < $G/secrets/postgres_superuser.txt); export PGPASSWORD
  for b in kardex_p0_base kardex_p0_nuevo; do "$PG/psql.exe" -h 127.0.0.1 -p 55491 -U postgres -d postgres -w -c "DROP DATABASE IF EXISTS $b WITH (FORCE)" -c "CREATE DATABASE $b TEMPLATE kardex_p0_int" > /dev/null 2>&1; done
  (export KARDEX_ENTREGA_LEGADO=1 KARDEX_GRE_ENSAYO_SALIDA=1; hist D:/KardexBase759/backend kardex_p0_base $L/h-inv-base.txt --tb=line $T $D); pyt inventario_base_759a3b1 $L/h-inv-base.txt
  (export KARDEX_ENTREGA_LEGADO=1 KARDEX_GRE_ENSAYO_SALIDA=1 P0_STORAGE=D:/KardexV2Dev/tmp/mc-storage; bash $I/pytest/hist_foco.sh $W kardex_p0_nuevo $L/h-inv-nuevo.txt --tb=line $T $D); pyt inventario_nuevo $L/h-inv-nuevo.txt ;;
 ab)
  export KARDEX_RESULTADOS=$(cygpath -w $L/ab); mkdir -p $L/ab; export KARDEX_ENSAYO_RECIBO=; cd $M
  for n in a b; do D=/d/KardexV2Dev/tmp/v9-cli-$n; [ -f "$D/pgdata/postmaster.pid" ] && "$PG/pg_ctl.exe" -D "$D/pgdata" -m fast -w -t 60 stop > /dev/null 2>&1; "$PY" instalar_ensayo.py $n D:/KardexIntegracionV10/deploy/sql/ROLES_PRESTEP.sql > $L/ab-$n-inst.txt 2>&1; echo "inst_$n: $(grep -c INSTALACION $L/ab-$n-inst.txt) exit $?" >> $L/foco.txt; "$PY" $H/ab_v10.py operar $n > $L/ab-$n-op.txt 2>&1; res operar_$n $L/ab-$n-op.txt; done
  for s in "gre a" "gre b" "hse a" "hse b" "backup a" "backup b" cruce areas externa otros; do t=$(echo $s | tr ' ' _); "$PY" $H/ab_v10.py $s > $L/ab-$t.txt 2>&1; res $t $L/ab-$t.txt; done
  export KARDEX_ENSAYO_RECIBO=D:/KardexV2Dev/tmp/v9-cli-b/recibo.json; bash "$K/ejecutar_v10.sh" kardex_cliente_b 55482 $L/ab-zona.txt "$M/test_zona_v9.py"; pyt zona_v9 $L/ab-zona.txt
  export KARDEX_ENSAYO_RECIBO=D:/KardexV2Dev/tmp/v9-cli-a/recibo.json; bash "$K/ejecutar_v10.sh" kardex_cliente_a 55481 $L/ab-worker.txt "$M/test_worker_v9.py"; pyt worker_cdr $L/ab-worker.txt ;;
 multi)
  cd $I/multicliente; "$PY" -u pruebas_multicliente.py semilla > $L/mc-semilla.txt 2>&1; echo "mc_semilla: exit $? $(tail -1 $L/mc-semilla.txt | cut -c1-120)" >> $L/foco.txt; "$PY" -u pruebas_multicliente.py api > $L/mc-api.txt 2>&1; res multicliente_api $L/mc-api.txt; "$PY" -u pruebas_multicliente.py parar > /dev/null 2>&1 ;;
esac
