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
echo '[lab] mount state after procd initialization'
mount
echo '[lab] board data for virtual NIC in guest tmpfs'
if [ ! -e /dev/mtdblock5 ]; then
  cp /lab/board-mac.bin /dev/mtdblock5
fi
ls -l /dev/mtdblock5
/usr/sbin/macmanage get
sleep 38
snap stock
echo '--- board MAC reported at startup ---'
cat /var/macaddr.conf
ls -l /var/run/lighttpd.pid /var/www /dev/mtdblock*
echo '[lab] check Malta NIC addressing'
if ! ifconfig -a | grep -q '192.168.188.253'; then
  echo '[lab] assigning lab eth0 192.168.188.253/24'
  ifconfig eth0 192.168.188.253 netmask 255.255.255.0 up
fi
ifconfig lo 127.0.0.1 up
sleep 4
if ! netstat -lnt | grep -q ':80 '; then
  echo '[lab] no native TCP 80 after observation, starting supplied lighttpd explicitly'
  mkdir -p /var/log /var/run /tmp/lighttpd/cache/compress
  (cd /www && exec /usr/sbin/lighttpd -f /etc/lighttpd/lighttpd.conf -D) &
  sleep 3
else
  echo '[lab] native listener on TCP 80 (no manual web launch)'
fi
snap ready
echo '[lab] PROBE_NOW'
sleep 16
snap final
echo '--- LOGREAD ---'
logread
echo '--- lighttpd ---'
[ ! -f /var/log/lighttpd_error.log ] || cat /var/log/lighttpd_error.log
echo '[lab] FINISHED'
