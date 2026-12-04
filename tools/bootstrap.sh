#!/usr/bin/env bash
# recria o venv (o sandbox zera .venv entre sessões)
set -e
cd "$(dirname "$0")/.."
python3 -m venv .venv
.venv/bin/pip install -q -r requirements.txt
echo "venv pronto"
