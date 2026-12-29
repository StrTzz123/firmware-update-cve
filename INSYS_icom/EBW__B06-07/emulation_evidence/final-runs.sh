#!/usr/bin/env bash
set -euo pipefail
export DUAL_NIC=1
for MODEL in ebw lte; do
  export MODEL LABEL="$MODEL"
  bash "$OUT/prepare-test.sh"
  python "$OUT/vm.py" "$MODEL"
done
for f in console.log netstat.txt probes.txt probes.verbose https.txt https.verbose host-ss.txt qemu.cmd qemu.log run.json; do
  cp "$OUT/ebw/$f" "$OUT/$f"
done
