#!/usr/bin/env bash
set -euo pipefail
cd "$HOME/lab_runs/B15-13"
. out/virt.sh
"${QEMU[@]}" -machine "$MACHINE,dumpdtb=_work/virt.dtb" -serial null -serial null -netdev user,id=n0,restrict=on "${NETDEV[@]}" -kernel _work/debian/linux
python out/board.py
grep -E 'CONFIG_(ARCH_MEDIATEK|BLK_DEV_INITRD|RD_GZIP|DEVTMPFS|SERIAL_AMBA_PL011|SERIAL_8250_CONSOLE|VIRTIO_PCI|VIRTIO_MMIO)' _work/rootfs/etc/kernel.config
qemu-system-aarch64 --version
( cd _work/rootfs && find . -print0 | LC_ALL=C sort -z | cpio --null -o -H newc --owner=0:0 --quiet ) >_work/root.cpio
ls -lh _work/root.cpio
