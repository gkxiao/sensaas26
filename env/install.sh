#!/usr/bin/env bash
# Run inside the activated conda/mamba env (mamba activate sensaas26).
set -e
DIR="$(cd "$(dirname "$0")" && pwd)"

# 1) pip part (open3d 0.20.0 + its transitive deps)
python -m pip install --no-input -r "$DIR/requirements.txt"

# 2) env-level noise filter: the legacy sensaas scripts contain non-raw regex
#    literals ('\s+', '\.', ...) which raise 94 SyntaxWarnings on Python >= 3.12.
ACTIVATE_D="$CONDA_PREFIX/etc/conda/activate.d"
mkdir -p "$ACTIVATE_D"
cat > "$ACTIVATE_D/sensaas_py313_compat.sh" <<'SH'
# Legacy sensaas scripts contain non-raw regex literals ('\s+', '\.', ...) that emit
# 94 SyntaxWarning lines on Python 3.12+. Silence them for this environment only.
if [ -z "${PYTHONWARNINGS:-}" ]; then
    export PYTHONWARNINGS="ignore::SyntaxWarning"
fi
SH

# 2b) site-level safety net: also silence them when the env python is called by
#     absolute path / `conda run` without activation (respects a user-set PYTHONWARNINGS).
PTH="$(python -c 'import site; print(site.getsitepackages()[0])')/zz_sensaas_silence.pth"
echo 'import os, warnings; os.environ.get("PYTHONWARNINGS") or warnings.filterwarnings("ignore", category=SyntaxWarning)' > "$PTH"
echo "wrote $PTH"

# 3) self-check
python - <<'PY'
import sys, numpy, rdkit, open3d
print("python  :", sys.version.split()[0], sys.executable)
print("rdkit   :", rdkit.__version__)
print("numpy   :", numpy.__version__)
print("open3d  :", open3d.__version__)
assert sys.version_info[:2] == (3, 13)
assert rdkit.__version__.startswith("2026.09"), "expected rdkit 2026.09.x"
assert numpy.__version__.startswith("2.")
assert open3d.__version__ == "0.20.0"
print("OK")
PY
perl -e 'print "perl    : $]\n"'
