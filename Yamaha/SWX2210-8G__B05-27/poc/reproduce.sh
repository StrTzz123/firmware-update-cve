#!/usr/bin/env bash
# Rebuild every artefact of this report from the vendor file (opened read-only) in a scratch directory.
# Usage: bash reproduce.sh <swx2210-8g.bin> [work_dir] [evidence_dir]
# The emulator exits 0 whenever it ran to completion; the verdict is the vendor code's own behaviour
# (the "VERDICT:" line: whether rom_write() was reached). A crash/timeout aborts this script.
set -euo pipefail
FW=${1:?vendor file}; WORK=${2:-_work}; EV=${3:-evidence}
PY=$HOME/.conda/envs/iotverify/bin/python          # unicorn 2.1.4 + capstone 5.0.6
HERE=$(cd "$(dirname "$0")" && pwd)
mkdir -p "$WORK/unpack" "$WORK/images" "$EV"

python3 -I "$HERE/unpack.py" "$FW" "$WORK/unpack" | tee "$EV/unpack.log"
python3 -I "$HERE/forge.py" "$FW" "$WORK/images" | tee "$EV/forge.log"

run() {                                            # label, emulator options...
  local label=$1; shift
  timeout 300 "$PY" -I "$HERE/emu_firmup.py" "$WORK/unpack/app.bin" "$WORK/unpack/dec.bin" "$@" > "$EV/emu_$label.log" 2>&1
  tail -n +5 "$EV/emu_$label.log"
}
run vendor_same_rev "$FW"                          # control: genuine file, same revision -> not written
run vendor_as_new --running 1,2,13,0 "$FW"         # control: genuine file, older running image -> written
run forged "$WORK/images/forged.bin"               # attacker-built image -> written
run stale_crc "$WORK/images/forged_stale_crc.bin"  # tampered, CRC not recomputed -> rejected
run downgrade_denied --revdown 0 "$WORK/images/forged_old.bin"
run downgrade_allowed --revdown 1 "$WORK/images/forged_old.bin"
run plain_cli "$WORK/images/forged_plain.bin"      # no XOR layer on the CLI/HTTP path -> rejected
run stale_crc_state1 --dlstate 1 "$WORK/images/forged_stale_crc.bin"   # CRC step skipped when state word is 1

"$PY" -I "$HERE/verify_static.py" "$FW" "$WORK" "$EV" > "$EV/static_checks.stdout"
echo "evidence written to $EV: $(ls "$EV" | tr '\n' ' ')"
