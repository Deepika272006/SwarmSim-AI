#!/usr/bin/env bash

set -e

cd "$(dirname "$0")"

if [ -f "$HOME/swarm-env/bin/activate" ]; then
    source "$HOME/swarm-env/bin/activate"
elif [ -f ".venv/bin/activate" ]; then
    source ".venv/bin/activate"
fi

mkdir -p data/media/files
mkdir -p data/mission_archive
mkdir -p logs
mkdir -p results/benchmarks
mkdir -p results/validation
mkdir -p frontend/live

echo "=========================================="
echo "           SWARMSIM AI"
echo "     Intelligence Beyond Flight"
echo "=========================================="
echo ""
echo "Website: http://127.0.0.1:8000/home"
echo "API:     http://127.0.0.1:8000/docs"
echo ""
echo "Press Ctrl+C to stop the server."
echo ""

exec python -m uvicorn \
    backend.app.commander.geospatial_api:app \
    --host "${HOST:-0.0.0.0}" \
    --port "${PORT:-8000}"
