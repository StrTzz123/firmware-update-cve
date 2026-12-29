#!/lab/busybox sh
export PATH=/bin:/sbin:/usr/bin:/usr/sbin
b=/lab/busybox
$b mount -t devtmpfs devtmpfs /dev
exec </dev/console >/dev/console 2>&1
$b mkdir -p /dev/pts
$b mount -t proc proc /proc
echo "== lab: early userspace =="
$b uname -a
$b ip link set lo up
$b ip link set eth0 up
$b ip addr add 192.168.77.10/24 dev eth0
/bin/busybox echo "== lab: vendor BusyBox executed =="
echo "vendor busybox rc=$?"
$b chmod 400 /lab/mtd1
if [ -c /dev/rtc0 ]; then
  ma=$($b stat -c '%t' /dev/rtc0)
  mi=$($b stat -c '%T' /dev/rtc0)
  $b mknod /lab/rtc c "$((0x$ma))" "$((0x$mi))"
fi
/lab/serial </dev/null >/dev/console 2>&1 &
(
for wait in 6 10 11 15 15 15 15 15; do
  $b sleep "$wait"
  echo "== lab: snapshot =="
  $b date -u
  $b cat /proc/uptime
  $b ps w
  $b ip address
  echo "== lab: netstat =="
  $b netstat -lntu
  $b cat /proc/net/tcp /proc/net/tcp6 /proc/net/udp /proc/net/udp6
  /lab/serial sockets
  echo "== lab: rmcp in-guest ping =="
  $b grep -a 'Udp:' /proc/net/snmp
  echo -n "loopback 127.0.0.1:623 -> "; $b printf '\006\000\377\006\276\021\000\000\200\000\000\201' | $b nc -u -w 2 127.0.0.1 623 | $b od -An -tx1; echo "nc rc=$?"
  echo -n "eth0 192.168.77.10:623 -> "; $b printf '\006\000\377\006\276\021\000\000\200\000\000\201' | $b nc -u -w 2 192.168.77.10 623 | $b od -An -tx1; echo "nc rc=$?"
  $b grep -a 'Udp:' /proc/net/snmp
  echo "== lab: end rmcp in-guest ping =="
  echo "== lab: end netstat =="
  $b ls -l /dev/rtc /lab/rtc /dev/mtd1 /config/!system /dev/eric0 /dev/eric1
  $b cat /proc/sys/kernel/boardtype /proc/sys/kernel/producttype /proc/sys/kernel/production
  $b ls -ld /lib/liberic_webs.so.1.0 /config /flashdisk /tmp/webpages /var/webpages
  $b tail -n 25 /var/log/messages
  echo "== lab: end snapshot =="
done
) </dev/null >/dev/console 2>&1 &
(
for wait in 9 9 9 9 9 9 9 9 9 9 9 9; do $b sleep "$wait"; done
echo "== lab: rmcp in-guest probe 127.0.0.1:623 =="
/lab/rmcpprobe -target 127.0.0.1:623 -t 20s
echo "== lab: rmcp in-guest probe 192.168.77.10:623 =="
/lab/rmcpprobe -target 192.168.77.10:623 -ping
echo "== lab: end rmcp in-guest probe =="
) </dev/null >/dev/console 2>&1 &
(
for wait in 9 9 9 9 9 9 9 9 9 9 9 9; do $b sleep "$wait"; done
echo "== lab: rmcp in-guest probe 127.0.0.1:623 =="
/lab/rmcpprobe -target 127.0.0.1:623 -t 20s
echo "== lab: rmcp in-guest probe 192.168.77.10:623 =="
/lab/rmcpprobe -target 192.168.77.10:623 -ping
echo "== lab: end rmcp in-guest probe =="
) </dev/null >/dev/console 2>&1 &
echo "== lab: exec /bin/init =="
exec /bin/init
