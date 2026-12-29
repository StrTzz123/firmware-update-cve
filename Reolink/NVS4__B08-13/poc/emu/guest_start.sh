#!/bin/sh
# Guest init (rdinit=/lab/start) for the B08-13 PoC VM.  Lab preparation only:
# load modules, prepare the "USB stick" (/lab/usb + mkfs.vfat'd virtio disk),
# install the lab mount shim, then hand control to the UNMODIFIED vendor /init (BusyBox init -> rcS -> S99_Sysctl
# -> cd /mnt/app; ./do_before_app).  Nothing of the vendor rootfs is modified.
export PATH=/sbin:/bin:/usr/sbin:/usr/bin
ulimit -c 0
[ -c /dev/console ] || mknod /dev/console c 5 1
[ -c /dev/null ] || mknod /dev/null c 1 3
exec </dev/console >/dev/console 2>&1
echo "[LAB] start: modules, USB stick"
mount -t proc proc /proc
mount -t sysfs sysfs /sys
PAK=$(sed -n 's/.*LAB_PAK=\([^ ]*\).*/\1/p' /proc/cmdline)
BOARD=$(sed -n 's/.*LAB_BOARD=\([^ ]*\).*/\1/p' /proc/cmdline)
[ -z "$BOARD" ] && BOARD=NVR_NNT3NA54P
echo "[LAB] LAB_PAK=$PAK LAB_BOARD=$BOARD"
for m in virtio_mmio virtio_blk failover net_failover virtio_net; do
 insmod "/lab/$m.ko" || echo "[LAB] module failed: $m"
done
sleep 1
mdev -s
USBD=$(ls /dev/vd? 2>/dev/null | tail -1)
echo "[LAB] usb disk device: ${USBD:-none}"
if [ -n "$USBD" ]; then
 # raw FAT filesystem so that the vendor blkid reports TYPE="vfat" for the stick
 /sbin/mkfs.vfat "$USBD" || echo "[LAB] mkfs.vfat failed"
fi
# contents of the "USB stick" (a directory, see /lab/usbmount_shim)
mkdir -p /lab/usb/upgrade /usr/local/bin
ln -sf "/lab/poc/$PAK" /lab/usb/upgrade/NVS4.evil.paks
printf 'dst_ver="999_00000000"\nboard="%s"\nmodel="NVS4"\n' "$BOARD" > /lab/usb/upgrade/descriptor
echo "[LAB] USB stick /upgrade:"; ls -la /lab/usb/upgrade
echo "[LAB] descriptor:"; cat /lab/usb/upgrade/descriptor
echo "$USBD" > /lab/usbd
cp /lab/usbmount_shim /usr/local/bin/mount && chmod 755 /usr/local/bin/mount
echo "[LAB] installed /usr/local/bin/mount (lab shim: /mnt/usb <- /lab/usb)"
ifconfig lo up
umount /sys
/lab/prepare >/dev/console 2>&1 </dev/null &
echo "[LAB] helper pid $!"
umount /proc
echo "[LAB] exec firmware /init"
exec /init
