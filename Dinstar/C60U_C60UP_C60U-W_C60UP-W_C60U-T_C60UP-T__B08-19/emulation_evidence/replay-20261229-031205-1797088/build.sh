#!/bin/bash
set -euo pipefail
source "$HOME/lab_runs/B08-19/out/environment.sh"
mode=$1
dest="$BASE/out/$mode"
mkdir -p "$dest" _work/add/lab
if [ "$mode" = oem ]; then
  mkdir -p _work/add/oem
  cp -a _work/jffs2/. _work/add/oem/
elif [ -d _work/add/oem ]; then
  rm -rf -- "$BASE/_work/add/oem"
fi
k="$HOME/datasets/kernels/arm_virt"
cp "$k"/modules/{virtio_mmio,failover,net_failover,virtio_net,virtio-rng,virtio_console}.ko _work/add/lab/
install -m 755 out/guest-init.sh _work/add/lab/start
install -m 755 out/guest-observe.sh _work/add/lab/observe
echo "$mode" >_work/add/lab/mode
cp out/guest-{init,observe}.sh "$dest/"
{
  date -Is
  qemu-system-arm -version
  sha256sum "$k"/vmlinuz-6.1.0-50-armmp _work/add/lab/* _work/rootfs/app/resources/www/htdocs/index.html
  cpio --version
} >"$dest/build.log"
# Keep firmware rootfs pristine, build a separate newc archive for the guest-only additions.
for tree in rootfs add; do
  (cd "_work/$tree"; find . -mindepth 1 -print0 | LC_ALL=C sort -z | cpio --null -o -H newc --owner=0:0) 2>>"$dest/build.log" >"_work/$tree.cpio"
done
cat _work/rootfs.cpio _work/add.cpio >_work/boot.cpio
ls -l _work/boot.cpio >>"$dest/build.log"
