#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
(cd backend && ../.venv/bin/pytest -q)
(cd frontend && npm test && npm run build)
.venv/bin/python scripts/evaluate.py
.venv/bin/python scripts/check_runs.py
.venv/bin/python scripts/version_corpus.py --check
if [[ -f data/external/cuad/data.zip ]]; then
  .venv/bin/python scripts/prepare_corpus.py --check
else
  echo "Corpus source check skipped: run scripts/fetch_cuad.py to download CUAD."
fi
