#!/bin/bash
# B10-27 - reproduce the report from scratch (read-only on the firmware).
#   bash poc/emu/run.sh <NOS_4.15.1584.A28F-WEB.002.20190227.zip> <scratch_dir>
# <scratch_dir> must not exist; it receives package/, images/, forged/ (delete it afterwards).
set -euo pipefail
ZIP=$1
WORK=$2
RD=$(cd "$(dirname "$0")/../.." && pwd)
PY=$HOME/.conda/envs/iotverify/bin/python
[ -e "$WORK" ] && { echo "refusing to reuse $WORK" >&2; exit 2; }
mkdir -p "$WORK"
cd "$RD"
echo "== sha256 of the package"; sha256sum "$ZIP"
echo "== 1. unpack"; "$PY" -I poc/unpack.py "$ZIP" "$WORK"
echo "== 2. forge"; "$PY" -I poc/forge_image.py "$WORK/package" "$WORK/forged"
echo "== 3. emulate the vendor gates"; "$PY" -I poc/emu/emu_gates.py "$WORK"
