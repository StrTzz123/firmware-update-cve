#!/usr/bin/env bash
set -euo pipefail
cd "$BASE/_work"
cp "$BASE/out/disk-init" Dagger/lab-init
cp "$BASE/out/$1" Dagger/lab/observe
chmod 755 Dagger/lab-init Dagger/lab/observe
if [[ "$2" != pci ]]; then cp Dagger/lab-init Dagger/init; fi
(cd Dagger && find . -print0 | cpio --null -o --owner=0:0 -H newc) | gzip -1 > initrd.cpio.gz
truncate -s 64M "$2.img"
/usr/sbin/mkfs.ext3 -q -F -L Config "$2.img"
