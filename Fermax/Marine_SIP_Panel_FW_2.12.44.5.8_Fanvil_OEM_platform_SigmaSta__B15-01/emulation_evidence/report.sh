#!/bin/sh
echo '=== guest report ==='
uname -a
cat /proc/uptime
mount
lsmod
ifconfig -a
cat /var/run/postdetect
echo '=== processes ==='
ps
echo '=== netstat begin ==='
netstat -lntup || netstat -ln
echo '=== netstat end ==='
echo '=== dmesg begin ==='
dmesg
echo '=== dmesg end ==='
echo '=== report complete ==='
