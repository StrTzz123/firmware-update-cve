#!/bin/sh
# Read-only observation. Leave firmware service scheduling entirely to init and sysevent.
export PATH=/bin:/sbin:/usr/bin:/usr/sbin
snapshot() {
  echo
  echo "+++BEGIN $1+++"
  cat /proc/uptime
  cat /proc/1/comm
  ip -4 addr show
  {
    echo "+++NET $1+++"
    netstat -lntup
    echo "+++ENDNET $1+++"
  } >/tmp/lab-net.$1 2>&1
  cat /tmp/lab-net.$1
  ps
  ls -l /tmp/lighttpd.conf /var/run/lighttpd.pid /var/run/syseventd.pid
  for s in system-status lan-status httpd-status jnap-status; do
    echo "[LAB] $s=$(sysevent get "$s")"
  done
  echo "+++END $1+++"
}
sleep 30
snapshot early
sleep 50
snapshot native
sleep 33
snapshot web
sleep 28
snapshot late
sleep 24
snapshot final
if [ -f /tmp/lighttpd.conf ]; then
  echo '+++CONF+++'
  grep -E '^server\.(bind|document-root)|^\$SERVER|\^/\$' /tmp/lighttpd.conf
  echo '+++ENDCONF+++'
fi
echo '+++COMPLETE+++'
