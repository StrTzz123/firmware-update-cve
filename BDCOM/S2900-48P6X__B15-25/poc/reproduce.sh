#!/usr/bin/env bash
# Reproduce the PoC: unpack -> craft images -> static cross-checks -> vendor validator under Unicorn -> screenshots.
# Usage: bash reproduce.sh <BD_3954_interAptiv_2.2.0F_103119.bin> <scratch_dir> [evidence_dir] [--shots]
# Needs: 7z, python3 with unicorn + capstone (analysis server: ~/.conda/envs/iotverify/bin/python), node for --shots.
set -euo pipefail
BIN=$1; WORK=$2; EVID=${3:-}; SHOTS=${4:-}
PY=${PYTHON:-$HOME/.conda/envs/iotverify/bin/python}
HERE=$(cd "$(dirname "$0")" && pwd)
ROOT=$(cd "$HERE/.." && pwd)
export PATH=$HOME/.conda/envs/iotverify/bin:$PATH
mkdir -p "$WORK"
[[ -n $EVID ]] && mkdir -p "$EVID"
run() { echo "\$ $*"; "$@"; echo; }

run "$PY" -I -u "$HERE/unpack_bdco.py" "$BIN" "$WORK"
run "$PY" -I -u "$HERE/craft_images.py" "$BIN" "$WORK/images"
run "$PY" -I -u "$HERE/verify_static.py" "$BIN" "$WORK/payload/firmware.bin" "${EVID:-$WORK/evidence}"
if [[ -n $EVID ]]; then
  run "$PY" -I -u "$HERE/emu_check_image.py" "$WORK/payload/firmware.bin" "$WORK/images" \
      --json "$EVID/emu_results.json" --full-with-prefix-len 2>&1 | tee "$EVID/emu_run.log"
  if [[ $SHOTS == --shots ]]; then
    run "$PY" -I "$HERE/make_shots.py" "$ROOT" "$(dirname "$HERE")/../../tools/shot/shot.py" 2>/dev/null \
      || run "$PY" -I "$HERE/make_shots.py" "$ROOT" "$HOME/FirmwareUpdateAudit/tools/shot/shot.py"
  fi
else
  run "$PY" -I -u "$HERE/emu_check_image.py" "$WORK/payload/firmware.bin" "$WORK/images" --full-with-prefix-len
fi
echo "scratch directory $WORK can be deleted now"
