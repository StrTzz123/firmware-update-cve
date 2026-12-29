#!/lab/busybox sh
export PATH=/usr/sbin:/usr/bin:/sbin:/bin
b=/lab/busybox
exec </dev/console >/dev/console 2>&1
echo '[lab] OpenWrt armvirt built-in drivers'
$b mount -t proc proc /proc
$b mount -t sysfs sysfs /sys
$b sleep 1
$b ip link show
for node in /sys/class/virtio-ports/vport*p1; do
  if [ -f "$node/dev" ]; then
    nums=$($b cat "$node/dev")
    echo "[lab] observer uses $node ($nums)"
    $b mknod /lab/obs c "${nums%:*}" "${nums#*:}"
    break
  fi
done
if [ -c /lab/obs ]; then
  /lab/watch.sh </dev/null >/lab/obs 2>&1 &
else
  /lab/watch.sh </dev/null >/dev/console 2>&1 &
fi
$b umount -l /sys
$b umount -l /proc
echo '[lab] exec original /init'
exec /init
