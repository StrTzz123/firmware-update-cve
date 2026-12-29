#!/bin/busybox sh
export PATH=/bin:/sbin:/usr/bin:/usr/sbin
/bin/busybox mount -t devtmpfs devtmpfs /dev
exec </dev/console >/dev/console 2>&1
/bin/busybox --install -s /bin
mount -t proc proc /proc
mount -t sysfs sysfs /sys
ln -sf /bin/busybox /sbin/ifconfig
ln -sf /bin/busybox /sbin/route
mkdir -p /config/param /config/onvif
mkdir -p /dev/pts /dev/shm /var/log /var/tmp /var/run /var/lock
mount -t devpts devpts /dev/pts
mount -t tmpfs tmpfs /dev/shm
ulimit -c 0
hostname lab-arm
echo '[lab] temporary init'
uname -a
for m in virtio_mmio virtio_console virtio-rng failover net_failover virtio_net; do
  insmod "/lab/$m.ko" || echo "[lab] insmod $m failed"
done
sleep 1
ip link set lo up
ip link set eth0 up
ip addr add 10.0.2.15/24 dev eth0
ip addr
exec 3>&1
for port in /sys/class/virtio-ports/*; do
  test -r "$port/dev" || continue
  echo "$port $(cat "$port/name") $(cat "$port/dev")"
  major_minor=$(cat "$port/dev")
  mknod /dev/lablog c "${major_minor%:*}" "${major_minor#*:}"
  exec 3>/dev/lablog
  break
done
echo '[lab] initial network' >&3
ip addr >&3
ip route >&3
export LD_LIBRARY_PATH=/lib:/usr/lib
echo '[lab] original ix3000, ELF dependencies'
/lib/ld-linux.so.3 --list /usr/ix3000
snapshot() {
  echo "[lab] snapshot $1 uptime $(cut -d' ' -f1 /proc/uptime)"
  ps
  echo 'netstat -lntue'
  netstat -lntue
  echo 'ix3000 sockets from /proc'
  for pid in $(pidof ix3000); do
    ls -l /proc/$pid/fd/ | grep 'socket:'
  done
  for x in tcp tcp6 udp udp6; do echo /proc/net/$x; cat /proc/net/$x; done
  echo 'ip -4 addr' 
  ip -4 addr
  echo "[lab] end $1"
}
snapshot before >&3 2>&1
echo '[lab] starting /usr/ix3000'
(
  cd /usr
  ./ix3000
  echo "[lab] ix3000 exit=$?"
) &
for t in 2 5 9 10 12 12; do
  sleep "$t"
  snapshot "step-$t" >/tmp/lab-snapshot 2>&1
  cat /tmp/lab-snapshot >&3
  echo "[lab] probe window $(cut -d' ' -f1 /proc/uptime)"
done
echo '[lab] done'
sync
poweroff -f
while :; do sleep 10; done
