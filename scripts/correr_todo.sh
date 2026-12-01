#!/usr/bin/env bash
# Repite el análisis completo: datos → OSM → 5 modelos → SFINCS → análisis.
# Uso: bash scripts/correr_todo.sh   (desde la raíz del repo, con pixi instalado y Docker abierto)
set -euo pipefail
pixi run python scripts/01_bajar_datos.py      # necesita GEE_PROJECT en .env (ver .env.example)
pixi run python scripts/02_bajar_osm.py

# carpeta | laguna | caudal pico m³/s | volumen m³ | n de Manning
while read -r carpeta laguna pico volumen manning; do
  pixi run python scripts/03_armar_modelo.py "modelos/$carpeta" --laguna "$laguna" --pico "$pico" --volumen "$volumen" --manning "$manning"
  bash scripts/04_correr_sfincs.sh "modelos/$carpeta"
done <<'TABLA'
huayta-chuspi-q1107-n040  chuspicocha 1107 502857  0.04
huayta-chuspi-q1107-n080  chuspicocha 1107 502857  0.08
huayta-lazo-v963-n040     lazohuntay  937  962813  0.04
huayta-lazo-v1500-n040    lazohuntay  1471 1500000 0.04
huayta-lazo-v1500-n080    lazohuntay  1471 1500000 0.08
TABLA

pixi run python scripts/05_analisis.py
