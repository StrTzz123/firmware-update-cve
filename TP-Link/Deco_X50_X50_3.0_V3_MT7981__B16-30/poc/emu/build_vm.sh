#!/usr/bin/env bash
# Build the full-system lab image for the Deco X50 rootfs (after Codex's recipe in
# emulation_evidence/: Alpine "virt" kernel + vendor rootfs as initramfs; the vendor
# 5.4.124 kernel has no driver for QEMU's virt UART/ NIC).
#   Usage: bash build_vm.sh <work dir W> <vendor rootfs dir> <CT base64>
# W must be empty except for scratch output; the rootfs is read in place (not modified).
# Needs cpio (in the iotverify conda env on the Tsinghua server), curl, python3; downloads ~50 MB once.
set -euo pipefail
export PATH=$HOME/.conda/envs/iotverify/bin:$PATH   # cpio lives only here on the Tsinghua server
W=$(realpath -s "$1"); RF=$(realpath "$2"); CT=$3; HERE=$(cd "$(dirname "$0")" && pwd)
export W    # prepare.py / mkinit.py (from emulation_evidence) read the work dir from $W
base=https://mirrors.tuna.tsinghua.edu.cn/alpine/v3.21/releases/aarch64/netboot
mkdir -p "$W"; cd "$W"
[ -e rootfs ] || ln -s "$RF" rootfs
if [ ! -s initramfs-virt ] || ! sha256sum -c --status <<'SUM'
9e24e2ae4db247fe7f05034b7b2d351a0c8b1e5cb0f174e58789476493fd0b97  vmlinuz-virt
a42207383e03b28cc32e7856932885c66276c3d4caf633637a03ca1086f16344  initramfs-virt
SUM
then
  for f in vmlinuz-virt initramfs-virt; do curl -q -fsSL --max-time 120 --retry 2 "$base/$f" -o "$f"; done
fi
sha256sum -c <<'SUM'
9e24e2ae4db247fe7f05034b7b2d351a0c8b1e5cb0f174e58789476493fd0b97  vmlinuz-virt
a42207383e03b28cc32e7856932885c66276c3d4caf633637a03ca1086f16344  initramfs-virt
SUM
mkdir -p alpine
(cd alpine; gzip -dc ../initramfs-virt | cpio -idm --no-absolute-filenames 'bin/busybox' 'lib/ld-musl-aarch64.so.1' 'lib/modules/*/virtio_net.ko' 'lib/modules/*/net_failover.ko' 'lib/modules/*/failover.ko' 'lib/modules/*/virtio-rng.ko' 'lib/modules/*/virtio_mmio.ko' 'lib/modules/*/modules.dep' 'lib/modules/*/rng-core.ko' 2>/dev/null)
rm -rf extras; mkdir -p extras/lab          # prepare.py fills extras/lab with busybox, musl and the virtio modules
python "$HERE/prepare.py"
install -m 755 "$HERE/init" extras/init
sed "s|@@CT_B64@@|$CT|" "$HERE/observe" > extras/lab/observe; chmod 755 extras/lab/observe
install -m 755 "$HERE/poc.lua" extras/lab/poc.lua
python "$HERE/mkinit.py" | gzip -1 > initrd.gz
ls -l Image-virt initrd.gz
