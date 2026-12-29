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
      if [ "$p" = httpd.elf ]; then
        ls -l /proc/$pid/fd
        for t in /proc/$pid/task/*; do echo "$t $(cat $t/comm) $(cat $t/wchan)"; done
      fi
   done
 done
 echo '== IPC =='
 ls -l /tmp/redis/
 netstat -xlpn | head -55
 echo '== init script log =='
 tail -35 /tmp/log.txt
 echo '== END SNAPSHOT =='
done
