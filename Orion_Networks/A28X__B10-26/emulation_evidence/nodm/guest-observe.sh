#!/bin/sh
for period in 3 3 3 6 12 15 20 25 30 30 30; do
 sleep "$period"
 echo "===== BEGIN $(cat /proc/uptime) ====="
 echo '== NET =='
 ifconfig -a
 netstat -lntup
 cat /proc/net/tcp /proc/net/tcp6 /proc/net/udp /proc/net/udp6
 echo '== END NET =='
 ps w | grep -v "\["
 head -1 /proc/1/status
 cat /proc/1/cmdline | tr "\000" " "; echo
 for p in init ham dm_app lsm.elf redis-server httpd.elf rg-upgrade upgrade_mgmt; do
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
 cat /proc/net/unix
 echo '== init script log =='
 tail -35 /tmp/log.txt
 cat /proc/meminfo | head -6
 echo '== END SNAPSHOT =='
done
