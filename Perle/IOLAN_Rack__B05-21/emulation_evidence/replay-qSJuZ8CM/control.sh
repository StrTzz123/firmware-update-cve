#!/bin/bash
set -euo pipefail
mkdir -p out/control
cp out/diagnose _work/extra/lab/observe
chmod 755 _work/extra/lab/observe
sed 's/^null::/::/' _work/rootfs/etc/inittab >_work/extra/etc/inittab
diff -u _work/rootfs/etc/inittab _work/extra/etc/inittab >out/control/inittab.diff || [ "$?" = 1 ]
( cd _work/extra; find . \( -type f -o -path ./lab \) -print0 | LC_ALL=C sort -z | cpio --null -o -H newc --owner=0:0 ) >_work/extra.cpio
cat _work/base.cpio _work/extra.cpio >_work/boot.cpio
python out/launch.py control
