#!/bin/sh
snapshot() {
   echo "===== snapshot $1 ====="
   cat /proc/uptime
   ifconfig -a
   ps
   echo '=== netstat begin ==='
   netstat -lntu
   echo '=== netstat end ==='
   cat /proc/net/tcp /proc/net/tcp6 /proc/net/udp /proc/net/udp6
   echo "===== end $1 ====="
}
echo 'B06-26 | diagnostic serial'
sleep 5
snapshot early
cat /proc/mounts /proc/modules
echo "===== manual httpd ====="
if ! pidof httpd; then
  (cd / && /runos/bin/httpd -d; echo "httpd launch rc=$?") &
fi
sleep 6
snapshot normal
sleep 6
snapshot last
dmesg
echo '===== collected ====='
