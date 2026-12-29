#!/bin/sh
# Guest helper for the B08-13 PoC VM, started by /lab/start before the vendor /init.
# Waits until the vendor /init has mounted procfs and populated /dev (mdev -s),
# then provides the NAND flash that QEMU virt has no hardware for:
#   - nandsim (2048-byte pages, 128 KiB erase blocks) with the NVS4 partition sizes
#     taken from the firmware device tree (poc/fdt_mtd_table.py);
#     (mtd0 "loader" ... mtd8 "param" ... mtd12 "all": the device's numbering, some
#     vendor tools hard-code /dev/mtd8 and /dev/mtdblock8);
#   - a watchdog device (/dev/watchdog = softdog) because update gives up without one;
#   - /proc/mtd replaced by a bind-mounted text file carrying the real table.
# It also points /dev/usb/usbhd1 at the "USB stick" (FAT-formatted virtio disk).
# Vendor binaries and init scripts are not touched.
export PATH=/sbin:/bin:/usr/sbin:/usr/bin
echo "[LAB] helper: waiting for vendor /init"
i=0
while [ $i -lt 300 ]; do
 [ -e /proc/mtd ] && [ -e /proc/mounts ] && grep -q ' /proc proc' /proc/mounts && break
 sleep 0.1; i=$((i+1))
done
sleep 2
insmod /lab/mtd_blkdevs.ko; insmod /lab/mtdblock.ko
insmod /lab/nandsim.ko first_id_byte=0x20 second_id_byte=0xaa third_id_byte=0x00 fourth_id_byte=0x15 \
	parts=2,2,2,16,2,40,120,256,64,8,8,504 || echo "[LAB] nandsim insmod failed"
sleep 1
echo "[LAB] helper: kernel /proc/mtd with nandsim:"; cat /proc/mtd
# nandsim with parts= registers the partitions as mtd0..mtd11 (loader ... download) and the
# whole chip as mtd12 "all": the same numbering as on the real device.  The vendor watchdog
# daemon needs /dev/watchdog: softdog (soft_noboot=1 -> never reboots the VM).
insmod /lab/softdog.ko soft_noboot=1 || echo "[LAB] softdog insmod failed"
sleep 1
mdev -s
[ -e /dev/watchdog ] || ln -sf watchdog0 /dev/watchdog
mount -o bind /lab/fake_mtd /proc/mtd || echo "[LAB] bind /proc/mtd failed"
echo "[LAB] helper: /proc/mtd seen by the vendor tools:"; cat /proc/mtd
echo "[LAB] helper: /sys/class/mtd:"; for f in /sys/class/mtd/mtd[0-9]*; do case "$f" in *ro) continue;; esac; echo "$f name=$(cat $f/name) type=$(cat $f/type) dev=$(cat $f/dev)"; done
USBD=$(cat /lab/usbd 2>/dev/null)
[ -b "$USBD" ] || { n=$(cat /sys/block/vda/dev 2>/dev/null); [ -n "$n" ] && mknod /dev/vda b ${n%:*} ${n#*:}; USBD=/dev/vda; }
mkdir -p /dev/usb
ln -sf "$USBD" /dev/usb/usbhd1
echo "[LAB] helper: /dev/usb/usbhd1 -> $(readlink /dev/usb/usbhd1); blkid: $(/sbin/blkid /dev/usb/usbhd1)"
echo "[LAB] helper: device nodes:"; ls -la /dev/mtd0 /dev/mtd8 /dev/mtd12 /dev/mtdblock8 /dev/watchdog0 /dev/watchdog 2>&1
echo "[LAB] helper done"
# diagnostics after the vendor boot flow has run
sleep 45
echo "[LAB] diag +45s"; date; ps 2>&1 | grep -vE 'autos|\]$' | head -40
for p in /proc/[0-9]*; do
 c=$(cat $p/comm 2>/dev/null)
	case "$c" in update*|do_before*) echo "pid ${p#/proc/} comm=$c state=$(grep -E '^(State|Threads)' $p/status 2>/dev/null | tr -s ' \t' ' ' | tr '\n' ';') wchan=$(cat $p/wchan 2>/dev/null)"; cat $p/stack 2>/dev/null | head -6;; esac
done
ls -la /dev/mtd0 /dev/mtd8 /dev/mtd12 /dev/mtdblock8 2>&1 | cut -c1-120
cat /proc/mtd
sleep 30
echo "[LAB] diag +75s"; ps 2>&1 | grep -E 'update|do_before|sh -c' | head
echo "[LAB] stopping VM"
sync
poweroff -f
