#!/bin/bash
set -eu
source "$HOME/lab_runs/B13-23/out/env.sh"
{
  sha256sum sample.fw
  file sample.fw
  od -Ax -tx1z -N 160 sample.fw
  tail -c 128 sample.fw | od -Ax -tx1z
  cat out/binwalk.txt out/ubi.txt
  cd "$ROOT"
  grep -E '^(21|BOARDCARD_NAMES|Revision)' etc/fw.info
  for path in init bin/busybox bin/pc bin/cspd bin/httpd bin/httpds bin/fw_flashing lib/ld-uClibc-0.9.33.2.so; do
    echo "===== $path ====="
    file "$path"
    if [[ "$path" != init ]]; then
      readelf -h "$path"
      readelf -A "$path"
      readelf -d "$path" | grep NEEDED || :
    fi
  done
  echo '===== UBIFS index: original mode, uid:gid, inode size, path, link or device ====='
  "$PY" "$OUT/metadata.py"
} > "$OUT/layout.txt"
