#!/usr/bin/env bash
# Regresiones históricas, copias sin modificar, bajo el nuevo contrato: el recibo llega solo por entorno. Uso: correr_regresion_v10.sh fallos|carrera|ui|caso14
export KARDEX_ENSAYO_RECIBO=D:/KardexV2Dev/tmp/v10-reg/RECIBO_ENSAYO.json PYTHONIOENCODING=utf-8 PYTHONUTF8=1
PY=/d/proyectos/kardex-rhidroperu/backend/.venv/Scripts/python.exe; K=/d/proyectos/kardex-rhidroperu/.kardex-ai/diagnostics/comercial-post-v9/integracion; D=/d/proyectos/kardex-rhidroperu/.kardex-ai/diagnostics/v10-demo-local/integ/regresion; L=/d/KardexV10Local/logs
cd "$D" || exit 1
para() { "$PY" v7_instance.py parar > /dev/null 2>&1; for X in $(netstat -ano | grep -E ":8032 .*LISTENING" | awk '{print $NF}' | sort -u); do taskkill //T //F //PID "$X" > /dev/null 2>&1; done; }
prep() { para; "$PY" v7_instance.py clon > /dev/null 2>&1 && "$PY" v7_instance.py migrar > /dev/null 2>&1 && "$PY" "$K/fijar_logins.py" kardex_v7_cand > /dev/null 2>&1; }
case "$1" in
 fallos) prep; timeout 500 "$PY" -u pruebas_fallos_v7.py > $L/h-fallos.txt 2>&1; para; tail -1 $L/h-fallos.txt | cut -c1-160; grep "^FAIL" $L/h-fallos.txt | cut -c1-240 ;;
 carrera) prep; "$PY" v7_instance.py api > /dev/null 2>&1; timeout 560 "$PY" -u pruebas_carrera_v7.py > $L/h-carrera.txt 2>&1; para; tail -1 $L/h-carrera.txt | cut -c1-160; grep "^FAIL" $L/h-carrera.txt | cut -c1-240 ;;
 ui) prep; "$PY" v7_instance.py api > /dev/null 2>&1; "$PY" v7_instance.py build > /dev/null 2>&1; "$PY" v7_instance.py web > /dev/null 2>&1; timeout 560 "$PY" -u ui_v2_suite.py > $L/h-ui.txt 2>&1; para; for X in $(netstat -ano | grep -E ":5198 .*LISTENING" | awk '{print $NF}' | sort -u); do taskkill //T //F //PID "$X" > /dev/null 2>&1; done; tail -1 $L/h-ui.txt | cut -c1-160; grep "^FAIL" $L/h-ui.txt | cut -c1-240 ;;
 api) prep; "$PY" v7_instance.py api > /dev/null 2>&1; timeout 400 "$PY" -u pruebas_v7.py > $L/h-api.txt 2>&1; para; tail -1 $L/h-api.txt | cut -c1-160; grep "^FAIL" $L/h-api.txt | cut -c1-240 ;;
 caso14) prep; "$PY" v7_instance.py api > /dev/null 2>&1; "$PY" -u /d/KardexV10Local/herramientas/caso14_v10.py; para ;;
esac
