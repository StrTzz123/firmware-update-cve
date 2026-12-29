#!/usr/bin/env bash
set -euo pipefail
cd "$ROOT"
find . -print0 | LC_ALL=C sort -z | cpio --null -o -H newc --owner=0:0 --reproducible | gzip -1n > "$BASE/_work/root.cpio.gz"

