#!/bin/sh
export PATH=/bin:/sbin:/usr/bin:/usr/sbin
snap() {
  echo "=== $1 STATE BEGIN ==="
  cat /proc/uptime
  ps
  ifconfig -a
  echo "=== $1 NETSTAT BEGIN ==="
  netstat -lntu
  echo "=== $1 NETSTAT END ==="
  for table in tcp tcp6 udp udp6; do
    if [ -f "/proc/net/$table" ]; then echo "/proc/net/$table"; cat "/proc/net/$table"; fi
  done
  echo "=== $1 STATE END ==="
}
sleep 3
echo '[lab] Check kernel / NIC support'
uname -a
mount
ls -l /dev/console /dev/nvram /dev/mtdblock5
cat /proc/mtd
/lab/busd --insmod /lab/mii.ko
/lab/busd --insmod /lab/pcnet32.ko
sleep 2
ifconfig lo 127.0.0.1 up
ifconfig eth0 192.168.60.1 netmask 255.255.255.0 up
sleep 15
echo "[lab] confirm interface before snapshots"
ifconfig eth0 192.168.60.1 netmask 255.255.255.0 up
snap AUTO
echo '[lab] explicit check of Web service init configuration'
nvram get platform
nvram show http_rule 0 enable
nvram show http_rule 0 port
nvram get lan0_ipaddr
if ! pidof httpd; then
  echo '[lab] retry original service script with diagnostics'
  /etc/init.d/httpd boot
  echo "[lab] httpd script exit=$?"
  sleep 2
fi
if ! pidof httpd; then
  echo '[lab] no httpd process, try direct invocation from the firmware init script with explicit IP, port, docroot'
  /usr/sbin/httpd -p 80 -d /www -i 192.168.60.1 &
  child=$!
  sleep 3
  if ! kill -0 "$child" 2>/dev/null; then
    wait "$child"
    echo "[lab] direct httpd initial process exit=$?"
  fi
fi
sleep 2
snap FINAL
echo '=== PROBE NOW ==='
sleep 10
snap POST
echo '=== DMESG BEGIN ==='
dmesg
echo '=== DMESG END ==='
echo '=== COMPLETE ==='
