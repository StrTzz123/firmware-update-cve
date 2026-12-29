#!/bin/sh
export PATH=/bin:/sbin:/usr/bin:/usr/sbin
snapshot() {
  echo
  echo "+++BEGIN $1+++"
  cat /proc/uptime
  cat /proc/1/comm
  ip -4 addr show
  echo "+++NET $1+++"
  netstat -lntup
  echo "+++ENDNET $1+++"
  ps
  ls -l /tmp/lighttpd.conf /var/run/lighttpd.pid /var/run/syseventd.pid /var/config/syscfg/
  echo "+++END $1+++"
}
sleep 14
snapshot early
sleep 35
snapshot native
if ! pidof lighttpd >/dev/null 2>&1; then
  echo '[LAB] No lighttpd yet; request stock service_httpd.sh httpd-start'
  ifconfig eth0 192.168.1.1 netmask 255.255.255.0 up
  /etc/init.d/service_httpd.sh httpd-start &
fi
sleep 20
snapshot web
sleep 20
snapshot late
if [ -f /tmp/lighttpd.conf ]; then
  echo '+++CONF+++'
  grep -E 'server\.(bind|document-root)|^\$SERVER|\^/\$' /tmp/lighttpd.conf
  echo '+++ENDCONF+++'
fi
echo '+++COMPLETE+++'
