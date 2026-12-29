#!/bin/bash
set -eu
mkdir -p out/diagnostic
cp out/diagnose _work/extra/lab/observe
chmod 755 _work/extra/lab/observe
sed -e 's/^null::/::/' -e 's|^::respawn:/usr/bin/perleinit$|::respawn:/usr/bin/perleinit perleinit.log|' -e '/^::sysinit:\/usr\/bin\/init_var$/a ::sysinit:/bin/mkdir -p /var/volatile/log /var/volatile/tmp' _work/rootfs/etc/inittab >_work/extra/etc/inittab
diff -u _work/rootfs/etc/inittab _work/extra/etc/inittab >out/diagnostic/inittab.diff || [ "$?" = 1 ]
( cd _work/extra; find . \( -type f -o -path ./lab \) -print0 | LC_ALL=C sort -z | cpio --null -o -H newc --owner=0:0 ) >_work/extra.cpio
cat _work/base.cpio _work/extra.cpio >_work/boot.cpio
python out/launch.py diagnostic
