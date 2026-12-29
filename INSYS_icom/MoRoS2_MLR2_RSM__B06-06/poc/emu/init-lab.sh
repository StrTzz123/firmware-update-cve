#!/lab/busybox sh
# Lab init for qemu-system-arm (no KS8695 board): RAM MTD + two virtio NICs, then hand over to the
# vendor /init -> bin/busybox -> /etc/rc -> /usr/bin/startup_moros. Nothing of the firmware is modified.
B=/lab/busybox
export PATH=/sbin:/bin:/usr/sbin:/usr/bin
$B mount -t proc proc /proc
$B mount -t sysfs sysfs /sys
$B mount -t devtmpfs devtmpfs /dev
echo '=== LAB: RAM flash and virtual NICs ==='
$B cat /proc/mtd
if [ ! -c /dev/mtd4 ]; then echo 'LAB: MTD layout missing'; $B poweroff -f; exit 1; fi
$B dd if=/lab/env.bin of=/dev/mtdblock1 bs=65536 seek=2 conv=notrunc
$B dd if=/lab/system.uimg of=/dev/mtdblock2 bs=65536
$B dd if=/lab/data.sq of=/dev/mtdblock3 bs=65536
$B sync
if $B mount -t jffs2 /dev/mtdblock4 /etc_flash; then
    # fresh config partition: seed it with the firmware's own /etc (what the vendor's `write_default` does).
    # From the second boot on, the PoC marker is present and the partition is left untouched.
    if ! [ -e /etc_flash/PWNED_BY_CVE_POC ]; then $B cp -a /etc/. /etc_flash/; fi
    $B sync
    $B umount /etc_flash
fi
echo '=== LAB: starting firmware /init ==='
$B umount /dev
$B umount /sys
$B umount /proc
/lab/observe </dev/null >/dev/console 2>&1 &
exec /init
