#!/bin/sh
export PATH=/sbin:/bin:/usr/sbin:/usr/bin:/pfrm2.0/bin
for wait in 9 16 15 18; do
  sleep $wait
  echo '[lab] sample'
  cat /proc/uptime
  ps
  echo '[lab] dmesg tail'
  dmesg | tail -24
  echo '[lab] dmesg end'
  if [ -f /tmp/system.db ]; then
    LD_LIBRARY_PATH=/pfrm2.0/lib /pfrm2.0/bin/sqlite3 /tmp/system.db 'select count(*) from sqlite_master where type="table";'
    echo "[lab] DB check rc=$?"
  fi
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
sleep 5
echo '[lab] done'
