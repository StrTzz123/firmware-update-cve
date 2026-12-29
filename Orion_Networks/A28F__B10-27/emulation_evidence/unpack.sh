#!/bin/bash
set -eu
. "$HOME/lab_runs/B10-27/out/env.sh"
date -Is > "$OUT/start.txt"
pgrep -a qemu-system | awk '{print $1,$2}' > "$OUT/qemu-before.txt"
sha256sum sample.fw > "$OUT/sample.sha256"
{
  cat "$OUT/start.txt" "$OUT/sample.sha256"
  file sample.fw
  unzip -l sample.fw
  unzip -o sample.fw -d _work/package
  cat _work/package/README_first.txt
  echo
  for f in _work/package/*; do
    echo "=== $f ==="
    sha256sum "$f"
    file "$f"
    head -c 128 "$f" | od -Ax -tx1z
    tail -c 64 "$f" | od -Ax -tx1z
    readelf -h "$f" || :
    if [[ "$f" != *.txt ]]; then HOME="$W/home" binwalk "$f" || :; fi
  done
} > "$OUT/layout.txt" 2>&1
