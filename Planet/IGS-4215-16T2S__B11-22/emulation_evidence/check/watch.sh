#!/bin/sh
/lab/util sleep 5
echo '=== B11-22 after rc ==='
uname -a
cat /proc/mounts
cat /proc/modules
ifconfig -a
netstat -lntu
echo '=== launching /bin/boa -c /etc ==='
echo 7 > /proc/sys/kernel/printk
cd /
/bin/boa -c /etc &
B=$!
echo "boa pid=$B"
/lab/util sleep 5
if test -d "/proc/$B"; then
  cat /proc/$B/status
  cat /proc/$B/wchan
else
  wait $B
  echo "boa exit=$?"
fi
ls -la /var/run
ps
echo '=== BEGIN NETSTAT ==='
netstat -lntu
cat /proc/net/tcp /proc/net/tcp6 /proc/net/udp /proc/net/udp6
echo '=== END NETSTAT ==='
/lab/util sockets all
echo '=== RC READY ==='
