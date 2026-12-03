#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
for p in python3 gcc g++ ar; do
 command -v "$p" >/dev/null || { echo "Dependance manquante : $p (Ubuntu/Debian : sudo apt install build-essential python3)"; exit 1; }
done
bash build.sh
exec python3 -u src/launch.py "$@"
