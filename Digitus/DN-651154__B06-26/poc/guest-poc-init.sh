#!/bin/sh
# B06-26 PoC init for the full-system QEMU run (rdinit=/lab/init).
# Runs inside the unmodified vendor initramfs (BusyBox + uClibc + /runos/bin/runos_upgrade from
# the Digitus DN-651154 V3.0.6.1 image) on a generic 4.19 Malta kernel.  The emulated board has
# neither the NVRAM nor the Realtek SPI flash of the switch (the kernel has no MTD layer at all),
# so two stand-ins are created before the vendor flasher starts:
#   /proc/mtd  - a directory bind-mounted over /proc that holds a partition table with "Image" = mtd6
#   /dev/mtd6  - a plain 16 MiB file on devtmpfs standing in for the "Image" partition
# runos_upgrade is then run unmodified, natively, on every image in /lab/img (name order).
export PATH=/sbin:/bin:/usr/sbin:/usr/bin:/runos/bin
mount -t devtmpfs devtmpfs /dev
mount -t proc proc /proc
exec </dev/console >/dev/console 2>&1
mkdir -p /var/spool /tmp
echo "B06-26 | PoC run inside the vendor initramfs (full-system QEMU)"
uname -a
echo "runos_upgrade sha256: $(sha256sum /runos/bin/runos_upgrade)"
dd if=/dev/zero of=/dev/mtd6 bs=65536 count=256 2>/dev/null
mkdir -p /lab/proc
cp /lab/proc_mtd /lab/proc/mtd
mount --bind /lab/proc /proc
echo "stand-in /proc/mtd: $(tr '\n' '|' < /proc/mtd)"
echo "stand-in /dev/mtd6 : $(ls -la /dev/mtd6)"
for img in /lab/img/*; do
    rm -f /var/spool/upgrade.lock /tmp/linux.trx
    cp "$img" /tmp/linux.trx
    echo "================================================================"
    echo "image: $(basename "$img")  $(wc -c < /tmp/linux.trx) bytes"
    echo "sha256: $(sha256sum /tmp/linux.trx)"
    echo "===== runos_upgrade /tmp/linux.trx : begin ====="
    /runos/bin/runos_upgrade /tmp/linux.trx
    echo "runos_upgrade exit status: $?"
    echo "===== runos_upgrade /tmp/linux.trx : done ====="
done
echo "B06-26 | all images done"
poweroff -f
