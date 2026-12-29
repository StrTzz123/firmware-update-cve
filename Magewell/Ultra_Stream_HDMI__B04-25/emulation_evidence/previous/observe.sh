#!/bin/sh
export PATH=/sbin:/bin:/usr/sbin:/usr/bin
echo '=== B04 rc5 scripts completed ===' >/dev/console
touch /run/b04-rc-complete
(
  sleep 5
  echo '=== B04 state ==='
  uname -a
  cat /proc/uptime /proc/cmdline /etc/mw-release
  ls -l /proc/1/exe
  cat /proc/mounts
  lsmod
  ifconfig -a
  ps w
  echo '=== B04 netstat ==='
  netstat -lntup || netstat -lntu
  echo '=== B04 end netstat ==='
  cat /proc/net/tcp /proc/net/tcp6 /proc/net/udp /proc/net/udp6
  /usr/sbin/nginx -t
  echo '=== B04 probe now ==='
  sleep 14
  echo '=== B04 late state ==='
  cat /proc/uptime
  ps w
  echo '=== B04 late netstat ==='
  netstat -lntup || netstat -lntu
  echo '=== B04 end late netstat ==='
  for f in /var/log/nginx/error.log /var/log/nginx/access.log /var/log/messages; do
    if [ -f "$f" ]; then
      echo "=== $f ==="
      tail -n 45 "$f"
    fi
  done
  echo '=== B04 dmesg ==='
  dmesg
  echo '=== B04 end dmesg ==='
  echo '=== B04 done ==='
) </dev/null >/dev/console 2>&1 &
exit 0
