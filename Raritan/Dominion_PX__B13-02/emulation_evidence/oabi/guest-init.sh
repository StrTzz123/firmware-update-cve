#!/lab/busybox sh
export PATH=/bin:/sbin:/usr/bin:/usr/sbin
b=/lab/busybox
$b mount -t devtmpfs devtmpfs /dev
exec </dev/console >/dev/console 2>&1
$b mkdir -p /dev/pts
$b mount -t proc proc /proc
$b mount -t sysfs sysfs /sys
echo "== lab: early userspace =="
$b uname -a
$b ip link set lo up
$b ip link set eth0 up
$b ip addr add 192.168.77.10/24 dev eth0
/bin/busybox echo "== lab: vendor BusyBox executed =="
echo "vendor busybox rc=$?"
(
for wait in 5 10 15 20; do
  $b sleep "$wait"
  echo "== lab: snapshot =="
  $b cat /proc/uptime
  $b ps w
  $b ip address
  echo "== lab: netstat =="
  $b netstat -lntup
  echo "== lab: end netstat =="
  $b ls -ld /config /flashdisk /tmp/webpages /var/webpages
  $b tail -n 25 /var/log/messages
  echo "== lab: end snapshot =="
done
) </dev/null >/dev/console 2>&1 &
echo "== lab: exec /bin/init =="
exec /bin/init
