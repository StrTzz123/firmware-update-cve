#!/bin/ash
export PATH=/bin:/sbin:/usr/bin:/usr/sbin
B=/bin/busybox
snapshot() {
 echo "=== SNAP $1 ==="
 $B cat /proc/uptime
 $B cat /proc/1/comm
 $B ps
 $B ifconfig -a
 echo "=== NETSTAT $1 ==="
 /bin/netstat -lntup
 echo "=== ENDNET $1 ==="
 if [ -f /var/log/apache/error_log ]; then $B tail -n 20 /var/log/apache/error_log; fi
 echo "=== END $1 ==="
}
$B sleep 6
snapshot early
i=0
while [ "$i" -lt 44 ]; do
 if $B pidof login >/dev/null || $B pidof server >/dev/null; then break; fi
 i=$((i+1))
 $B sleep 1
done
snapshot before
$B grep flash /proc/mounts
if $B pidof login >/dev/null && ! $B pidof server >/dev/null; then
  echo '[lab] separate launch of /bin/server; console login untouched'
  ( /bin/server; echo "[lab] /bin/server return $?" ) &
fi
$B sleep 12
snapshot service
if $B pidof server >/dev/null; then
  $B sleep 15
  snapshot warm
  if ! $B ifconfig eth0 | $B grep -q '192.168.76.10'; then
    echo '[lab] Add LAN test alias after change to guest eth0'
    /bin/ifconfig eth0:lab 192.168.76.10 netmask 255.255.255.0 up
  fi
fi
$B sleep 6
if ! /bin/netstat -lnt | $B grep -qE ':(80|443)[[:space:]]'; then
 echo '[lab] /etc/init.d/webs start'
 /etc/init.d/webs start
 echo "[lab] webs return $?"
 $B sleep 3
 snapshot webs
fi
if ! /bin/netstat -lnt | $B grep -qE ':(80|443)[[:space:]]'; then
 echo '[lab] lt-httpd config test'
 /bin/lt-httpd -t
 echo '[lab] lt-httpd with extra Listen only'
 /bin/lt-httpd -C 'Listen 80'
 echo "[lab] lt-httpd return $?"
 $B sleep 4
 snapshot listen
fi
$B sleep 7
snapshot final
$B sleep 7
$B tail -n 8 /var/log/apache/access_log
echo "=== DONE ==="
