#!/bin/sh
export PATH=/usr/sbin:/usr/bin:/sbin:/bin
snap(){
  echo "=== $1 ==="
  cat /proc/uptime
  echo "--- PS ---"
  ps w
  echo "--- IFCONFIG ---"
  ifconfig -a
  route -n
  echo "--- NETSTAT-$1 ---"
  netstat -lntup || netstat -lntu || netstat -ln
  echo "--- END-$1 ---"
}
echo "[lab] observer started"
sleep 3
uname -a
cat /proc/cmdline
mount
echo '[lab] load Malta PCnet drivers'
insmod /lab/mii.ko
insmod /lab/pcnet32.ko
cat /proc/modules
sleep 10
snap initial
sleep 14
snap stock
echo '[lab] check Malta NIC addressing'
if ! ifconfig -a | grep -q '192.168.188.253'; then
  echo '[lab] assigning lab eth0 192.168.188.253/24'
  ifconfig eth0 192.168.188.253 netmask 255.255.255.0 up
fi
ifconfig lo 127.0.0.1 up
sleep 3
snap ready
echo '[lab] PROBE_NOW'
sleep 18
snap final
echo '--- LOGREAD ---'
logread
echo '--- lighttpd ---'
[ ! -f /var/log/lighttpd_error.log ] || cat /var/log/lighttpd_error.log
echo '[lab] FINISHED'
