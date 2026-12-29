#!/bin/sh
for period in 3 6 10 15 20 25 30 30 30 30; do
 sleep "$period"
 echo "===== BEGIN $(cat /proc/uptime) ====="
 echo '== NET =='
 ifconfig -a
 netstat -lntup
 cat /proc/net/tcp /proc/net/tcp6 /proc/net/udp /proc/net/udp6
 echo '== END NET =='
 ps w
 for p in init ham dm_app redis-server httpd.elf; do
   for pid in $(pidof "$p"); do
      echo "== $p pid $pid =="
      cat /proc/$pid/wchan; echo
      cat /proc/$pid/syscall
   done
 done
 echo '== END SNAPSHOT =='
done
