#!/bin/sh
export PATH=/sbin:/bin:/usr/sbin:/usr/bin
echo '=== B04 rc5 scripts completed ===' >/dev/console
touch /run/b04-rc-complete
snapshot() {
  cat /proc/uptime
  ps w
  if [ -s /var/run/sbox.pid ]; then
    p="$(cat /var/run/sbox.pid)"
    echo "sbox pidfile: $p"
    if [ -r "/proc/$p/status" ]; then
      grep -E '^(Name|State|Pid|Threads):' "/proc/$p/status"
      ls -l "/proc/$p/exe"
    else echo 'sbox PID absent'; fi
  fi
}
(
  sleep 5
  echo '=== B04 state ==='
  uname -a
  cat /proc/cmdline /etc/mw-release
  ls -l /proc/1/exe
  cat /proc/mounts
  cat /proc/mtd
  lsmod
  ifconfig -a
  snapshot
  echo '=== B04 netstat ==='
  netstat -lntup || netstat -lntu
  echo '=== B04 end netstat ==='
  cat /proc/net/tcp /proc/net/tcp6 /proc/net/udp /proc/net/udp6
  /usr/sbin/nginx -t
  echo '=== B04 probe now ==='
  sleep 24
  echo '=== B04 late state ==='
  snapshot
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
