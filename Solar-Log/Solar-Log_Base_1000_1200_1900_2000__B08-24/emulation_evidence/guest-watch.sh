#!/bin/sh
export PATH=/sbin:/bin:/usr/sbin:/usr/bin
if [ -e /dev/vport0p1 ]; then exec >/dev/vport0p1 2>&1; fi
snap() {
  echo "=== snapshot $1 ==="
  cat /proc/uptime
  runlevel
  ip -br addr
  ps w
  echo '=== netstat ==='
  netstat -lntup
  echo '=== end netstat ==='
  ls -l /tmp/sl_socket:0 /etc/lighttpd.d/ssl/solarlog.pem
  grep 'sl_socket' /proc/net/unix
  cat /var/log/check_integrity_sldata
  echo "=== snapshot done $1 ==="
}
sleep 8
snap 1
sleep 16
snap 2
sleep 22
snap 3
cat /proc/mounts
tail -n 35 /var/log/messages
echo '=== observe done ==='
