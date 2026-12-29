#!/lab/busybox sh
# rdinit for the emulated device (helper shell only; vendor /init is exec'd untouched).
export PATH=/usr/sbin:/usr/bin:/sbin:/bin
b=/lab/busybox
exec </dev/console >/dev/console 2>&1
$b mount -t proc proc /proc
$b mount -t sysfs sysfs /sys
$b sleep 1
for node in /sys/class/virtio-ports/vport*p1; do
  if [ -f "$node/dev" ]; then
    nums=$($b cat "$node/dev")
    $b mknod /lab/obs c "${nums%:*}" "${nums#*:}"
    break
  fi
done
if [ -c /lab/obs ]; then
  /lab/poc.sh </dev/null >/lab/obs 2>&1 &
else
  /lab/poc.sh </dev/null >/dev/console 2>&1 &
fi
$b umount -l /sys
$b umount -l /proc
echo '[lab] exec original /init'
exec /init
