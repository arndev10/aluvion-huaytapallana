#!/usr/bin/env bash
# Corre SFINCS (Docker, imagen oficial de Deltares) en una carpeta de modelo armada por scripts/03.
# Uso (Git Bash en Windows, o bash en Linux/macOS):  bash scripts/04_correr_sfincs.sh modelos/huayta-chuspi-q1107-n040
# Requisito: Docker Desktop abierto. La imagen pesa ~220 MB y se baja sola la primera vez.
set -euo pipefail
carpeta="$(cd "$1" && (pwd -W 2>/dev/null || pwd))"  # pwd -W da la ruta de Windows en Git Bash
# MSYS_NO_PATHCONV evita que Git Bash convierta /data en una ruta de Windows
MSYS_NO_PATHCONV=1 docker run --rm -v "${carpeta}:/data" deltares/sfincs-cpu:latest > "$1/sfincs_log.txt" 2>&1
echo "SFINCS terminó → $1 (log en sfincs_log.txt)"
