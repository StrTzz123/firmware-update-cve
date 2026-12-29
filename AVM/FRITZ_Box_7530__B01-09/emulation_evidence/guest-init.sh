#!/bin/sh
export PATH=/sbin:/bin:/usr/sbin:/usr/bin
cd /
umask 022
ulimit -c 0
mode=$(cat /lab/mode)
echo "[lab] mode=$mode; starting vendor /sbin/init"
(
  while [ ! -r /proc/uptime ] || [ ! -d /var/run ]; do sleep 1; done
  echo '[lab] vendor head mounted proc and prepared var'
  for mod in virtio_mmio failover net_failover virtio_net virtio-rng; do
    insmod "/lab/$mod.ko" || echo "[lab] insmod $mod failed"
  done
  ifconfig lo 127.0.0.1 up
  ifconfig eth0 192.168.178.1 netmask 255.255.255.0 up
  if [ "$mode" != stock ]; then /bin/sh "/lab/$mode"; fi
  n=0
  while :; do
    sleep 5
    n=$((n+1))
    echo "=== LAB SNAP $n ==="
    cat /proc/uptime
    ps w
    ifconfig -a
    echo '=== LAB NETSTAT ==='
    netstat -lntup || netstat -an
    echo '=== LAB END NETSTAT ==='
    for t in tcp tcp6 udp udp6; do echo "/proc/net/$t"; cat /proc/net/$t; done
    ls -l /var/html /var/default /var/environment.cache /var/log
    echo "=== LAB END SNAP $n ==="
    sleep 5
  done
) </dev/null >/dev/console 2>&1 &
exec /sbin/init
