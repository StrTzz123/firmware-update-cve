#!/bin/sh
export PATH=/sbin:/bin:/usr/sbin:/usr/bin
exec </dev/null >/dev/console 2>&1
echo '=== B04 rc5 scripts completed ==='
touch /run/b04-rc-complete
snapshot() {
  cat /proc/uptime
  ifconfig -a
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
sockets() {
  for net in tcp tcp6 udp udp6; do
    echo "FILE /proc/net/$net"
    cat /proc/net/$net
  done
  for d in /proc/[0-9]*; do
    read -r name < "$d/comm" || continue
    case "$name" in
      sbox|nginx|dropbear|chronyd|sc-control|udhcpc|syslogd|avahi-daemon|miniupnpd)
        echo "OWNER ${d##*/} $name"
        ls -l "$d/fd/" 2>/dev/null | grep 'socket:\['
        ;;
    esac
  done
}
(
  sleep 5
  echo '=== B04 early netstat ==='
  cat /proc/uptime
  netstat -lntu
  echo '=== B04 end early netstat ==='
  n=0
  while [ "$n" -lt 45 ]; do
    if grep -Eq ':[0]*50 [0-9A-F]+:0000 0A ' /proc/net/tcp; then
      echo '=== B04 HTTP port 80 listening ==='
      cat /proc/uptime
      break
    fi
    sleep 1
    n=$((n+1))
  done
  sleep 3
  echo '=== B04 state ==='
  uname -a
  cat /proc/cmdline /etc/mw-release
  ls -l /proc/1/exe
  cat /proc/mounts
  cat /proc/mtd
  lsmod
  snapshot
  echo '=== B04 netstat ==='
  netstat -lntu
  echo '=== B04 end netstat ==='
  echo '=== B04 sockets ==='
  sockets
  echo '=== B04 end sockets ==='
  /usr/sbin/nginx -t
  echo '=== B04 probe now ==='
  sleep 28
  echo '=== B04 late state ==='
  snapshot
  echo '=== B04 late netstat ==='
  netstat -lntu
  echo '=== B04 end late netstat ==='
  echo '=== B04 late sockets ==='
  sockets
  echo '=== B04 end late sockets ==='
  echo '=== B04 repeat now ==='
  sleep 9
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
