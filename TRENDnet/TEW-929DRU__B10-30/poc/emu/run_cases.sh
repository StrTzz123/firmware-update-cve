#!/bin/bash
# run_cases.sh <workdir> <emu-dir>
# Runs the three PoC cases inside <workdir>/jail with the images in <workdir>/x/forge and stores the
# transcripts in <workdir>/logs/case_<label>.txt.  One bwrap/qemu-aarch64 process tree at a time.
set -euo pipefail
W=$1; E=$2
J="$W/jail"; F="$W/x/forge"
mkdir -p "$W/logs"
run() {   # <label> <image>
  local label=$1 img=$2 log="$W/logs/case_$1.txt"
  {
    echo "# $(date '+%Y-%m-%d %H:%M:%S %z') host=$(hostname) qemu=$(qemu-aarch64 --version | head -1)"
    echo "# jail: bwrap --unshare-user --unshare-pid --unshare-net --unshare-ipc --unshare-uts --uid 0 --gid 0 --ro-bind <jail> / --dev /dev --tmpfs /tmp --bind <jail>/proc /proc --ro-bind <images dir> /images -- /xh /bin/busybox sh /poc_case.sh $label $img"
    timeout 900 "$E/jail_run.sh" "$J" "$F" /poc_case.sh "$label" "$img" < /dev/null 2>&1 || true
    echo "# harness exit status: $?"
  } > "$log" 2>&1
  echo "--- $label: $(grep -c . "$log") transcript lines -> $log"
}
run vendor_original /images/TEW-929DRU_v1.0.0.15.bin
run poc_backdoored  /images/TEW-929DRU_v1.0.0.15_POC.bin
run poc_stale_crc   /images/TEW-929DRU_v1.0.0.15_POC_stale_crc.bin
