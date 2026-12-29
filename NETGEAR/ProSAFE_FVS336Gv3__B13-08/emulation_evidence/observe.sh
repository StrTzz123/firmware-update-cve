#!/bin/sh
export PATH=/sbin:/bin:/usr/sbin:/usr/bin:/pfrm2.0/bin
for wait in 8 13 20 25; do
  sleep $wait
  echo '[lab] sample'
  cat /proc/uptime
  ps
  ifconfig -a
  ls -l /tmp/system.db /var/certs/self/default
  ifconfig eth0:lab 10.0.2.15 netmask 255.255.255.0 up
  ifconfig eth0:lab
  echo '[lab] netstat begin'
  netstat -lntup || netstat -an
  cat /proc/net/tcp /proc/net/tcp6 /proc/net/udp /proc/net/udp6
  echo '[lab] netstat end'
  echo '[lab] probe'
done
sleep 8
echo '[lab] done'
