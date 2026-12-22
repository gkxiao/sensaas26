#!/usr/bin/env bash
# Thin wrapper: put the sensaas26 python (with RDKit) on PATH and exec the main script.
# Usage: run_scaffold_hop.sh -ref ref.sdf -atoms "2 3 4 5 22 23 18 20 21" [-db all] ...
set -euo pipefail
SKILL_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
ENV_DIR="${SENSAAS_ENV:-/public/gkxiao/software/miniforge3/envs/sensaas26}"
export PATH="$ENV_DIR/bin:$PATH"
export PYTHONWARNINGS="${PYTHONWARNINGS:-ignore::SyntaxWarning}"
exec python "$SKILL_DIR/scripts/scaffold_hop.py" "$@"
