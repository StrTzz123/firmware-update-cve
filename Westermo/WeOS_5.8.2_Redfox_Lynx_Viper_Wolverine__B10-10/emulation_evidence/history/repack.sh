#!/usr/bin/env bash
set -euo pipefail
cd "$BASE/_work"
cp "$BASE/out/$1" Dagger/lab-init
cp Dagger/lab-init Dagger/init
cp "$BASE/out/observe-auto" Dagger/lab/observe
chmod 755 Dagger/{init,lab-init,lab/observe}
(cd Dagger && find . -print0 | cpio --null -o --owner=0:0 -H newc) | gzip -1 > initrd.cpio.gz
