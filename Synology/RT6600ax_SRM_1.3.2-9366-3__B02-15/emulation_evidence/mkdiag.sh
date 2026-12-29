#!/usr/bin/env bash
set -euo pipefail
cd "$W"
mkdir -p diag/{dev,proc,sys,tmp,lab/bin,lab/lib}
cp tools/usr/bin/busybox diag/lab/
cp tools/usr/lib/aarch64-linux-gnu/{ld-linux-aarch64.so.1,libc.so.6,libm.so.6} diag/lab/lib/
install -m 0755 "$O/diag-init.sh" diag/lab/init
cp raw.cpio.gz diag.cpio.gz
(cd diag && find . -print0 | LC_ALL=C sort -z | cpio --null --create -H newc --owner=0:0) | gzip -1 >> diag.cpio.gz
