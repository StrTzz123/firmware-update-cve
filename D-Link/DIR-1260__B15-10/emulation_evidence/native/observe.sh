#!/bin/sh
sleep 5
echo '[B15] snapshot 1'
cat /proc/version /proc/cmdline /proc/mounts
ps
ifconfig -a
echo '[B15] netstat 1'
LD_LIBRARY_PATH=/lab /lab/ld-uClibc.so.0 /lab/busybox netstat -lntup || LD_LIBRARY_PATH=/lab /lab/ld-uClibc.so.0 /lab/busybox netstat -lntu
echo '[B15] done 1'
cat /proc/net/tcp /proc/net/udp
ls -l /var/run
sleep 10
echo '[B15] snapshot 2'
cat /proc/uptime
ps
ifconfig -a
echo '[B15] netstat 2'
LD_LIBRARY_PATH=/lab /lab/ld-uClibc.so.0 /lab/busybox netstat -lntup || LD_LIBRARY_PATH=/lab /lab/ld-uClibc.so.0 /lab/busybox netstat -lntu
echo '[B15] done 2'
for f in tcp tcp6 udp udp6 unix; do echo "/proc/net/$f"; cat "/proc/net/$f"; done
ls -l /var/run
echo '[B15] syslog'
/usr/bin/logread | tail -100
echo '[B15] end'
