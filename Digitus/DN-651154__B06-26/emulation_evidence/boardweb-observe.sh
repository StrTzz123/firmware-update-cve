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
for pid in $(pidof snmp); do
   echo "snmp pid=$pid sockets"
   ls -l /proc/$pid/fd | grep 'socket:'
done
cat /proc/mounts /proc/modules
echo "RAM key count"; ls /lab/kv | wc -l
echo '===== runos_modules ====='
/runos/bin/nvram get runos_modules
echo '===== end modules =====' 
sleep 7
snapshot normal
if ! pidof httpd; then
   echo "===== manual httpd ====="
   (cd / && /runos/bin/httpd -d; echo "httpd launch rc=$?") &
fi
sleep 9
snapshot last
for pid in $(pidof httpd mono msger zebra statistics vlog timer); do
   echo "$(cat /proc/$pid/comm) pid=$pid sockets"
   ls -l /proc/$pid/fd | grep 'socket:'
done
dmesg
echo '===== collected ====='
sleep 6
snapshot post
echo '===== post done ====='
