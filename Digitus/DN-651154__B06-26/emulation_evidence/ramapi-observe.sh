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
echo "LD_PRELOAD=$LD_PRELOAD"; grep nvram /proc/1/maps; ls /lab/kv | wc -l
echo '===== runos_modules ====='
/runos/bin/nvram get runos_modules
echo '===== end modules =====' 
sleep 10
snapshot normal
sleep 12
snapshot last
for pid in $(pidof httpd); do
   echo "httpd pid=$pid sockets"
   ls -l /proc/$pid/fd | grep 'socket:'
done
dmesg
echo '===== collected ====='
