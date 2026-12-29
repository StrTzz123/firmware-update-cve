#!/bin/bash
set -euo pipefail
source "$HOME/lab_runs/B13-23/out/env.sh"
mode="$1"
mkdir -p "$OUT/$mode"
"$PY" "$OUT/prepare.py" "$mode"
"$PY" "$OUT/mkinitrd.py" "$mode" > "$OUT/$mode/pack.log"
gzip -dc "$W/root.cpio.gz" | cpio -it > "$W/archive.list" 2>> "$OUT/$mode/pack.log"
wc -l "$W/archive.list" >> "$OUT/$mode/pack.log"
sha256sum "$W/root.cpio.gz" >> "$OUT/$mode/pack.log"
"$PY" "$OUT/runvm.py" "$mode"
