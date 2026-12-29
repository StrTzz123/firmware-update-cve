#!/bin/bash
# B02-08 PoC, complete run (benign markers only, no real device involved).
#   usage: run.sh <empty scratch dir> <vendor .swu>
# Steps: unpack the image, build the emulated eMMC + the attacker USB stick, boot the
# unmodified firmware once in QEMU with the stick attached (full system), then run the
# vendor swupdate under qemu-arm on a forged, unsigned .swu (user mode).
# Needs: qemu-system-arm, qemu-arm, cpio, gzip, debugfs, mkfs.ext4, bwrap, python3.
set -euo pipefail
HERE=$(cd "$(dirname "$0")" && pwd)
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
W=$(mkdir -p "$1" && cd "$1" && pwd); FW=$(cd "$(dirname "$2")" && pwd)/$(basename "$2")
mkdir -p "$W/logs"
[ -e "$W/scripts" ] || ln -s "$HERE" "$W/scripts"       # scripts stay in poc/emu
bash "$HERE/extract.sh" "$W" "$FW"
bash "$HERE/build_poc.sh" "$W" "$W/scripts" > "$W/logs/build.log" 2>&1
tail -3 "$W/logs/build.log"
python3 "$HERE/poc_vm.py" "$W" "$W/run-poc" 240 2>&1 | tee "$W/logs/run-poc.log"
bash "$HERE/l2_run.sh" "$W" "$FW" > "$W/logs/l2_stdout.log" 2>&1
echo "evidence: $W/run-poc/{console.log,guest.log,result.json,qemu.cmd}  $W/l2/transcript.txt"
