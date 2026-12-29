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
echo '[lab] Waiting for R99done to set sysstat=ready. No service starts from observer.'
i=0
while [ "$i" -lt 40 ]; do
  state="$(nvram get sysstat)"
  if [ "$state" = ready ] && pidof httpd >/dev/null; then break; fi
  sleep 2
  i=$((i+1))
done
sleep 4
echo "[lab] sysstat=$(nvram get sysstat) platform=$(nvram get platform) http_enable=$(nvram show http_rule 0 enable) http_port=$(nvram show http_rule 0 port) lan0_ipaddr=$(nvram get lan0_ipaddr)"
echo '[lab] PID1 executable and interface routes'
ls -l /proc/1/exe
route -n
cat /proc/modules
snap FINAL
echo '=== PROBE NOW ==='
sleep 10
echo "[lab] post-probe sysstat=$(nvram get sysstat)"
snap POST
echo '=== DMESG BEGIN ==='
dmesg
echo '=== DMESG END ==='
echo '=== COMPLETE ==='
