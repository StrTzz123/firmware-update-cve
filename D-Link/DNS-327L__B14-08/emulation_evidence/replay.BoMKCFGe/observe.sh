#!/bin/sh
exec </dev/null
for delay in 5 15 17 17 15 15 18 25; do
  sleep "$delay"
  echo '=== B14-08 SNAP ==='
  cat /proc/uptime
  if [ -e /tmp/boot_finished ]; then echo 'B14-08 boot_finished=yes'; else echo 'B14-08 boot_finished=no'; fi
  ls -ld /usr/local/tmp/image.cfs /etc/lighttpd/lighttpd.conf /var/www/web/login.html
  ifconfig -a
  ps
  echo "B14-08 mounts"
  cat /proc/mounts | grep -E " (/|/usr/local/config|/usr/local/modules) "
  echo '=== B14-08 NETSTAT ==='
  /usr/local/modules/bin/netstat -lntup
  echo '=== B14-08 ENDNET ==='
  echo '=== B14-08 END ==='
done
