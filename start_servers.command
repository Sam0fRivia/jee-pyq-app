#!/bin/bash
set -euo pipefail

cd "$(dirname "$0")"

export TRANSFORMERS_OFFLINE=1
export HF_HUB_OFFLINE=1

/Users/Samyak/jee_pyq_app/.venv/bin/python -m uvicorn api.main:app --reload --port 8001 &

cd frontend
npm run dev
