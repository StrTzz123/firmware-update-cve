#!/bin/bash
set -euo pipefail
stage=$1
mkdir -p _work/rootfs/lab
cp "$HOME"/datasets/kernels/malta_419_modules/{mii,pcnet32}.ko _work/rootfs/lab/
if [[ "$stage" == native ]]; then
  cp out/guest-boot.sh _work/rootfs/lab/boot
  cp out/guest-watch.sh _work/rootfs/lab/watch
elif [[ "$stage" == diag ]]; then
  bash out/compat-diag.sh
  cp out/guest-boot-compat.sh _work/rootfs/lab/boot
  cp out/guest-watch-diag.sh _work/rootfs/lab/watch
else
  bash out/compat.sh
  cp out/guest-boot-compat.sh _work/rootfs/lab/boot
  cp out/guest-watch-compat.sh _work/rootfs/lab/watch
fi
chmod 755 _work/rootfs/lab/{boot,watch}
(
 cd _work/rootfs
 find . -print0 | LC_ALL=C sort -z | cpio --null -o -H newc --owner=0:0 | gzip -1n
) >_work/rootfs.cpio.gz 2>"out/$stage-pack.log"
