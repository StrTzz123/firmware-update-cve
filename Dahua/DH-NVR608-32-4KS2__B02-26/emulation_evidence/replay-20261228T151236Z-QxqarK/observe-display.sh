#!/bin/bash
# Runs only in the instrumented RAM disk. Preserve vendor PID 1 and the normal rc scripts.
export PATH=/usr/local/sbin:/usr/local/bin:/sbin:/bin:/usr/sbin:/usr/bin
(
 sleep 1
 /bin/busybox stty 115200 -echo < /dev/ttyS1
 echo '=== B02-26 guest observations ==='
 uname -a
 cat /proc/cmdline
 cat /proc/partitions
 for wait_s in 8 6 6 12 14 16 20 24 24; do
   sleep "$wait_s"
   echo '=== snapshot ==='
   cat /proc/uptime
   echo '=== netstat -lntup ==='
   netstat -lntup || netstat -lntu
   echo '=== end netstat ==='
   ls -l /dev/dri /sys/class/drm /dev/fb* /dev/snd
   cat /etc/display.conf
   ifconfig -a
   cat /proc/net/route
   ps -eo pid,ppid,stat,etime,comm | awk 'NR==1 || $2!=2'
   if [ "$wait_s" = 6 ] || [ "$wait_s" = 16 ]; then
     echo '=== hardware, mounts ==='
     cat /proc/mounts /proc/modules
     /sbin/lspci -n
     echo '=== guest sockets ==='
     cat /proc/net/tcp /proc/net/tcp6 /proc/net/udp /proc/net/udp6
   fi
   echo '=== end snapshot ==='
 done
) </dev/null >/dev/ttyS1 2>&1 &
exec /sbin/init "$@"

