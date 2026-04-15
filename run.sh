#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"

# Auto-setup
if [ ! -d .venv ]; then
    echo "Creando entorno virtual..."
    python3 -m venv .venv
    .venv/bin/pip install -q -U pip setuptools wheel
    echo "Instalando dependencias (incluye modelos ML, puede tomar unos minutos)..."
    .venv/bin/pip install -q -r requirements.txt
    echo "Instalación completa."
fi

mkdir -p input output

echo "Iniciando pdftomd en http://localhost:${PORT:-8501}"
exec .venv/bin/streamlit run app.py \
    --server.headless true \
    --server.address "${HOST:-0.0.0.0}" \
    --server.port "${PORT:-8501}" \
    --browser.gatherUsageStats false
