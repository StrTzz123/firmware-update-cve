#!/lab/busybox sh
B=/lab/busybox
export PATH=/sbin:/bin:/usr/sbin:/usr/bin
$B mount -t proc proc /proc
$B mount -t sysfs sysfs /sys
$B mount -t devtmpfs devtmpfs /dev
echo '=== RAM flash and virtual NICs ==='
$B cat /proc/mtd
$B ip link
if [ ! -c /dev/mtd4 ]; then echo 'LAB: MTD layout missing'; $B poweroff -f; exit 1; fi
$B dd if=/lab/env.bin of=/dev/mtdblock1 bs=65536 seek=2 conv=notrunc
$B dd if=/lab/system.uimg of=/dev/mtdblock2 bs=65536
$B dd if=/lab/data.sq of=/dev/mtdblock3 bs=65536
$B dd if=/lab/test.pem of=/dev/mtdblock6 bs=4096
$B sync
if $B mount -t jffs2 /dev/mtdblock4 /etc_flash; then
    $B cp -a /etc/. /etc_flash/
    $B sync
    $B umount /etc_flash
fi
echo '=== Starting firmware /init ==='
$B umount /dev
$B umount /sys
$B umount /proc
/lab/observe </dev/null >/dev/console 2>&1 &
exec /init
