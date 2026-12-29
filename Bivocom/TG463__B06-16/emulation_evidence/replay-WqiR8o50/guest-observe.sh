#!/bin/sh
export PATH=/usr/sbin:/usr/bin:/sbin:/bin
echo '=== observer online, ttyS1 ==='
for interval in 6 12 16 20 20 20 20 20 20; do
  sleep "$interval"
  echo '=== SNAPSHOT ==='
  cat /proc/uptime
  echo '=== PROCESSES ==='
  ps w || ps
  echo '=== END PROCESSES ==='
  echo '=== NETSTAT ==='
  netstat -lntup || netstat -lntu
  echo '=== END NETSTAT ==='
  echo '=== NETWORK ==='
  ifconfig -a
  route -n
  echo '=== END NETWORK ==='
  echo '=== BOOT ==='
  cat /proc/1/comm
  cat /proc/mounts
  if [ -e /tmp/sys_booting ]; then echo 'sys_booting=present'; else echo 'sys_booting=absent'; fi
  ls -l /tmp/run/ubus.sock /dev/console /dev/ttyS1 /proc/mtd
  echo '=== END BOOT ==='
  echo '=== LOG ==='
  [ ! -f /var/log/messages ] || tail -45 /var/log/messages
  echo '=== END LOG ==='
  echo '=== END SNAPSHOT ==='
done
