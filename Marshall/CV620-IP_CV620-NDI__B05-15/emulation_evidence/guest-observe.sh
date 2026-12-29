#!/bin/sh
export PATH=/bin:/sbin:/usr/bin:/usr/sbin
snapshot() {
  echo "=== $1 uptime ==="
  cat /proc/uptime
  readlink /proc/1/exe
  /sbin/runlevel
  echo "=== $1 ifconfig ==="
  ifconfig -a
  echo "=== $1 ps ==="
  ps
  echo "=== $1 netstat ==="
  netstat -lntup || netstat -an
  echo "=== $1 end-netstat ==="
  cat /proc/net/tcp /proc/net/udp
  echo "=== $1 mounts ==="
  cat /proc/mounts
  for f in /var/lumens_log/*.log /var/log/messages /tmp/error_log; do
    if test -f "$f"; then echo "=== $f ==="; tail -n 18 "$f"; fi
  done
  echo "=== $1 ready ==="
}
sleep 12
snapshot sysv
sleep 8
if ! netstat -lnt | grep -q ':80 '; then
  echo '=== manual start: /opt/ipnc/boa -c /etc ==='
  ( cd /opt/ipnc || exit 1; ./boa -c /etc; echo "boa launch rc=$?" ) &
else
  echo '=== existing port 80, no manual start ==='
fi
sleep 6
snapshot boa
sleep 14
snapshot final
