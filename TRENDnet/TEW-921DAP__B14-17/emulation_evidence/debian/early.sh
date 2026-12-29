#!/lab/busybox sh
export PATH=/usr/sbin:/usr/bin:/sbin:/bin
b=/lab/busybox
exec </dev/console >/dev/console 2>&1
echo '[lab] prepare QEMU virt drivers'
$b mount -t proc proc /proc
$b mount -t sysfs sysfs /sys
$b mount -t devtmpfs devtmpfs /dev
while read mod; do
  $b insmod "$mod" || echo "[lab] cannot load $mod"
done </lab/modules
$b sleep 1
$b ip link show
$b ls -l /dev/vport*
if [ -c /dev/vport0p1 ]; then
  /lab/watch.sh </dev/null >/dev/vport0p1 2>&1 &
else
  /lab/watch.sh </dev/null >/dev/console 2>&1 &
fi
$b umount -l /dev
$b umount -l /sys
$b umount -l /proc
echo '[lab] exec original /init'
exec /init
