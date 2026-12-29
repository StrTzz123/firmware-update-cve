#!/bin/busybox sh
export PATH=/bin:/sbin:/usr/bin:/usr/sbin
/bin/busybox mount -t devtmpfs devtmpfs /dev
exec </dev/console >/dev/console 2>&1
/bin/busybox --install -s /bin
mount -t proc proc /proc
mount -t sysfs sysfs /sys
mount -t tmpfs tmpfs /tmp
mkdir -p /dev/pts /dev/shm
mount -t devpts devpts /dev/pts
hostname in6014-lab
ulimit -c 0
echo '=== B05-19 INIT ==='
uname -a
for m in virtio_mmio failover net_failover virtio_net; do insmod /modules/$m.ko; done
ifconfig lo 127.0.0.1 up
ifconfig eth0 192.168.0.158 netmask 255.255.255.0 up
ifconfig -a
cd /mnt/mtd/ipc || poweroff -f
export LD_LIBRARY_PATH=/lib:/lib/arm-linux-gnueabi:/usr/lib/arm-linux-gnueabi:/mnt/mtd/ipc
for f in tmpfs/ipc_server tmpfs/onvif; do
  echo "=== loader $f ==="
  /lib/ld-linux.so.3 --list "$f"
  sha256sum "$f"
done
snapshot(){
  echo "=== SNAPSHOT $1 ==="
  cat /proc/uptime
  ifconfig -a
  ps
  echo "=== NETSTAT $1 ==="
  netstat -lntu
  echo "=== END NETSTAT $1 ==="
  cat /proc/net/tcp /proc/net/udp /proc/net/tcp6 /proc/net/udp6
  for d in /proc/[0-9]*; do
    links=$(ls -l "$d/fd" 2>/dev/null | grep 'socket:\[')
    [ -n "$links" ] && { echo "$d $(cat "$d/comm")"; echo "$links"; }
  done
}
echo '=== START COMPAT run ==='
( ./run.compat; echo "=== run.compat exit=$? ===" ) &
sleep 7
snapshot early
sleep 8
if ! pidof ipc_server >/dev/null; then
  echo '=== RETRY ipc_server FROM IPC DIRECTORY ==='
  ifconfig eth0 192.168.0.158 netmask 255.255.255.0 up
  sha256sum tmpfs/ipc_server
  ( /mnt/mtd/ipc/tmpfs/ipc_server; echo "=== ipc_server exit=$? ===" ) &
fi
sleep 4
snapshot middle
sleep 14
snapshot late
sleep 8
snapshot final
echo '=== POWER OFF ==='
poweroff -f
sleep 30

