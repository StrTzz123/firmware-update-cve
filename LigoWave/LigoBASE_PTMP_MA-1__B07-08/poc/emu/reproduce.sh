#!/bin/bash
# B07-08 - LigoWave LigoBASE PTMP (MA-1) v7.55: boot the vendor userland in qemu-system-arm and
# run the factoryd TCP/7777 PoC against it.  Tested on the Tsinghua server (QEMU 10.2.1).
#
#   bash poc/emu/reproduce.sh <LigoBASE_PTMP.MA-1.v7.55-1.47069.img> <scratch_dir>
#
# Output in <scratch_dir>/run/: console.log (guest serial), poc_transcript.txt (client side),
# qemu-command.txt, run.json.  One VM at a time; the script terminates QEMU when done.
set -euo pipefail
FW=$1
W=$2
HERE=$(cd "$(dirname "$0")/.." && pwd)          # .../poc
export PATH="$HOME/.conda/envs/iotverify/bin:$PATH"
PY="$HOME/.conda/envs/iotverify/bin/python"
K="$HOME/datasets/kernels/arm_virt"

mkdir -p "$W"
# 1) uImage (64-byte header) -> UBI (PEB 131072) -> UBIFS volume "rootfs"; keeps rwx bits, no chown
[ -d "$W/ubi/1411711966/rootfs" ] || "$PY" -I "$HERE/extract_ubi.py" "$FW" "$W/ubi"

# 2) pack rootfs + lab scripts into an initramfs, boot, wait for the vendor factoryd listener,
#    send the PoC over the forwarded port, dump the guest state, power off
"$PY" -I "$HERE/emu/runpoc.py" "$W/ubi/1411711966/rootfs" "$K" "$HERE/emu/guest" \
    "$HERE/factoryd_7777_poc.py" "$W/run"

echo "--- transcript ($W/run/poc_transcript.txt)"
cat "$W/run/poc_transcript.txt"
echo "--- guest state"
tr -d '\r' < "$W/run/console.log" | sed 's/\x1b\[[0-9;]*[a-zA-Z]//g' | sed -n '/== LAB POC GUEST STATE/,/== LAB END POC/p'
pgrep -a qemu-system | command grep -F 'B07-08-poc' && echo "WARNING: VM still running" || echo "VM stopped"
