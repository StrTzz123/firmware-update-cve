#!/bin/sh
export PATH=/usr/sbin:/usr/bin:/sbin:/bin
for n in 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15 16 17 18 19 20 21 22 23 24 25 26 27 28 29 30; do
 echo "=== SNAP $n ==="
 cat /proc/uptime
 echo '=== IP ==='
 ip addr
 echo '=== NETSTAT ==='
 netstat -lntup
 echo '=== END NETSTAT ==='
 echo '=== PROCESSES ==='
 ps w
 echo '=== END PROCESSES ==='
 if [ -f /tmp/start_time ]; then echo '[lab] rc.local start_time present'; fi
 if [ "$n" -eq 1 ]; then echo '=== MODULES ==='; cat /proc/modules; echo '=== MOUNTS ==='; cat /proc/mounts; fi
 if [ "$n" -gt 1 ]; then
  echo '=== LOGREAD ==='
  logread | tail -60
 fi
 echo "=== END SNAP $n ==="
 sleep 8
done
