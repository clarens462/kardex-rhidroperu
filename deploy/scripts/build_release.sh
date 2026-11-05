#!/usr/bin/env bash
# Build a release folder on the build machine (Node 22+): repository sources + compiled frontend. No secrets, no .env.
set -euo pipefail
ROOT=$(cd "$(dirname "$0")/../.." && pwd); OUT=${1:?destino}
[ ! -e "$OUT" ] || { echo "el destino ya existe: no se sobrescribe"; exit 2; }
( cd "$ROOT/frontend" && npm ci --no-audit --no-fund && npm run build )
"${PYTHON:-python3}" "$ROOT/deploy/scripts/package_release.py" "$OUT"
