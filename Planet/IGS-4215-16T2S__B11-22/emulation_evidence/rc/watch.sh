#!/bin/sh
/lab/util sleep 8
echo '=== B11-22 RC SNAPSHOT ==='
uname -a
ps
cat /proc/mounts
cat /proc/modules
ifconfig -a
echo '=== BEGIN NETSTAT ==='
netstat -lntu
cat /proc/net/tcp /proc/net/tcp6 /proc/net/udp /proc/net/udp6
echo '=== END NETSTAT ==='
echo '=== RC READY ==='
