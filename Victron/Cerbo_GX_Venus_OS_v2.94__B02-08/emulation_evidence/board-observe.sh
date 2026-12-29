#!/bin/sh
export PATH=/sbin:/bin:/usr/sbin:/usr/bin
echo "LAB-OBSERVE"
uname -a
cat /proc/cmdline
for rounds in 1 2 3 4 5 6 7 8 9 10 11 12; do
  sleep 7
  echo "=== SAMPLE $rounds ==="
  cat /proc/uptime
  readlink /proc/1/exe
  runlevel
  ip -4 addr show
  if ! ip -4 addr show dev eth0 | grep -q '10.0.2.15/'; then
    echo 'LAB: restoring emulated Ethernet address'
    ip link set eth0 up
    ip addr add 10.0.2.15/24 dev eth0
  fi
  echo '=== NETSTAT ==='
  netstat -lntu
  echo '=== END NETSTAT ==='
  case "$rounds" in
    1|3|6|10|12)
      cat /proc/mounts
      cat /run/data-partition-state
      cat /run/versions
      ps w
      if [ "$rounds" -ge 3 ]; then
        echo "=== SOCKET OWNERS ==="
        python3 -B /lab-listeners.py
        echo "=== END SOCKET OWNERS ==="
      fi
      svstat /service/*
      ls -l /var/run/php* /run/www /var/volatile/log/hiawatha
      for l in /var/volatile/log/hiawatha/{system,error}.log /var/log/messages /var/log/php-fpm.log; do
        if [ -f "$l" ]; then echo "=== $l ==="; tail -20 "$l"; fi
      done
    ;;
  esac
  echo "=== END SAMPLE $rounds ==="
done
