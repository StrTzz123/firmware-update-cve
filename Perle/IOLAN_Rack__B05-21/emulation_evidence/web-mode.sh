#!/bin/bash
set -euo pipefail
cp out/observe _work/extra/lab/observe
chmod 755 _work/extra/lab/observe
cp out/lab-init _work/extra/lab-init
chmod 755 _work/extra/lab-init
# In this pass only, retain the firmware's sysinit commands, omit the restarting
# supervisor, and use tmpfs for volatile state in the absence of a product disk.
sed -e 's/^null::/::/' -e '/^::respawn:\/usr\/bin\/perleinit$/d' \
  -e '/^::sysinit:\/usr\/bin\/init_var$/a ::sysinit:/bin/mkdir -p /var/volatile/log /var/volatile/tmp' \
  -e '/^::sysinit:\/bin\/mount -a$/a ::sysinit:/bin/mount -t tmpfs tmpfs /product' \
  _work/rootfs/etc/inittab >_work/extra/etc/inittab
diff -u _work/rootfs/etc/inittab _work/extra/etc/inittab >out/inittab.diff || [ "$?" = 1 ]
( cd _work/extra; find . \( -type f -o -path ./lab \) -print0 | LC_ALL=C sort -z | cpio --null -o -H newc --owner=0:0 ) >_work/extra.cpio
cat _work/base.cpio _work/extra.cpio >_work/boot.cpio
python out/launch.py
